#!/usr/bin/env python3
"""Write the STAC metadata, styles and READMEs under catalog/.

    python3 tools/make_catalog.py [--data-dir ../work/publish]
                                  [--archive ID:LABEL:KEY:PATH ...]

Inputs:
  tools/nasr.py, tools/columns.py   facts about the source, column meanings
  tools/upstream.json               what the last sync saw, and the cycle built
  tools/build_report.json           what the last build measured
  <data-dir>/<id>/...               the built files, for file:size and
                                    file:checksum. For a file not there, or
                                    without --data-dir, the values already in
                                    the JSON are kept.
  --archive                         a file tools/sync.py staged under
                                    versions/<LABEL>/ (KEY is data or pmtiles)

Generated, never hand-edited: catalog.json, every collection.json, every
styles/*.json and every README.md. The AGENTS.md files are hand-written and
this script never touches them. Running it twice changes nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import columns  # noqa: E402
import nasr  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
SLUG = "faa-nasr"
PUBLIC = f"https://data.source.coop/portolan-mirrors/{SLUG}"
HOSTING = f"https://source.coop/portolan-mirrors/{SLUG}"
REPO = f"https://github.com/portolan-mirrors/{SLUG}"
BROWSER = "https://browser.portolan-sdi.org/#/external/"
CONTACT = "nissim@radiant.earth"
SCHEMA = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"
FILE_EXT = "https://stac-extensions.github.io/file/v2.1.0/schema.json"
TABLE_EXT = "https://stac-extensions.github.io/table/v1.2.0/schema.json"
WEBMAP_EXT = "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json"
ROOT_TITLE = "FAA NASR airspace, navaids and fixes"
BASEMAP_CREDIT = ("Esri World Light Gray Base basemap: Esri, HERE, Garmin, (c) OpenStreetMap "
                  "contributors, and the GIS user community")
NOT_FOR_NAVIGATION = ("Not for navigation: one 28-day cycle, for analysis and mapping, with "
                      "no NOTAMs and no temporary flight restrictions.")
COMMON_KEYWORDS = ["aviation", "airspace", "FAA", "NASR", "AIRAC", "aeronautical data",
                   "United States"]

PROVIDERS = [
    {"name": "U.S. Federal Aviation Administration, Aeronautical Information Services",
     "description": "Publishes the National Airspace System Resources (NASR) subscription "
                    "every 28 days on the AIRAC cycle.",
     "roles": ["producer", "licensor"],
     "url": nasr.INDEX},
    {"name": "Portolan Mirrors",
     "description": "Converts one NASR cycle's class airspace shapefile, special use "
                    "airspace AIXM files and navaid and fix CSVs to GeoParquet and PMTiles, "
                    "writes the documentation, styles and thumbnails, copies the source "
                    "files, and hosts the mirror on Source Cooperative.",
     "roles": ["processor", "host"],
     "url": REPO,
     "email": CONTACT},
]

TEXT = {
    "class-airspace": {
        "title": "Class B, C, D and E airspace",
        "description": (
            "The lateral and vertical limits of US controlled airspace, Class B, C, D and E, "
            "from the FAA's `Class_Airspace` shapefile in the 28-day [NASR subscription]"
            "({page}), cycle effective {cycle}. One polygon per shelf or area, with floor and "
            "ceiling as the FAA codes them. GeoParquet in NAD83 as published, with PMTiles. "
            "Read the [agent guide](AGENTS.md) before you query: several of the FAA's codes "
            "are undocumented. {nfn}"),
        "keywords": ["class B", "class C", "class D", "class E", "controlled airspace"],
        "default": "class",
    },
    "special-use-airspace": {
        "title": "Special use airspace (restricted, prohibited, warning, alert, MOA, NSA)",
        "description": (
            "Restricted, prohibited, warning and alert areas, military operations areas and "
            "national security areas from the FAA's Special Activity Airspace subscriber "
            "files (AIXM 5.0) in the 28-day [NASR subscription]({page}), cycle effective "
            "{cycle}. One row per airspace volume, with its vertical limits, its role in the "
            "airspace's shape (`BASE`, `UNION`, `SUBTR`), its schedule and its legal "
            "definition. GeoParquet with PMTiles. Read the [agent guide](AGENTS.md) for how "
            "volumes combine. {nfn}"),
        "keywords": ["special use airspace", "SUA", "restricted area", "prohibited area",
                     "military operations area", "MOA", "warning area", "AIXM"],
        "default": "sua-type",
    },
    "navaids": {
        "title": "Navigational aids (VOR, VORTAC, TACAN, DME, NDB)",
        "description": (
            "Radio navigation aids from the FAA's `NAV_BASE.csv` in the 28-day [NASR "
            "subscription]({page}), cycle effective {cycle}: VORs, VORTACs, TACANs, DMEs, "
            "NDBs, VOR test facilities and fan markers, with frequency, channel, status, "
            "service volume and owner. Remarks and receiver checkpoints are nested on each "
            "navaid. GeoParquet with PMTiles. "
            "See the [agent guide](AGENTS.md). {nfn}"),
        "keywords": ["navaids", "VOR", "VORTAC", "TACAN", "DME", "NDB"],
        "default": "facility-type",
    },
    "fixes": {
        "title": "Airspace fixes (waypoints and reporting points)",
        "description": (
            "Named fixes from the FAA's `FIX_BASE.csv` in the 28-day [NASR subscription]"
            "({page}), cycle effective {cycle}: waypoints, reporting points, computer "
            "navigation fixes, military points and VFR waypoints, with the navaid radials "
            "that define them and the charts they appear on. GeoParquet with PMTiles. See "
            "the [agent guide](AGENTS.md). {nfn}"),
        "keywords": ["fixes", "waypoints", "reporting points", "intersections"],
        "default": "fix-type",
    },
}

TYPE_MAP = {"VARCHAR": "string", "INTEGER": "int32", "BIGINT": "int64", "DOUBLE": "float64",
            "BOOLEAN": "boolean", "DATE": "date", "JSON": "json",
            "TIMESTAMP WITH TIME ZONE": "datetime", "VARCHAR[]": "list<string>",
            "GEOMETRY": "binary", "STRUCT": "struct"}


def col_type(t: str) -> str:
    if t.startswith("STRUCT") and t.endswith("[]"):
        return "list<struct>"
    if t.startswith("STRUCT"):
        return "struct"
    if t.startswith("GEOMETRY"):
        return "binary"
    return TYPE_MAP[t]


def multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "1220" + h.hexdigest()


def file_info(path: Path) -> dict:
    return {"file:size": path.stat().st_size, "file:checksum": multihash(path)}


def browser(url: str) -> str:
    return BROWSER + url.removeprefix("https://")


def nav_links(json_url: str, title: str) -> list[dict]:
    return [
        {"rel": "alternate", "href": browser(json_url), "type": "text/html",
         "title": f"{title} in the Portolan data browser"},
        {"rel": "vcs", "href": REPO, "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": REPO + "/issues", "type": "text/html", "title": "Issue tracker"},
        {"rel": "about", "href": HOSTING, "type": "text/html",
         "title": "Hosting page on Source Cooperative"},
    ]


def nav_line(json_url: str) -> str:
    return (f"[Open in data browser]({browser(json_url)}) · [Source repository]({REPO}) · "
            f"[Report a problem]({REPO}/issues) · [Hosting repository]({HOSTING})")


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def write_text(path: Path, text: str) -> None:
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def cycle_interval(cycle: str) -> tuple[str, str]:
    start = dt.datetime.combine(dt.date.fromisoformat(cycle), nasr.EFFECTIVE_TIME)
    end = start + dt.timedelta(days=28)
    return start.strftime("%Y-%m-%dT%H:%M:%SZ"), end.strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt(text: str, up: dict) -> str:
    return text.format(page=nasr.cycle_page(up["cycle"]), cycle=up["cycle"], nfn=NOT_FOR_NAVIGATION)


# --- styles --------------------------------------------------------------------
CLASS_COLOURS = [("B", "#1f5fbf"), ("C", "#b0287e"), ("D", "#6fa8e8"), ("E", "#d68fc4")]
E_TYPES = [("CLASS_B", "#1f5fbf"), ("CLASS_C", "#b0287e"), ("CLASS_D", "#6fa8e8"),
           ("CLASS_E2", "#7b3294"), ("CLASS_E3", "#c2a5cf"), ("CLASS_E4", "#e7d4e8"),
           ("CLASS_E5", "#f4c6df"), ("CLASS_E6", "#a6dba0"), ("CLASS_E7", "#5aae61")]
SUA_COLOURS = [("PA", "#a50026"), ("RA", "#e8412c"), ("WA", "#f99d3a"), ("AA", "#e6c619"),
               ("MOA", "#7b4fa3"), ("NSA", "#1b9e77")]
SUA_ORDER = {"PA": 6, "RA": 5, "NSA": 4, "WA": 3, "AA": 2, "MOA": 1}
FLOOR_STEPS = [(None, "#bdbdbd", "floor not a number (OTHER or missing)"),
               (0, "#d7301f", "from the surface"), (1, "#fc8d59", "1 to 4,999 ft"),
               (5000, "#fdcc8a", "5,000 to 17,999 ft"), (18000, "#c6dbef", "18,000 ft and above")]
NAV_COLOURS = [("VOR", "#1f78b4"), ("VORTAC", "#08306b"), ("VOR/DME", "#4292c6"),
               ("TACAN", "#6a3d9a"), ("DME", "#9e9ac8"), ("NDB", "#a6611a"),
               ("NDB/DME", "#dfc27d"), ("MARINE NDB", "#80cdc1"), ("VOT", "#33a02c"),
               ("FAN MARKER", "#e31a1c")]
STATUS_COLOURS = [("OPERATIONAL IFR", "#1a9850"), ("OPERATIONAL RESTRICTED", "#fdae61"),
                  ("OPERATIONAL VFR ONLY", "#4575b4"), ("SHUTDOWN", "#d73027")]
FIX_COLOURS = [("WP", "#4d4d4d"), ("RP", "#1f78b4"), ("CN", "#33a02c"), ("MR", "#e31a1c"),
               ("MW", "#fb9a99"), ("NRS", "#ff7f00"), ("VFR", "#6a3d9a"), ("RADAR", "#b15928")]
COMPULSORY_COLOURS = [("LOW", "#1f78b4"), ("HIGH", "#e31a1c"), ("LOW/HIGH", "#6a3d9a")]


def present(rep: dict, cid: str, dist: str) -> list:
    return [v for v, _n in rep[cid]["distributions"][dist] if v is not None]


def matched(prop, pairs, values, default, cid, what):
    """A match expression over the values present in the data, so every legend
    entry exists; a present value with no colour stops the run."""
    colours = dict(pairs)
    missing = [v for v in values if v not in colours]
    if missing:
        raise SystemExit(f"{cid}: {what} {missing} have no colour; extend tools/make_catalog.py")
    expr = ["match", ["get", prop]]
    for v, c in pairs:
        if v in values:
            expr += [v, c]
    return expr + [default]


def base_style(cid: str, name: str, desc: str, layers: list) -> dict:
    return {"version": 8, "name": name,
            "metadata": {"portolan:collection": cid, "description": desc},
            "sources": {cid: {"type": "vector", "url": f"pmtiles://../{cid}.pmtiles",
                              "attribution": nasr.ATTRIBUTION}},
            "layers": layers}


def fill_layers(cid: str, colour, sort_key=None, flt=None, opacity=0.22) -> list:
    fill = {"id": f"{cid}-fill", "type": "fill", "source": cid, "source-layer": cid,
            "paint": {"fill-color": colour, "fill-opacity": opacity}}
    line = {"id": f"{cid}-outline", "type": "line", "source": cid, "source-layer": cid,
            "paint": {"line-color": colour,
                      "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.4, 8, 1.2, 12, 2]}}
    for layer in (fill, line):
        if sort_key is not None:
            layer["layout"] = {("fill-sort-key" if layer["type"] == "fill" else "line-sort-key"):
                               sort_key}
        if flt is not None:
            layer["filter"] = flt
    return [fill, line]


def circle_layers(cid: str, colour, radius) -> list:
    return [{"id": f"{cid}-points", "type": "circle", "source": cid, "source-layer": cid,
             "paint": {"circle-color": colour, "circle-radius": radius,
                       "circle-stroke-color": "#ffffff", "circle-stroke-width": 0.5}}]


def styles(cid: str, rep: dict) -> list[tuple[str, str, str, dict]]:
    if cid == "class-airspace":
        classes = present(rep, cid, "class")
        c = matched("class", CLASS_COLOURS, classes, "#999999", cid, "classes")
        d1 = ("Airspace class (`class`), in the colours of FAA sectional charts as the "
              f"[Aeronautical Chart User's Guide]({nasr.CHART_GUIDE}) describes them: blue "
              "for Class B and D, magenta for Class C and E; D and E are lighter here so the "
              "four read apart. Class B is drawn on top.")
        sort = ["match", ["get", "class"], "B", 4, "C", 3, "D", 2, 1]
        types = present(rep, cid, "local_type")
        t = matched("local_type", E_TYPES, types, "#999999", cid, "local types")
        d2 = ("The FAA's `local_type`, which splits Class E into E2 to E7; see the column "
              "description for what the subscription says about each.")
        return [
            ("class", "Airspace by class (FAA chart colours)", d1,
             base_style(cid, "Class airspace by class", d1, fill_layers(cid, c, sort))),
            ("local-type", "Airspace by FAA local type (Class E subtypes)", d2,
             base_style(cid, "Class airspace by local type", d2, fill_layers(cid, t, sort))),
        ]
    if cid == "special-use-airspace":
        types = present(rep, cid, "sua_type")
        c = matched("sua_type", SUA_COLOURS, types, "#999999", cid, "SUA types")
        sort = ["match", ["get", "sua_type"], *[x for k, v in SUA_ORDER.items() for x in (k, v)], 0]
        not_subtr = ["!=", ["get", "operation"], "SUBTR"]
        d1 = ("Special use airspace type (`sua_type`): prohibited, restricted, warning and "
              "alert areas, military operations areas and national security areas, "
              "prohibited and restricted drawn on top. Volumes with `operation` `SUBTR` are "
              "cut out of their airspace, so they are not drawn.")
        floor = ["case", ["==", ["get", "lower_limit"], "GND"], 0,
                 ["coalesce", ["get", "lower_ft"], -1]]
        step = ["step", floor, FLOOR_STEPS[0][1]]
        for lo, col, _lbl in FLOOR_STEPS[1:]:
            step += [lo, col]
        d2 = ("The floor of each volume: from the surface (`GND`, or 0), 1 to 4,999 ft, 5,000 "
              "to 17,999 ft, and 18,000 ft or flight level 180 and above, by the number in "
              "`lower_ft` whatever its datum (`lower_limit_reference`); grey where the floor "
              "is not a number. `SUBTR` volumes are not drawn.")
        return [
            ("sua-type", "Special use airspace by type", d1,
             base_style(cid, "Special use airspace by type", d1,
                        fill_layers(cid, c, sort, not_subtr, opacity=0.25))),
            ("floor", "Special use airspace by floor altitude", d2,
             base_style(cid, "Special use airspace by floor", d2,
                        fill_layers(cid, step, ["*", -1, floor], not_subtr, opacity=0.25))),
        ]
    radius = ["interpolate", ["linear"], ["zoom"], 3, 2.2, 8, 4, 12, 6]
    if cid == "navaids":
        c = matched("nav_type", NAV_COLOURS, present(rep, cid, "nav_type"), "#999999", cid,
                    "navaid types")
        d1 = "Navaid type (`nav_type`): VOR family in blues, TACAN and DME in purples, NDBs in browns."
        s = matched("nav_status", STATUS_COLOURS, present(rep, cid, "nav_status"), "#999999",
                    cid, "statuses")
        d2 = "Navaid status (`nav_status`): operational IFR, restricted, VFR only, shut down."
        return [
            ("facility-type", "Navaids by facility type", d1,
             base_style(cid, "Navaids by facility type", d1, circle_layers(cid, c, radius))),
            ("status", "Navaids by status", d2,
             base_style(cid, "Navaids by status", d2, circle_layers(cid, s, radius))),
        ]
    small = ["interpolate", ["linear"], ["zoom"], 3, 0.9, 8, 2.5, 12, 4.5]
    c = matched("fix_use_code", FIX_COLOURS, present(rep, cid, "fix_use_code"), "#999999", cid,
                "fix types")
    d1 = ("Fix type (`fix_use_code`): waypoints, reporting points, computer navigation fixes, "
          "military points, NRS waypoints, VFR waypoints and radar fixes.")
    comp = matched("compulsory", COMPULSORY_COLOURS, present(rep, cid, "compulsory"), "#bdbdbd",
                   cid, "compulsory values")
    big = ["case", ["has", "compulsory"], ["*", 1.8, small], small]
    d2 = ("Compulsory reporting points (`compulsory`): low, high, or both, drawn larger; "
          "every other fix small and grey.")
    return [
        ("fix-type", "Fixes by type", d1,
         base_style(cid, "Fixes by type", d1, circle_layers(cid, c, small))),
        ("compulsory", "Compulsory reporting points", d2,
         base_style(cid, "Compulsory reporting points", d2,
                    [{**circle_layers(cid, comp, big)[0],
                      "layout": {"circle-sort-key": ["case", ["has", "compulsory"], 1, 0]}}])),
    ]


# --- collections -------------------------------------------------------------------
def table_columns(cid: str, r: dict) -> list[dict]:
    out = []
    for name, t in r["columns"]:
        if name not in columns.COLS[cid]:
            raise SystemExit(f"{cid}: column {name} has no description in tools/columns.py")
        out.append({"name": name, "type": col_type(t), "description": columns.COLS[cid][name]})
    return out


def kept(old_assets: dict, key: str) -> dict:
    a = old_assets.get(key, {})
    if "file:checksum" not in a:
        raise SystemExit(f"no previous checksum for {key}; pass --data-dir")
    return {k: a[k] for k in ("file:size", "file:checksum")}


def archive_text(label: str, key: str) -> dict:
    """Title and description of an archived file. The label says how the file
    was made (tools/sync.py): a cycle date alone is that cycle's first build;
    r<time> means built from the file the FAA put in its place within the
    cycle (Last-Modified <time>); b<time> means rebuilt at <time> from the
    source already served. Why the file was later replaced is not in the
    label, so the description lists the possible reasons."""
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?:r(\d{8}T\d{4}Z))?(?:b(\d{8}T\d{4}Z))?", label)
    if not m:
        raise SystemExit(f"archive label {label!r} is not <cycle>[r<time>][b<time>]")
    cycle, replaced, rebuilt = m.groups()
    parts = [f"NASR cycle {cycle}"]
    if replaced:
        parts.append(f"built from the replacement file the FAA issued within the cycle "
                     f"(Last-Modified {replaced})")
    if rebuilt:
        parts.append(f"rebuilt {rebuilt} from the same source")
    if not replaced and not rebuilt:
        parts.append("first build")
    kind = " (GeoParquet)" if key == "data" else " (PMTiles)"
    return {"title": f"Archived version: {', '.join(parts)}{kind}",
            "description": f"The file served until a sync replaced it (label `{label}`), "
                           "by a later cycle, a replacement file from the FAA, or a rebuild. "
                           "Never "
                           "overwritten."}


def versions(old_assets: dict, archives: dict) -> dict:
    """Archived files: kept from the previous JSON (their title and
    description regenerated from the label, everything else as recorded),
    plus the ones tools/sync.py archived in this run (archives[key] =
    (label, path)). Never removed."""
    out = {}
    for k, a in old_assets.items():
        if k.startswith("version-"):
            key = "pmtiles" if k.endswith("-pmtiles") else "data"
            label = a["href"].split("/")[2]
            out[k] = {**a, **archive_text(label, key)}
    media = {"data": "application/vnd.apache.parquet", "pmtiles": "application/vnd.pmtiles"}
    for key in ("data", "pmtiles"):
        if key not in archives:
            continue
        label, path = archives[key]
        info = file_info(path)
        name = f"version-{label}" if key == "data" else f"version-{label}-pmtiles"
        prev = out.get(name)
        if prev and prev.get("file:checksum") != info["file:checksum"]:
            raise SystemExit(f"{key}: {name} already records a different file")
        out[name] = {
            "href": f"./versions/{label}/{path.name}", "type": media[key],
            **archive_text(label, key),
            # rashid PTL-AST-009 wants the visual role on every PMTiles asset.
            "roles": ["archive"] if key == "data" else ["archive", "visual"], **info}
    return dict(sorted(out.items()))


def old_sources(old_assets: dict, current_href: str) -> dict:
    """Source copies of earlier cycles stay listed, with the archive role."""
    out = {k: a for k, a in old_assets.items() if k.startswith("source-")}
    prev = old_assets.get("source")
    if prev and prev["href"] != current_href:
        label = prev["href"].split("/")[2]
        out[f"source-{label}"] = {**prev, "roles": ["archive"],
                                  "title": prev["title"].replace(" (this cycle)", "")}
    return dict(sorted(out.items()))


def thumb_asset(cdir: Path, title: str) -> dict:
    if not (cdir / "thumbnail.png").exists():
        return {}
    return {"thumbnail": {"href": "./thumbnail.png", "type": "image/png",
                          "title": f"{title}: default style over a light basemap",
                          "description": "Rendered by tools/thumbnail.py from the PMTiles over "
                                         "the contiguous United States, drawn over the "
                                         f"{BASEMAP_CREDIT} (Esri's terms).",
                          "roles": ["thumbnail"], **file_info(cdir / "thumbnail.png")}}


def collection(cid: str, rep: dict, up: dict, data_dir: Path | None, archives: dict) -> dict:
    t = TEXT[cid]
    r = rep[cid]
    cdir = CAT / cid
    old = json.loads((cdir / "collection.json").read_text()) if (cdir / "collection.json").exists() else {}
    old_assets = old.get("assets", {})
    title = t["title"]
    src = r["source"]
    src_href = f"./sources/{src['label']}/{src['name']}"

    def info(key: str, name: str) -> dict:
        # A file not in --data-dir (a collection a sync kept as served) keeps
        # the size and checksum already recorded.
        if data_dir is not None and (data_dir / cid / name).exists():
            return file_info(data_dir / cid / name)
        return kept(old_assets, key)

    style_assets = {}
    for sid, stitle, sdesc, style in styles(cid, rep):
        path = cdir / "styles" / f"{sid}.json"
        dump(path, style)
        roles = ["style", "default"] if sid == t["default"] else ["style"]
        style_assets[f"style-{sid}"] = {
            "href": f"./styles/{sid}.json", "type": "application/vnd.mapbox.style+json",
            "title": stitle, "description": sdesc, "roles": roles, **file_info(path)}
    pm_title = f"{title}, PMTiles (layer: {cid})"
    zoom = "zoom 0 to 12"
    pm_desc = (f"Vector tiles, {zoom}, for the styles. Carries "
               + ", ".join(f"`{c}`" for c in r["tile_columns"]) + ".")
    pm_desc += " No feature is dropped at any zoom."
    if cid == "class-airspace":
        pm_desc += " NAD83 coordinates are tiled as if they were WGS84."
    start, end = cycle_interval(up["cycle"])
    assets = {
        "data": {"href": f"./{cid}.parquet", "type": "application/vnd.apache.parquet",
                 "title": f"{title}, GeoParquet",
                 "description": "Every record of the source for this cycle, rows in Hilbert "
                                "order, with a bbox covering column. See the agent guide.",
                 "roles": ["data"], **info("data", f"{cid}.parquet"),
                 "table:primary_geometry": "geometry", "table:row_count": r["rows"]},
        "pmtiles": {"href": f"./{cid}.pmtiles", "type": "application/vnd.pmtiles",
                    "title": pm_title, "description": pm_desc,
                    "roles": ["visual"], **info("pmtiles", f"{cid}.pmtiles"),
                    "pmtiles:layers": [cid]},
        **style_assets,
        **thumb_asset(cdir, title),
        "source": {"href": src_href, "type": "application/zip",
                   "title": f"FAA {nasr.SOURCES[cid]['title']}, cycle {up['cycle']} (this cycle)",
                   "description": f"A byte-for-byte copy of [{src['name']}]({src['url']}) from "
                                  f"nfdc.faa.gov (Last-Modified {src['last_modified']}), the "
                                  "file this collection was converted from. Copied because "
                                  "nfdc.faa.gov sends no CORS headers, so a browser cannot "
                                  "read the original.",
                   "roles": ["source"], "file:size": src["size"],
                   "file:checksum": "1220" + src["sha256"]},
        **old_sources(old_assets, src_href),
        **versions(old_assets, archives),
    }
    links = [
        {"rel": "root", "href": "../catalog.json", "type": "application/json", "title": ROOT_TITLE},
        {"rel": "parent", "href": "../catalog.json", "type": "application/json", "title": ROOT_TITLE},
        {"rel": "self", "href": f"{PUBLIC}/{cid}/collection.json", "type": "application/json",
         "title": title},
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
         "title": "Collection README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
         "title": "Collection agent guide"},
        {"rel": "via", "href": nasr.cycle_page(up["cycle"]), "type": "text/html",
         "title": f"FAA 28-day NASR subscription, cycle effective {up['cycle']} (original source)"},
        {"rel": "license", "href": nasr.LICENSE_URL, "type": "text/html", "title": nasr.LICENSE_TITLE},
        {"rel": "pmtiles", "href": f"./{cid}.pmtiles", "type": "application/vnd.pmtiles",
         "title": pm_title, "pmtiles:layers": [cid]},
    ]
    if cid == "class-airspace":
        links.append({"rel": "related", "href": nasr.ADDS_CLASS, "type": "text/html",
                      "title": "FAA ADDS: Class Airspace (the FAA's own web layer of this data)"})
    links += nav_links(f"{PUBLIC}/{cid}/collection.json", title)
    coll = {
        "type": "Collection",
        "stac_version": "1.1.0",
        "stac_extensions": [SCHEMA, FILE_EXT, TABLE_EXT, WEBMAP_EXT],
        "id": cid,
        "title": title,
        "description": fmt(t["description"], up),
        "license": nasr.LICENSE_ID,
        "keywords": COMMON_KEYWORDS + t["keywords"],
        "providers": PROVIDERS,
        "attribution": nasr.ATTRIBUTION,
        "extent": {"spatial": {"bbox": [r["bbox"]]}, "temporal": {"interval": [[start, end]]}},
        "updated": up["synced"],
        "nasr:cycle": up["cycle"],
        "nasr:source_last_modified": src["last_modified"],
        "assets": assets,
        "links": links,
        "table:columns": table_columns(cid, r),
        "table:row_count": r["rows"],
    }
    dump(cdir / "collection.json", coll)
    return coll


# --- READMEs -------------------------------------------------------------------
def columns_table(coll: dict) -> str:
    rows = ["| Column | Type | Description |", "|---|---|---|"]
    for c in coll["table:columns"]:
        rows.append(f"| `{c['name']}` | {c['type']} | {c['description'].replace('|', '/')} |")
    return "\n".join(rows)


def dist_table(rep: dict, cid: str, key: str, label: str) -> str:
    rows = [f"| {label} | Rows |", "|---|---|"]
    for v, n in rep[cid]["distributions"][key]:
        rows.append(f"| {'`' + str(v) + '`' if v is not None else '(null)'} | {n:,} |")
    return "\n".join(rows)


QUICK = {
    "class-airspace": ("The Class B airspace polygons, one row per shelf, with floor and ceiling:",
                       """SELECT ident, name, lower_val, lower_code, upper_val, upper_code
