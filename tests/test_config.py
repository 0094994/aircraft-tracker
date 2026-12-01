import pytest
from aircraft_tracker.cli import build_config, build_parser
from aircraft_tracker.config import Config, ConfigError, validate


def ok(**kw):
    return Config(**{"lat": 51.0, "lon": -0.5, **kw})


@pytest.mark.parametrize("kw,msg", [
    ({"lat": 91}, "lat must"), ({"lon": 181}, "lon must"), ({"radius_km": 0}, "radius_km"),
    ({"poll_interval_s": 4}, "at least 5"), ({"lat": 0.0, "lon": 0.0}, "placeholder"),
])
def test_validation_rules(kw, msg):
    with pytest.raises(ConfigError, match=msg):
        validate(ok(**kw))


def test_valid():
    validate(ok())


def test_cli_overrides_file(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text("[home]\nlat=51.0\nlon=-0.5\n[tracking]\nradius_km=10\n")
    cfg = build_config(build_parser().parse_args(["--config", str(f), "--radius-km", "25"]))
    assert cfg.radius_km == 25 and cfg.lat == 51.0


def test_provider_override_switches_map_url(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text("[home]\nlat=51.0\nlon=-0.5\n")
    cfg = build_config(build_parser().parse_args(["--config", str(f), "--provider", "airplanes.live"]))
    assert "airplanes.live" in cfg.map_url_template