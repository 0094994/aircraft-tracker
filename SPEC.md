# Aircraft Proximity Tracker: Build Spec

Nov 12, 2026

## Overview

Build a small cross-platform Python tool that polls a free public ADS-B API and raises a desktop notification whenever an aircraft is within a set distance of a fixed home location. The default radius is 10 km and is configurable.

**Scope for v1**

- Single fixed location, one radius, one data source.
- Desktop notification plus console output when an aircraft enters the radius.
- No database, no web UI, no paid services, no API keys.
- Targets Windows 10 and 11 with Python 3.10 or later. macOS and Linux are best effort.

**Out of scope for v1:** own SDR receiver support, map display, mobile push, multiple locations. See the last section.

## Functional requirements

1. Read settings from `config.toml`; CLI flags override file values.
2. Poll the data source every `poll_interval_s` seconds (default 15, minimum 5).
3. Compute the great-circle distance from home to every returned aircraft that has a position.
4. Treat an aircraft as "inside" when distance is at or below `radius_km` (default 10).
5. Notify once when an aircraft enters the radius, not on every poll while it stays inside.
6. Notify again only if it left the radius and re-enters, or after `cooldown_s` has passed (default 600).
7. Each alert shows callsign, registration, aircraft type, altitude, ground speed, distance and bearing from home. Missing fields show as "unknown". Each alert also carries a link to that aircraft on a live map, and where the platform allows it, clicking the desktop notification opens that link.
8. Optional filters: `max_altitude_ft`, `min_altitude_ft`, `include_ground` (default false), and `ignore_hex` (list of ICAO hex codes to skip).
9. Log every alert as one JSON line to `alerts.jsonl` when `log_file` is set.
10. Survive network failures and bad responses without crashing; resume on the next poll.
11. Exit cleanly on Ctrl+C.
12. `--dry-run` fetches and prints nearby aircraft without sending notifications.

## Configuration

Create `config.example.toml` in the repo and have the user copy it to `config.toml`. Add `config.toml` to `.gitignore` so the home coordinates are never committed. Load it with `tomllib` (standard library on Python 3.11+; use `tomli` on 3.10).

```toml
[home]
lat = 0.0          # decimal degrees, REPLACE with your location
lon = 0.0          # decimal degrees, REPLACE with your location

[tracking]
radius_km = 10.0   # alert distance, any positive number
poll_interval_s = 15
cooldown_s = 600
include_ground = false
min_altitude_ft = 0
max_altitude_ft = 60000
ignore_hex = []

[source]
provider = "adsb.lol"   # or "airplanes.live"

[output]
desktop_notifications = true
log_file = "alerts.jsonl"   # empty string disables
```

**CLI flags** (argparse), each overriding the file: `--config PATH`, `--radius-km`, `--interval`, `--lat`, `--lon`, `--provider`, `--dry-run`, `--no-notify`, `--verbose`.

**Validation:** refuse to start if lat is outside -90 to 90, lon outside -180 to 180, radius is not positive, interval is below 5, or if lat and lon are both still 0.0 (the placeholder). Print a clear error message for each case.

## Data source

Both providers serve the same ADS-B Exchange v2 JSON shape from a `point` endpoint, so one parser covers both. Put each behind a small `Provider` class that returns a list of normalised `Aircraft` objects.

| Provider | Base URL | Query | Rate limit | Terms |
| --- | --- | --- | --- | --- |
| adsb.lol (default) | `https://api.adsb.lol` | `/v2/point/{lat}/{lon}/{radius_nm}` | Not published; poll no faster than 1 request per second | Community run, no key |
| airplanes.live | `https://api.airplanes.live` | `/v2/point/{lat}/{lon}/{radius_nm}` | 1 request per second | Non-commercial use, no SLA, no feeder needed at present |

