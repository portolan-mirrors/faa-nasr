# AGENTS.md: Special use airspace

Every claim here is quoted from a source or measured from the data with the
query beside it. The source documents are the AIXM 5.0 Special Activity
Airspace files and their interface document, "AIM SIP IRD.doc", both in the
cycle's `aixm5.0.zip` (quoted below as [IRD]). Read the
[catalog guide](../AGENTS.md) first. Not for navigation.

## What a row is

One **volume** of an airspace: an AIXM `AirspaceGeometryComponent` with its
horizontal shape and vertical limits. An airspace (one `airspace_id`, one
`designator`, one source file) has one `BASE` volume and may have `UNION` and
`SUBTR` volumes. [IRD]: `operation` is "A code indicating how the component
participates in the aggregation, such as addition, subtraction or
intersection", and `operation_sequence` "A number indicating the order of the
component in the aggregation".

<!-- claim-check: SELECT airspace_id FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') GROUP BY 1 HAVING count(*) FILTER (WHERE operation = 'BASE') <> 1 -->
<!-- claim-check: SELECT airspace_id FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') GROUP BY 1 HAVING count(DISTINCT designator) <> 1 OR count(DISTINCT source_file) <> 1 -->
<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') WHERE operation NOT IN ('BASE', 'UNION', 'SUBTR') -->

**A `SUBTR` volume is a hole, and usually only part of the height.** Most
subtracted volumes have other limits than their airspace's base: more than
eight in ten `SUBTR` rows differ from their `BASE` in floor or ceiling. Cutting the 2D shape out of the airspace at every altitude is wrong
for those. Count airspaces with `count(DISTINCT airspace_id)`, not `count(*)`.

<!-- claim-check: SELECT 1 WHERE (SELECT avg(CASE WHEN s.lower_limit IS DISTINCT FROM b.lower_limit OR s.upper_limit IS DISTINCT FROM b.upper_limit THEN 1 ELSE 0 END) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') s JOIN read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') b ON b.airspace_id = s.airspace_id AND b.operation = 'BASE' WHERE s.operation = 'SUBTR') <= 0.8 /* drift */ -->

## Recipes

Airspaces by type (one row each, not volumes):

```sql
SELECT sua_type, count(DISTINCT airspace_id) AS airspaces, count(*) AS volumes
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet')
GROUP BY sua_type ORDER BY airspaces DESC;
```

The 2D footprint of each airspace that includes a point, with the vertical
limits of the volumes that contain it (holes listed, not applied):

```sql
INSTALL spatial; LOAD spatial;
SELECT designator, name, sua_type, operation, lower_limit, lower_limit_uom,
       lower_limit_reference, upper_limit, upper_limit_uom, upper_limit_reference
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet')
WHERE ST_Intersects(geometry, ST_Point(-117.69, 35.69))
ORDER BY designator, operation_sequence;
```

Restricted areas whose floor is at or below 1,000 ft above the surface:

```sql
SELECT DISTINCT designator, name, lower_limit, lower_limit_reference
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet')
WHERE sua_type = 'RA' AND operation <> 'SUBTR'
  AND (lower_limit = 'GND' OR (lower_limit_reference = 'SFC' AND lower_ft <= 1000))
ORDER BY designator;
```

## Vertical limits

- `upper_limit` / `lower_limit` are the source text: a number, `GND` or
  `UNL`. The unit is `*_uom` (`FT`, `FL` flight level, `OTHER` for `UNL`),
  the datum `*_reference` (`MSL`, `SFC`, `STD` standard pressure, `OTHER`).
  `upper_ft` / `lower_ft` are the number in feet (`FL` times 100), null for
  `GND` and `UNL`. A number in feet is only comparable within one datum.
- The reference is missing on a few rows (`lower_limit` `GND` with no
  reference, for example). Read it, do not assume `MSL`.
- `*_note` holds `INCLUSIVE` or `EXCLUSIVE`: whether the limit itself belongs
  to the airspace [IRD].
- `minimum_limit` / `maximum_limit`, when set, override: [IRD] "When
  specified, the minimum limit overrides the lower limit, in those parts of the
  airspace where the lower limit is situated below the minimum limit".

<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') WHERE lower_ft IS NULL AND lower_limit <> 'GND' -->
<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') WHERE upper_limit_uom = 'FL' AND upper_ft <> TRY_CAST(upper_limit AS DOUBLE) * 100 -->

## Schedules

`working_hours` lists each usage timetable's code: `H24`, `TIMSH` (by the
timesheets in `usage`) or `NOTAM`. [IRD]: with no timesheets, `NOTAM` means
"other times by NOTAM"; with timesheets, "the specified times are by NOTAM".
Times in `usage` are local unless `timeReference` is given ([IRD]: "If
timeReference is not present, the time is in local time"). Whether an area is
active right now is a NOTAM question this data cannot answer.

## Shapes

- [IRD] asks for srsName EPSG:4269; the files give CRS84, which the geometry
  keeps.
- Arcs and circles (`ArcByCenterPoint`, `CircleByCenterPoint`) are turned into
  vertices by GDAL's GML reader. Checked against the source: every source vertex
  is in the result, and no edge is longer than the source's.
- Volumes with `geometry_repaired` true (about one in fourteen; the README
  gives the count) are nearly all ones whose ring the source left open (it is
  closed by repeating its first point).
- Two volumes of R-4812 have no shape of their own and name another airspace's
  ([IRD] AirspaceVolumeDependency `HORZ_PROJECTION`); `horizontal_projection_from`
  says which, and the row takes that shape. R-4812's file also carries copies of
  R4810 and R4804A; each airspace is kept once, from its own file.

<!-- claim-check: SELECT 1 WHERE (SELECT avg(CASE WHEN geometry_repaired THEN 1 ELSE 0 END) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet')) NOT BETWEEN 0.04 AND 0.1 /* drift */ -->
<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') WHERE horizontal_projection_from IS NOT NULL AND designator <> 'R4812' /* drift */ -->

## What is not here

Temporary flight restrictions and ATCAAs: `sua_type` holds only `RA`, `PA`,
`WA`, `AA`, `MOA` and `NSA`.

<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet') WHERE sua_type NOT IN ('RA', 'PA', 'WA', 'AA', 'MOA', 'NSA') -->
