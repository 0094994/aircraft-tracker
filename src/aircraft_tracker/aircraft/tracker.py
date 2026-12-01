"""Poll loop and state. No network or UI calls: provider, clock and notifier are injected."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from ..geo import bearing_deg, compass_point, haversine_km
from .models import AircraftAlert as Alert
from .providers import ProviderError

BACKOFF_STEPS = (30, 60, 120, 300)
FAILURES_BEFORE_WARNING = 5


class Tracker:
    def __init__(self, config, provider, notifier, clock=time.monotonic, sleep=time.sleep,
                 now=lambda: datetime.now(timezone.utc), log=print):
        self.cfg, self.provider, self.notifier = config, provider, notifier
        self.clock, self.sleep, self.now, self.log = clock, sleep, now, log
        self.inside = {}      # hex -> Aircraft
        self.last_alert = {}  # hex -> monotonic time
        self.polls = 0
        self.alerts_sent = 0
        self.consecutive_failures = 0
        self.backoff_level = 0
        self.warned_unreachable = False
        self.next_extra_wait = 0.0
        self.nearby_now = []        # [(aircraft, distance_km, bearing)] from the last good poll
        self.last_poll_ok = None    # wall-clock time of the last successful poll
        self.last_error = None

    # --- filtering -----------------------------------------------------
    def _passes_filters(self, ac):
        c = self.cfg
        if ac.hex in c.ignore_hex:
            return False
        if ac.on_ground:
            return bool(c.include_ground)
        if ac.altitude_ft is not None:
            if c.min_altitude_ft is not None and ac.altitude_ft < c.min_altitude_ft:
                return False
            if c.max_altitude_ft is not None and ac.altitude_ft > c.max_altitude_ft:
                return False
        return True

    def nearby(self, aircraft):
        """Return [(aircraft, distance_km, bearing)] inside the radius after filters."""
        out = []
        for ac in aircraft:
            if not self._passes_filters(ac):
                continue
            d = haversine_km(self.cfg.lat, self.cfg.lon, ac.lat, ac.lon)
            if d <= self.cfg.radius_km:
                b = bearing_deg(self.cfg.lat, self.cfg.lon, ac.lat, ac.lon)
                out.append((ac, d, b))
        out.sort(key=lambda t: t[1])
        return out

    # --- one poll ------------------------------------------------------
    def poll_once(self):
        """Returns list of alerts raised, or None if the poll failed."""
        self.polls += 1
        try:
            aircraft = self.provider.fetch(self.cfg.lat, self.cfg.lon, self.cfg.radius_km)
        except ProviderError as e:
            self._on_failure(e)
            return None
        self._on_success()

        found = self.nearby(aircraft)
        self.nearby_now = found
        self.last_poll_ok = time.time()
        now = self.clock()
        cooldown = self.cfg.cooldown_s
        self.last_alert = {h: t for h, t in self.last_alert.items() if now - t < cooldown}

        alerts = []
        current = {}
        for ac, d, b in found:
            current[ac.hex] = ac
            if ac.hex in self.inside:
                continue
            if ac.hex in self.last_alert:  # re-entered within cooldown
                continue
            alerts.append(self._make_alert(ac, d, b))
            self.last_alert[ac.hex] = now
        self.inside = current

        if self.cfg.verbose:
            self.log(f"[poll {self.polls}] returned={len(aircraft)} inside={len(found)}")
            for ac, d, _ in found:
                if ac.api_dst_nm is not None:
                    self.log(f"  {ac.hex}: ours={d:.2f} km, api dst={ac.api_dst_nm * 1.852:.2f} km")
        if not self.cfg.dry_run:
            for a in alerts:
                self.notifier.send(a)
                self.alerts_sent += 1
        return alerts

    def _make_alert(self, ac, d, b):
        return Alert(
            aircraft=ac, distance_km=d, bearing_deg=b, compass=compass_point(b),
            radius_km=self.cfg.radius_km,
            map_url=self.cfg.map_url_template.format(hex=ac.hex),
            timestamp=self.now().isoformat(timespec="seconds"),
        )

    # --- failure handling ----------------------------------------------
    def _on_failure(self, err):
        self.consecutive_failures += 1
        self.last_error = str(err)
        self.log(f"Poll failed: {err}")
        if err.backoff:
            wait = BACKOFF_STEPS[min(self.backoff_level, len(BACKOFF_STEPS) - 1)]
            self.backoff_level += 1
            self.next_extra_wait = wait
            if self.cfg.verbose:
                self.log(f"Backing off for {wait}s")
        if self.consecutive_failures >= FAILURES_BEFORE_WARNING and not self.warned_unreachable:
            self.warned_unreachable = True
            self.log("WARNING: data source looks unreachable "
                     f"({self.consecutive_failures} failed polls in a row).")

    def _on_success(self):
        if self.warned_unreachable:
            self.log("Data source recovered.")
        self.consecutive_failures = 0
        self.backoff_level = 0
        self.next_extra_wait = 0.0
        self.warned_unreachable = False

    # --- main loop -----------------------------------------------------
    def run(self, max_polls=None):
        start = self.clock()
        try:
            while max_polls is None or self.polls < max_polls:
                t0 = self.clock()
                self.poll_once()
                if max_polls is not None and self.polls >= max_polls:
                    break
                interval = max(self.cfg.poll_interval_s, self.next_extra_wait)
                self.sleep(max(1.0, interval - (self.clock() - t0)))
        except KeyboardInterrupt:
            pass
        runtime = int(self.clock() - start)
        self.log(f"Stopped. Runtime {runtime}s, polls {self.polls}, alerts {self.alerts_sent}.")