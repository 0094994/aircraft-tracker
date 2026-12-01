"""First-run setup: ask for the essentials, then hand back a validated Config."""
from __future__ import annotations

import re
import tkinter as tk
from dataclasses import replace
from tkinter import ttk

from .config import Config, ConfigError, validate

PRIVACY_NOTE = (
    "Aircraft data comes from adsb.fi, a free community network. To find nearby aircraft, each "
    "update sends your home coordinates to adsb.fi. Nothing else is sent anywhere, and your "
    "settings stay on this PC. adsb.fi's data is for personal, non-commercial use."
)
LOCATION_HELP = ("Paste your home as \"latitude, longitude\" (for example 51.5007, -0.1246). "
                 "In Google Maps, right-click your home and click the numbers to copy them.")


def parse_location(text):
    """Parse 'lat, lon' (comma or whitespace separated) into two floats."""
    parts = [p for p in re.split(r"[,\s;]+", (text or "").strip()) if p]
    if len(parts) != 2:
        raise ConfigError('Enter your location as two numbers: latitude, longitude (e.g. 51.5007, -0.1246).')
    try:
        return float(parts[0]), float(parts[1])
    except ValueError:
        raise ConfigError("Latitude and longitude must be plain decimal numbers (e.g. 51.5007, -0.1246).")


def config_from_inputs(base, location, radius_km, desktop_notifications, quiet_when_gaming):
    """Build and validate a Config from the wizard's raw field values."""
    lat, lon = parse_location(location)
    try:
        radius = float(str(radius_km).strip())
    except ValueError:
        raise ConfigError("The alert radius must be a number of kilometres (e.g. 10).")
    cfg = replace(base, lat=lat, lon=lon, radius_km=radius,
                  desktop_notifications=bool(desktop_notifications),
                  quiet_when_gaming=bool(quiet_when_gaming))
    return validate(cfg)


class FirstRunDialog:
    """Modal setup window. After run(), .result is (Config, start_with_windows) or None."""

    def __init__(self, base=None):
        self.base = base or Config()
        self.result = None
        self.root = tk.Tk()
        self.root.title("Aircraft Tracker: first-time setup")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._cancel)
        f = ttk.Frame(self.root, padding=16)
        f.grid()

        ttk.Label(f, text="Welcome to Aircraft Tracker", font=("Segoe UI", 13, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(f, text="Get a notification when an aircraft flies near your home. "
                          "Two quick questions to start:", wraplength=460).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 10))

        self.location = tk.StringVar()
        self.radius = tk.StringVar(value=f"{self.base.radius_km:g}")
        ttk.Label(f, text="Home location").grid(row=2, column=0, sticky="w")
        self.location_entry = ttk.Entry(f, textvariable=self.location, width=34)
        self.location_entry.grid(row=2, column=1, sticky="w", padx=8)
        ttk.Label(f, text=LOCATION_HELP, wraplength=460, foreground="#555").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(2, 8))
        ttk.Label(f, text="Alert radius (km)").grid(row=4, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.radius, width=10).grid(row=4, column=1, sticky="w", padx=8)

        self.notify = tk.BooleanVar(value=self.base.desktop_notifications)
        self.quiet = tk.BooleanVar(value=self.base.quiet_when_gaming)
        self.autostart = tk.BooleanVar(value=True)
        for i, (text, var) in enumerate((
                ("Show desktop notifications", self.notify),
                ("Mute notifications during fullscreen games and presentations", self.quiet),
                ("Start Aircraft Tracker when I sign in to Windows", self.autostart)), start=5):
            ttk.Checkbutton(f, text=text, variable=var).grid(
                row=i, column=0, columnspan=2, sticky="w", pady=(6 if i == 5 else 0, 0))

        ttk.Label(f, text=PRIVACY_NOTE, wraplength=460, foreground="#555").grid(
            row=8, column=0, columnspan=2, sticky="w", pady=(12, 4))
        self.error = tk.StringVar()
        ttk.Label(f, textvariable=self.error, foreground="#b00020", wraplength=460).grid(
            row=9, column=0, columnspan=2, sticky="w")
        btns = ttk.Frame(f)
        btns.grid(row=10, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(btns, text="Cancel", command=self._cancel).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text="Start tracking", command=self.submit).pack(side="right")
        self.root.bind("<Return>", lambda e: self.submit())
        self.root.bind("<Escape>", lambda e: self._cancel())
        self.location_entry.focus_set()

    def submit(self):
        try:
            cfg = config_from_inputs(self.base, self.location.get(), self.radius.get(),
                                     self.notify.get(), self.quiet.get())
        except ConfigError as e:
            self.error.set(str(e))
            return
        self.result = (cfg, bool(self.autostart.get()))
        self.root.destroy()

    def _cancel(self):
        self.result = None
        self.root.destroy()

    def run(self):
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        x = (self.root.winfo_screenwidth() - w) // 2
        y = max(0, (self.root.winfo_screenheight() - h) // 3)
        self.root.geometry(f"+{x}+{y}")
        self.root.mainloop()
        return self.result
