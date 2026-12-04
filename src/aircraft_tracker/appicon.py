"""The app's aircraft icon: drawn in code for the tray, and saved as a PNG where the desktop needs a
file (Linux notifications, menu and autostart entries)."""
from __future__ import annotations

from pathlib import Path


def make_icon_image(size=64):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((1, 1, 62, 62), fill=(31, 111, 235, 255))
    d.rounded_rectangle((29, 8, 35, 56), radius=3, fill="white")
    d.polygon([(32, 24), (58, 40), (58, 46), (32, 36), (6, 46), (6, 40)], fill="white")
    d.polygon([(32, 48), (44, 56), (44, 60), (32, 56), (20, 60), (20, 56)], fill="white")
    return img.resize((size, size))


def ensure_icon_png(path, size=128):
    """Write the icon to `path` if it isn't there yet; return the path (or None if it can't be written)."""
    p = Path(path)
    if p.exists():
        return p
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        make_icon_image(size).save(p, "PNG")
        return p
    except OSError:
        return None
