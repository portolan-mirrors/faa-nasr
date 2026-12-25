"""Read the FAA's Special Activity Airspace (SAA) subscriber files, AIXM 5.0.

aixm5.0.zip holds SAA-AIXM_5_Schema/SaaSubscriberFile.zip, which holds
Saa_Sub_File.zip, which holds one XML file per airspace (a SaaMessage). An
Airspace feature has one or more geometry components. Each component is an
AirspaceVolume with its own vertical limits and an `operation`: BASE, UNION or
SUBTR, applied in `operationSequence` order (AIXM 5.0). This module returns one
row per component, so no limit is lost and no 3-D subtraction is flattened
into a misleading 2-D shape.

The horizontal projection is a GML 3.2 Surface whose rings mix straight
segments, ArcByCenterPoint and CircleByCenterPoint. GDAL's GML reader turns the
arcs into vertices. Some rings in the source are not closed, or cross
themselves; the build repairs them and flags the row (`geometry_repaired`).
"""
from __future__ import annotations

import hashlib
import json
import zipfile
from io import BytesIO
from pathlib import Path

from lxml import etree
from osgeo import gdal, ogr

# Not ogr.UseExceptions(): it imports gdal_array, which needs the NumPy GDAL
# was built against. A None return is checked instead. Unclosed rings are
# reported by the build (rings_closed), so GDAL's warning about them is muted.
gdal.PushErrorHandler("CPLQuietErrorHandler")
GML = "http://www.opengis.net/gml/3.2"
XLINK = "http://www.w3.org/1999/xlink"


def local(el) -> str:
    return etree.QName(el).localname


def kids(el, name: str) -> list:
    return [c for c in el if isinstance(c.tag, str) and local(c) == name]


def kid(el, name: str):
    found = kids(el, name)
    return found[0] if found else None


def text(el, name: str) -> str | None:
    c = kid(el, name) if el is not None else None
    if c is None or c.text is None:
        return None
    return c.text.strip() or None


def descendants(el, name: str) -> list:
    return [d for d in el.iter() if isinstance(d.tag, str) and local(d) == name]


def to_plain(el):
    """An element as JSON-ready data: text, or a dict of child name to value
    (a list when the name repeats). A `uom` attribute becomes `<name>_uom` on
    the parent; gml:id attributes and extension wrappers are dropped."""
    children = [c for c in el if isinstance(c.tag, str)]
    if not children:
        return (el.text or "").strip() or None
    out: dict = {}
    lists: set[str] = set()
    for c in children:
        name = local(c)
        if name in ("extension",):
            for ext in c:
                if isinstance(ext.tag, str):
                    for k, v in to_plain(ext).items():
                        out[k] = v
            continue
        value = to_plain(c)
        if c.get("uom"):
            out[f"{name}_uom"] = c.get("uom")
        if c.get(f"{{{XLINK}}}href"):
            value = c.get(f"{{{XLINK}}}href")
        if name in out:
            if name not in lists:
                out[name] = [out[name]]
                lists.add(name)
            out[name].append(value)
        else:
            out[name] = value
    return out


def limit(vol, name: str) -> tuple[str | None, str | None, str | None]:
    el = kid(vol, name)
    if el is None:
        return None, None, None
    return ((el.text or "").strip() or None, el.get("uom"), text(vol, f"{name}Reference"))


def limit_ft(value: str | None, uom: str | None) -> float | None:
    """A limit in feet, where the source gives a number: FT as is, FL times
    100 (a flight level is hundreds of feet on the standard pressure datum).
    Null for GND, UNL and the other words; the text columns keep them."""
    if value is None or uom not in ("FT", "FL"):
        return None
    try:
        n = float(value)
    except ValueError:
        return None
    return n * 100 if uom == "FL" else n


def notes(el) -> dict[str, str]:
    """propertyName -> note text, from the annotations directly on `el`."""
    out = {}
    for ann in kids(el, "annotation"):
        for note in kids(ann, "Note"):
            prop = text(note, "propertyName")
            body = [n.text.strip() for n in descendants(note, "note") if n.text and n.text.strip()]
            if prop and body:
                out[prop] = "\n".join(body)
    return out


