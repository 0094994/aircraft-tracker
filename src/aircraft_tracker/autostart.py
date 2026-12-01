"""Start-with-Windows via the per-user Run registry key (no admin needed)."""
from __future__ import annotations

import sys
from pathlib import Path

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_NAME = "AircraftTracker"


def _pythonw():
    exe = Path(sys.executable)
    cand = exe.with_name("pythonw.exe")
    return str(cand if cand.exists() else exe)


def command(config_path):
    cfg = Path(config_path).resolve()
    if getattr(sys, "frozen", False):  # packaged exe: sys.executable is the app itself
        return f'"{sys.executable}" --minimized --config "{cfg}"'
    return f'"{_pythonw()}" -m aircraft_tracker.gui --minimized --config "{cfg}"'


def is_enabled():
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY) as k:
            winreg.QueryValueEx(k, _NAME)
            return True
    except FileNotFoundError:
        return False


def enable(config_path):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, _NAME, 0, winreg.REG_SZ, command(config_path))


def disable():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, _NAME)
    except FileNotFoundError:
        pass
