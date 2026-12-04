"""Tray app + small window. Run with: pythonw -m aircraft_tracker.gui [--minimized] [--config PATH]
(the packaged exe takes the same flags)."""
from __future__ import annotations

import argparse
import logging
import os
import queue
import sys
import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import messagebox, ttk

from . import autostart
from .config import Config, ConfigError, PROVIDER_MAP_URLS, load_config, save_config, validate
from .paths import default_config_path
from .geo import compass_point
from .aircraft.service import TrackerService

from .appicon import make_icon_image  # noqa: F401  (also used by packaging/make_icon.py)

MUTEX_NAME = "Local\\AircraftTrackerGui"
REFRESH_MS = 2000
WINDOWS = sys.platform == "win32"

# Windows can tell when a fullscreen game is running; on Linux only the listed programs count.
QUIET_LABEL = ("Mute notifications during fullscreen games / presentations" if WINDOWS
               else "Mute notifications while the programs listed above are running")
ALREADY_RUNNING = ("Aircraft Tracker is already running. Look for its icon in the system tray "
                   "(click ^ if hidden)." if WINDOWS else
                   "Aircraft Tracker is already running. Look for its icon in the top bar.")


def show_message(text, error=False):
    """A plain dialog that works before (or without) the main window."""
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "Aircraft Tracker", 0x10 if error else 0x40)
    else:
        from .linux import message_box
        message_box(text, error=error)


def fmt_alt(row):
    if row.get("on_ground"):
        return "ground"
    alt = row.get("altitude_ft")
    return "?" if alt is None else f"{alt:,.0f} ft"