def surface_geometry(vol) -> tuple[ogr.Geometry | None, str | None]:
    """The volume's horizontal projection, and the sha256 of its canonical GML.

    GDAL turns arcs into vertices whose last bits differ between machines
    (about 2e-10 degrees, measured between a local build and a GitHub runner),
    so the change detection hashes the GML the shape came from, not the
    vertices."""
    hp = kid(vol, "horizontalProjection")
    if hp is None:
        return None, None
    surfaces = [c for c in hp if isinstance(c.tag, str)]
    if len(surfaces) != 1:
        raise SystemExit(f"a horizontalProjection holds {len(surfaces)} elements")
    gml = etree.tostring(surfaces[0]).decode()
    g = ogr.CreateGeometryFromGML(gml)
    if g is None:
        raise SystemExit("GDAL could not read a horizontalProjection")
    g.FlattenTo2D()
    source = hashlib.sha256(etree.tostring(surfaces[0], method="c14n")).hexdigest()
    return g, source


def closed_copy(g) -> tuple[bool, ogr.Geometry]:
    """Whether every ring of a polygon is closed, and a copy with each closed."""
    ok = all(_closed(g.GetGeometryRef(k)) for k in range(g.GetGeometryCount()))
    c = g.Clone()
    c.CloseRings()
    return ok, c