FROM read_parquet('{data}')
WHERE class = 'B'
ORDER BY ident, TRY_CAST(lower_val AS INTEGER)
LIMIT 10;"""),
    "special-use-airspace": ("Restricted and prohibited areas that start at the surface, without "
                             "the volumes cut out of them:",
                             """SELECT designator, name, sua_type, upper_limit, upper_limit_uom,
       upper_limit_reference, working_hours
FROM read_parquet('{data}')
WHERE sua_type IN ('RA', 'PA') AND operation <> 'SUBTR' AND lower_limit = 'GND'
ORDER BY designator
LIMIT 10;"""),
    "navaids": ("VORTACs that are operational for IFR, with frequency and service volume:",
                """SELECT nav_id, name, state_code, freq, chan, alt_code
FROM read_parquet('{data}')
WHERE nav_type = 'VORTAC' AND nav_status = 'OPERATIONAL IFR'
ORDER BY nav_id
LIMIT 10;"""),
    "fixes": ("Compulsory reporting points, with the navaid radials that define them:",
              """SELECT fix_id, state_code, compulsory, navaid_radials
FROM read_parquet('{data}')
WHERE compulsory IS NOT NULL
ORDER BY fix_id
LIMIT 10;"""),
}

DISTS = {"class-airspace": [("local_type", "`local_type`")],
         "special-use-airspace": [("sua_type", "`sua_type`"), ("operation", "`operation`")],
         "navaids": [("nav_type", "`nav_type`"), ("nav_status", "`nav_status`")],
         "fixes": [("fix_use_code", "`fix_use_code`")]}


def collection_readme(cid: str, coll: dict, rep: dict, up: dict) -> str:
    r = rep[cid]
    url = f"{PUBLIC}/{cid}/collection.json"
    data = f"{PUBLIC}/{cid}/{cid}.parquet"
    style_rows = "\n".join(f"| {a['title']}{' (default)' if 'default' in a['roles'] else ''} | "
                           f"{a['description']} |"
                           for k, a in coll["assets"].items() if k.startswith("style-"))
    lead, sql = QUICK[cid]
    dists = "\n\n".join(f"Rows by {label}, measured at build time:\n\n{dist_table(rep, cid, k, label)}"
                        for k, label in DISTS[cid])
    repaired = ""
    if "geometry_repaired" in r:
        n = r["geometry_repaired"]
        repaired = (f"\n\n{n:,} {'row has' if n == 1 else 'rows have'} a repaired geometry "
                    "(`geometry_repaired`); the agent guide says how.")
    src = r["source"]
    versions_list = sorted(k.removeprefix("version-") for k in coll["assets"]
                           if k.startswith("version-") and not k.endswith("-pmtiles"))
    cycle = coll["nasr:cycle"]
    vtext = (", ".join(f"`{v}`" + (" (an earlier build of this cycle)"
                                    if v[:10] == cycle else "") for v in versions_list)
             if versions_list else "none yet")
    return f"""# {coll['title']}

