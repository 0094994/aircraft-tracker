# Aircraft Proximity Tracker

Polls a free public ADS-B API and raises a desktop notification when an aircraft comes within a set distance of home. Windows 10/11, Python 3.10+.

## Setup (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy config.example.toml config.toml   # then edit lat/lon
```

## Run

```powershell
.\.venv\Scripts\python.exe -m aircraft_tracker --dry-run      # list nearby aircraft, no alerts
.\.venv\Scripts\python.exe -m aircraft_tracker                # live
.\.venv\Scripts\python.exe -m aircraft_tracker --radius-km 100 --interval 5   # test: forces an alert
.\.venv\Scripts\python.exe -m pytest                          # tests (no network)
```

CLI flags: `--config --radius-km --interval --lat --lon --provider --dry-run --no-notify --verbose`. Flags override `config.toml`. Config errors exit with code 2.

## Config reference

See `config.example.toml`; every key is commented. `config.toml` is git-ignored so your home coordinates are not committed.

## Notes

- Windows hides toasts while Focus Assist / Do Not Disturb is on.
- Clicking a Windows toast opens the aircraft on the live map (via `winotify`). macOS/Linux: console link only.
- The free APIs are non-commercial with no uptime guarantee. `dst` from the API is in nautical miles and is only logged in `--verbose`; alerts use our own haversine distance.
- **Data sources.** The default is [adsb.fi](https://adsb.fi) open data (no key, personal non-commercial use, please credit adsb.fi; documented limit 1 request/second). Data for this tool comes from adsb.fi.
  - `adsb.lol` enforces a cap of **500 requests per day** (`x-ratelimit-limit: 500;w=86400`, resets 00:00 UTC). At a 15 s poll interval that runs out in about 2 hours and every poll then fails with HTTP 429 ("Data source problem"). It is only usable with a poll interval of ~173 s or more.
  - `airplanes.live` returns an error asking you to email them before use.

## Tray app (recommended)

```powershell
.\.venv\Scripts\pythonw.exe -m aircraft_tracker.gui            # or add --minimized to start hidden
```

An aircraft icon appears in the system tray (click `^` by the clock if hidden). It runs the tracker in the background and has a small window:

- **Nearby now:** aircraft currently inside your radius. Double-click one to open it on the live map.
- **Recent alerts:** the latest alerts, including ones muted while you were gaming. Double-click to open the map.
- **Settings:** home location, radius, poll interval, cooldown, altitude limits, ignore list, data source, ground traffic, notifications, gaming mute, and "Start with Windows". **Save and apply** writes `config.toml` and takes effect immediately, with no restart.

Tray menu (right-click): Open window, Pause, Mute notifications for 1 hour, Quit. Closing the window only hides it; use **Quit** to stop the tracker.

"Start with Windows" adds a per-user entry under `HKCU\...\Run` that launches the app hidden at logon. It needs no admin rights. Only one copy runs at a time. With no console, problems are logged to `aircraft-tracker.log` next to `config.toml`, and alerts to `alerts.jsonl`.

## Muting alerts while gaming

Toasts are skipped (still shown in Recent alerts and logged to `alerts.jsonl`) when Windows reports a fullscreen game, presentation or quiet time. This is on by default (`quiet_when_gaming = true`).

Borderless-windowed games sometimes aren't detected. In Settings, list their executables under "Mute while these run", e.g. `eldenring.exe`. Toasts are muted while any of them is running.

## Uninstall / disable

| Goal | How |
| --- | --- |
| Pause for now | Tray menu, Pause (or Mute for 1 hour) |
| Stop for this session | Tray menu, Quit |
| Don't start at logon | Settings, untick "Start with Windows", Save |
| Remove everything that auto-starts, and stop it | `powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1` |
| Remove the project | Run the script above, then delete the project folder |

The uninstall script also removes the older "Aircraft Tracker" scheduled task if one exists. It leaves the project files and Python in place.

## Headless / command-line use

`python -m aircraft_tracker` still runs the console version (see Run above). It reads `config.toml` only at start-up, so restart it after editing.

---
