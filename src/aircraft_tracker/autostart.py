"""Start the app when the user logs in.

Windows: the per-user Run registry key (no admin needed).
Linux: an XDG autostart entry, ~/.config/autostart/aircraft-tracker.desktop.
"""
from __future__ import annotations

import sys
from pathlib import Path

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_NAME = "AircraftTracker"

# What the option is called in the app, in the platform's own words.
LABEL = "Start with Windows" if sys.platform == "win32" else "Start at login"
FIRST_RUN_LABEL = ("Start Aircraft Tracker when I sign in to Windows" if sys.platform == "win32"
                   else "Start Aircraft Tracker when I log in")


def _pythonw():
    exe = Path(sys.executable)
    cand = exe.with_name("pythonw.exe")
    return str(cand if cand.exists() else exe)


def command(config_path):
    if sys.platform != "win32":
        from .linux import autostart_command
        return autostart_command(config_path)
    cfg = Path(config_path).resolve()
    if getattr(sys, "frozen", False):  # packaged exe: sys.executable is the app itself
        return f'"{sys.executable}" --minimized --config "{cfg}"'
    return f'"{_pythonw()}" -m aircraft_tracker.gui --minimized --config "{cfg}"'


def is_enabled():
    if sys.platform != "win32":
        from .linux import autostart_is_enabled
        return autostart_is_enabled()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY) as k:
            winreg.QueryValueEx(k, _NAME)
            return True
    except FileNotFoundError:
        return False


def enable(config_path):
    if sys.platform != "win32":
        from .linux import autostart_enable
        return autostart_enable(config_path)
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, _NAME, 0, winreg.REG_SZ, command(config_path))


def disable():
    if sys.platform != "win32":
        from .linux import autostart_disable
        return autostart_disable()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, _NAME)
    except FileNotFoundError:
        pass
