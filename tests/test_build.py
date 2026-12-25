#!/usr/bin/env python3
"""Unit gates for the conversion helpers: vertical limits in feet, ring
closing, and the column guard. No network, no data files. Skips the AIXM
parts when GDAL's Python bindings or lxml are absent (the light CI job).

    python3 tests/test_build.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import columns  # noqa: E402
import nasr  # noqa: E402

failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


# Every collection's every column is described, and the tiles carry only
# described columns.
expect(sorted(columns.COLS) == sorted(nasr.COLLECTION_IDS), "COLS covers the four collections")
for cid, cols in columns.COLS.items():
    for name, text in cols.items():
        expect(bool(text and text.strip()), f"{cid}.{name} has an empty description")
    for name in columns.TILE_COLUMNS[cid]:
        expect(name in cols, f"{cid}: tile column {name} is not described")

try:
    import saa  # noqa: E402
    from osgeo import ogr  # noqa: E402
except ImportError as exc:
    print(f"skip  AIXM helper gates: {exc}")
else:
    expect(saa.limit_ft("180", "FL") == 18000, "FL180 is 18,000 ft")
    expect(saa.limit_ft("5000", "FT") == 5000, "FT as is")
    expect(saa.limit_ft("GND", None) is None, "GND has no number")
    expect(saa.limit_ft("UNL", "OTHER") is None, "UNL has no number")
    expect(saa.limit_ft("12", "M") is None, "an unknown unit has no number")
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
        ring.AddPoint_2D(x, y)
    poly = ogr.Geometry(ogr.wkbPolygon)
    poly.AddGeometry(ring)
    ok, fixed = saa.closed_copy(poly)
    expect(not ok, "an open ring is reported")
    r = fixed.GetGeometryRef(0)
    expect(r.GetPoint_2D(0) == r.GetPoint_2D(r.GetPointCount() - 1), "the copy is closed")
    ok2, _ = saa.closed_copy(fixed)
    expect(ok2, "a closed ring is reported closed")

if failures:
    raise SystemExit(1)
print("build gates passed")
