from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field, fields
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

PROVIDER_MAP_URLS = {
    "adsb.fi": "https://globe.adsb.lol/?icao={hex}",  # reuse the adsb.lol map; verified to open the aircraft
    "adsb.lol": "https://globe.adsb.lol/?icao={hex}",
    "airplanes.live": "https://globe.airplanes.live/?icao={hex}",
}
DEFAULT_MAP_URL = PROVIDER_MAP_URLS["adsb.lol"]


class ConfigError(Exception):
    pass


@dataclass
class Config:
    lat: float = 0.0
    lon: float = 0.0
    radius_km: float = 10.0
    poll_interval_s: float = 15
    cooldown_s: float = 600
    include_ground: bool = False
    min_altitude_ft: float = 0
    max_altitude_ft: float = 60000
    ignore_hex: list = field(default_factory=list)
    provider: str = "adsb.fi"
    desktop_notifications: bool = True
    log_file: str = "alerts.jsonl"
    play_sound: bool = False
    quiet_when_gaming: bool = True
    quiet_processes: list = field(default_factory=list)
    map_url_template: str = DEFAULT_MAP_URL
    dry_run: bool = False
    verbose: bool = False


_SECTIONS = {
    "home": ["lat", "lon"],
    "tracking": ["radius_km", "poll_interval_s", "cooldown_s", "include_ground",
                 "min_altitude_ft", "max_altitude_ft", "ignore_hex"],
    "source": ["provider"],
    "output": ["desktop_notifications", "log_file", "play_sound", "map_url_template",
               "quiet_when_gaming", "quiet_processes"],
}


def load_config(path):
    """Load a TOML file into a Config. A missing path returns defaults."""
    cfg = Config()
    if path is None:
        return cfg
    p = Path(path)
    if not p.exists():
        raise ConfigError(
            f"Config file not found: {p}\nCopy config.example.toml to config.toml and edit it."
        )
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"Could not parse {p}: {e}")
    for section, keys in _SECTIONS.items():
        for k in keys:
            if k in data.get(section, {}):
                setattr(cfg, k, data[section][k])
    cfg.ignore_hex = [str(h).lower() for h in (cfg.ignore_hex or [])]
    return cfg


def save_config(cfg, path):
    """Write cfg to a TOML file (atomically). Comments in an existing file are replaced."""
    q = json.dumps

    def arr(xs):
        return "[" + ", ".join(q(str(x)) for x in xs) + "]"

    def b(v):
        return "true" if v else "false"

    text = f"""[home]
lat = {cfg.lat!r}          # decimal degrees
lon = {cfg.lon!r}          # decimal degrees

[tracking]
radius_km = {cfg.radius_km!r}   # alert distance, any positive number
poll_interval_s = {cfg.poll_interval_s!r}
cooldown_s = {cfg.cooldown_s!r}
include_ground = {b(cfg.include_ground)}
min_altitude_ft = {cfg.min_altitude_ft!r}
max_altitude_ft = {cfg.max_altitude_ft!r}
ignore_hex = {arr(cfg.ignore_hex)}

[source]
provider = {q(cfg.provider)}   # "adsb.fi", "adsb.lol" (500 requests/day cap) or "airplanes.live"

[output]
desktop_notifications = {b(cfg.desktop_notifications)}
log_file = {q(cfg.log_file)}   # empty string disables
play_sound = {b(cfg.play_sound)}
map_url_template = {q(cfg.map_url_template)}
quiet_when_gaming = {b(cfg.quiet_when_gaming)}   # suppress toasts during fullscreen games / presentations
quiet_processes = {arr(cfg.quiet_processes)}   # extra exe names that mute toasts
"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    tmp.replace(p)


def apply_overrides(cfg, **overrides):
    """Apply non-None overrides (CLI flags) on top of a Config."""
    names = {f.name for f in fields(Config)}
    for k, v in overrides.items():
        if v is not None:
            if k not in names:
                raise KeyError(k)
            setattr(cfg, k, v)
    return cfg


def validate(cfg):
    """Raise ConfigError listing every problem found."""
    errs = []
    num = (int, float)
    if not isinstance(cfg.lat, num) or isinstance(cfg.lat, bool) or not -90 <= cfg.lat <= 90:
        errs.append(f"lat must be between -90 and 90 (got {cfg.lat!r}).")
    if not isinstance(cfg.lon, num) or isinstance(cfg.lon, bool) or not -180 <= cfg.lon <= 180:
        errs.append(f"lon must be between -180 and 180 (got {cfg.lon!r}).")
    if cfg.lat == 0.0 and cfg.lon == 0.0:
        errs.append("lat and lon are both 0.0, which is the placeholder. Set your real location "
                    "in config.toml or pass --lat and --lon.")
    if not isinstance(cfg.radius_km, num) or cfg.radius_km <= 0:
        errs.append(f"radius_km must be a positive number (got {cfg.radius_km!r}).")
    if not isinstance(cfg.poll_interval_s, num) or cfg.poll_interval_s < 5:
        errs.append(f"poll_interval_s must be at least 5 seconds (got {cfg.poll_interval_s!r}).")
    if not isinstance(cfg.cooldown_s, num) or cfg.cooldown_s < 0:
        errs.append(f"cooldown_s must be zero or more (got {cfg.cooldown_s!r}).")
    if cfg.provider not in PROVIDER_MAP_URLS:
        errs.append(f"provider must be one of {sorted(PROVIDER_MAP_URLS)} (got {cfg.provider!r}).")
    if "{hex}" not in cfg.map_url_template:
        errs.append("map_url_template must contain {hex}.")
    if errs:
        raise ConfigError("\n".join(errs))
    return cfg