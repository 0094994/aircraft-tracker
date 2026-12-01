# Stops the tracker and removes everything that makes it start automatically:
#   - the "Start with Windows" registry entry (tray app)
#   - the legacy "Aircraft Tracker" scheduled task, if present
# Project files and Python are left in place.
if (Get-ScheduledTask -TaskName "Aircraft Tracker" -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName "Aircraft Tracker" -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName "Aircraft Tracker" -Confirm:$false
    Write-Host "Removed scheduled task."
}
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
if (Get-ItemProperty -Path $key -Name "AircraftTracker" -ErrorAction SilentlyContinue) {
    Remove-ItemProperty -Path $key -Name "AircraftTracker"
    Write-Host "Removed start-with-Windows entry."
}
Get-CimInstance Win32_Process |
    Where-Object { $_.Name -like "pythonw*" -and $_.CommandLine -like "*aircraft_tracker*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host "Stopped process $($_.ProcessId)" }
Write-Host "Done."
