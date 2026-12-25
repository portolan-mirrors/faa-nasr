#!/usr/bin/env python3
"""Draw the catalog icon as a 64 px PNG: the rings of a Class B airspace
around a runway, in the chart blue the class-airspace style uses.

No third-party logo. stac-js rejects SVG icons, hence PNG.

    python3 tools/icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "catalog" / "_assets" / "icon.png"
S = 256  # drawn at 4x, saved at 64 px
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=48, fill=255)
img.paste(Image.new("RGBA", (S, S), "#f1e9d6"), (0, 0), mask)
d = ImageDraw.Draw(img)
# Three shelves of a Class B (an upside-down wedding cake seen from above),
# and a runway at the centre.
for r, w in ((108, 10), (74, 10), (40, 12)):
    d.ellipse([128 - r, 128 - r, 128 + r, 128 + r], outline="#1f5fbf", width=w)
d.line([(98, 158), (158, 98)], fill="#333333", width=18)
img.resize((64, 64), Image.LANCZOS).save(OUT)
print(OUT)
