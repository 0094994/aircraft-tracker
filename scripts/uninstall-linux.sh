#!/usr/bin/env bash
# Remove Aircraft Tracker's menu entry, start-at-login entry and icon, and stop it if running.
# Your settings (~/.config/aircraft-tracker) are kept unless you choose to delete them.
# Usage:  ./scripts/uninstall-linux.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -x .venv/bin/python ]]; then
  .venv/bin/python -m aircraft_tracker.linux stop   # matches the app's exact arguments only
  .venv/bin/python -m aircraft_tracker.linux uninstall-desktop
else
  rm -fv "${XDG_DATA_HOME:-$HOME/.local/share}/applications/aircraft-tracker.desktop" \
         "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/aircraft-tracker.desktop" \
         "${XDG_DATA_HOME:-$HOME/.local/share}/aircraft-tracker/icon.png"
fi

settings="${XDG_CONFIG_HOME:-$HOME/.config}/aircraft-tracker"
if [[ -d "$settings" ]]; then
  read -r -p "Also delete your settings and alert history in $settings (includes your home location)? [y/N] " a
  if [[ "${a,,}" == y* ]]; then rm -rf "$settings" && echo "Deleted $settings"; else echo "Kept $settings"; fi
fi
echo "Done. To remove the program itself, delete this folder: $(pwd)"
