from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import (DEFAULT_MAP_URL, PROVIDER_MAP_URLS, ConfigError, apply_overrides,
                     load_config, validate)
from .geo import bearing_deg, compass_point, haversine_km
from .notify import ConsoleNotifier, DesktopNotifier, JsonlNotifier, MultiNotifier
from .aircraft.providers import ProviderError, make_provider
from .aircraft.tracker import Tracker


def build_parser():
    p = argparse.ArgumentParser(prog="aircraft_tracker",
                                description="Alert when aircraft come within a set distance of home.")
    p.add_argument("--config", metavar="PATH", help="config file (default: ./config.toml)")
    p.add_argument("--radius-km", type=float)
    p.add_argument("--interval", type=float, help="poll interval in seconds (min 5)")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--provider", choices=sorted(PROVIDER_MAP_URLS))
    p.add_argument("--dry-run", action="store_true", help="print nearby aircraft, no notifications")
    p.add_argument("--no-notify", action="store_true", help="disable desktop notifications")
    p.add_argument("--verbose", action="store_true")
    return p


def build_config(args):
    path = args.config
    if path is None and Path("config.toml").exists():
        path = "config.toml"
    cfg = load_config(path)
    apply_overrides(cfg, radius_km=args.radius_km, poll_interval_s=args.interval,
                    lat=args.lat, lon=args.lon, provider=args.provider)
    if args.dry_run:
        cfg.dry_run = True
    if args.verbose:
        cfg.verbose = True
    if args.no_notify:
        cfg.desktop_notifications = False
    if cfg.map_url_template == DEFAULT_MAP_URL and cfg.provider in PROVIDER_MAP_URLS:
        cfg.map_url_template = PROVIDER_MAP_URLS[cfg.provider]
    return validate(cfg)


def dry_run(cfg, provider):
    tracker = Tracker(cfg, provider, notifier=None)
    try:
        aircraft = provider.fetch(cfg.lat, cfg.lon, cfg.radius_km)
    except ProviderError as e:
        print(f"Fetch failed: {e}")
        return 1
    found = tracker.nearby(aircraft)
    print(f"{len(aircraft)} aircraft returned, {len(found)} within {cfg.radius_km:g} km:")
    for ac, d, b in found:
        alt = "ground" if ac.on_ground else ("unknown" if ac.altitude_ft is None else f"{ac.altitude_ft:,.0f} ft")
        print(f"  {ac.hex}  {ac.callsign or 'unknown':<8} {ac.type_code or '?':<5} "
              f"{alt:>10}  {d:5.1f} km {compass_point(b):<2} ({b:3.0f} deg)")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)  # so redirected output isn't held back
    try:
        cfg = build_config(args)
    except ConfigError as e:
        print(f"Config error:\n{e}", file=sys.stderr)
        return 2
    provider = make_provider(cfg.provider)
    if cfg.dry_run:
        return dry_run(cfg, provider)

    notifiers = [ConsoleNotifier(play_sound=cfg.play_sound)]
    if cfg.desktop_notifications:
        notifiers.append(DesktopNotifier(quiet_when_gaming=cfg.quiet_when_gaming,
                                         quiet_processes=cfg.quiet_processes))
    if cfg.log_file:
        notifiers.append(JsonlNotifier(cfg.log_file))
    print(f"Watching {cfg.radius_km:g} km around ({cfg.lat}, {cfg.lon}) via {cfg.provider}, "
          f"every {cfg.poll_interval_s:g}s. Ctrl+C to stop.")
    Tracker(cfg, provider, MultiNotifier(notifiers)).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())