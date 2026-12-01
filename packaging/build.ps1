# Builds dist\AircraftTracker\AircraftTracker.exe (a folder build: faster to start and less
# likely to trip antivirus than a single self-extracting file).
# Usage, from the project folder:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Create the venv first (see README)." }

& $py -m pip install -q -e ".[build]"
& $py packaging\make_icon.py
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

# Absolute paths throughout: PyInstaller resolves relative ones against the spec folder.
$icon  = Join-Path $root "packaging\aircraft-tracker.ico"
$entry = Join-Path $root "packaging\entry.py"
& $py -m PyInstaller --noconfirm --clean --windowed --name AircraftTracker `
    --icon $icon --paths (Join-Path $root "src") `
    --hidden-import pystray._win32 --hidden-import plyer.platforms.win.notification `
    --distpath (Join-Path $root "dist") --workpath (Join-Path $root "build") `
    --specpath (Join-Path $root "build") `
    $entry
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Write-Host "Built: $root\dist\AircraftTracker\AircraftTracker.exe"
