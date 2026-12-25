# AGENTS.md: FAA NASR airspace, navaids and fixes

Guidance for AI agents and automated clients working with this catalog.

**One rule survives every edit to this file.** Every claim here is either quoted
from a source or measured from the data. If you cannot point at where a fact
came from, it does not belong in this file.

**Not for navigation.** This is one 28-day cycle of the FAA's NASR subscription,
for analysis and mapping. It has no NOTAMs and no temporary flight restrictions.

## What this catalog holds

The root is <https://data.source.coop/portolan-mirrors/faa-nasr/catalog.json>. Four collections, each one GeoParquet file with
PMTiles beside it, all from the same NASR cycle (`nasr:cycle` on the catalog
and every collection; `eff_date` on every row):

| Collection | One row per | Geometry | CRS |
|---|---|---|---|
| [`class-airspace`](class-airspace/AGENTS.md) | Class B, C, D or E shelf or area | Polygon, MultiPolygon | NAD83 (EPSG:4269) |
| [`special-use-airspace`](special-use-airspace/AGENTS.md) | volume (component) of a restricted, prohibited, warning or alert area, MOA or NSA | Polygon, MultiPolygon | OGC:CRS84 |
| [`navaids`](navaids/AGENTS.md) | navigation aid | Point | OGC:CRS84 |
| [`fixes`](fixes/AGENTS.md) | named fix | Point | OGC:CRS84 |

Each collection's `table:columns` describes every column and names the FAA
document it is quoted from. Read the collection guide before you query: the
FAA's codes have traps.

## How to read it

DuckDB, straight from the bucket (no download):

```sql
INSTALL spatial; LOAD spatial;
SELECT class, count(*) AS polygons
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet')
GROUP BY class ORDER BY class;
```

The PMTiles (`<collection>/<collection>.pmtiles`, one layer named after the
collection) carry a few columns for maps; the GeoParquet has them all.

## Join keys

- `fixes.navaid_radials[].nav_id` with `nav_type` to `navaids.nav_id`
  with `nav_type`. Not unique on the navaid side: an identifier and type can
  name two navaids in different states (`HO` is an NDB at Hot Springs, AR and
  one at Huron, SD), so add `state_code` or the distance from the fix when it
  matters. Radials to localizers and ILS markers (`LOC`, `OM`, `MM`) find no
  navaid: those are not in `NAV_BASE`.
- `fixes.fix_id` is unique. `navaids` is unique on
  (`nav_id`, `nav_type`, `country_code`, `city`), not on `nav_id`.
- No key joins the airspace collections to each other or to the points. Join
  them spatially, after putting both sides in one CRS (see below).

<!-- claim-check: SELECT fix_id, count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet') GROUP BY 1 HAVING count(*) > 1 -->
<!-- claim-check: SELECT nav_id, nav_type, country_code, city FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') GROUP BY ALL HAVING count(*) > 1 -->
<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM (SELECT nav_id, nav_type FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') GROUP BY ALL HAVING count(*) > 1)) = 0 /* drift */ -->

## Quirks that produce silently wrong answers

- **Two CRSs.** `class-airspace` is NAD83 (EPSG:4269), as the shapefile's `.prj`
  says; the other three are WGS84 (the CSV README: "All US coordinate
  information provided currently references WGS84"; the AIXM files' srsName is
  CRS84). They are different datums; DuckDB's `ST_Intersects` ignores the CRS,
  so a point-in-polygon test across them is treated as if both were one. For
  work at the boundaries, transform one side first.
- **Altitudes are text with a datum.** Floors and ceilings are published as
  text with a unit and a reference (`MSL`, `SFC` above the surface, `STD`
  flight levels). Never compare them as numbers across references. The special
  use airspace collection adds `upper_ft` and `lower_ft`; the class airspace
  collection has a placeholder ceiling of `-9998` (see its guide).
- **Special use airspace volumes combine.** One airspace is several rows:
  `operation` `BASE` and `UNION` add to it, `SUBTR` cuts out of it, each
  with its own vertical limits. Counting or mapping rows without reading
  `operation` counts the holes as airspace.
- **One cycle.** A new cycle replaces every file within a day of taking effect;
  (the sync runs daily); files a sync replaced are `version-<label>` assets in each `collection.json`, a
  label being a cycle date, with a suffix for a rebuild within the cycle. Record
  `nasr:cycle` with any result you keep.

## Structure

Assets and structural links resolve relative to the object that carries them.
The source zips the files were converted from are copied under
`<collection>/sources/<cycle>/` (asset `source`). Each collection's `via` link
is the FAA cycle page.
