"""Where the app keeps its per-user files."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "Aircraft Tracker"


def is_frozen():
    """True when running as a packaged exe (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def app_data_dir():
    """Per-user folder for config.toml, the log and the alerts file:
    %APPDATA%\\Aircraft Tracker on Windows, ~/.config/aircraft-tracker (XDG) elsewhere."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        return (Path(base) if base else Path.home() / ".config") / APP_DIR_NAME
    from .linux import app_config_dir
    return app_config_dir()


def default_config_path():
    """The packaged app always uses the per-user folder. From source, a config.toml in the
    project folder wins (developer convenience); otherwise the per-user folder is used too."""
    if not is_frozen():
        dev = Path(__file__).resolve().parents[2] / "config.toml"
        if dev.exists():
            return dev
    return app_data_dir() / "config.toml"