{nav_line(url)}

{coll['description']}

## This version

NASR cycle **{up['cycle']}** (effective 0901 UTC that day, for 28 days), **{r['rows']:,} rows**
(`table:row_count`).{repaired}

{dists}

Files a sync replaced (from earlier cycles, or earlier builds of a cycle) stay in the bucket as
`version-<label>` assets in `collection.json`: {vtext}.

## Quickstart

{lead}

```sql
{sql.format(data=data)}
```

More recipes, and the traps in the FAA's coding, are in the [agent guide](AGENTS.md).

## Files

| Asset | File |
|---|---|
| GeoParquet | [`{cid}.parquet`]({data}) |
| PMTiles | [`{cid}.pmtiles`]({PUBLIC}/{cid}/{cid}.pmtiles) |
| Source zip (copy) | [`{src['name']}`]({PUBLIC}/{cid}/sources/{src['label']}/{src['name']}) |

## Styles

| Style | What it shows |
|---|---|
{style_rows}

## Schema

{columns_table(coll)}

## Provenance

- Source: [{src['name']}]({src['url']}) from the FAA's [28-day NASR subscription]({nasr.cycle_page(up['cycle'])}),
  cycle {up['cycle']}; Last-Modified {src['last_modified']}, {src['size']:,} bytes, sha256 `{src['sha256']}`.