def read_message(name: str, data: bytes) -> list[dict]:
    root = etree.parse(BytesIO(data)).getroot()
    usages = {}
    for u in descendants(root, "AirspaceUsageTimeSlice"):
        ref = kid(u, "restrictedAirspace")
        href = ref.get(f"{{{XLINK}}}href") if ref is not None else None
        usages.setdefault(href, []).append(u)
    rows = []
    geoms: dict[str, list] = {}   # gml:id -> the airspace's own projections
    sources: dict[str, list] = {}  # gml:id -> the sha256 of each projection's GML
    designators: dict[str, str] = {}
    for air in descendants(root, "Airspace"):
        if local(air.getparent()) != "hasMember":
            continue
        gml_id = air.get(f"{{{GML}}}id")
        identifier = text(air, "identifier")
        ts = descendants(air, "AirspaceTimeSlice")
        if len(ts) != 1:
            raise SystemExit(f"{name}: {gml_id} has {len(ts)} time slices")
        ts = ts[0]
        ext: dict = {}
        for e in kids(ts, "extension"):
            for x in e:
                if isinstance(x.tag, str):
                    for c in x:
                        if isinstance(c.tag, str):
                            ext[local(c)] = (c.text or "").strip() or None
        ann = notes(ts)
        valid = kid(ts, "validTime")
        layer_usages, activities, status, traffic, hours = [], [], [], [], []
        daylight = []
        for u in usages.get(f"#{gml_id}", []):
            for e in kids(u, "extension"):
                for x in descendants(e, "daylightSavings"):
                    daylight.append((x.text or "").strip())
            for lu in descendants(u, "AirspaceLayerUsage"):
                plain = to_plain(lu)
                layer_usages.append(plain)
                activities += [a.text.strip() for a in kids(lu, "activity") if a.text]
                if text(lu, "statusActivation"):
                    status.append(text(lu, "statusActivation"))
                traffic += [a.text.strip() for a in kids(lu, "trafficAllowed") if a.text]
                hours += [w.text.strip() for w in descendants(lu, "workingHours") if w.text]
        comps = descendants(ts, "AirspaceGeometryComponent")
        if not comps:
            raise SystemExit(f"{name}: {gml_id} has no geometry component")
        for i, comp in enumerate(comps):
            vols = descendants(comp, "AirspaceVolume")
            if len(vols) != 1:
                raise SystemExit(f"{name}: a component of {gml_id} has {len(vols)} volumes")
            vol = vols[0]
            up_v, up_u, up_r = limit(vol, "upperLimit")
            lo_v, lo_u, lo_r = limit(vol, "lowerLimit")
            mn_v, mn_u, mn_r = limit(vol, "minimumLimit")
            mx_v, mx_u, mx_r = limit(vol, "maximumLimit")
            vnotes = notes(vol)
            stray = set(vnotes) - VOLUME_NOTES
            if stray:
                raise SystemExit(f"{name}: annotations on {sorted(stray)} of a volume; "
                                 "add columns for them in tools/saa.py and tools/columns.py")
            contrib = kid(vol, "contributorAirspace")
            geom, shape_source = surface_geometry(vol)
            closed = None
            if geom is not None:
                closed, geom = closed_copy(geom)
                geoms.setdefault(gml_id, []).append(geom)
                sources.setdefault(gml_id, []).append(shape_source)
            rows.append({
                "_gml_id": gml_id,
                "source_file": name,
                "airspace_id": identifier,
                "designator": text(ts, "designator"),
                "name": text(ts, "name"),
                "sua_type": ext.get("suaType"),
                "saa_type": ext.get("saaType"),
                "administrative_area": ext.get("administrativeArea"),
                "city": ext.get("city"),
                "valid_from": descendants(valid, "beginPosition")[0].text.strip() if valid is not None else None,
                "sequence_number": int(text(ts, "sequenceNumber")) if text(ts, "sequenceNumber") else None,
                "component_index": i,
                "component_count": len(comps),
                "operation": text(comp, "operation"),
                "operation_sequence": int(text(comp, "operationSequence")) if text(comp, "operationSequence") else None,
                "upper_limit": up_v, "upper_limit_uom": up_u, "upper_limit_reference": up_r,
                "upper_limit_note": vnotes.get("upperLimit"),
                "upper_ft": limit_ft(up_v, up_u),
                "lower_limit": lo_v, "lower_limit_uom": lo_u, "lower_limit_reference": lo_r,
                "lower_limit_note": vnotes.get("lowerLimit"),
                "lower_ft": limit_ft(lo_v, lo_u),
                "minimum_limit": mn_v, "minimum_limit_uom": mn_u, "minimum_limit_reference": mn_r,
                "minimum_limit_note": vnotes.get("minimumLimit"),
                "maximum_limit": mx_v, "maximum_limit_uom": mx_u, "maximum_limit_reference": mx_r,
                "maximum_limit_note": vnotes.get("maximumLimit"),
                "_contributor": to_plain(contrib) if contrib is not None else None,
                "horizontal_projection_from": None,
                "conditional_exclusion": ext.get("conditionalExclusion"),
                "conditional_exclusion_note": ann.get("conditionalExclusion"),
                "legal_definition_type": ext.get("legalDefinitionType"),
                "legal_definition": ann.get("legalDefinitionType"),
                "activity": sorted(set(activities)) or None,
                "status_activation": sorted(set(status)) or None,
                "traffic_allowed": sorted(set(traffic)) or None,
                "working_hours": sorted(set(hours)) or None,
                "daylight_savings": "/".join(sorted(set(daylight))) or None,
                "usage": json.dumps(layer_usages, sort_keys=True) if layer_usages else None,
                "wkb": geom.ExportToIsoWkb() if geom is not None else None,
                "_shape_source": shape_source,
                "rings_closed": closed,
            })
        designators[gml_id] = text(ts, "designator")
    # A volume with no projection of its own names another airspace in the same
    # message (AirspaceVolumeDependency, dependency HORZ_PROJECTION): it takes
    # that airspace's horizontal projection.
    for r in rows:
        dep = r.pop("_contributor")
        gid = r.pop("_gml_id")
        if r["wkb"] is not None:
            continue
        d = (dep or {}).get("AirspaceVolumeDependency") or {}
        target = str(d.get("theAirspace") or "").removeprefix("#")
        if d.get("dependency") != "HORZ_PROJECTION" or target not in geoms or target == gid:
            raise SystemExit(f"{name}: a volume of {gid} has no horizontal projection")
        union = geoms[target][0].Clone()
        for g in geoms[target][1:]:
            union = union.Union(g)
        r["wkb"] = union.ExportToIsoWkb()
        r["_shape_source"] = "union:" + ",".join(sources[target])
        r["rings_closed"] = True  # built from rings closed above
        r["horizontal_projection_from"] = designators[target]
    return rows


