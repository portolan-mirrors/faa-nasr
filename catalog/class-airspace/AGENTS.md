# AGENTS.md: Class B, C, D and E airspace

Every claim here is quoted from a source or measured from the data with the
query beside it. Read the [catalog guide](../AGENTS.md) first. Not for navigation.

## What a row is

One record of the FAA's `Class_Airspace` shapefile: one shelf or area of a
Class B, C, D or E airspace, as a polygon with a floor and a ceiling. A Class B
is several rows, one per shelf, sharing `ident` and `name`. The shapefile has
no documentation in the subscription: the FAA ships it with no layout file, and
its Esri metadata gives no attribute definitions. The column descriptions in
`collection.json` say which meanings are documented elsewhere and which are not.

## Recipes

The Class B airspace polygons, one per shelf, with floor and ceiling:

```sql
INSTALL spatial; LOAD spatial;
SET geometry_always_xy = true;
SELECT ident, name, lower_val, lower_code, upper_val, upper_code,
       ST_Area_Spheroid(geometry) / 1e6 AS area_km2
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet')
WHERE class = 'B'
ORDER BY ident, TRY_CAST(lower_val AS INTEGER);
```

(DuckDB 2.0 refuses `ST_Area_Spheroid` until `geometry_always_xy` is set;
`true` reads the coordinates as longitude, latitude, as they are stored.)

Is a point inside the Class B, C or D surface area? The floor must be the
surface:

```sql
INSTALL spatial; LOAD spatial;
SELECT name, class, lower_val, lower_code, upper_val, upper_code
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet')
WHERE class IN ('B', 'C', 'D')
  AND lower_val = '0' AND lower_code = 'SFC'
  AND ST_Intersects(geometry, ST_Point(-84.4277, 33.6407));
```

## Floors, ceilings and their codes

- Values are text in feet (`lower_uom`, `upper_uom` `FT`) above `lower_code` /
  `upper_code`: `MSL` (mean sea level) or `SFC` (the surface). Every value
  is a whole number written as text, so `TRY_CAST(... AS INTEGER)` never
  returns null.
- **`upper_val` -9998 is not a ceiling.** It comes only with `upper_desc`
  `AA` or `ANI`, with no unit and no datum. Almost every Class E row has it
  (4,295 of 4,338 in cycle 2026-12-24); Class B, C and D rows never do. Filter it out before any `max(upper_val)`.
- `upper_desc` (`TI`, `TNI`, `AA`, `ANI`) and `lower_desc` (null or `ANI`)
  are undocumented. Measured: `TI` and `TNI` always come with a number in feet;
  `AA` and `ANI` always with -9998, except one `AA` row with a unit.
  Do not guess what the letters stand for.

<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE TRY_CAST(upper_val AS INTEGER) IS NULL OR TRY_CAST(lower_val AS INTEGER) IS NULL -->
<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE upper_val = '-9998' AND upper_desc NOT IN ('AA', 'ANI') -->
<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE upper_val = '-9998' AND class <> 'E' -->
<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE upper_desc IN ('TI', 'TNI') AND (upper_val = '-9998' OR upper_uom IS DISTINCT FROM 'FT') -->

## Class E subtypes

`local_type` splits Class E into `CLASS_E2` to `CLASS_E7`. A Federal Register
rule (2020-04258) names "Class E2, E4 and E5 airspace designations ... published
in paragraph 6002, 6004 and 6005" of FAA Order JO 7400.11: surface areas,
extensions to a surface area, and airspace "extending upward from 700 feet or
more above the surface". The subscription does not define E3, E6 or E7. Measured
in cycle 2026-12-24: most E5 floors are `700` or `1200` `SFC`, and some are in
feet MSL; 501 of 511 E2 rows start at the surface (`0` `SFC`), and the other ten
do not. Read the floor of each row; do not infer it from the subtype.

<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE local_type = 'CLASS_E2' AND NOT (lower_val = '0' AND lower_code = 'SFC')) <> 10 /* pinned: 2026-12-24 */ -->
<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE class = 'E' AND upper_val = '-9998') <> 4295 /* pinned: 2026-12-24 */ -->

## Other traps

- `exclusion` and `onshore` are undocumented `0`/`1` flags. Measured: the
  `exclusion` `1` rows are four shelves of SAN DIEGO CLASS B and the KING
  SALMON Class D and E2, so do not drop them as "not airspace" without checking.
- `mil_code` spells one thing two ways, `CIV` and `CIVIL`.
- `wkhr_rmk` holds the literal text `<Null>` on two rows, copied as published.
- The extent reaches Pago Pago, American Samoa (14.6 S), and Midway. EPSG:4269's area of use
  does not, so `gpio check all` reports "coordinates outside valid range for
  CRS" on this file. The coordinates are as the FAA published them.
- One source polygon is invalid; it is repaired with `ST_MakeValid` and has
  `geometry_repaired` true.
- The FAA's own web layer of this data ([ADDS Class Airspace](https://adds-faa.opendata.arcgis.com/datasets/faa::class-airspace))
  reported 6,051 features on 2026-12-25, against 5,625 rows here from the NASR
  shapefile of cycle 2026-12-24. This mirror does not explain the difference;
  it converts the NASR file only.

<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE mil_code NOT IN ('CIV', 'CIVIL') -->
<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet') WHERE geometry_repaired) <> 1 /* pinned: 2026-12-24 */ -->
<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet')) <> 5625 /* pinned: 2026-12-24 */ -->
<!-- claim-check: SELECT 1 WHERE (SELECT min(ST_YMin(geometry)) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet')) > -14 -->
