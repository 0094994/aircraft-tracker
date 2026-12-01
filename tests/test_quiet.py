from aircraft_tracker import notify
from aircraft_tracker.aircraft.models import Aircraft, Alert


def _alert():
    return Alert(Aircraft("a", 1, 2), 5.0, 90.0, "E", 10.0, "http://x", "2026-01-01T00:00:00")


def _notifier(**kw):
    sent = []
    n = notify.DesktopNotifier(**kw)
    n._send = sent.append
    return n, sent


def test_suppressed_when_windows_busy(monkeypatch):
    monkeypatch.setattr(notify, "windows_quiet_state", lambda: True)
    n, sent = _notifier()
    n.send(_alert())
    assert sent == []


def test_suppressed_when_game_process_running(monkeypatch):
    monkeypatch.setattr(notify, "windows_quiet_state", lambda: False)
    monkeypatch.setattr(notify, "process_running", lambda names: "game.exe" in names)
    n, sent = _notifier(quiet_processes=["game.exe"])
    n.send(_alert())
    assert sent == []


def test_sent_when_quiet_check_disabled(monkeypatch):
    monkeypatch.setattr(notify, "windows_quiet_state", lambda: True)
    n, sent = _notifier(quiet_when_gaming=False)
    n.send(_alert())
    assert len(sent) == 1
