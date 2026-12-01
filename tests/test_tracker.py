import math
from types import SimpleNamespace

import pytest
from aircraft_tracker.config import Config
from aircraft_tracker.aircraft.models import Aircraft
from aircraft_tracker.aircraft.providers import ProviderError
from aircraft_tracker.aircraft.tracker import Tracker

HOME = (51.0, 0.0)


def at_km(km, hex_="aaa111", **kw):
    """Aircraft due north of home at the given distance."""
    lat = HOME[0] + math.degrees(km / 6371.0)
    return Aircraft(hex=hex_, lat=lat, lon=HOME[1], altitude_ft=kw.pop("altitude_ft", 3000), **kw)


class FakeProvider:
    def __init__(self):
        self.script = []

    def fetch(self, lat, lon, radius_km):
        r = self.script.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class Sink:
    def __init__(self):
        self.alerts = []

    def send(self, a):
        self.alerts.append(a)


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def make(**kw):
    cfg = Config(lat=HOME[0], lon=HOME[1], **kw)
    p, s, c = FakeProvider(), Sink(), Clock()
    tr = Tracker(cfg, p, s, clock=c, sleep=lambda _: None, log=lambda *_: None)
    return tr, p, s, c


@pytest.mark.parametrize("radius,inside,outside", [(10, 9.99, 10.01), (25, 24.99, 25.01)])
def test_radius_boundary(radius, inside, outside):
    tr, p, s, _ = make(radius_km=radius)
    p.script = [[at_km(inside, "a1")], [at_km(outside, "b2")]]
    tr.poll_once(); tr.poll_once()
    assert [a.aircraft.hex for a in s.alerts] == ["a1"]


def test_dedupe_five_polls_alerts_once():
    tr, p, s, _ = make()
    p.script = [[at_km(5)] for _ in range(5)]
    for _ in range(5):
        tr.poll_once()
    assert len(s.alerts) == 1


def test_leave_and_reenter_after_cooldown():
    tr, p, s, c = make(cooldown_s=600)
    p.script = [[at_km(5)], [], [at_km(5)], [], [at_km(5)]]
    tr.poll_once(); tr.poll_once()
    c.t = 10; tr.poll_once()      # re-enter within cooldown: suppressed
    assert len(s.alerts) == 1
    tr.poll_once()
    c.t = 700; tr.poll_once()     # cooldown expired: alerts again
    assert len(s.alerts) == 2


def test_stay_inside_does_not_realert_after_cooldown():
    tr, p, s, c = make(cooldown_s=600)
    p.script = [[at_km(5)], [at_km(5)]]
    tr.poll_once(); c.t = 5000; tr.poll_once()
    assert len(s.alerts) == 1


def test_failed_poll_keeps_state():
    tr, p, s, _ = make()
    p.script = [[at_km(5)], ProviderError("boom"), [at_km(5)]]
    tr.poll_once(); assert tr.poll_once() is None
    assert "aaa111" in tr.inside
    tr.poll_once()
    assert len(s.alerts) == 1


def test_last_alert_pruned():
    tr, p, _, c = make(cooldown_s=100)
    p.script = [[at_km(5)], []]
    tr.poll_once(); c.t = 500; tr.poll_once()
    assert tr.last_alert == {}


def test_filters():
    tr, p, s, _ = make(min_altitude_ft=1000, max_altitude_ft=5000, ignore_hex=["ign000"])
    p.script = [[at_km(3, "low", altitude_ft=500), at_km(3, "high", altitude_ft=9000),
                 at_km(3, "ok", altitude_ft=3000), at_km(3, "ign000"),
                 at_km(3, "gnd", altitude_ft=0, on_ground=True)]]
    tr.poll_once()
    assert [a.aircraft.hex for a in s.alerts] == ["ok"]


def test_include_ground():
    tr, p, s, _ = make(include_ground=True)
    p.script = [[at_km(3, "gnd", altitude_ft=0, on_ground=True)]]
    tr.poll_once()
    assert len(s.alerts) == 1


def test_backoff_sequence_and_reset():
    tr, p, _, _ = make()
    p.script = [ProviderError("x", backoff=True)] * 5 + [[]]
    waits = []
    for _ in range(5):
        tr.poll_once(); waits.append(tr.next_extra_wait)
    assert waits == [30, 60, 120, 300, 300]
    tr.poll_once()
    assert tr.next_extra_wait == 0 and tr.consecutive_failures == 0


def test_unreachable_warning_once():
    logs = []
    tr, p, _, _ = make()
    tr.log = logs.append
    p.script = [ProviderError("x")] * 7 + [[]]
    for _ in range(8):
        tr.poll_once()
    assert sum("unreachable" in m for m in logs) == 1
    assert any("recovered" in m for m in logs)