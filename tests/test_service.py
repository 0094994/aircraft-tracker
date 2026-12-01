import math
import time
from dataclasses import replace

from aircraft_tracker.config import Config, load_config, save_config, validate
from aircraft_tracker.aircraft.models import Aircraft
from aircraft_tracker.aircraft.service import TrackerService

HOME = (51.0, 0.0)


def at_km(km, hex_="aaa111"):
    return Aircraft(hex=hex_, lat=HOME[0] + math.degrees(km / 6371.0), lon=HOME[1], altitude_ft=3000)


class FakeProvider:
    def __init__(self, aircraft):
        self.aircraft, self.calls = aircraft, 0

    def fetch(self, lat, lon, radius_km):
        self.calls += 1
        return list(self.aircraft)


def cfg(**kw):
    base = dict(lat=HOME[0], lon=HOME[1], desktop_notifications=False, log_file="")
    base.update(kw)
    return Config(**base)


def test_save_load_roundtrip(tmp_path):
    c = cfg(radius_km=12.5, ignore_hex=["abc123"], quiet_processes=["game.exe"],
            log_file="alerts.jsonl", include_ground=True)
    p = tmp_path / "config.toml"
    save_config(c, p)
    back = validate(load_config(p))
    for k in ("lat", "lon", "radius_km", "ignore_hex", "quiet_processes", "log_file", "include_ground",
              "provider", "map_url_template", "quiet_when_gaming"):
        assert getattr(back, k) == getattr(c, k), k


def test_service_alerts_and_state():
    svc = TrackerService(cfg(), provider=FakeProvider([at_km(5), at_km(50, "far")]))
    svc.tracker.poll_once()
    assert [r["hex"] for r in svc.nearby()] == ["aaa111"]
    assert len(svc.recent) == 1 and "OK" in svc.status_text()


def test_apply_changes_radius_live():
    svc = TrackerService(cfg(radius_km=10), provider=FakeProvider([at_km(50)]))
    svc.tracker.poll_once()
    assert svc.nearby() == []
    svc.apply(replace(svc.cfg, radius_km=100))
    svc.tracker.poll_once()
    assert len(svc.nearby()) == 1


def test_pause_stops_polling_and_resume_works():
    prov = FakeProvider([])
    svc = TrackerService(cfg(poll_interval_s=5), provider=prov)
    svc.set_paused(True)
    svc.start()
    time.sleep(0.4)
    assert prov.calls == 0 and svc.status_text() == "Paused"
    svc.set_paused(False)
    time.sleep(0.4)
    svc.stop()
    assert prov.calls >= 1


def test_mute_propagates_to_desktop_notifier():
    svc = TrackerService(cfg(desktop_notifications=True), provider=FakeProvider([]))
    svc.mute_for(3600)
    assert svc.muted and svc.desktop.is_quiet()
    svc.mute_for(0)
    assert not svc.muted


def test_save_config_creates_missing_folder(tmp_path):
    p = tmp_path / "new" / "folder" / "config.toml"
    save_config(cfg(), p)
    assert p.exists() and validate(load_config(p)).lat == HOME[0]
