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

# Archived files: the data keeps role archive, the PMTiles adds visual
# (rashid PTL-AST-009 requires it on every PMTiles asset).
import tempfile  # noqa: E402

import make_catalog  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    d, t = Path(tmp) / "x.parquet", Path(tmp) / "x.pmtiles"
    d.write_bytes(b"d")
    t.write_bytes(b"t")
    v = make_catalog.versions({}, {"data": ("2026-12-24", d), "pmtiles": ("2026-12-24", t)})
    expect(v["version-2026-12-24"]["roles"] == ["archive"], f"archived data roles {v}")
    expect(set(v["version-2026-12-24-pmtiles"]["roles"]) == {"archive", "visual"},
           f"archived PMTiles roles {v}")
    expect(v["version-2026-12-24-pmtiles"]["href"] == "./versions/2026-12-24/x.pmtiles",
           "archive href")
    # A recorded archive keeps its file fields; its text follows the label.
    rec = {"version-2026-12-24b20261225T1521Z": {
        "href": "./versions/2026-12-24b20261225T1521Z/x.parquet", "title": "old",
        "description": "old", "roles": ["archive"], "file:size": 1, "file:checksum": "1220aa"}}
    k = make_catalog.versions(rec, {})["version-2026-12-24b20261225T1521Z"]
    expect(k["file:checksum"] == "1220aa" and k["href"].endswith("/x.parquet")
           and k["title"] == "Archived version: NASR cycle 2026-12-24, rebuilt "
                             "20261225T1521Z from the same source (GeoParquet)",
           f"recorded archive {k}")
    t = make_catalog.archive_text("2026-12-24r20270102T0645Z", "data")["title"]
    expect("built from the replacement file the FAA issued within the cycle (Last-Modified "
           "20270102T0645Z)" in t and "rebuilt" not in t, f"an r label: {t}")
    t = make_catalog.archive_text("2026-12-24r20270102T0645Zb20270103T1000Z", "data")["title"]
    expect("replacement file" in t and "rebuilt 20270103T1000Z" in t, f"an r...b label: {t}")
    expect(make_catalog.archive_text("2026-12-24", "pmtiles")["title"]
           == "Archived version: NASR cycle 2026-12-24, first build (PMTiles)", "a cycle label")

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
