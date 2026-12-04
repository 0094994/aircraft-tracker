"""The only module that writes output: console, desktop, JSONL."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from typing import Protocol

from .geo import ft_to_m
from .aircraft.models import AircraftAlert as Alert


class Notifier(Protocol):
    def send(self, alert: Alert) -> None: ...


def _unknown(v):
    return "unknown" if v is None else v


def format_body(alert):
    a = alert.aircraft
    name = _unknown(a.callsign)
    if a.type_code:
        name += f" ({a.type_code})"
    if a.on_ground:
        alt = "on ground"
    elif a.altitude_ft is None:
        alt = "altitude unknown"
    else:
        alt = f"{a.altitude_ft:,.0f} ft ({ft_to_m(a.altitude_ft):,.0f} m)"
    spd = "speed unknown" if a.ground_speed_kt is None else f"{a.ground_speed_kt:.0f} kt"
    return (f"{name} {_unknown(a.registration)}, {alt}, {spd}, "
            f"{alert.distance_km:.1f} km {alert.compass}")


def format_title(alert):
    r = alert.radius_km
    return f"Aircraft within {r:g} km"


# SHQueryUserNotificationState values that mean "don't pop a toast":
# 2 busy (fullscreen app), 3 D3D fullscreen (games), 4 presentation mode, 6 quiet time.
_QUIET_STATES = {2, 3, 4, 6}


def windows_quiet_state():
    """True if Windows reports a fullscreen game/presentation/quiet time. False elsewhere:
    Linux (Wayland) offers no portable way to spot a fullscreen app, but the desktop's own
    Do Not Disturb still holds notifications back, and listed programs mute them (process_running)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        state = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
            return state.value in _QUIET_STATES
    except Exception:
        pass
    return False


def process_running(names):
    """True if any of the given executable names (e.g. 'eldenring.exe') is running."""
    wanted = {n.lower() for n in names if n}
    if not wanted:
        return False
    if sys.platform != "win32":
        from .linux import process_running as linux_process_running
        return linux_process_running(wanted)
    try:
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                             timeout=10, creationflags=0x08000000).stdout.lower()
        return any(f'"{n}"' in out for n in wanted)
    except Exception:
        return False


class ConsoleNotifier:
    def __init__(self, play_sound=False, out=None):
        self.play_sound, self.out = play_sound, out or sys.stdout

    def send(self, alert):
        stamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{stamp}] {format_title(alert)}: {format_body(alert)} {alert.map_url}",
              file=self.out, flush=True)
        if self.play_sound:
            self.out.write("\a")
            self.out.flush()


class JsonlNotifier:
    def __init__(self, path):
        self.path = path

    def send(self, alert):
        a = alert.aircraft
        rec = {
            "timestamp": alert.timestamp, "hex": a.hex, "callsign": a.callsign,
            "registration": a.registration, "type": a.type_code, "altitude_ft": a.altitude_ft,
            "speed_kt": a.ground_speed_kt, "distance_km": round(alert.distance_km, 3),
            "bearing_deg": round(alert.bearing_deg, 1), "lat": a.lat, "lon": a.lon,
            "map_url": alert.map_url,
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
            f.flush()


class DesktopNotifier:
    """Windows: winotify (click opens the map). Linux: notify-send (click opens the map).
    Otherwise plyer (no click), else silent with one warning."""

    def __init__(self, app_name="Aircraft Tracker", quiet_when_gaming=True, quiet_processes=()):
        self.app_name = app_name
        self.quiet_when_gaming = quiet_when_gaming
        self.quiet_processes = list(quiet_processes)
        self._warned = False
        self._send = self._pick_backend()

    def _pick_backend(self):
        if sys.platform == "win32":
            try:
                from winotify import Notification

                def send_win(alert):
                    t = Notification(app_id=self.app_name, title=format_title(alert),
                                     msg=format_body(alert), launch=alert.map_url, duration="short")
                    t.show()
                return send_win
            except Exception:
                pass
        else:
            from . import linux
            if linux.NotifySend.available():
                from .appicon import ensure_icon_png
                ns = linux.NotifySend(self.app_name, icon=ensure_icon_png(linux.icon_path()))

                def send_linux(alert):
                    ns.send(format_title(alert), format_body(alert), alert.map_url)
                return send_linux
        try:
            from plyer import notification

            def send_plyer(alert):
                notification.notify(title=format_title(alert), message=format_body(alert),
                                    app_name=self.app_name, timeout=10)
            return send_plyer
        except Exception:
            return None

    mute_until = 0.0  # time.monotonic() deadline set by the tray "mute" action

    def is_quiet(self):
        if time.monotonic() < self.mute_until:
            return True
        if not self.quiet_when_gaming:
            return False
        return windows_quiet_state() or process_running(self.quiet_processes)

    def send(self, alert):
        if self.is_quiet():
            return  # still logged to console / JSONL by the other notifiers
        if self._send is None:
            return self._warn("no desktop notification backend available")
        try:
            self._send(alert)
        except Exception as e:
            self._warn(str(e))

    def _warn(self, why):
        if not self._warned:
            self._warned = True
            print(f"WARNING: desktop notifications unavailable ({why}); console only.")


class MultiNotifier:
    def __init__(self, notifiers):
        self.notifiers = notifiers

    def send(self, alert):
        for n in self.notifiers:
            n.send(alert)