- Conversion: [`tools/build_data.py`]({REPO}/blob/main/tools/build_data.py); column meanings and
  their sources in [`tools/columns.py`]({REPO}/blob/main/tools/columns.py). PMTiles by tippecanoe.
- Metadata regenerated: {up['checked']}. A daily job checks the FAA's subscription page and
  rebuilds when a new cycle takes effect ([`tools/sync.py`]({REPO}/blob/main/tools/sync.py)).

## License

A work of the US government: {nasr.LICENSE_TITLE} ([usa.gov]({nasr.LICENSE_URL})). The FAA's
subscription page states no licence of its own. Credit: {nasr.ATTRIBUTION}. See the
[root README](../README.md#license).
"""


def root(colls: list[dict], rep: dict, up: dict) -> None:
    url = f"{PUBLIC}/catalog.json"
    desc = (f"Mirror of the US Federal Aviation Administration's 28-day [NASR subscription]"
            f"({nasr.INDEX}): Class B, C, D and E airspace, special use airspace, navaids and "
            f"fixes, as GeoParquet with PMTiles, one cycle at a time (now the cycle effective "
            f"{up['cycle']}). Earlier cycles are kept as archived versions. A work of the US "
            f"government, in the public domain in the United States. {NOT_FOR_NAVIGATION} "
            "Start with the [agent guide](AGENTS.md).")
    cat = {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": [SCHEMA],
        "id": SLUG,
        "title": ROOT_TITLE,
        "description": desc,
        "updated": up["synced"],
        "nasr:cycle": up["cycle"],
        "links": [
            {"rel": "root", "href": "./catalog.json", "type": "application/json", "title": ROOT_TITLE},
            {"rel": "self", "href": url, "type": "application/json", "title": ROOT_TITLE},
            {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
             "title": "Catalog README"},
            {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
             "title": "Catalog agent guide"},
            {"rel": "icon", "href": "./_assets/icon.png", "type": "image/png",
             "title": "Airspace rings around a runway (catalog icon, not an FAA logo)"},
            {"rel": "via", "href": nasr.INDEX, "type": "text/html",
             "title": "FAA 28-day NASR subscription (original source)"},
            {"rel": "license", "href": nasr.LICENSE_URL, "type": "text/html",
             "title": nasr.LICENSE_TITLE},
            *[{"rel": "child", "href": f"./{c['id']}/collection.json", "type": "application/json",
               "title": c["title"]} for c in colls],
            *nav_links(url, ROOT_TITLE),
        ],
    }
    dump(CAT / "catalog.json", cat)
    rows = "\n".join(
        f"| [{c['title']}]({browser(f'{PUBLIC}/{c['id']}/collection.json')}) | "
        f"{c['table:row_count']:,} | [README]({c['id']}/README.md) · [agent guide]({c['id']}/AGENTS.md) |"
        for c in colls)
    readme = f"""# {ROOT_TITLE}

{nav_line(url)}

{desc}

## Collections

| Collection | Rows | Docs |
|---|---|---|
{rows}

## The source

The FAA's Aeronautical Information Services publish the National Airspace System Resources
(NASR) subscription every 28 days, on the AIRAC cycle. Each cycle has a [page]({nasr.cycle_page(up['cycle'])})
with the files; the FAA lists the next cycle there about four weeks before it takes effect. This
mirror converts four of them: the Class B, C, D and E airspace shapefile, the special activity
airspace files in AIXM 5.0, and the navaid and fix CSV groups. It holds the cycle in effect
(**{up['cycle']}**), and a daily job switches to the next cycle on its effective date. Airports
are not here: the [us-federal-data](https://source.coop/portolan-mirrors/us-federal-data) catalog
mirrors FAA airports.

The source zips are copied beside the data, under `<collection>/sources/<cycle>/`, because
nfdc.faa.gov does not send the CORS headers a browser needs.

## License

{nasr.LICENSE_TITLE}; see [usa.gov]({nasr.LICENSE_URL}). The FAA's subscription page states no
licence of its own. Credit: {nasr.ATTRIBUTION}. The thumbnails draw the data over the
{BASEMAP_CREDIT}; that basemap is Esri's, under Esri's terms.

## Contact

The mirror is maintained in [{REPO.removeprefix('https://github.com/')}]({REPO}). Report a
problem in its [issue tracker]({REPO}/issues), or write to {CONTACT}. Questions about the data
itself go to the FAA's Aeronautical Information Services.
"""
    write_text(CAT / "README.md", readme)


def parse_archives(values: list[str]) -> dict:
    out: dict = {}
    for v in values:
        cid, label, key, path = v.split(":", 3)
        if cid not in nasr.COLLECTION_IDS or key not in ("data", "pmtiles"):
            raise SystemExit(f"bad --archive {v}")
        out.setdefault(cid, {})[key] = (label, Path(path))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data-dir", type=Path)
    ap.add_argument("--archive", action="append", default=[])
    args = ap.parse_args()
    rep = json.loads((ROOT / "tools" / "build_report.json").read_text())
    up = json.loads((ROOT / "tools" / "upstream.json").read_text())
    if rep["cycle"] != up["cycle"]:
        raise SystemExit(f"tools/build_report.json was built from cycle {rep['cycle']}, "
                         f"tools/upstream.json records {up['cycle']}; rebuild first")
    for cid in nasr.COLLECTION_IDS:
        if rep[cid]["source"]["url"] != up["sources"][cid]["url"]:
            raise SystemExit(f"{cid}: the build report's source is not the one "
                             "tools/upstream.json records")
    archives = parse_archives(args.archive)
    colls = [collection(cid, rep, up, args.data_dir, archives.get(cid, {}))
             for cid in nasr.COLLECTION_IDS]
    for c in colls:
        write_text(CAT / c["id"] / "README.md", collection_readme(c["id"], c, rep, up))
    root(colls, rep, up)
    print("catalog written")


if __name__ == "__main__":
    main()
