"""The only module that touches the network."""
from __future__ import annotations

import math
import time

import requests

from .models import Aircraft

USER_AGENT = "aircraft-proximity-tracker/0.1"
TIMEOUT_S = 10
MAX_RADIUS_NM = 250
STALE_POSITION_S = 60


class ProviderError(Exception):
    """A poll failed. `retry_after_hint` is True for 429/503 (back off)."""

    def __init__(self, message, backoff=False):
        super().__init__(message)
        self.backoff = backoff


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _str(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def parse_aircraft(raw):
    """Parse one ADS-B Exchange v2 record. Returns None if unusable."""
    try:
        hex_ = _str(raw.get("hex"))
        lat, lon = _num(raw.get("lat")), _num(raw.get("lon"))
        if not hex_ or lat is None or lon is None:
            return None
        seen_pos = _num(raw.get("seen_pos"))
        if seen_pos is not None and seen_pos > STALE_POSITION_S:
            return None
        alt_raw = raw.get("alt_baro")
        on_ground = isinstance(alt_raw, str) and alt_raw.lower() == "ground"
        alt = 0.0 if on_ground else _num(alt_raw)
        return Aircraft(
            hex=hex_.lower(), lat=lat, lon=lon,
            callsign=_str(raw.get("flight")), registration=_str(raw.get("r")),
            type_code=_str(raw.get("t")), altitude_ft=alt, on_ground=on_ground,
            ground_speed_kt=_num(raw.get("gs")), track=_num(raw.get("track")),
            seen_pos=seen_pos, api_dst_nm=_num(raw.get("dst")), api_dir=_num(raw.get("dir")),
        )
    except (AttributeError, TypeError, ValueError):
        return None


def parse_response(payload):
    if not isinstance(payload, dict):
        raise ProviderError("response was not a JSON object")
    if "error" in payload and not payload.get("ac"):
        raise ProviderError(f"API error: {payload['error']}")
    # adsb.lol / airplanes.live use "ac"; adsb.fi uses "aircraft".
    items = payload.get("ac") or payload.get("aircraft") or []
    if not isinstance(items, list):
        raise ProviderError("aircraft list was not a list")
    out = []
    for item in items:
        if isinstance(item, dict):
            a = parse_aircraft(item)
            if a:
                out.append(a)
    return out


class Provider:
    name = ""
    base_url = ""
    min_gap_s = 1.0

    def __init__(self, session=None, clock=time.monotonic, sleep=time.sleep):
        self.session = session or requests.Session()
        self._clock, self._sleep = clock, sleep
        self._last_request = None

    @staticmethod
    def radius_nm(radius_km):
        return min(MAX_RADIUS_NM, max(1, math.ceil(radius_km / 1.852)))

    def _throttle(self):
        if self._last_request is not None:
            wait = self.min_gap_s - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()

    @staticmethod
    def _redact(text, lat, lon):
        """Replace the home coordinates in `text` with placeholders."""
        for value, label in ((lat, "<lat>"), (lon, "<lon>")):
            text = text.replace(str(value), label)
        return text

    def url_for(self, lat, lon, radius_nm):
        return f"{self.base_url}/v2/point/{lat}/{lon}/{radius_nm}"

    def fetch(self, lat, lon, radius_km):
        url = self.url_for(lat, lon, self.radius_nm(radius_km))
        self._throttle()
        try:
            r = self.session.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S)
        except requests.RequestException as e:
            # Connection errors quote the request URL, which contains the user's home position.
            # Redact it so logs and error messages are safe to share.
            raise ProviderError(f"{type(e).__name__}: {self._redact(str(e), lat, lon)}") from None
        if r.status_code in (429, 503):
            raise ProviderError(f"HTTP {r.status_code}", backoff=True)
        if r.status_code != 200:
            raise ProviderError(f"HTTP {r.status_code}")
        try:
            payload = r.json()
        except ValueError:
            raise ProviderError("response was not valid JSON")
        return parse_response(payload)


class AdsbLol(Provider):
    """adsb.lol caps requests at 500 per day (x-ratelimit-limit: 500;w=86400), which allows
    one poll every ~173 s at best. That is too slow for a small radius, so adsb.fi is the default."""
    name = "adsb.lol"
    base_url = "https://api.adsb.lol"


class AdsbFi(Provider):
    """adsb.fi open data (ADSBexchange v2 compatible). No key; personal, non-commercial use,
    attribution to adsb.fi required. Documented limit: 1 request/second."""
    name = "adsb.fi"
    base_url = "https://opendata.adsb.fi/api"

    def url_for(self, lat, lon, radius_nm):
        return f"{self.base_url}/v2/lat/{lat}/lon/{lon}/dist/{radius_nm}"


class AirplanesLive(Provider):
    name = "airplanes.live"
    base_url = "https://api.airplanes.live"


PROVIDERS = {"adsb.fi": AdsbFi, "adsb.lol": AdsbLol, "airplanes.live": AirplanesLive}


def make_provider(name):
    return PROVIDERS[name]()