Sources: [airplanes.live API guide](https://airplanes.live/api-guide). The adsb.lol row comes from search results and its client libraries, not its own docs page, so milestone 0 below checks it live.

**Query rules**

- Radius is in nautical miles, up to 250. Convert with `radius_nm = ceil(radius_km / 1.852)`, minimum 1. The API radius is only a coarse pre-filter; the tool's own haversine check against `radius_km` is what decides an alert.
- Send a `User-Agent` such as `aircraft-proximity-tracker/0.1`. Timeout 10 seconds. Use the `requests` library.
- Response is JSON with an `ac` list. Treat a missing or null `ac` as an empty list.

**Fields to read from each aircraft** (all optional except `hex`):

| Field | Meaning | Handling |
| --- | --- | --- |
| `hex` | ICAO 24-bit address | Unique key; lower-case it |
| `flight` | Callsign | Strip trailing spaces |
| `r` | Registration |  |
| `t` | ICAO type code, e.g. A320 |  |
| `alt_baro` | Barometric altitude in feet, or the string `"ground"` | Treat `"ground"` as on ground, altitude 0 |
| `gs` | Ground speed in knots |  |
| `track` | Heading in degrees |  |
| `lat`, `lon` | Position | Skip the aircraft if either is missing |
| `seen_pos` | Seconds since last position | Skip if over 60 |

If the response includes `dst` and `dir`, log them in verbose mode as a cross-check, but never use them for the alert decision.

## Project layout

Use a `src` layout with no framework and as few dependencies as possible: `requests`, `plyer` (desktop notifications), and `tomli` only on Python 3.10. Dev dependency: `pytest`.

```text
aircraft-tracker/
  pyproject.toml
  README.md
  config.example.toml
  .gitignore
  src/aircraft_tracker/
    __init__.py
    __main__.py        # python -m aircraft_tracker
    cli.py             # argparse, merges CLI over config
    config.py          # load + validate, Config dataclass
    models.py          # Aircraft, Alert dataclasses
    geo.py             # haversine, bearing, unit conversions
    providers.py       # Provider base, AdsbLol, AirplanesLive
    tracker.py         # poll loop, state, dedupe, cooldown
    notify.py          # desktop + console + JSONL output
  tests/
    test_geo.py
    test_tracker.py
    test_providers.py  # parses saved JSON fixtures
    fixtures/sample_point.json
```

**Module responsibilities**

- `geo.py` and `tracker.py` hold the logic and must not do network or UI calls, so they can be unit tested.
- `providers.py` is the only module that touches the network.
- `notify.py` is the only module that touches the desktop or filesystem for output. If `plyer` fails, fall back to console output and log one warning.

## Core logic

**Geo helpers (`geo.py`)**

- `haversine_km(lat1, lon1, lat2, lon2)` using Earth radius 6371.0 km.
- `bearing_deg(lat1, lon1, lat2, lon2)` returning 0 to 360, plus `compass_point(deg)` returning N, NE, E and so on.
- `km_to_nm(km)` and `nm_to_km(nm)` with 1 nm = 1.852 km. Also `ft_to_m` for display.

**Poll loop (`tracker.py`)**

1. Fetch aircraft from the provider using the converted radius.
2. Drop aircraft with no position, a stale position, or a filtered-out altitude, ground state or hex.
3. Compute distance and bearing for each remaining aircraft; keep those at or below `radius_km`.
4. Compare with the set of hex codes that were inside on the previous poll.
5. For each hex that is newly inside, and is not within its cooldown window, emit an alert and record the time.
6. Remove hex codes from the inside set once they are absent from the current inside list.
7. Sleep for `poll_interval_s` measured from the start of the poll, so the cadence does not drift. Never sleep less than 1 second.

**State**

- `inside: dict[str, Aircraft]` for aircraft currently in range.
- `last_alert: dict[str, float]` mapping hex to a monotonic timestamp. Prune entries older than `cooldown_s` each poll so it cannot grow without bound.
- A failed poll leaves state unchanged. It must not be read as "everything left", so no re-alerts follow a network blip.

**Alert text.** Title: `Aircraft within 10 km`, using the configured radius. Body, one line each, in this form: callsign and type, registration, altitude in feet and metres, speed in knots, distance in km, and compass bearing from home. For example: `BAW123 (A320) G-EUUU, 3,200 ft, 210 kt, 6.4 km NE`.

## Notifications and output

- **Console:** always print a timestamped line per alert, and in `--verbose` mode a summary of each poll (aircraft returned, aircraft inside).
- **Desktop:** `plyer.notification.notify(title, message, app_name, timeout=10)`. On Windows this is the fallback only; see click-through below. Wrap in try/except; on failure print a warning once and continue with console output only.
- **Log file:** when `log_file` is set, append one JSON object per alert with ISO 8601 timestamp, hex, callsign, registration, type, altitude, speed, distance\_km, bearing\_deg, lat, lon. Open in append mode and flush each write.
- **Sound (optional):** a `play_sound` setting that does a terminal bell (`\a`) only. Default off.
- Define a `Notifier` protocol with a `send(alert)` method so Telegram, ntfy or Home Assistant outputs can be added later without touching `tracker.py`.

**Map link and click-through**

- Every alert includes a URL to that aircraft on a live map, built from a new `map_url_template` key in the `[output]` config section. Default: `https://globe.adsb.lol/?icao={hex}`; the airplanes.live equivalent is `https://globe.airplanes.live/?icao={hex}`. Add the key to `config.example.toml`. Confirm the `icao` parameter works on both sites in milestone 0.
- The URL is always printed on the console line and stored as `map_url` in the JSONL log.
- **Windows click-through:** use `winotify` as the primary notifier, with a toast whose click action launches the map URL. Set the toast `app_id` to "Aircraft Tracker" so it is not labelled "Python". If `winotify` misbehaves, `windows-toasts` is the alternative. Confirm the click action in milestone 4. If neither works, fall back to `plyer` (no click), then to console only.
- Windows hides toasts while Focus Assist or Do Not Disturb is on. Mention this in the README.
- macOS and Linux are best effort in v1: console link only.
- Opening a browser automatically is out of v1.

## Error handling and polling behaviour

- **Rate limit:** never send more than 1 request per second to any provider, whatever `poll_interval_s` is set to. Enforce a floor of 5 seconds in config validation.
- **HTTP 429 or 503:** back off, doubling the wait each time (30 s, 60 s, 120 s, capped at 300 s), then reset after a success. Log each back-off in verbose mode.
- **Timeouts, connection errors, bad JSON:** log one line, skip the poll, keep state, continue.
- **Repeated failure:** after 5 failed polls in a row, print a single warning that the data source looks unreachable. Print a recovery message on the next success. Do not spam one warning per failure.
- **Unexpected field types:** parse defensively. A bad value for one aircraft must skip that aircraft, not the whole response.
- **Shutdown:** catch `KeyboardInterrupt`, print a short summary (runtime, polls, alerts sent), and exit with code 0.
- **Exit codes:** 2 for config errors, 0 for a normal stop.

## Testing

Use `pytest`. No test may hit the network; the provider tests parse a saved JSON fixture.

| Area | Cases |
| --- | --- |
| `geo.py` | Known distance between two fixed points within 0.1 km; zero distance; bearing due north, east, south and west; km to nm round trip; a pair across the antimeridian |
| Radius boundary | Aircraft at 9.99 km alerts, 10.01 km does not; same checks with `radius_km = 25` to prove the setting is honoured |
| Dedupe | Aircraft inside for 5 polls alerts once; leaves and re-enters alerts again; stays inside past `cooldown_s` follows the cooldown rule |
| Failed poll | A failed poll leaves state untouched and causes no re-alert on the next success |
| Parsing | `"ground"` altitude, missing `lat`, missing `flight`, padded callsign, null `ac`, extra unknown fields |
| Filters | Altitude min and max, `include_ground`, `ignore_hex` |
| Config | Each validation rule in Configuration fails with a clear message; CLI overrides file values |

To make the loop testable, inject the provider, clock and notifier into `Tracker` rather than importing them directly.

## Milestones and acceptance criteria

Build in this order and stop to confirm each milestone passes before starting the next.

1. **M0, verify the API.** With `curl`, call the adsb.lol and airplanes.live `point` endpoints for a busy test location and for a radius of 10 nm. Save one response as `tests/fixtures/sample_point.json`. Confirm the field names in the Data source section and that radius is in nautical miles. Also confirm the map URL pattern in Notifications opens the right aircraft. Check the units by comparing any returned `dst` values with your own haversine result. Report any difference before writing code.
   - Done when the fixture is saved and the field and unit assumptions are confirmed or corrected in this spec.
2. **M1, skeleton and config.** Project layout, `pyproject.toml`, config loading, validation and CLI overrides.
   - Done when `python -m aircraft_tracker --help` works and each invalid config is rejected with a clear message.
3. **M2, geo and provider.** `geo.py`, the provider classes and their parsing tests.
   - Done when `--dry-run` prints nearby aircraft with distance and bearing, and `pytest` passes for geo and providers.
4. **M3, tracker loop.** Enter and leave state, cooldown, filters, backoff.
   - Done when the dedupe, boundary and failed-poll tests pass, and a 10-minute live run raises no unhandled exceptions.
5. **M4, notifications and logging.** Console, desktop, JSONL.
   - Done when a real desktop notification appears and, on Windows, clicking it opens that aircraft on the map. To test it without waiting for a plane, run with a temporary radius of 100 km or more.
6. **M5, README.** Install steps for Windows, config reference, and how to run it at login with Task Scheduler using \`pythonw.exe\` so no console window stays open (output then goes to the log file), and a note that the free APIs are non-commercial with no uptime guarantee.
   - Done when a fresh clone can be set up from the README alone.

**Overall acceptance:** with the default 10 km radius the tool runs for an hour, alerts once per aircraft entry, keeps the request rate at or below 1 per second, and changing `radius_km` in `config.toml` or with `--radius-km` changes the alert distance with no code changes.

## Later extensions

Not part of v1; the layout above should leave room for them.

- **Local receiver:** a provider that reads `aircraft.json` from readsb or tar1090 on the local network, removing the API dependency and rate limit.
- **Route lookup:** show origin and destination for the callsign.
- **Richer filters:** helicopters only, military only, specific airlines or type codes.
- **More outputs:** ntfy, Telegram or Home Assistant notifications through the `Notifier` protocol.
- **Tray icon or small window** listing aircraft currently inside the radius.
- **Stats:** daily count of aircraft inside the radius, busiest hour.
