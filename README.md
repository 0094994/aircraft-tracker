# Aircraft Proximity Tracker

Polls a free public ADS-B API and raises a desktop notification when an aircraft comes within a set distance of home. Windows 10/11.

## Install (Windows, no Python needed)

1. Download `AircraftTracker-Setup-<version>.exe` from the repository's **Releases** page and run it. It installs for your user only and needs no administrator rights. You can choose a desktop shortcut.
2. Tick **Launch Aircraft Tracker and set it up** on the last page. The first time it runs, a short setup screen asks for your home location (paste "latitude, longitude" from Google Maps), the alert radius, and whether to show notifications, mute them during games, and start with Windows. Nothing is saved until you click **Start tracking**.
3. An aircraft icon appears in the system tray (click `^` by the clock if hidden). Everything else is in its window and Settings tab; see [Tray app](#tray-app-recommended).

**Windows may warn you.** The installer isn't code-signed, so Windows SmartScreen can show "Windows protected your PC". Choose **More info**, then **Run anyway**, only if you downloaded it from this repository's Releases page. Some antivirus tools are also wary of unsigned programs built with PyInstaller.

**Where your files are.** Settings, the log and the alert history are in `%APPDATA%\Aircraft Tracker\` (`config.toml`, `aircraft-tracker.log`, `alerts.jsonl`), not in the install folder.

**Uninstall.** Use *Settings, Apps, Installed apps* (or *Add/Remove Programs*). It removes the program and the start-with-Windows entry, then asks whether to delete your settings and alert history too (the default is to keep them).

## Setup from source (developers)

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
- `dst` from the API is in nautical miles and is only logged in `--verbose`; alerts use our own haversine distance.
- Positions come from volunteer-fed ADS-B receivers. Coverage is incomplete, some aircraft (for example some military flights) don't appear, and data can be delayed. **Don't use this for navigation, safety or any critical purpose.**

## Data sources and credit

Aircraft data comes from free community ADS-B networks. This project is not affiliated with or endorsed by any of them.

- **[adsb.fi](https://adsb.fi) open data (default).** No key needed. adsb.fi's open data is for personal, non-commercial use and asks that you credit adsb.fi, which this project does here. It documents a limit of 1 request per second; the tracker polls every 15 seconds by default.
- **adsb.lol** works without a key but enforces a cap of **500 requests per day** (`x-ratelimit-limit: 500;w=86400`, resets 00:00 UTC). At a 15 s poll interval that runs out in about 2 hours and every poll then fails with HTTP 429 ("Data source problem"). It is only usable with a poll interval of ~173 s or more.
- **airplanes.live** currently returns an error asking you to email them before use.

**You are responsible for following each provider's terms of use**, which can change at any time. Check them before using this tool, and don't use it commercially or at a request rate the provider doesn't allow. The map links open the aircraft on the adsb.lol web map.

## Licence

[MIT](LICENSE). The licence covers this code only, not the data, which stays subject to the providers' terms above.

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

These apply to both the installed app and a source checkout. To remove the installed app, use *Installed apps* as described under [Install](#install-windows-no-python-needed).

| Goal | How |
| --- | --- |
| Pause for now | Tray menu, Pause (or Mute for 1 hour) |
| Stop for this session | Tray menu, Quit |
| Don't start at logon | Settings, untick "Start with Windows", Save |
| Remove everything that auto-starts, and stop it | `powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1` |
| Remove the project | Run the script above, then delete the project folder |

The uninstall script leaves the project files and Python in place.

## Headless / command-line use

`python -m aircraft_tracker` still runs the console version (see Run above). It reads `config.toml` only at start-up, so restart it after editing.

## Building the exe and installer (maintainers)

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1             # dist\AircraftTracker\AircraftTracker.exe (PyInstaller, folder build)
powershell -ExecutionPolicy Bypass -File packaging\build-installer.ps1   # dist\AircraftTracker-Setup-<version>.exe
```

The installer step needs [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`); note its licence terms if you ever distribute commercially. The version comes from `src/aircraft_tracker/__init__.py`. The build output (`build/`, `dist/`) is git-ignored: publish the installer as a GitHub Release asset rather than committing it.

## Reporting a problem (privacy)

This tool knows where you live, so check before you share anything:

- **`aircraft-tracker.log`** has your home coordinates redacted from request errors (they appear as `<lat>` and `<lon>`), but read it before pasting it anywhere.
- **Never paste `config.toml`.** It contains your home location. Share `config.example.toml` and describe your changes instead.
- **Don't paste `alerts.jsonl`.** It records the positions of aircraft that came close to your home, which narrows down where you are.