class App:
    def __init__(self, cfg, cfg_path, minimized):
        self.cfg_path = Path(cfg_path)
        self.svc = TrackerService(cfg)
        self.jobs = queue.Queue()  # callables from the tray thread, run on the Tk thread
        self.icon = None

        self.root = tk.Tk()
        self.root.title("Aircraft Tracker")
        self.root.geometry("820x520")
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        self._build_ui()
        self._start_tray()
        self.svc.start()
        if minimized and self.icon is not None:
            self.root.withdraw()
        self.root.after(200, self._pump)
        self.root.after(500, self._refresh)

    # --- UI ------------------------------------------------------------
    def _build_ui(self):
        self.status = tk.StringVar(value="Starting...")
        ttk.Label(self.root, textvariable=self.status, anchor="w").pack(fill="x", padx=10, pady=(8, 0))
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        cols = ("callsign", "type", "reg", "alt", "speed", "dist", "dir")
        heads = ("Callsign", "Type", "Reg", "Altitude", "Speed", "Distance", "Bearing")
        widths = (110, 70, 90, 100, 80, 90, 90)
        near = ttk.Frame(nb)
        nb.add(near, text="Nearby now")
        self.near_tree = self._tree(near, cols, heads, widths)
        ttk.Label(near, text="Double-click an aircraft to open it on the live map.").pack(anchor="w", padx=4, pady=2)

        rec = ttk.Frame(nb)
        nb.add(rec, text="Recent alerts")
        rcols = ("time", "callsign", "type", "alt", "dist")
        self.rec_tree = self._tree(rec, rcols, ("Time", "Callsign", "Type", "Altitude", "Distance"),
                                   (170, 110, 70, 100, 120))
        self._build_settings(nb)

    def _tree(self, parent, cols, heads, widths):
        tree = ttk.Treeview(parent, columns=cols, show="headings", selectmode="browse")
        for c, h, w in zip(cols, heads, widths):
            tree.heading(c, text=h)
            tree.column(c, width=w, anchor="w")
        tree.pack(fill="both", expand=True, padx=4, pady=4)
        tree.bind("<Double-1>", lambda e, t=tree: self._open_selected(t))
        return tree

    def _open_selected(self, tree):
        sel = tree.selection()
        if sel and sel[0] in self.urls:
            webbrowser.open(self.urls[sel[0]])

    urls: dict = {}

    def _build_settings(self, nb):
        f = ttk.Frame(nb, padding=12)
        nb.add(f, text="Settings")
        c = self.svc.cfg
        self.vars = {}
        self.autostart_shown = autostart.is_enabled()
        rows = [
            ("Home latitude", "lat", c.lat), ("Home longitude", "lon", c.lon),
            ("Alert radius (km)", "radius_km", c.radius_km),
            ("Poll interval (s, min 5)", "poll_interval_s", c.poll_interval_s),
            ("Re-alert cooldown (s)", "cooldown_s", c.cooldown_s),
            ("Min altitude (ft)", "min_altitude_ft", c.min_altitude_ft),
            ("Max altitude (ft)", "max_altitude_ft", c.max_altitude_ft),
            ("Ignore hex codes (comma-separated)", "ignore_hex", ", ".join(c.ignore_hex)),
            ("Mute while these run (e.g. game.exe, ...)", "quiet_processes", ", ".join(c.quiet_processes)),
        ]
        for i, (label, key, val) in enumerate(rows):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=str(val))
            ttk.Entry(f, textvariable=v, width=34).grid(row=i, column=1, sticky="w", padx=8)
            self.vars[key] = v
        i = len(rows)
        ttk.Label(f, text="Data source").grid(row=i, column=0, sticky="w", pady=3)
        self.vars["provider"] = tk.StringVar(value=c.provider)
        ttk.Combobox(f, textvariable=self.vars["provider"], values=sorted(PROVIDER_MAP_URLS),
                     state="readonly", width=31).grid(row=i, column=1, sticky="w", padx=8)
        checks = [
            ("Include aircraft on the ground", "include_ground", c.include_ground),
            ("Show desktop notifications", "desktop_notifications", c.desktop_notifications),
            (QUIET_LABEL, "quiet_when_gaming", c.quiet_when_gaming),
            (autostart.LABEL, "autostart", self.autostart_shown),
        ]
        for j, (label, key, val) in enumerate(checks, start=i + 1):
            v = tk.BooleanVar(value=bool(val))
            ttk.Checkbutton(f, text=label, variable=v).grid(row=j, column=0, columnspan=2, sticky="w", pady=2)
            self.vars[key] = v
        self.save_msg = tk.StringVar()
        btns = ttk.Frame(f)
        btns.grid(row=i + len(checks) + 1, column=0, columnspan=2, sticky="w", pady=12)
        ttk.Button(btns, text="Save and apply", command=self.save_settings).pack(side="left")
        ttk.Label(btns, textvariable=self.save_msg).pack(side="left", padx=10)

    def save_settings(self):
        v = self.vars
        try:
            def num(key):
                try:
                    return float(v[key].get())
                except ValueError:
                    raise ConfigError(f"{key} must be a number.")

            def items(key, lower=False):
                parts = [p.strip() for p in v[key].get().split(",") if p.strip()]
                return [p.lower() for p in parts] if lower else parts

            cfg = replace(
                self.svc.cfg, lat=num("lat"), lon=num("lon"), radius_km=num("radius_km"),
                poll_interval_s=num("poll_interval_s"), cooldown_s=num("cooldown_s"),
                min_altitude_ft=num("min_altitude_ft"), max_altitude_ft=num("max_altitude_ft"),
                ignore_hex=items("ignore_hex", lower=True), quiet_processes=items("quiet_processes"),
                provider=v["provider"].get(), include_ground=v["include_ground"].get(),
                desktop_notifications=v["desktop_notifications"].get(),
                quiet_when_gaming=v["quiet_when_gaming"].get(),
            )
            validate(cfg)
        except ConfigError as e:
            messagebox.showerror("Invalid settings", str(e), parent=self.root)
            return
        try:
            save_config(cfg, self.cfg_path)
            # Only touch the Run entry if the user changed the box, so a stale checkbox can't
            # undo a change made outside the app.
            want = v["autostart"].get()
            if want != self.autostart_shown:
                if want:
                    autostart.enable(self.cfg_path)
                else:
                    autostart.disable()
                self.autostart_shown = want
            elif want and not autostart.is_enabled():
                autostart.enable(self.cfg_path)  # ticked but missing: repair it
        except OSError as e:
            messagebox.showerror("Could not save", str(e), parent=self.root)
            return
        self.svc.apply(cfg)
        self.save_msg.set("Saved and applied.")
        self.root.after(4000, lambda: self.save_msg.set(""))

    # --- refresh -------------------------------------------------------
    def _refresh(self):
        try:
            self.status.set(self.svc.status_text())
            rows = self.svc.nearby()
            self.urls = {r["hex"]: r["map_url"] for r in rows}
            self._fill(self.near_tree, [(
                r["hex"], (r["callsign"] or "unknown", r["type"] or "?", r["registration"] or "?",
                           fmt_alt(r), "?" if r["speed_kt"] is None else f"{r['speed_kt']:.0f} kt",
                           f"{r['distance_km']:.1f} km", f"{r['compass']} ({r['bearing_deg']:.0f}°)"))
                for r in rows])
            recent = list(self.svc.recent)
            for i, r in enumerate(recent):
                self.urls[f"r{i}"] = r.get("map_url", "")
            self._fill(self.rec_tree, [(
                f"r{i}", (r.get("timestamp", "")[:19].replace("T", " "), r.get("callsign") or "unknown",
                          r.get("type") or "?", fmt_alt(r) if r.get("altitude_ft") is not None else "?",
                          f"{r.get('distance_km', 0):.1f} km {compass_point(r.get('bearing_deg', 0))}"))
                for i, r in enumerate(recent)])
            if self.icon is not None:
                n = len(rows)
                state = "paused" if self.svc.paused else f"{n} within {self.svc.cfg.radius_km:g} km"
                self.icon.title = f"Aircraft Tracker: {state}"[:127]
        except Exception:
            logging.getLogger("aircraft_tracker").exception("refresh failed")
        self.root.after(REFRESH_MS, self._refresh)

    @staticmethod
    def _fill(tree, rows):
        sel = tree.selection()
        tree.delete(*tree.get_children())
        for iid, vals in rows:
            tree.insert("", "end", iid=iid, values=vals)
        if sel and tree.exists(sel[0]):
            tree.selection_set(sel[0])

    # --- tray ----------------------------------------------------------
    def _start_tray(self):
        try:
            import pystray
        except ImportError:
            return
        run = lambda fn: (lambda icon, item: self.jobs.put(fn))
        menu = pystray.Menu(
            pystray.MenuItem("Open window", run(self.show), default=True),
            pystray.MenuItem("Pause", run(self.toggle_pause), checked=lambda i: self.svc.paused),
            pystray.MenuItem("Mute notifications for 1 hour", run(self.toggle_mute),
                             checked=lambda i: self.svc.muted),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", run(self.quit)),
        )
        self.icon = pystray.Icon("aircraft-tracker", make_icon_image(), "Aircraft Tracker", menu)
        if WINDOWS:
            self.icon.run_detached()
        else:
            # On Linux (AppIndicator/GTK) run_detached doesn't run the GLib loop the icon and its
            # menu need, and Tk doesn't provide one, so give the icon its own loop on a thread.
            # Menu clicks still reach the Tk thread through self.jobs.
            import threading
            threading.Thread(target=self.icon.run, name="tray", daemon=True).start()

    def _pump(self):
        try:
            while True:
                self.jobs.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(200, self._pump)

    def show(self):
        self.root.deiconify()
        self.root.lift()
        if not WINDOWS:
            # GNOME's focus-stealing prevention ignores lift() from a background app, so the
            # window would reopen behind everything. Being 'always on top' for a moment is honoured.
            self.root.attributes("-topmost", True)
            self.root.after(500, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def hide(self):
        if self.icon is not None:
            self.root.withdraw()
        else:
            self.quit()

    def toggle_pause(self):
        self.svc.set_paused(not self.svc.paused)

    def toggle_mute(self):
        self.svc.mute_for(0 if self.svc.muted else 3600)

    def quit(self):
        if self.icon is not None:
            self.icon.stop()
        self.svc.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def already_running():
    if not WINDOWS:
        from .linux import already_running as linux_already_running
        return linux_already_running()
    import ctypes
    ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.windll.kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS


def first_run_setup(cfg_path):
    """Show the setup dialog, save the config, and apply the start-with-Windows choice."""
    from .firstrun import FirstRunDialog
    result = FirstRunDialog(Config()).run()
    if result is None:
        return None
    cfg, start_with_windows = result
    save_config(cfg, cfg_path)
    try:
        if start_with_windows:
            autostart.enable(cfg_path)
        else:
            autostart.disable()
    except OSError:
        logging.exception("could not update the start-with-Windows setting")
    return cfg


def main(argv=None):
    p = argparse.ArgumentParser(prog="aircraft_tracker.gui")
    p.add_argument("--config", metavar="PATH")
    p.add_argument("--minimized", action="store_true", help="start hidden in the tray")
    args = p.parse_args(argv)

    # pythonw has no console: make print() harmless and log to a file instead.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))

    cfg_path = Path(args.config) if args.config else default_config_path()
    cfg_path.resolve().parent.mkdir(parents=True, exist_ok=True)  # first run: folder may not exist
    os.chdir(cfg_path.resolve().parent)  # so a relative log_file lands beside config.toml
    logging.basicConfig(filename="aircraft-tracker.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    if already_running():
        show_message(ALREADY_RUNNING)
        return 0
    if not cfg_path.exists():
        cfg = first_run_setup(cfg_path)
        if cfg is None:
            return 0  # user cancelled setup: nothing was saved
    try:
        cfg = validate(load_config(cfg_path))
    except ConfigError as e:
        logging.error("config error: %s", e)
        show_message(f"Config error in {cfg_path}:\n\n{e}", error=True)
        return 2
    try:
        App(cfg, cfg_path, args.minimized).run()
    except Exception:
        logging.exception("fatal error")
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
