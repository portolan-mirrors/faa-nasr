#!/usr/bin/env python3
"""Layout, item-mirror, licence, provenance and style gates for every collection.

1. The root links exactly the collections in tools/nasr.py.
2. Single-file collections (one GeoParquet) expose it as a collection-level
   `data` asset with no items (PORTO-CORE-017); they carry their data at
   collection level, so they are exempt from the item mirror. A collection
   with item links MUST publish `items.parquet` with role `collection-mirror`
   (PORTO-FMT-040, PORTO-FMT-041); the test fails if one is missing.
3. The root and every collection carry the US-government licence statement
   and its link, and the FAA as producer with Portolan Mirrors as host.
4. Each collection records the cycle tools/upstream.json names; its via link
   is that cycle's page; its source asset is the copy under
   ./sources/<label>/ of the file the build converted, with that file's
   size and checksum (tools/build_report.json), and the build converted the
   URL upstream.json records.
5. Each collection has a PMTiles link with layers and a PMTiles asset with
   role visual, exactly one default style, and a thumbnail; every style's
   sources point at the collection's PMTiles, every source-layer is one of its
   layers, every `match` label exists in the data and every populated value
   has a branch (the legend rule). Sibling collections have different default
   styles.
6. Every asset has file:size and file:checksum (PTL-AST-003); for files in git
   both must match the file. With LAYOUT_DATA_DIR=<publish dir> the data
   files are checked too: of every collection, or of those listed in
   LAYOUT_LOCAL_COLLECTIONS (a partial sync rebuild).

    python3 tests/test_layout.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import nasr  # noqa: E402

CAT = ROOT / "catalog"
failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"FAIL  {msg}")


def load(p: Path) -> dict:
    return json.loads(p.read_text())


report = load(ROOT / "tools" / "build_report.json")
up = load(ROOT / "tools" / "upstream.json")
DATA_DIR = Path(os.environ["LAYOUT_DATA_DIR"]).resolve() if os.environ.get("LAYOUT_DATA_DIR") else None
# A sync that rebuilt only some collections has only those in LAYOUT_DATA_DIR;
# LAYOUT_LOCAL_COLLECTIONS (comma-separated ids) names them. Unset: all four.
_local = os.environ.get("LAYOUT_LOCAL_COLLECTIONS")
LOCAL_IDS = {c for c in _local.split(",") if c} if _local is not None else set(nasr.COLLECTION_IDS)
root = load(CAT / "catalog.json")
children = sorted((CAT / link["href"]).resolve() for link in root["links"] if link["rel"] == "child")
expected = sorted((CAT / c / "collection.json").resolve() for c in nasr.COLLECTION_IDS)
if children != expected:
    fail(f"root child links {children} are not exactly {expected}")
if report.get("cycle") != up["cycle"]:
    fail(f"build report cycle {report.get('cycle')} is not the recorded {up['cycle']}")
if root.get("nasr:cycle") != up["cycle"]:
    fail(f"catalog.json nasr:cycle {root.get('nasr:cycle')} is not {up['cycle']}")


def links(obj: dict) -> set[tuple[str, str]]:
    return {(link["rel"], link["href"]) for link in obj["links"]}


def check_licence(obj: dict, where: str) -> None:
    if ("license", nasr.LICENSE_URL) not in links(obj):
        fail(f"{where}: no license link to {nasr.LICENSE_URL}")
    if obj["type"] == "Collection":
        if obj.get("license") != nasr.LICENSE_ID:
            fail(f"{where}: license {obj.get('license')!r}, expected {nasr.LICENSE_ID}")
        roles = [(p["name"], p["roles"]) for p in obj.get("providers", [])]
        if not roles or "producer" not in roles[0][1] or "host" not in roles[-1][1]:
            fail(f"{where}: providers must name the FAA producer first and the host last")
        if obj.get("attribution") != nasr.ATTRIBUTION:
            fail(f"{where}: attribution differs from tools/nasr.py")


check_licence(root, "catalog.json")


def multihash(path: Path) -> str:
    return "1220" + hashlib.sha256(path.read_bytes()).hexdigest()


LIVE_DATA_ROLES = {"data", "visual", "collection-mirror"}
SAFE_PART = re.compile(r"[A-Za-z0-9._-]+")


def check_files(assets: dict, where: str, base: Path, data: bool = False) -> None:
    """Every asset declares file:size and file:checksum; for a file in git
    (style, thumbnail) both must match the file on disk. With data=True,
    `base` is a local build and every current data file must exist there."""
    for key, a in assets.items():
        roles = set(a.get("roles", []))
        for f in ("file:size", "file:checksum"):
            if f not in a:
                fail(f"{where}: asset {key} has no {f}")
        href = a.get("href", "")
        parts = href.split("/")
        if parts[0] != "." or len(parts) < 2 or not all(
                SAFE_PART.fullmatch(p) and p not in (".", "..") for p in parts[1:]):
            fail(f"{where}: asset {key} href {href!r} is not a ./ path inside its folder")
            continue
        local = base / href
        if data:
            # Archived files are in the bucket, not in a local build.
            if not (roles & LIVE_DATA_ROLES) or "archive" in roles:
                continue
            if not local.is_file():
                fail(f"{where}: asset {key} ({href}) is missing from the local build")
                continue
        if local.is_file() and "file:checksum" in a:
            if a.get("file:size") != local.stat().st_size or a["file:checksum"] != multihash(local):
                fail(f"{where}: asset {key} file:size/file:checksum do not match {href}")


def match_exprs(expr):
    """Every ["match", ["get", col], ...] inside a style expression."""
    if isinstance(expr, list):
        if len(expr) > 2 and expr[0] == "match" and isinstance(expr[1], list) \
                and expr[1][:1] == ["get"]:
            yield expr
        for e in expr:
            yield from match_exprs(e)


defaults_seen: dict[str, str] = {}
for cid in nasr.COLLECTION_IDS:
    path = CAT / cid / "collection.json"
    coll = load(path)
    if coll["id"] != cid:
        fail(f"{path}: id {coll['id']!r}")
    check_licence(coll, cid)
    if coll.get("nasr:cycle") != up["cycle"]:
        fail(f"{cid}: nasr:cycle {coll.get('nasr:cycle')} is not {up['cycle']}")
    assets = coll["assets"]
    check_files(assets, cid, path.parent)
    if DATA_DIR and cid in LOCAL_IDS:
        check_files(assets, f"{cid} (data)", DATA_DIR / cid, data=True)

    rep = report[cid]
    src = assets.get("source", {})
    want = f"./sources/{rep['source']['label']}/{rep['source']['name']}"
    if src.get("href") != want or src.get("roles") != ["source"]:
        fail(f"{cid}: source asset {src.get('href')} is not {want} with role source")
    if (src.get("file:size") != rep["source"]["size"]
            or src.get("file:checksum") != "1220" + rep["source"]["sha256"]):
        fail(f"{cid}: source asset differs from the file the build converted")
    if rep["source"]["url"] != up["sources"][cid]["url"]:
        fail(f"{cid}: the build converted {rep['source']['url']}, upstream.json records "
             f"{up['sources'][cid]['url']}")
    if ("via", nasr.cycle_page(up["cycle"])) not in links(coll):
        fail(f"{cid}: no via link to the cycle page")

    items = [link for link in coll["links"] if link["rel"] == "item"]
    data = [k for k, a in assets.items() if "data" in a.get("roles", [])]
    if items:
        mirror = [a for a in assets.values() if "collection-mirror" in a.get("roles", [])
                  and a["href"] == "./items.parquet"]
        if not mirror:
            fail(f"{cid}: has {len(items)} items but no items.parquet collection-mirror asset")
    elif data != ["data"]:
        fail(f"{cid}: single-file collection needs exactly one collection-level data asset, has {data}")
    if assets.get("data", {}).get("table:row_count") != rep["rows"]:
        fail(f"{cid}: data table:row_count is not the build's {rep['rows']}")
    if "thumbnail" not in assets:
        fail(f"{cid}: no thumbnail asset")
    pm_asset = assets.get("pmtiles", {})
    if pm_asset.get("type") != "application/vnd.pmtiles" or pm_asset.get("roles") != ["visual"]:
        fail(f"{cid}: the PMTiles asset needs type application/vnd.pmtiles and role visual")

    pm = [link for link in coll["links"] if link["rel"] == "pmtiles"]
    if len(pm) != 1 or not pm[0].get("pmtiles:layers") or pm[0]["href"] != pm_asset.get("href"):
        fail(f"{cid}: needs one pmtiles link with pmtiles:layers, beside the PMTiles asset")
        continue
    layers = set(pm[0]["pmtiles:layers"])
    styles = {k: a for k, a in assets.items() if "style" in a.get("roles", [])}
    defaults = [k for k, a in styles.items() if "default" in a["roles"]]
    if len(defaults) != 1:
        fail(f"{cid}: {len(defaults)} default styles")
    else:
        defaults_seen[cid] = defaults[0]
    dists = rep["distributions"]
    tiled = set(rep["tile_columns"])
    for key, a in styles.items():
        style = load(path.parent / a["href"])
        for name, s in style["sources"].items():
            if s.get("url") != f"pmtiles://../{cid}.pmtiles":
                fail(f"{cid}/{key}: source {name} url {s.get('url')}")
        for layer in style["layers"]:
            if layer.get("source-layer") not in layers:
                fail(f"{cid}/{key}: layer {layer['id']} reads {layer.get('source-layer')!r}, "
                     f"not one of {sorted(layers)}")
            for expr in match_exprs([layer.get("paint", {}), layer.get("layout", {})]):
                column = expr[1][1]
                if column not in tiled:
                    fail(f"{cid}/{key}: styles {column!r}, which is not in the tiles")
                    continue
                if column not in dists:
                    fail(f"{cid}/{key}: no measured distribution of {column!r} to check against")
                    continue
                present = {v for v, _n in dists[column] if v is not None}
                labels = set(expr[2:-1:2])
                # A match used as a sort key may rank only some values; a
                # colour match must give every value present its own colour.
                colour = any(isinstance(x, str) and x.startswith("#") for x in expr[3::2])
                for lb in sorted(labels - present):
                    fail(f"{cid}/{key}: legend lists {lb!r}, which the data does not have")
                if colour:
                    for lb in sorted(present - labels):
                        fail(f"{cid}/{key}: {lb!r} has no colour")
    print(f"ok    {cid}")

if len(set(defaults_seen.values())) != len(defaults_seen):
    fail(f"sibling collections share a default style: {defaults_seen}")

if failures:
    raise SystemExit(1)
print("layout, item-mirror, licence, provenance and style gates passed")
