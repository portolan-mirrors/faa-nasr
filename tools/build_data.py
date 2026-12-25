#!/usr/bin/env python3
"""Build the four collections from one NASR cycle.

    python3 tools/build_data.py --work ../work [--fresh]

tools/upstream.json names the cycle and, per collection, the FAA file (URL,
size, Last-Modified) and the label of its copy (`sources/<label>/`). Downloads
go to <work>/src/<label>/ and are reused unless --fresh; a file whose size is
not the one recorded is downloaded again, and a second mismatch stops the build.

Per collection, into a private staging directory:

class-airspace
    Class_Airspace.shp read with DuckDB spatial (GDAL) from inside the zip.
    Column names lower-cased; text trimmed, empty text stored as null;
    SHAPE_Leng and SHAPE_Area dropped (lengths and areas in square degrees of
    the source's planar calculation). The polygons carry a Z of 0 everywhere,
    dropped. Invalid polygons repaired with ST_MakeValid and flagged.
    Kept in the source CRS, NAD83 (EPSG:4269), as the .prj states.
special-use-airspace
    tools/saa.py, one row per airspace volume. OGC:CRS84, as the files state.
    Unclosed rings closed, then invalid shapes repaired and flagged.
navaids, fixes
    NAV_BASE.csv / FIX_BASE.csv read as text and typed by the group's
    *_CSV_DATA_STRUCTURE.csv (NUMBER(p,0) to BIGINT, NUMBER(p,s) to DOUBLE,
    VARCHAR stays text), names lower-cased, text trimmed. EFF_DATE becomes a
    DATE. The point is LONG_DECIMAL, LAT_DECIMAL (WGS84 by the CSV README);
    the position columns it repeats are dropped. The child tables nest into
    list columns: NAV_RMK (remarks) and NAV_CKPT (checkpoints) per navaid,
    FIX_NAV (navaid radials) and FIX_CHRT (charting types) per fix, joined on
    the unique record keys the layout documents give.

Each is written as GeoParquet 1.1 (WKB, bbox covering, Hilbert order, ZSTD),
checked with `gpio check all`, and tiled with tippecanoe. The source zip is
copied beside it, because nfdc.faa.gov sends no CORS headers.

Guards stop the build on a column the catalog does not describe
(tools/columns.py), a CSV header that differs from its structure file, a key
that is not unique, a child row with no parent, an empty geometry, or a row
count that differs from the source.

Outputs are promoted into <work>/publish/<collection>/ only after all four
built, with tools/build_report.json.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import fcntl
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import columns  # noqa: E402
import nasr  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "tools" / "build_report.json"
UPSTREAM = ROOT / "tools" / "upstream.json"
INCOMPLETE = ".promotion-incomplete"
LOCK = ".build.lock"

# Tile settings. Nothing is dropped for feature-count or tile-size limits, and
# small polygons are not merged into placeholder squares at low zooms
# (tippecanoe's default): a map of airspace with pieces missing would misinform. Zoom 12 resolves about 10 m
# (detail 12); clients overzoom beyond it.
TIPPECANOE = {
    "class-airspace": ["-Z0", "-z12", "--no-feature-limit", "--no-tile-size-limit",
                       "--no-tiny-polygon-reduction", "--detect-shared-borders",
                       "--simplification=4"],
    "special-use-airspace": ["-Z0", "-z12", "--no-feature-limit", "--no-tile-size-limit",
                             "--no-tiny-polygon-reduction", "--simplification=4"],
    "navaids": ["-Z0", "-z12", "-r1", "--no-feature-limit", "--no-tile-size-limit"],
    "fixes": ["-Z0", "-z12", "-r1", "--no-feature-limit", "--no-tile-size-limit"],
}
# The map opens over the contiguous United States.
CENTER = (-98.0, 39.0, 3)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lit(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise SystemExit(f"guard failed: {msg}")


def fetch(work: Path, info: dict, fresh: bool = False) -> Path:
    name = info["url"].rsplit("/", 1)[1]
    dest = work / "src" / info["label"] / name
    if dest.exists() and not fresh and dest.stat().st_size == info["size"]:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in (1, 2):
        print(f"download {info['url']}", flush=True)
        tmp = dest.with_name(dest.name + ".part")
        req = urllib.request.Request(info["url"], headers={"User-Agent": nasr.USER_AGENT})
        with urllib.request.urlopen(req, timeout=600) as r, tmp.open("wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        if tmp.stat().st_size == info["size"]:
            tmp.replace(dest)
            return dest
        print(f"  {tmp.stat().st_size} bytes, expected {info['size']}", flush=True)
        tmp.unlink()
    raise SystemExit(f"{info['url']}: size differs from tools/upstream.json twice; probe again")


class Result:
    def __init__(self, rows: list, description):
        self.rows, self.description = rows, description

    def fetchall(self) -> list:
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class Con:
    """A DuckDB connection whose execute() reads the whole result at once.
    DuckDB 2.0 refuses new work on a connection while a result is unread, and
    every result here is small."""

    def __init__(self, con):
        self._con = con

    def execute(self, sql: str) -> Result:
        res = self._con.execute(sql)
        desc = res.description
        rows = res.fetchall() if desc else []
        return Result(rows, desc)

    def register(self, name, obj):
        self._con.register(name, obj)

    def unregister(self, name):
        self._con.unregister(name)


def connect(memory: str = "8GB") -> Con:
    import duckdb
    con = Con(duckdb.connect())
    con.execute(f"SET memory_limit={lit(memory)}")
    con.execute("INSTALL spatial; LOAD spatial")
    con.execute("SET geometry_always_xy = true")
    return con


def table_hash(con, path: Path) -> str:
    """Order-independent hash of the rows, geometry normalized
    (automated-catalog-updates skill). The cycle date is left out, so a cycle
    that changes nothing else hashes the same."""
    inner = (f"SELECT * EXCLUDE (bbox, eff_date) REPLACE (ST_AsWKB(ST_Normalize(geometry)) "
             f"AS geometry) FROM read_parquet({lit(path)})")
    return con.execute(f"SELECT sum(hash(t)::HUGEINT)::VARCHAR || ':' || count(*) "
                       f"FROM ({inner}) t").fetchone()[0]


def projjson(epsg: int) -> dict:
    """The CRS as PROJJSON, from tools/epsg<code>.projjson.json (written once by
    `projinfo EPSG:<code> -o PROJJSON -q`; reading it avoids GDAL's osr module,
    which imports gdal_array and its NumPy ABI)."""
    return json.loads((ROOT / "tools" / f"epsg{epsg}.projjson.json").read_text())


def write_geoparquet(con, table: str, dest: Path, order: str, crs: dict | None,
                     row_group: int) -> list[float]:
    ext = con.execute(f"""SELECT min(ST_XMin(geometry)), min(ST_YMin(geometry)),
                                 max(ST_XMax(geometry)), max(ST_YMax(geometry)) FROM {table}
                          WHERE geometry IS NOT NULL""").fetchone()
    types = sorted({t for (t,) in con.execute(
        f"SELECT DISTINCT ST_GeometryType(geometry)::VARCHAR FROM {table}").fetchall()})
    names = {"POINT": "Point", "POLYGON": "Polygon", "MULTIPOLYGON": "MultiPolygon"}
    col = {"encoding": "WKB", "geometry_types": [names[t] for t in types],
           "bbox": [float(v) for v in ext],
           "covering": {"bbox": {k: ["bbox", k] for k in ("xmin", "ymin", "xmax", "ymax")}}}
    if crs is not None:
        col["crs"] = crs
    geo = {"version": "1.1.0", "primary_column": "geometry", "columns": {"geometry": col}}
    con.execute(f"""
        COPY (
          SELECT * EXCLUDE (geometry), ST_AsWKB(geometry) AS geometry,
                 struct_pack(xmin := ST_XMin(geometry), ymin := ST_YMin(geometry),
                             xmax := ST_XMax(geometry), ymax := ST_YMax(geometry)) AS bbox
          FROM {table}
          ORDER BY ST_Hilbert(geometry, ST_Extent(ST_MakeEnvelope(-180, -90, 180, 90))), {order}
        ) TO {lit(dest)} (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE {row_group},
                          GEOPARQUET_VERSION 'NONE', KV_METADATA {{geo: {lit(json.dumps(geo))}}})""")
    if row_group < DUCKDB_MIN_ROW_GROUP:
        regroup(dest, row_group)
    return [round(float(v), 6) for v in ext]


# DuckDB writes row groups in whole multiples of 2,048 rows, whatever
# ROW_GROUP_SIZE asks for: the 152 MB class airspace file came out as three
# 50 MB row groups, too coarse for a remote spatial filter (rashid
# PTL-DAT-006 wants at least eight).
DUCKDB_MIN_ROW_GROUP = 2048


def regroup(path: Path, rows: int) -> None:
    """Rewrite `path` with `rows` rows per row group, in the same order, with
    the schema metadata (the `geo` key) and column statistics kept."""
    import pyarrow.parquet as papq
    table = papq.read_table(path)
    tmp = path.with_suffix(".regroup.parquet")
    papq.write_table(table, tmp, row_group_size=rows, compression="zstd",
                     write_statistics=True)
    check(papq.ParquetFile(tmp).schema_arrow.metadata.get(b"geo")
          == table.schema.metadata.get(b"geo"), f"{path.name}: geo metadata lost in regroup")
    tmp.replace(path)


def set_center(path: Path) -> None:
    """Write the PMTiles v3 header's centre (bytes 118-126): tippecanoe puts
    it at the data's centre at its max zoom, which opens a US-wide map at a
    street corner."""
    import struct
    with path.open("r+b") as f:
        head = f.read(127)
        check(head[:7] == b"PMTiles" and head[7] == 3, f"{path.name}: not PMTiles v3")
        lon, lat, zoom = CENTER
        f.seek(118)
        f.write(struct.pack("<Bii", zoom, round(lon * 1e7), round(lat * 1e7)))


def tile(con, cid: str, src: Path, dest: Path, srs: str) -> None:
    fgb = dest.with_name(f"{cid}.fgb")
    lists = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet({lit(src)})").fetchall()
             if r[1].endswith("[]")}
    cols = [f"array_to_string({c}, '/') AS {c}" if c in lists else c
            for c in columns.TILE_COLUMNS[cid]]
    con.execute(f"""
        COPY (SELECT {', '.join(cols)}, geometry FROM read_parquet({lit(src)})
              WHERE geometry IS NOT NULL)
        TO {lit(fgb)} (FORMAT gdal, DRIVER 'FlatGeobuf', SRS {lit(srs)})""")
    try:
        subprocess.run(["tippecanoe", "-o", str(dest), "--force", "-q", "-l", cid,
                        *TIPPECANOE[cid], str(fgb)], check=True)
    finally:
        fgb.unlink(missing_ok=True)
    set_center(dest)


# The one gpio finding accepted, and only for class-airspace: the FAA's .prj
# declares NAD83 (EPSG:4269), whose area of use stops at 14.92 N, and the file
# also holds airspace in American Samoa (14.6 S). The CRS is the source's, so
# the coordinates are kept as published; the agent guide records it.
GPIO_ACCEPTED = {"class-airspace": "coordinates outside valid range for CRS"}


def gpio_check(pq: Path, cid: str) -> list[str]:
    r = subprocess.run(["gpio", "check", "all", str(pq)], capture_output=True, text=True)
    if r.returncode == 0:
        return []
    spec = subprocess.run(["gpio", "check", "spec", "-v", "--sample-size", "0", str(pq)],
                          capture_output=True, text=True)
    failed = [ln.strip()[2:].split(" (")[0] for ln in spec.stdout.splitlines()
              if ln.strip().startswith("\u2717")]
    other_ok = "1 failed" in r.stdout and spec.stdout.count("\u2717") == 1
    if other_ok and failed == [GPIO_ACCEPTED.get(cid)]:
        print(f"   {cid}: gpio finding accepted: {failed[0]}", flush=True)
        return failed
    print(r.stdout, r.stderr, spec.stdout, sep="\n", file=sys.stderr)
    kept = pq.parent.parent.parent / f"failed-{pq.name}"
    shutil.copyfile(pq, kept)
    raise SystemExit(f"guard failed: {cid}: gpio check all failed (file kept at {kept})")


def described(con, table: str, cid: str) -> list[list[str]]:
    cols = [[r[0], r[1]] for r in con.execute(f"DESCRIBE {table}").fetchall()]
    missing = [c for c, _t in cols if c not in columns.COLS[cid] and c not in ("bbox",)]
    check(not missing, f"{cid}: columns {missing} have no description in tools/columns.py; "
                       "research them first")
    return cols


def text_clean(cols: list[str], types: dict[str, str] | None = None) -> str:
    """A SELECT list: lower-case names, trimmed text, empty text as null."""
    out = []
    for c in cols:
        t = (types or {}).get(c, "VARCHAR")
        expr = f"NULLIF(trim(CAST(\"{c}\" AS VARCHAR)), '')"
        if t != "VARCHAR":
            expr = f"CAST({expr} AS {t})"
        out.append(f"{expr} AS {c.strip().lower()}")
    return ", ".join(out)


def counts(con, table: str, col: str) -> list:
    return [list(r) for r in con.execute(
        f"SELECT {col}, count(*) FROM {table} GROUP BY 1 ORDER BY 2 DESC, 1 NULLS LAST").fetchall()]


# --- class airspace ------------------------------------------------------------
def build_class(con, src: Path, d: Path) -> dict:
    with zipfile.ZipFile(src) as z:
        shp = [n for n in z.namelist() if n.lower().endswith(".shp")]
        check(len(shp) == 1, f"class-airspace: {len(shp)} shapefiles in the zip")
        prj = z.read(shp[0][:-4] + ".prj").decode()
    check('"NAD83"' in prj or "North_American_1983" in prj, "class-airspace: the .prj is not NAD83")
    path = f"/vsizip/{src}/{shp[0]}"
    raw = con.execute(f"SELECT * FROM ST_Read({lit(path)}) LIMIT 0").description
    src_cols = [c[0] for c in raw if c[0] != "geom"]
    keep = [c for c in src_cols if c not in ("SHAPE_Leng", "SHAPE_Area", "OGC_FID")]
    n_src = con.execute(f"SELECT count(*) FROM ST_Read({lit(path)})").fetchone()[0]
    con.execute(f"""CREATE OR REPLACE TABLE cls AS
        SELECT row_number() OVER () - 1 AS source_index, {text_clean(keep)}, ST_Force2D(geom) AS g0
        FROM ST_Read({lit(path)})""")
    con.execute("""CREATE OR REPLACE TABLE cls AS
        SELECT * EXCLUDE (g0), getvariable('cycle') AS eff_date,
               NOT ST_IsValid(g0) AS geometry_repaired,
               CASE WHEN ST_IsValid(g0) THEN g0
                    ELSE ST_CollectionExtract(ST_MakeValid(g0), 3) END AS geometry
        FROM cls""")
    # One or two polygons that follow the antimeridian reach 180.0000000000001
    # (floating-point noise in the source); snap only those rows to a 1e-9
    # degree grid so every coordinate is within the CRS range.
    con.execute("""UPDATE cls SET geometry = ST_ReducePrecision(geometry, 1e-9)
                   WHERE ST_XMin(geometry) < -180 OR ST_XMax(geometry) > 180
                      OR ST_YMin(geometry) < -90 OR ST_YMax(geometry) > 90""")
    return finish_polygons(con, "cls", "class-airspace", d, n_src, crs=projjson(4269),
                           srs="EPSG:4269", order="source_index",
                           dists={"class": "class", "local_type": "local_type",
                                  "upper_desc": "upper_desc", "lower_desc": "lower_desc",
                                  "upper_val_by_desc": "upper_desc || ':' || upper_val",
                                  "wkhr_code": "wkhr_code", "mil_code": "mil_code"})


# --- special use airspace ------------------------------------------------------
def build_sua(con, src: Path, d: Path) -> dict:
    import pyarrow as pa
    import saa
    rows, n_files, deduped = saa.read_all(src)
    list_cols = {"activity", "status_activation", "traffic_allowed", "working_hours"}
    ints = {"sequence_number", "component_index", "component_count", "operation_sequence"}
    floats = {"upper_ft", "lower_ft"}
    fields = []
    for k in rows[0]:
        if k == "wkb":
            fields.append((k, pa.binary()))
        elif k == "rings_closed":
            fields.append((k, pa.bool_()))
        elif k in list_cols:
            fields.append((k, pa.list_(pa.string())))
        elif k in ints:
            fields.append((k, pa.int32()))
        elif k in floats:
            fields.append((k, pa.float64()))
        else:
            fields.append((k, pa.string()))
    tbl = pa.Table.from_pylist(rows, schema=pa.schema(fields))
    con.register("sua_rows", tbl)
    # The shape's GML hash stands in for the vertices in the row hash (see
    # saa.surface_geometry); it is not published.
    con.execute("""CREATE OR REPLACE TABLE sua_shape AS
        SELECT airspace_id, component_index, _shape_source FROM sua_rows""")
    con.execute("""CREATE OR REPLACE TABLE sua AS
        SELECT * EXCLUDE (wkb, rings_closed, valid_from, usage, _shape_source),
               CAST(valid_from AS TIMESTAMPTZ) AS valid_from,
               CAST(usage AS JSON) AS usage,
               ST_GeomFromWKB(wkb) AS g0, rings_closed FROM sua_rows""")
    con.unregister("sua_rows")
    # tools/saa.py closed any open ring by repeating its first point; repair the rest.
    con.execute("""CREATE OR REPLACE TABLE sua AS
        SELECT * EXCLUDE (g0, rings_closed), getvariable('cycle') AS eff_date,
               (NOT rings_closed) OR NOT ST_IsValid(g0) AS geometry_repaired,
               CASE WHEN ST_IsValid(g0) THEN g0
                    ELSE ST_CollectionExtract(ST_MakeValid(g0), 3) END AS geometry
        FROM sua""")
    holes = con.execute("SELECT count(*) FROM sua WHERE ST_GeometryType(geometry)::VARCHAR = 'POLYGON' "
                        "AND ST_NumInteriorRings(geometry) > 0").fetchone()[0]
    rep = finish_polygons(con, "sua", "special-use-airspace", d, len(rows), crs=None,
                          srs="EPSG:4326", order="source_file, component_index",
                          dists={"sua_type": "sua_type", "operation": "operation",
                                 "working_hours": "array_to_string(working_hours, '/')",
                                 "upper_limit_uom": "upper_limit_uom",
                                 "lower_limit_reference": "lower_limit_reference",
                                 "status_activation": "array_to_string(status_activation, '/')"})
    tag = saa.converter_tag()
    rep["row_hash"] = con.execute(f"""
        SELECT sum(hash(t)::HUGEINT)::VARCHAR || ':' || count(*) FROM (
          SELECT s.* EXCLUDE (geometry, eff_date), h._shape_source, {lit(tag)} AS converter
          FROM sua s JOIN sua_shape h USING (airspace_id, component_index)) t""").fetchone()[0]
    rep["row_hash_geometry"] = f"sha256 of each volume's GML, not its vertices; {tag}"
    rep["source_files"] = n_files
    rep["airspaces_in_two_files"] = deduped
    rep["airspaces"] = con.execute("SELECT count(DISTINCT airspace_id) FROM sua").fetchone()[0]
    rep["projection_from_other_airspace"] = con.execute(
        "SELECT count(*) FROM sua WHERE horizontal_projection_from IS NOT NULL").fetchone()[0]
    rep["holes"] = holes
    return rep


def finish_polygons(con, table, cid, d, n_src, crs, srs, order, dists) -> dict:
    n, empty = con.execute(f"SELECT count(*), count(*) FILTER (WHERE geometry IS NULL OR "
                           f"ST_IsEmpty(geometry)) FROM {table}").fetchone()
    check(n == n_src, f"{cid}: {n} rows from {n_src} source records")
    check(empty == 0, f"{cid}: {empty} empty geometries")
    bad = con.execute(f"SELECT count(*) FROM {table} WHERE ST_GeometryType(geometry)::VARCHAR "
                      "NOT IN ('POLYGON', 'MULTIPOLYGON') OR NOT ST_IsValid(geometry)").fetchone()[0]
    check(bad == 0, f"{cid}: {bad} geometries are not valid polygons after repair")
    return write_out(con, table, cid, d, crs, srs, order, row_group=512, dists=dists)


def write_out(con, table, cid, d, crs, srs, order, row_group, dists) -> dict:
    cols = described(con, table, cid)
    d.mkdir(parents=True, exist_ok=True)
    pq = d / f"{cid}.parquet"
    bbox = write_geoparquet(con, table, pq, order, crs, row_group)
    accepted = gpio_check(pq, cid)
    tile(con, cid, pq, d / f"{cid}.pmtiles", srs)
    rep = {
        "rows": con.execute(f"SELECT count(*) FROM {table}").fetchone()[0],
        "bbox": bbox,
        "row_hash": table_hash(con, pq),
        "columns": [[c, t] for c, t in cols] + [["bbox", "STRUCT"]],
        "geometry_types": sorted({t for (t,) in con.execute(
            f"SELECT DISTINCT ST_GeometryType(geometry)::VARCHAR FROM {table}").fetchall()}),
        "distributions": {k: counts(con, table, v) for k, v in dists.items()},
        "tile_columns": columns.TILE_COLUMNS[cid],
        "tippecanoe": TIPPECANOE[cid],
        "gpio_accepted": accepted,
    }
    if "geometry_repaired" in [c for c, _t in cols]:
        rep["geometry_repaired"] = con.execute(
            f"SELECT count(*) FROM {table} WHERE geometry_repaired").fetchone()[0]
    return rep


# --- navaids and fixes ---------------------------------------------------------
def read_group(src: Path, tmp: Path) -> tuple[dict[str, Path], dict[str, list[tuple[str, str]]]]:
    """Extract the CSVs; read the structure file: file -> [(column, type)]."""
    with zipfile.ZipFile(src) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        z.extractall(tmp, members=names)
    files = {Path(n).stem: tmp / n for n in names}
    struct = [k for k in files if k.endswith("_CSV_DATA_STRUCTURE")]
    check(len(struct) == 1, f"{src.name}: {len(struct)} structure files")
    spec: dict[str, list[tuple[str, str]]] = {}
    with files.pop(struct[0]).open(newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            m = re.fullmatch(r"\((\d+),(\d+)\)", (r["Max Length"] or "").strip())
            if r["Data Type"].strip() == "NUMBER":
                check(m is not None, f"{src.name}: NUMBER without (p,s): {r}")
                t = "BIGINT" if m.group(2) == "0" else "DOUBLE"
            else:
                check(r["Data Type"].strip() == "VARCHAR", f"{src.name}: type {r['Data Type']}")
                t = "VARCHAR"
            spec.setdefault(r["CSV File"].strip(), []).append((r["Column Name"].strip(), t))
    for name, path in files.items():
        with path.open(newline="", encoding="utf-8-sig") as f:
            header = next(csv.reader(f))
        want = [c for c, _t in spec.get(name, [])]
        check([h.strip() for h in header] == want,
              f"{src.name}: {name}.csv header differs from the structure file")
    return files, spec


def typed(con, name: str, path: Path, spec, drop: tuple = ()) -> str:
    cols = [c for c, _t in spec[name] if c not in drop]
    types = {c: t for c, t in spec[name]}
    view = name.lower()
    con.execute(f"""CREATE OR REPLACE TABLE {view} AS SELECT {text_clean(cols, types)}
                    FROM read_csv({lit(path)}, all_varchar=true, header=true, quote='"')""")
    return view


POS = ("LAT_DEG", "LAT_MIN", "LAT_SEC", "LAT_HEMIS", "LAT_DECIMAL",
       "LONG_DEG", "LONG_MIN", "LONG_SEC", "LONG_HEMIS", "LONG_DECIMAL")


def unique(con, table: str, key: list[str], cid: str) -> None:
    n, k = con.execute(f"SELECT count(*), count(DISTINCT ({', '.join(key)})) FROM {table}").fetchone()
    check(n == k, f"{cid}: {table} key ({', '.join(key)}) is not unique ({n} rows, {k} keys)")


def orphans(con, child: str, parent: str, key: list[str], cid: str) -> None:
    n = con.execute(f"SELECT count(*) FROM {child} ANTI JOIN {parent} USING ({', '.join(key)})"
                    ).fetchone()[0]
    check(n == 0, f"{cid}: {n} {child} rows have no {parent} row")


def build_nav(con, src: Path, d: Path, tmp: Path) -> dict:
    files, spec = read_group(src, tmp / "nav")
    check({"NAV_BASE", "NAV_RMK", "NAV_CKPT"} <= set(files), f"navaids: files {sorted(files)}")
    typed(con, "NAV_BASE", files["NAV_BASE"], spec)
    typed(con, "NAV_RMK", files["NAV_RMK"], spec)
    typed(con, "NAV_CKPT", files["NAV_CKPT"], spec)
    n_src = con.execute("SELECT count(*) FROM nav_base").fetchone()[0]
    key = ["nav_id", "nav_type", "country_code", "city"]
    unique(con, "nav_base", key, "navaids")
    orphans(con, "nav_rmk", "nav_base", key, "navaids")
    orphans(con, "nav_ckpt", "nav_base", key, "navaids")
    pos = ", ".join(c.lower() for c in POS)
    con.execute(f"""CREATE OR REPLACE TABLE nav AS
        WITH r AS (SELECT {', '.join(key)},
                     list(struct_pack(tab_name, ref_col_name, ref_col_seq_no, remark)
                          ORDER BY tab_name, ref_col_name, ref_col_seq_no) AS remarks
                   FROM nav_rmk GROUP BY ALL),
             c AS (SELECT {', '.join(key)},
                     list(struct_pack(air_gnd_code, brg, altitude, chk_desc, arpt_id, state_chk_code)
                          ORDER BY air_gnd_code, brg) AS checkpoints
                   FROM nav_ckpt GROUP BY ALL)
        SELECT b.* EXCLUDE (eff_date, {pos}),
               strptime(b.eff_date, '%Y/%m/%d')::DATE AS eff_date,
               r.remarks, c.checkpoints,
               ST_Point(b.long_decimal, b.lat_decimal) AS geometry
        FROM nav_base b LEFT JOIN r USING ({', '.join(key)}) LEFT JOIN c USING ({', '.join(key)})""")
    return finish_points(con, "nav", "navaids", d, n_src, "nav_id, nav_type, country_code, city",
                         {"nav_type": "nav_type", "nav_status": "nav_status",
                          "public_use_flag": "public_use_flag", "country_code": "country_code",
                          "alt_code": "alt_code"})


def build_fix(con, src: Path, d: Path, tmp: Path) -> dict:
    files, spec = read_group(src, tmp / "fix")
    check({"FIX_BASE", "FIX_NAV", "FIX_CHRT"} <= set(files), f"fixes: files {sorted(files)}")
    typed(con, "FIX_BASE", files["FIX_BASE"], spec)
    typed(con, "FIX_NAV", files["FIX_NAV"], spec)
    typed(con, "FIX_CHRT", files["FIX_CHRT"], spec)
    n_src = con.execute("SELECT count(*) FROM fix_base").fetchone()[0]
    key = ["fix_id", "icao_region_code"]
    unique(con, "fix_base", key, "fixes")
    orphans(con, "fix_nav", "fix_base", key, "fixes")
    orphans(con, "fix_chrt", "fix_base", key, "fixes")
    pos = ", ".join(c.lower() for c in POS)
    con.execute(f"""CREATE OR REPLACE TABLE fix AS
        WITH n AS (SELECT {', '.join(key)},
                     list(struct_pack(nav_id, nav_type, bearing, distance)
                          ORDER BY nav_id, nav_type) AS navaid_radials
                   FROM fix_nav GROUP BY ALL),
             c AS (SELECT {', '.join(key)}, list(charting_type_desc ORDER BY charting_type_desc)
                          AS charting_types
                   FROM fix_chrt GROUP BY ALL)
        SELECT b.* EXCLUDE (eff_date, {pos}),
               strptime(b.eff_date, '%Y/%m/%d')::DATE AS eff_date,
               n.navaid_radials, c.charting_types,
               ST_Point(b.long_decimal, b.lat_decimal) AS geometry
        FROM fix_base b LEFT JOIN n USING ({', '.join(key)}) LEFT JOIN c USING ({', '.join(key)})""")
    return finish_points(con, "fix", "fixes", d, n_src, "fix_id, icao_region_code",
                         {"fix_use_code": "fix_use_code", "compulsory": "compulsory",
                          "country_code": "country_code", "charting_types":
                          "unnest(coalesce(charting_types, [NULL]))"})


def finish_points(con, table, cid, d, n_src, order, dists) -> dict:
    n, bad = con.execute(f"""SELECT count(*), count(*) FILTER (WHERE geometry IS NULL
                             OR ST_X(geometry) NOT BETWEEN -180 AND 180
                             OR ST_Y(geometry) NOT BETWEEN -90 AND 90) FROM {table}""").fetchone()
    check(n == n_src, f"{cid}: {n} rows from {n_src} source rows")
    check(bad == 0, f"{cid}: {bad} rows without a usable position")
    # Web Mercator stops at 85.05 degrees; points beyond it are not in the tiles.
    rep = write_out(con, table, cid, d, None, "EPSG:4326", order, row_group=8192, dists=dists)
    rep["rows_outside_web_mercator"] = con.execute(
        f"SELECT count(*) FROM {table} WHERE abs(ST_Y(geometry)) > 85.0511").fetchone()[0]
    rep["eff_dates"] = [str(v) for (v,) in con.execute(
        f"SELECT DISTINCT eff_date FROM {table} ORDER BY 1").fetchall()]
    return rep


BUILDERS = {"class-airspace": build_class, "special-use-airspace": build_sua,
            "navaids": build_nav, "fixes": build_fix}


@contextlib.contextmanager
def locked(work: Path):
    """One build at a time. tools/upload_data.py holds the same lock shared."""
    work.mkdir(parents=True, exist_ok=True)
    with (work / LOCK).open("a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def run(work: Path, upstream: dict, fresh: bool = False, report_path: Path = REPORT,
        only: list[str] | None = None) -> dict:
    """Build the collections from the cycle `upstream` records, then promote
    them and write the report. The caller holds locked(work). With `only`,
    the other collections keep their entries from the existing report."""
    cycle = upstream["cycle"]
    publish = work / "publish"
    con = connect()
    con.execute(f"SET VARIABLE cycle = DATE {lit(cycle)}")
    staging = Path(tempfile.mkdtemp(prefix=".build-", dir=work))
    report: dict = {"cycle": cycle}
    if only is not None and report_path.exists():
        report = {**json.loads(report_path.read_text()), "cycle": cycle}
    ids = only or nasr.COLLECTION_IDS
    try:
        for cid in ids:
            info = upstream["sources"][cid]
            src = fetch(work, info, fresh)
            print(f"== {cid} from {src.name}", flush=True)
            d = staging / cid
            if cid in ("navaids", "fixes"):
                rep = BUILDERS[cid](con, src, d, staging / ".csv")
            else:
                rep = BUILDERS[cid](con, src, d)
            # The cycle's effective date on every row, as the CSVs carry it.
            if cid in ("navaids", "fixes"):
                check(rep["eff_dates"] == [cycle], f"{cid}: EFF_DATE {rep['eff_dates']}, cycle {cycle}")
            copy = d / "sources" / info["label"] / src.name
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, copy)
            rep["source"] = {"url": info["url"], "name": src.name, "label": info["label"],
                             "size": src.stat().st_size, "sha256": sha256(src),
                             "last_modified": info["last_modified"]}
            report[cid] = rep
            print(f"   ok {cid}: {rep['rows']} rows", flush=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".build_report-", suffix=".json",
                                        dir=report_path.parent)
        tmp_report = Path(tmp_name)
        try:
            with open(fd, "w") as fh:
                fh.write(json.dumps(report, indent=1, sort_keys=True, default=str) + "\n")
            publish.mkdir(parents=True, exist_ok=True)
            (publish / INCOMPLETE).write_text("promotion in progress\n")
            for cid in ids:
                for f in sorted((staging / cid).rglob("*")):
                    if f.is_file():
                        dest = publish / cid / f.relative_to(staging / cid)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        f.replace(dest)
            tmp_report.replace(report_path)
            (publish / INCOMPLETE).unlink()
        finally:
            tmp_report.unlink(missing_ok=True)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work", type=Path, required=True, help="work dir (holds src/ and publish/)")
    ap.add_argument("--fresh", action="store_true", help="download again even if cached")
    ap.add_argument("--only", default="", help="comma-separated collection ids")
    args = ap.parse_args()
    upstream = json.loads(UPSTREAM.read_text())
    only = [c for c in args.only.split(",") if c] or None
    work = args.work.resolve()
    with locked(work):
        run(work, upstream, args.fresh, only=only)
    print(f"wrote {REPORT}")


if __name__ == "__main__":
    main()
