"""PyInstaller entry point for the Windows exe."""
import sys

from aircraft_tracker.gui import main

if __name__ == "__main__":
    sys.exit(main())
