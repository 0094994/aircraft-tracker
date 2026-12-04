import sys

import pytest

from aircraft_tracker import autostart, paths
from aircraft_tracker.config import Config, ConfigError
from aircraft_tracker.firstrun import config_from_inputs, parse_location


@pytest.mark.parametrize("text,expected", [
    ("51.5007, -0.1246", (51.5007, -0.1246)),
    ("51.5007,-0.1246", (51.5007, -0.1246)),
    ("  51.5007   -0.1246 ", (51.5007, -0.1246)),
    ("-33.8688; 151.2093", (-33.8688, 151.2093)),
])
def test_parse_location_accepts_common_paste_formats(text, expected):
    assert parse_location(text) == expected


@pytest.mark.parametrize("text", ["", "51.5", "51.5, -0.12, 99", "north, west", "51,5, -0,12"])
def test_parse_location_rejects_bad_input_with_a_clear_message(text):
    with pytest.raises(ConfigError, match="latitude|decimal"):
        parse_location(text)


def test_config_from_inputs_builds_a_valid_config():
    cfg = config_from_inputs(Config(), "54.0, -1.5", "12.5", True, False)
    assert (cfg.lat, cfg.lon, cfg.radius_km) == (54.0, -1.5, 12.5)
    assert cfg.desktop_notifications is True and cfg.quiet_when_gaming is False
    assert cfg.provider == "adsb.fi"


@pytest.mark.parametrize("loc,radius,msg", [
    ("95, 0.5", "10", "lat must"),
    ("51, 200", "10", "lon must"),
    ("0, 0", "10", "placeholder"),
    ("51, -1", "abc", "radius"),
    ("51, -1", "-5", "radius_km"),
])
def test_config_from_inputs_rejects_bad_values(loc, radius, msg):
    with pytest.raises(ConfigError, match=msg):
        config_from_inputs(Config(), loc, radius, True, True)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows behaviour; Linux is in test_linux.py")
def test_packaged_app_uses_per_user_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert paths.default_config_path() == tmp_path / "Aircraft Tracker" / "config.toml"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows behaviour; Linux is in test_linux.py")
def test_frozen_autostart_launches_the_exe_itself(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\AircraftTracker.exe")
    cmd = autostart.command(tmp_path / "config.toml")
    assert cmd.startswith('"C:\\Apps\\AircraftTracker.exe" --minimized --config ')
    assert "-m aircraft_tracker" not in cmd


def test_source_autostart_still_uses_python_module(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert "-m aircraft_tracker.gui --minimized" in autostart.command(tmp_path / "config.toml")
