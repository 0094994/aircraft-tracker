"""Background tracker service for the GUI. No tkinter here, so it can be tested."""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from dataclasses import replace
from pathlib import Path

from ..config import DEFAULT_MAP_URL, PROVIDER_MAP_URLS
from ..geo import compass_point
from ..notify import DesktopNotifier, JsonlNotifier, MultiNotifier
from .providers import make_provider
from .tracker import Tracker

log = logging.getLogger("aircraft_tracker")


class _Recorder:
    """Keeps recent alerts in memory for the GUI's Recent tab."""

    def __init__(self, store):
        self.store = store

    def send(self, alert):
        a = alert.aircraft
        self.store.appendleft({
            "timestamp": alert.timestamp, "hex": a.hex, "callsign": a.callsign,
            "type": a.type_code, "registration": a.registration, "altitude_ft": a.altitude_ft,
            "distance_km": alert.distance_km, "bearing_deg": alert.bearing_deg,
            "map_url": alert.map_url,
        })


def _resolve_map_url(cfg):
    if cfg.map_url_template == DEFAULT_MAP_URL and cfg.provider in PROVIDER_MAP_URLS:
        cfg.map_url_template = PROVIDER_MAP_URLS[cfg.provider]
    return cfg


class TrackerService:
    def __init__(self, cfg, provider=None):
        self.cfg = _resolve_map_url(replace(cfg))
        self.recent = deque(maxlen=200)
        self.messages = deque(maxlen=50)
        self.paused = False
        self.mute_until = 0.0
        self.desktop = None
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._provider_override = provider
        self._seed_recent()
        self.tracker = Tracker(self.cfg, provider or make_provider(self.cfg.provider),
                               self._build_notifier(), log=self._log)

    # --- setup ---------------------------------------------------------
    def _seed_recent(self):
        path = self.cfg.log_file
        if not path or not Path(path).exists():
            return
        try:
            lines = Path(path).read_text(encoding="utf-8").splitlines()[-50:]
            for line in lines:
                try:
                    self.recent.appendleft(json.loads(line))
                except ValueError:
                    pass
        except OSError:
            pass

    def _build_notifier(self):
        parts = [_Recorder(self.recent)]
        self.desktop = None
        if self.cfg.desktop_notifications:
            self.desktop = DesktopNotifier(quiet_when_gaming=self.cfg.quiet_when_gaming,
                                           quiet_processes=self.cfg.quiet_processes)
            self.desktop.mute_until = self.mute_until
            parts.append(self.desktop)
        if self.cfg.log_file:
            parts.append(JsonlNotifier(self.cfg.log_file))
        return MultiNotifier(parts)

    def _log(self, msg):
        self.messages.append((time.time(), str(msg)))
        log.info("%s", msg)

    # --- control -------------------------------------------------------
    def start(self):
        self._thread = threading.Thread(target=self._loop, name="tracker", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=3)

    def apply(self, cfg):
        """Swap in a new (already validated) config; takes effect immediately."""
        cfg = _resolve_map_url(replace(cfg))
        provider_changed = cfg.provider != self.cfg.provider
        self.cfg = cfg
        self.tracker.cfg = cfg
        if provider_changed and self._provider_override is None:
            self.tracker.provider = make_provider(cfg.provider)
        self.tracker.notifier = self._build_notifier()
        self._wake.set()

    def set_paused(self, paused):
        self.paused = paused
        self._wake.set()

    def mute_for(self, seconds):
        self.mute_until = time.monotonic() + seconds if seconds else 0.0
        if self.desktop:
            self.desktop.mute_until = self.mute_until

    @property
    def muted(self):
        return time.monotonic() < self.mute_until

    # --- loop ----------------------------------------------------------
    def _loop(self):
        while not self._stop.is_set():
            t0 = time.monotonic()
            if not self.paused:
                try:
                    self.tracker.poll_once()
                except Exception:  # never let the thread die
                    log.exception("unexpected error in poll")
                    self._log("Unexpected error in poll (see log file)")
            t = self.tracker
            interval = max(t.cfg.poll_interval_s, t.next_extra_wait, 1.0)
            self._wake.wait(max(1.0, interval - (time.monotonic() - t0)))
            self._wake.clear()

    # --- state for the GUI --------------------------------------------
    def status_text(self):
        t = self.tracker
        if self.paused:
            return "Paused"
        if t.consecutive_failures:
            return f"Data source problem ({t.consecutive_failures} failed): {t.last_error}"
        if t.last_poll_ok is None:
            return "Starting..."
        when = time.strftime("%H:%M:%S", time.localtime(t.last_poll_ok))
        extra = " | alerts muted" if self.muted else ""
        return f"OK, last poll {when}{extra}"

    def nearby(self):
        return [{"hex": a.hex, "callsign": a.callsign, "type": a.type_code,
                 "registration": a.registration, "altitude_ft": a.altitude_ft,
                 "on_ground": a.on_ground, "speed_kt": a.ground_speed_kt,
                 "distance_km": d, "bearing_deg": b, "compass": compass_point(b),
                 "map_url": self.cfg.map_url_template.format(hex=a.hex)}
                for a, d, b in list(self.tracker.nearby_now)]
