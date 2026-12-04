#!/usr/bin/env bash
# Install Aircraft Tracker for the current user, from this folder.
# Tested on Ubuntu 24.04 (GNOME). Other distros: install the equivalent packages listed below.
# Usage:  ./scripts/install-linux.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "Checking what's needed..."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
  || { echo "Python 3.10 or later is required."; exit 1; }
missing=()
python3 -c 'import ensurepip' 2>/dev/null || missing+=(python3-venv)
python3 -c 'import tkinter' 2>/dev/null || missing+=(python3-tk)
python3 -c 'import gi' 2>/dev/null || missing+=(python3-gi)
python3 -c 'import gi; gi.require_version("AyatanaAppIndicator3", "0.1"); from gi.repository import AyatanaAppIndicator3' \
  2>/dev/null || missing+=(gir1.2-ayatanaappindicator3-0.1)
command -v notify-send >/dev/null || missing+=(libnotify-bin)
if (( ${#missing[@]} )); then
  echo
  echo "Some system packages are missing. Install them, then run this script again:"
  echo "  sudo apt update && sudo apt install ${missing[*]}"
  exit 1
fi
if [[ "${XDG_CURRENT_DESKTOP:-}" == *GNOME* ]] && command -v gnome-extensions >/dev/null \
   && ! gnome-extensions list --enabled 2>/dev/null | grep -qi appindicator; then
  echo
  echo "Note: GNOME shows tray icons only with the AppIndicator extension. On Ubuntu it's"
  echo "'Ubuntu AppIndicators' (on by default); elsewhere install 'AppIndicator and"
  echo "KStatusNotifierItem Support'. Without it the app runs, but you won't see its icon."
fi

echo "Setting up Python (.venv)..."
# --system-site-packages lets the app use the desktop's own GTK bindings for the tray icon.
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -e . 2>&1 \
  | grep -v "dist-info due to invalid metadata" || true
.venv/bin/python -c 'import aircraft_tracker, pystray, PIL' \
  || { echo "Installing the Python packages failed."; exit 1; }

echo "Adding Aircraft Tracker to the Applications menu..."
.venv/bin/python -m aircraft_tracker.linux install-desktop
command -v update-desktop-database >/dev/null \
  && update-desktop-database "${XDG_DATA_HOME:-$HOME/.local/share}/applications" 2>/dev/null || true

echo
echo "Done. Open 'Aircraft Tracker' from your Applications menu (or run:"
echo "  $(pwd)/.venv/bin/python -m aircraft_tracker.gui )"
echo "The first time, it asks for your home location. Tick 'Start Aircraft Tracker when I"
echo "log in' there, or later in Settings, to have it start automatically."
