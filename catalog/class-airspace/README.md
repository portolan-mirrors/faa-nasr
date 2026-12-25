# Class B, C, D and E airspace

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/class-airspace/collection.json) · [Source repository](https://github.com/portolan-mirrors/faa-nasr) · [Report a problem](https://github.com/portolan-mirrors/faa-nasr/issues) · [Hosting repository](https://source.coop/portolan-mirrors/faa-nasr)

The lateral and vertical limits of US controlled airspace, Class B, C, D and E, from the FAA's `Class_Airspace` shapefile in the 28-day [NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24), cycle effective 2026-12-24. One polygon per shelf or area, with floor and ceiling as the FAA codes them. GeoParquet in NAD83 as published, with PMTiles. Read the [agent guide](AGENTS.md) before you query: several of the FAA's codes are undocumented. Not for navigation. This is a copy of one 28-day cycle for analysis and mapping; it has no NOTAMs and no temporary flight restrictions. Pilots and drone operators use current FAA charts, NOTAMs and the FAA's own tools.

## This version

NASR cycle **2026-12-24** (effective 0901 UTC that day, for 28 days), **5,625 rows**
(`table:row_count`).

1 rows have a repaired geometry (`geometry_repaired`); the agent guide says how.

Rows by `local_type`, measured at build time:

| `local_type` | Rows |
|---|---|
| `CLASS_E5` | 3,342 |
| `CLASS_D` | 578 |
| `CLASS_E2` | 511 |
| `CLASS_B` | 369 |
| `CLASS_C` | 340 |
| `CLASS_E4` | 272 |
| `CLASS_E7` | 78 |
| `CLASS_E3` | 69 |
| `CLASS_E6` | 66 |

Earlier cycles stay in the bucket as `version-<cycle>` assets in `collection.json`: none yet; this is the first cycle mirrored.

## Quickstart

The Class B airspace polygons, one row per shelf, with floor and ceiling (the issue's acceptance query):

```sql
SELECT ident, name, lower_val, lower_code, upper_val, upper_code
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet')
WHERE class = 'B'
ORDER BY ident, TRY_CAST(lower_val AS INTEGER)
LIMIT 10;
```

More recipes, and the traps in the FAA's coding, are in the [agent guide](AGENTS.md).

## Files

| Asset | File |
|---|---|
| GeoParquet | [`class-airspace.parquet`](https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.parquet) |
| PMTiles | [`class-airspace.pmtiles`](https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/class-airspace.pmtiles) |
| Source zip (copy) | [`class_airspace_shape_files.zip`](https://data.source.coop/portolan-mirrors/faa-nasr/class-airspace/sources/2026-12-24/class_airspace_shape_files.zip) |

## Styles

| Style | What it shows |
|---|---|
| Airspace by class (FAA chart colours) (default) | Airspace class (`class`), in the colours of FAA sectional charts as the [Aeronautical Chart User's Guide](https://www.faa.gov/air_traffic/flight_info/aeronav/digital_products/aero_guide/) describes them: blue for Class B and D, magenta for Class C and E; D and E are lighter here so the four read apart. Class B is drawn on top. |
| Airspace by FAA local type (Class E subtypes) | The FAA's `local_type`, which splits Class E into E2 to E7; see the column description for what the subscription says about each. |

## Schema

| Column | Type | Description |
|---|---|---|
| `source_index` | int64 | Added by this mirror. The record's 0-based position in `Class_Airspace.shp`. Unique within a version, not stable across cycles. |
| `ident` | string | Source column `IDENT`, undocumented. A location identifier; on Class B, C and D rows it matches the airport in `name` (for example `MSY`, NEW ORLEANS CLASS B). Several rows share one `ident`: a Class B is drawn as several shelves. |
| `name` | string | Source column `NAME`, undocumented. The airspace's name, such as `NEW ORLEANS CLASS B` or `YUMA CLASS E2`. |
| `upper_desc` | string | Source column `UPPER_DESC`, undocumented code that qualifies the ceiling. Values: `AA`, `TI`, `TNI`, `ANI`; `AA` comes with `upper_val` -9998. See the agent guide for the counts. |
| `upper_val` | string | Source column `UPPER_VAL`, the ceiling as text, in `upper_uom` above `upper_code`. -9998 is a placeholder with no numeric ceiling (it appears only with `upper_desc` `AA` or `ANI`). |
| `upper_uom` | string | Source column `UPPER_UOM`: `FT` (feet); null on all but one row where `upper_val` is -9998. |
| `upper_code` | string | Source column `UPPER_CODE`: `MSL` (above mean sea level), or null where `upper_val` is -9998. |
| `lower_desc` | string | Source column `LOWER_DESC`, undocumented code that qualifies the floor; null on almost every row, `ANI` on the rest. |
| `lower_val` | string | Source column `LOWER_VAL`, the floor as text, in `lower_uom` above `lower_code`. `0` with `SFC` is the surface. |
| `lower_uom` | string | Source column `LOWER_UOM`: `FT` (feet). |
| `lower_code` | string | Source column `LOWER_CODE`: `SFC` (the value is height above the surface; Class E5 floors of 700 ft are coded `700`, `SFC`, as paragraph 6005 of JO 7400.11 names E5 "extending upward from 700 feet or more above the surface" [FR 2020]) or `MSL` (above mean sea level). |
| `type_code` | string | Source column `TYPE_CODE`: `CLASS` on every row. |
| `local_type` | string | Source column `LOCAL_TYPE`: `CLASS_B`, `CLASS_C`, `CLASS_D`, or a Class E subtype `CLASS_E2` to `CLASS_E7`. E2, E4 and E5 are the designations of paragraphs 6002 (surface areas), 6004 (extensions to a Class D or E surface area) and 6005 (from 700 ft or more above the surface) of FAA Order JO 7400.11 [FR 2020]; the subscription does not define E3, E6 or E7. |
| `class` | string | Source column `CLASS`: the airspace class, `B`, `C`, `D` or `E`. |
| `mil_code` | string | Source column `MIL_CODE`, undocumented: `CIV` or `CIVIL`, two spellings in the source. |
| `comm_name` | string | Source column `COMM_NAME`, undocumented; null on every row of this version. |
| `level` | string | Source column `LEVEL`, undocumented: `L` on every row but one (null). |
| `sector` | string | Source column `SECTOR`, undocumented: the sector of a Class B or C, such as `AREA A`; null on most rows. |
| `onshore` | string | Source column `ONSHORE`, undocumented: `1` or `0`; the `0` rows are offshore areas such as HAWAIIAN ISLANDS LOW. |
| `exclusion` | string | Source column `EXCLUSION`, undocumented: `1` or `0`. |
| `wkhr_code` | string | Source column `WKHR_CODE`, undocumented working-hours code: `H24`, `NOTAM` or `RMK` (see `wkhr_rmk`). |
| `wkhr_rmk` | string | Source column `WKHR_RMK`, working-hours remark, such as "Legal description references NOTAM". Two rows hold the literal text `<Null>`, copied as published. |
| `dst` | string | Source column `DST`, undocumented; null on every row of this version. |
| `gmtoffset` | string | Source column `GMTOFFSET`, undocumented; null on every row of this version. |
| `eff_date` | date | The 28-day NASR cycle's effective date. Added by this mirror; the shapefile carries no date. It is the same on every row of a version; the archived versions keep their own. |
| `geometry_repaired` | boolean | Added by this mirror. True where the source polygon was invalid and was repaired with ST_MakeValid. |
| `geometry` | binary | The lateral boundary, a Polygon or MultiPolygon, in NAD83 (EPSG:4269) as the shapefile's .prj states, longitude then latitude. The source's Z of 0 is dropped. |
| `bbox` | struct | Added by this mirror. The feature's bounding box (GeoParquet 1.1 covering), for fast spatial filters. |

## Provenance

- Source: [class_airspace_shape_files.zip](https://nfdc.faa.gov/webContent/28DaySub/2026-12-24/class_airspace_shape_files.zip) from the FAA's [28-day NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24),
  cycle 2026-12-24; Last-Modified Wed, 25 Nov 2026 06:42:38 GMT, 150,804,131 bytes, sha256 `f1853fe928bb25df346d170d2fdcc1422aaacc58ba9e741e25285e12f349e61c`.
- Conversion: [`tools/build_data.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/build_data.py); column meanings and
  their sources in [`tools/columns.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/columns.py). PMTiles by tippecanoe.
- Metadata regenerated: 2026-12-25T14:17:31Z. A daily job checks the FAA's subscription page and
  rebuilds when a new cycle takes effect ([`tools/sync.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/sync.py)).

## License

A work of the US government: U.S. government works are not subject to copyright in the United States (17 U.S.C. 105) ([usa.gov](https://www.usa.gov/government-copyright)). The FAA's
subscription page states no licence of its own. Credit: U.S. Federal Aviation Administration, Aeronautical Information Services. See the
[root README](../README.md#license).