def _closed(ring) -> bool:
    n = ring.GetPointCount()
    return n > 0 and ring.GetPoint_2D(0) == ring.GetPoint_2D(n - 1)


def inner_files(outer: Path) -> list[tuple[str, bytes]]:
    """The per-airspace XML files inside the nested zips, sorted by name."""
    with zipfile.ZipFile(outer) as z:
        mid = [n for n in z.namelist() if n.endswith("SaaSubscriberFile.zip")]
        if len(mid) != 1:
            raise SystemExit(f"{outer.name}: {len(mid)} SaaSubscriberFile.zip members")
        with zipfile.ZipFile(BytesIO(z.read(mid[0]))) as z2:
            inner = [n for n in z2.namelist() if n.endswith("Saa_Sub_File.zip")]
            if len(inner) != 1:
                raise SystemExit(f"{outer.name}: {len(inner)} Saa_Sub_File.zip members")
            with zipfile.ZipFile(BytesIO(z2.read(inner[0]))) as z3:
                names = sorted(n for n in z3.namelist() if n.lower().endswith(".xml"))
                return [(Path(n).name, z3.read(n)) for n in names]


# Mixed into the row hash with GDAL's version, since the hash reads the GML and
# not the vertices: bump it whenever the shapes the conversion makes change
# (arc stroking, ring closing, the HORZ_PROJECTION union, the repair in
# tools/build_data.py), so a forced rebuild publishes the new shapes.
GEOMETRY_CONVERTER = "1"


def converter_tag() -> str:
    return f"saa-geometry {GEOMETRY_CONVERTER}, GDAL {gdal.__version__}"


# The volume properties whose INCLUSIVE/EXCLUSIVE annotation has a column; an
# annotation on any other stops the build rather than being dropped.
VOLUME_NOTES = {"upperLimit", "lowerLimit", "minimumLimit", "maximumLimit"}

# The fields a copy of an airspace in another airspace's file may lack.
# _shape_source too: a copy's GML carries other gml:ids; its shape (wkb) is compared.
IGNORED_IN_COPY = {"source_file", "activity", "status_activation", "traffic_allowed",
                   "working_hours", "daylight_savings", "usage", "_shape_source"}


def read_all(outer: Path) -> tuple[list[dict], int, list[str]]:
    """Every volume row of every file, each airspace once.

    A file can carry, besides its own airspace, a copy of another airspace it
    takes a shape from (R-4812's file holds R4810 and R4804A, which have
    files of their own). The copy has the shape and limits but no usage
    (schedule), and may list the components in another order. Such an airspace is kept from the file with the fewest
    airspaces, its own; apart from the usage, the copies must be identical,
    or the run stops. Returns the rows, the file count and the airspaces
    de-duplicated."""
    files = inner_files(outer)
    by_file = {name: read_message(name, data) for name, data in files}
    homes: dict[str, set[str]] = {}
    for name, rows in by_file.items():
        for r in rows:
            homes.setdefault(r["airspace_id"], set()).add(name)
    count = {name: len({r["airspace_id"] for r in rows}) for name, rows in by_file.items()}
    out, deduped = [], []
    for aid, names in sorted(homes.items()):
        ranked = sorted(names, key=lambda n: (count[n], n))
        keep = [r for r in by_file[ranked[0]] if r["airspace_id"] == aid]
        # Compared as a set of components: a copy may list them in another
        # order (R4804A's do), so component_index is left out too.
        strip = lambda rows: sorted(  # noqa: E731
            json.dumps({k: (bytes(v).hex() if isinstance(v, (bytes, bytearray)) else v)
                        for k, v in r.items() if k not in IGNORED_IN_COPY | {"component_index"}},
                       sort_keys=True, default=str) for r in rows)
        for other in ranked[1:]:
            copy = [r for r in by_file[other] if r["airspace_id"] == aid]
            if strip(copy) != strip(keep):
                raise SystemExit(f"airspace {aid} differs between {ranked[0]} and {other}")
        if len(ranked) > 1:
            deduped.append(f"{keep[0]['designator']} (kept from {ranked[0]})")
        out += keep
    return out, len(files), deduped
