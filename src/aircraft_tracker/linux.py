"""Linux versions of the few platform-specific pieces: where files live, start at login,
one copy at a time, desktop notifications, muting while listed programs run, and message boxes.

Tested on Ubuntu 24.04 (GNOME, Wayland). Other freedesktop desktops should work, since everything
here uses the shared standards (XDG folders, .desktop autostart entries, notify-send/libnotify).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

APP_SLUG = "aircraft-tracker"
APP_NAME = "Aircraft Tracker"


# --- folders (XDG base directories) -----------------------------------------
def config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def runtime_dir():
    """Per-user, per-session folder for the lock file (falls back to ~/.cache)."""
    d = os.environ.get("XDG_RUNTIME_DIR")
    if d and Path(d).is_dir():
        return Path(d)
    p = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / APP_SLUG
    p.mkdir(parents=True, exist_ok=True)
    return p


def app_config_dir():
    return config_home() / APP_SLUG


def icon_path():
    """Where the PNG icon lives for notifications and menu/autostart entries."""
    return data_home() / APP_SLUG / "icon.png"


# --- one copy at a time -------------------------------------------------------
_lock_fd = None   # held open for the life of the process; the OS releases it if we crash


def already_running(lock_dir=None):
    """True if another copy holds the lock. Uses flock, so a stale file after a crash is harmless."""
    global _lock_fd
    import fcntl
    path = Path(lock_dir or runtime_dir()) / f"{APP_SLUG}.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return True
    _lock_fd = fd
    return False


# --- start at login (XDG autostart) -------------------------------------------
def autostart_file():
    return config_home() / "autostart" / f"{APP_SLUG}.desktop"


def _exec_arg(arg):
    """Quote one argument for a .desktop Exec= line (freedesktop Desktop Entry spec)."""
    s = str(arg).replace("%", "%%")          # % starts a field code (%f, %u, ...) in Exec=
    if s and not any(c in s for c in ' \t\n"\'\\><~|&;$*?#()`'):
        return s
    for ch in ('\\', '"', '`', '$'):
        s = s.replace(ch, '\\' + ch)
    return f'"{s}"'


def autostart_command(config_path):
    cfg = Path(config_path).resolve()
    if getattr(sys, "frozen", False):
        args = [sys.executable, "--minimized", "--config", cfg]
    else:
        args = [sys.executable, "-m", "aircraft_tracker.gui", "--minimized", "--config", cfg]
    return " ".join(_exec_arg(a) for a in args)


def desktop_entry(exec_line, icon=None, comment="Alerts when aircraft fly near home", autostart=False):
    lines = ["[Desktop Entry]", "Type=Application", f"Name={APP_NAME}", f"Comment={comment}",
             f"Exec={exec_line}", "Terminal=false", "Categories=Utility;"]
    if icon:
        lines.append(f"Icon={icon}")
    if autostart:
        lines.append("X-GNOME-Autostart-enabled=true")
    return "\n".join(lines) + "\n"


def autostart_is_enabled():
    f = autostart_file()
    if not f.exists():
        return False
    text = f.read_text(encoding="utf-8", errors="replace")
    return "Hidden=true" not in text and "X-GNOME-Autostart-enabled=false" not in text


def autostart_enable(config_path):
    from .appicon import ensure_icon_png
    f = autostart_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    icon = ensure_icon_png(icon_path())
    f.write_text(desktop_entry(autostart_command(config_path), icon, autostart=True), encoding="utf-8")


def autostart_disable():
    try:
        autostart_file().unlink()
    except FileNotFoundError:
        pass


# --- Applications menu entry (used by scripts/install-linux.sh) ------------------
def menu_entry_file():
    return data_home() / "applications" / f"{APP_SLUG}.desktop"


def install_menu_entry():
    """Add 'Aircraft Tracker' to the Applications menu, launching this Python with the app."""
    from .appicon import ensure_icon_png
    icon = ensure_icon_png(icon_path())
    exec_line = " ".join(_exec_arg(a) for a in (sys.executable, "-m", "aircraft_tracker.gui"))
    f = menu_entry_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(desktop_entry(exec_line, icon), encoding="utf-8")
    return f


def remove_desktop_files():
    """Remove the menu entry, the start-at-login entry and the icon (not the settings)."""
    removed = []
    for f in (menu_entry_file(), autostart_file(), icon_path()):
        try:
            f.unlink()
            removed.append(f)
        except FileNotFoundError:
            pass
    try:
        icon_path().parent.rmdir()
    except OSError:
        pass
    return removed


def running_app_pids(proc=Path("/proc")):
    """PIDs of running copies of the app: processes whose arguments are exactly
    `... -m aircraft_tracker.gui ...`. Matching whole arguments (not text) means a shell or editor
    whose command merely mentions the name is never caught. Never includes this process."""
    me = os.getpid()
    pids = []
    try:
        entries = list(Path(proc).iterdir())
    except OSError:
        return pids
    for d in entries:
        if not d.name.isdigit() or int(d.name) == me:
            continue
        try:
            argv = [a.decode(errors="replace") for a in (d / "cmdline").read_bytes().split(b"\0") if a]
        except OSError:
            continue
        if any(argv[i] == "-m" and argv[i + 1] == "aircraft_tracker.gui" for i in range(len(argv) - 1)):
            pids.append(int(d.name))
    return pids


def stop_running_app():
    """Ask running copies to exit (SIGTERM); returns their PIDs."""
    import signal
    pids = running_app_pids()
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    return pids


# --- muting while listed programs run ------------------------------------------
def running_process_names(proc=Path("/proc")):
    """Lower-case names of running processes: each one's short name (comm, which the kernel
    cuts to 15 characters) and the file name of its program (argv[0])."""
    names = set()
    try:
        entries = list(Path(proc).iterdir())
    except OSError:
        return names
    for d in entries:
        if not d.name.isdigit():
            continue
        try:
            names.add((d / "comm").read_text(errors="replace").strip().lower())
            argv0 = (d / "cmdline").read_bytes().split(b"\0", 1)[0].decode(errors="replace")
            if argv0:
                names.add(argv0.replace("\\", "/").rsplit("/", 1)[-1].lower())
        except OSError:          # the process ended while we looked, or it isn't ours to read
            continue
    return names


def process_running(wanted, proc=Path("/proc")):
    wanted = {n.lower() for n in wanted if n}
    if not wanted:
        return False
    running = running_process_names(proc)
    return any(n in running or n[:15] in running for n in wanted)


# --- desktop notifications (notify-send / libnotify) ---------------------------
class NotifySend:
    """Sends notifications with notify-send. If there's a URL, clicking the notification (or its
    'Open map' button) opens it in the browser: notify-send waits for the click in the background."""

    MAX_WAITING = 8    # notifications still waiting for a click; beyond this, send them without one

    def __init__(self, app_name=APP_NAME, icon=None, runner=None, opener=None):
        self.app_name, self.icon = app_name, icon
        self._run = runner or subprocess.run
        self._open = opener or webbrowser.open
        self._waiting = 0
        self._lock = threading.Lock()

    @staticmethod
    def available():
        return shutil.which("notify-send") is not None

    def command(self, title, body, with_click):
        cmd = ["notify-send", f"--app-name={self.app_name}"]
        if self.icon:
            cmd.append(f"--icon={self.icon}")
        if with_click:
            cmd += ["--action=default=Open map", "--action=open=Open map", "--wait"]
        return cmd + ["--", title, body]

    def send(self, title, body, url=None):
        with self._lock:
            click = bool(url) and self._waiting < self.MAX_WAITING
            if click:
                self._waiting += 1
        cmd = self.command(title, body, click)
        if not click:
            self._run(cmd, check=False, capture_output=True, timeout=15)
            return

        def wait_for_click():
            try:
                r = self._run(cmd, check=False, capture_output=True, text=True)
                if (r.stdout or "").strip() in ("default", "open"):
                    self._open(url)
            finally:
                with self._lock:
                    self._waiting -= 1

        threading.Thread(target=wait_for_click, name="notify-click", daemon=True).start()


# --- message boxes ------------------------------------------------------------
def message_box(text, title=APP_NAME, error=False):
    """A simple dialog (Tk); falls back to printing if there's no display."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        (messagebox.showerror if error else messagebox.showinfo)(title, text, parent=root)
        root.destroy()
    except Exception:
        print(f"{title}: {text}", file=sys.stderr)


def _main(argv=None):
    """python -m aircraft_tracker.linux install-desktop | uninstall-desktop | stop (used by the scripts)."""
    import argparse
    p = argparse.ArgumentParser(prog="aircraft_tracker.linux")
    p.add_argument("action", choices=["install-desktop", "uninstall-desktop", "stop"])
    a = p.parse_args(argv)
    if a.action == "install-desktop":
        print(f"Menu entry: {install_menu_entry()}")
    elif a.action == "stop":
        pids = stop_running_app()
        print(f"Stopped Aircraft Tracker (process {', '.join(map(str, pids))})." if pids
              else "Aircraft Tracker wasn't running.")
    else:
        for f in remove_desktop_files():
            print(f"Removed {f}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
