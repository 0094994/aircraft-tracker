"""Write packaging/aircraft-tracker.ico from the same artwork the tray icon uses."""
from pathlib import Path

from aircraft_tracker.gui import make_icon_image

out = Path(__file__).with_name("aircraft-tracker.ico")
make_icon_image(256).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", out)
