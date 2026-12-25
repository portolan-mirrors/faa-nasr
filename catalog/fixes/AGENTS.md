# AGENTS.md: Airspace fixes

Every claim here is quoted from a source or measured from the data with the
query beside it. The sources are "FIX DATA LAYOUT.pdf" ([layout]) and
"CSV_README.pdf" in the cycle's FIX CSV zip. Read the
[catalog guide](../AGENTS.md) first. Not for navigation.

## What a row is

One row of `FIX_BASE.csv`: one named fix. `fix_id` is unique. The navaid
radials and distances that define a fix (`FIX_NAV.csv`) are nested as
`navaid_radials`, and the charts it is drawn on (`FIX_CHRT.csv`) as
`charting_types`; null where there are none. The point is `LONG_DECIMAL`,
`LAT_DECIMAL` in WGS84 (CSV README).

<!-- claim-check: SELECT fix_id FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet') GROUP BY 1 HAVING count(*) > 1 -->

## Recipes

Fixes defined by radials of one VORTAC, with bearing and distance:

```sql
SELECT fix_id, r.bearing, r.distance
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet'), unnest(navaid_radials) AS t(r)
WHERE r.nav_id = 'SAV' AND r.nav_type = 'VORTAC'
ORDER BY r.bearing;
```

Join the radials to the navaids (see the [catalog guide](../AGENTS.md#join-keys)
on why this can fan out):

```sql
SELECT f.fix_id, r.nav_id, r.nav_type, n.name, n.state_code
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet') f, unnest(f.navaid_radials) AS t(r)
JOIN read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') n
  ON n.nav_id = r.nav_id AND n.nav_type = r.nav_type
WHERE f.fix_id = 'BURNI';
```

## Traps

- `fix_use_code` is the fix type ([layout] "FIX Type"); `WP` (waypoint) and
  `RP` (reporting point) are most rows.
- `compulsory`: [layout] "Compulsory FIX identified as HIGH or LOW or
  LOW/HIGH. Null in this field identifies Non-Compulsory FIX."
- Radials to localizers and ILS markers (`nav_type` `LOC`, `OM`, `MM`) find
  no navaid in the navaids collection: `NAV_BASE` does not list them.
- `charting_types` holds the FAA's chart names (`IAP`, `ENROUTE LOW`, `STAR`,
  ...); `charts` is the same list as one comma-separated string from `FIX_BASE`.
- The extent is global: a few fixes are far outside the US, and some lie
  beyond Web Mercator's 85.05° limit, so they are in the GeoParquet but not in
  the tiles.

<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet') WHERE compulsory NOT IN ('HIGH', 'LOW', 'LOW/HIGH') -->
<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet') WHERE abs(bbox.ymin) > 85.05112878) = 0 /* drift */ -->
