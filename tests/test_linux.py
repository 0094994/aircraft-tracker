"""Linux pieces: XDG folders, start at login, one copy at a time, muting, notifications."""
import sys
import time

import pytest

from aircraft_tracker import linux

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux behaviour")


@pytest.fixture
def xdg(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delattr(sys, "frozen", raising=False)
    return tmp_path


# --- folders -------------------------------------------------------------------
def test_settings_live_in_xdg_config(xdg):
    from aircraft_tracker.paths import app_data_dir
    assert app_data_dir() == xdg / "config" / "aircraft-tracker"


# --- start at login --------------------------------------------------------------
def test_start_at_login_writes_and_removes_an_xdg_autostart_entry(xdg):
    from aircraft_tracker import autostart
    cfg = xdg / "my files" / "config.toml"
    assert autostart.LABEL == "Start at login" and not autostart.is_enabled()
    autostart.enable(cfg)
    f = xdg / "config" / "autostart" / "aircraft-tracker.desktop"
    text = f.read_text()
    assert autostart.is_enabled()
    assert "[Desktop Entry]" in text and "Type=Application" in text and "Name=Aircraft Tracker" in text
    assert f'"{cfg.resolve()}"' in text                       # path with a space is quoted
    assert "-m aircraft_tracker.gui --minimized --config" in text
    assert "Icon=" in text and (xdg / "data" / "aircraft-tracker" / "icon.png").exists()
    autostart.disable()
    assert not f.exists() and not autostart.is_enabled()
    autostart.disable()                                       # already off: no error


def test_an_entry_hidden_by_the_desktop_counts_as_off(xdg):
    f = linux.autostart_file()
    f.parent.mkdir(parents=True)
    f.write_text("[Desktop Entry]\nHidden=true\n")
    assert not linux.autostart_is_enabled()


def test_exec_quoting_follows_the_desktop_entry_spec():
    assert linux._exec_arg("/usr/bin/python3") == "/usr/bin/python3"
    assert linux._exec_arg('/a b/c"$d`\\') == '"/a b/c\\"\\$d\\`\\\\"'
    assert linux._exec_arg("/home/x/100%") == "/home/x/100%%"          # % is doubled, not quoted
    assert linux._exec_arg("/a b/100%") == '"/a b/100%%"'


def test_packaged_app_autostarts_itself(xdg, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/opt/aircraft-tracker/aircraft-tracker")
    cmd = linux.autostart_command(tmp_path / "config.toml")
    assert cmd.startswith("/opt/aircraft-tracker/aircraft-tracker --minimized --config ")
    assert "-m aircraft_tracker" not in cmd


# --- one copy at a time ------------------------------------------------------------
def test_second_copy_sees_the_lock(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(linux, "_lock_fd", None)
    assert linux.already_running(tmp_path) is False
    held = linux._lock_fd
    try:
        assert linux.already_running(tmp_path) is True        # another open of the same lock
    finally:
        os.close(held)
    monkeypatch.setattr(linux, "_lock_fd", None)
    assert linux.already_running(tmp_path) is False           # released when the holder exits
    os.close(linux._lock_fd)


# --- muting while listed programs run -------------------------------------------
def fake_proc(tmp_path, procs):
    root = tmp_path / "proc"
    for pid, (comm, argv0) in procs.items():
        d = root / str(pid)
        d.mkdir(parents=True)
        (d / "comm").write_text(comm + "\n")
        (d / "cmdline").write_bytes(argv0.encode() + b"\0--flag\0")
    (root / "self").mkdir()                                   # non-numeric entries are ignored
    return root


def test_process_check_matches_names_case_insensitively(tmp_path):
    proc = fake_proc(tmp_path, {101: ("steam", "/usr/bin/steam"),
                                202: ("eldenring.exe", "Z:\\games\\ELDEN RING\\eldenring.exe"),
                                303: ("averyverylongpr", "/opt/x/averyverylongprocessname")})
    assert linux.process_running(["EldenRing.exe"], proc)
    assert linux.process_running(["steam"], proc)
    assert linux.process_running(["averyverylongprocessname"], proc)   # comm is cut to 15 chars
    assert not linux.process_running(["notrunning.exe"], proc)
    assert not linux.process_running([], proc)


def test_notifier_uses_the_linux_process_check(monkeypatch):
    from aircraft_tracker import notify
    seen = []
    monkeypatch.setattr(linux, "process_running", lambda names: seen.append(names) or True)
    assert notify.process_running(["Game.exe"]) is True and seen == [{"game.exe"}]


# --- notifications ------------------------------------------------------------------
def test_notify_send_command():
    ns = linux.NotifySend("Aircraft Tracker", icon="/x/icon.png")
    with_click = ns.command("Aircraft within 10 km", "BAW123 ...", True)
    assert with_click[:3] == ["notify-send", "--app-name=Aircraft Tracker", "--icon=/x/icon.png"]
    assert "--action=default=Open map" in with_click and "--wait" in with_click
    assert with_click[-3:] == ["--", "Aircraft within 10 km", "BAW123 ..."]
    plain = ns.command("Title", "-starts with a dash", False)
    assert "--wait" not in plain and plain[-1] == "-starts with a dash"   # "--" keeps it a message


class FakeRun:
    def __init__(self, stdout):
        self.stdout, self.calls = stdout, []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        return type("R", (), {"stdout": self.stdout, "returncode": 0})()


def _settle(ns):
    for _ in range(200):
        if ns._waiting == 0:
            return
        time.sleep(0.01)


@pytest.mark.parametrize("clicked,opens", [("default", True), ("open", True), ("", False)])
def test_clicking_the_notification_opens_the_map(clicked, opens):
    opened, run = [], FakeRun(clicked + "\n")
    ns = linux.NotifySend(runner=run, opener=opened.append)
    ns.send("Aircraft within 10 km", "BAW123", "https://globe.adsb.lol/?icao=abc123")
    _settle(ns)
    assert "--wait" in run.calls[0]
    assert opened == (["https://globe.adsb.lol/?icao=abc123"] if opens else [])


def test_no_url_means_no_waiting_and_too_many_waiting_falls_back_to_plain():
    run = FakeRun("")
    ns = linux.NotifySend(runner=run, opener=lambda u: None)
    ns.send("t", "b", None)
    ns._waiting = ns.MAX_WAITING
    ns.send("t", "b", "https://example.test")
    assert all("--wait" not in c for c in run.calls) and len(run.calls) == 2


def test_desktop_notifier_picks_notify_send_on_linux(xdg, monkeypatch):
    from aircraft_tracker import notify
    monkeypatch.setattr(linux.NotifySend, "available", staticmethod(lambda: True))
    d = notify.DesktopNotifier()
    assert d._send is not None and d._send.__name__ == "send_linux"


def test_first_run_label_says_log_in():
    from aircraft_tracker import autostart
    assert autostart.FIRST_RUN_LABEL == "Start Aircraft Tracker when I log in"


# --- install / uninstall helpers used by the scripts --------------------------
def test_menu_entry_install_and_full_removal(xdg, capsys):
    f = linux.install_menu_entry()
    text = f.read_text()
    assert f == xdg / "data" / "applications" / "aircraft-tracker.desktop"
    assert "Exec=" in text and "-m aircraft_tracker.gui" in text and "--minimized" not in text
    linux.autostart_enable(xdg / "config.toml")
    removed = linux.remove_desktop_files()
    assert set(removed) == {f, linux.autostart_file(), linux.icon_path()}
    assert not (xdg / "data" / "aircraft-tracker").exists()          # empty icon folder tidied
    assert linux.remove_desktop_files() == []                         # second run: nothing to do


def test_linux_module_command_line(xdg, capsys):
    assert linux._main(["install-desktop"]) == 0 and "Menu entry:" in capsys.readouterr().out
    assert linux._main(["uninstall-desktop"]) == 0 and "Removed" in capsys.readouterr().out


def test_only_the_apps_exact_arguments_count_as_running(tmp_path, monkeypatch):
    root = tmp_path / "proc"
    procs = {
        11: [b"/home/u/at/.venv/bin/python", b"-m", b"aircraft_tracker.gui"],                # the app
        12: [b"/usr/bin/python3", b"-m", b"aircraft_tracker.gui", b"--minimized", b"--config", b"/x/c.toml"],
        21: [b"/bin/bash", b"-c", b"pkill -f aircraft_tracker.gui; python -m aircraft_tracker.gui"],  # a shell
        22: [b"vim", b"src/aircraft_tracker/gui.py"],                                        # an editor
        23: [b"/usr/bin/python3", b"-m", b"aircraft_tracker.cli", b"--dry-run"],             # the CLI
    }
    for pid, argv in procs.items():
        (root / str(pid)).mkdir(parents=True)
        (root / str(pid) / "cmdline").write_bytes(b"\0".join(argv) + b"\0")
    monkeypatch.setattr(linux.os, "getpid", lambda: 12)                 # never stop ourselves
    assert linux.running_app_pids(root) == [11]
