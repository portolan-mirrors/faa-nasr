# Airspace fixes (waypoints and reporting points)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/fixes/collection.json) · [Source repository](https://github.com/portolan-mirrors/faa-nasr) · [Report a problem](https://github.com/portolan-mirrors/faa-nasr/issues) · [Hosting repository](https://source.coop/portolan-mirrors/faa-nasr)

Named fixes from the FAA's `FIX_BASE.csv` in the 28-day [NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24), cycle effective 2026-12-24: waypoints, reporting points, computer navigation fixes, military points and VFR waypoints, with the navaid radials that define them and the charts they appear on. GeoParquet with PMTiles. See the [agent guide](AGENTS.md). Not for navigation. This is a copy of one 28-day cycle for analysis and mapping; it has no NOTAMs and no temporary flight restrictions. Pilots and drone operators use current FAA charts, NOTAMs and the FAA's own tools.

## This version

NASR cycle **2026-12-24** (effective 0901 UTC that day, for 28 days), **70,170 rows**
(`table:row_count`).

Rows by `fix_use_code`, measured at build time:

| `fix_use_code` | Rows |
|---|---|
| `WP` | 47,379 |
| `RP` | 14,061 |
| `MR` | 3,334 |
| `CN` | 2,486 |
| `MW` | 1,186 |
| `NRS` | 991 |
| `VFR` | 680 |
| `RADAR` | 53 |

Earlier cycles stay in the bucket as `version-<cycle>` assets in `collection.json`: none yet; this is the first cycle mirrored.

## Quickstart

Compulsory reporting points, with the navaid radials that define them:

```sql
SELECT fix_id, state_code, compulsory, navaid_radials
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet')
WHERE compulsory IS NOT NULL
ORDER BY fix_id
LIMIT 10;
```

More recipes, and the traps in the FAA's coding, are in the [agent guide](AGENTS.md).

## Files

| Asset | File |
|---|---|
| GeoParquet | [`fixes.parquet`](https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.parquet) |
| PMTiles | [`fixes.pmtiles`](https://data.source.coop/portolan-mirrors/faa-nasr/fixes/fixes.pmtiles) |
| Source zip (copy) | [`24_Dec_2026_FIX_CSV.zip`](https://data.source.coop/portolan-mirrors/faa-nasr/fixes/sources/2026-12-24/24_Dec_2026_FIX_CSV.zip) |

## Styles

| Style | What it shows |
|---|---|
| Fixes by type (default) | Fix type (`fix_use_code`): waypoints, reporting points, computer navigation fixes, military points, NRS waypoints, VFR waypoints and radar fixes. |
| Compulsory reporting points | Compulsory reporting points (`compulsory`): low, high, or both, drawn larger; every other fix small and grey. |

## Schema

| Column | Type | Description |
|---|---|---|
| `fix_id` | string | `FIX_ID`, "Fixed Geographical Position Identifier" [FIX layout]. |
| `icao_region_code` | string | `ICAO_REGION_CODE`, "International Civil Aviation Organization (ICAO) Code. In General, the First Letter of an ICAO Code refers to the Country. The Second Letter discerns the Region within the Country." [FIX layout] With `fix_id`, the unique key. |
| `state_code` | string | `STATE_CODE`, "Associated State Post Office Code" [FIX layout]. |
| `country_code` | string | `COUNTRY_CODE`, "Country Post Office Code" [FIX layout]. |
| `fix_id_old` | string | `FIX_ID_OLD`, "Previous Name(s) of the Fix before It was Renamed" [FIX layout]. |
| `charting_remark` | string | `CHARTING_REMARK`, "Charting Information" [FIX layout]. |
| `fix_use_code` | string | `FIX_USE_CODE`, "FIX Type" [FIX layout]: CN computer navigation fix, MR military reporting point, MW military waypoint, NRS NRS waypoint, RADAR, RP reporting point, VFR VFR waypoint, WP waypoint. |
| `artcc_id_high` | string | `ARTCC_ID_HIGH`, "Denotes High ARTCC Area Of Jurisdiction" [FIX layout]. |
| `artcc_id_low` | string | `ARTCC_ID_LOW`, "Denotes Low ARTCC Area Of Jurisdiction" [FIX layout]. |
| `pitch_flag` | string | `PITCH_FLAG`, "Pitch (Y = YES or N = NO)" [FIX layout]. |
| `catch_flag` | string | `CATCH_FLAG`, "Catch (Y = YES or N = NO)" [FIX layout]. |
| `sua_atcaa_flag` | string | `SUA_ATCAA_FLAG`, "SUA/ATCAA (Y = YES or N = NO)" [FIX layout]. |
| `min_recep_alt` | int64 | `MIN_RECEP_ALT`, "Fix Minimum Reception Altitude (MRA)" [FIX layout]. |
| `compulsory` | string | `COMPULSORY`, "Compulsory FIX identified as HIGH or LOW or LOW/HIGH. Null in this field identifies Non-Compulsory FIX." [FIX layout] |
| `charts` | string | `CHARTS`, "Concatenated list of the information found in the FIX_CHRT file separated by a comma" [FIX layout]. |
| `eff_date` | date | The 28-day NASR cycle's effective date. `EFF_DATE`, "The 28 Day NASR Subscription Effective Date" [FIX layout], as a DATE. It is the same on every row of a version; the archived versions keep their own. |
| `navaid_radials` | list<struct> | Added by this mirror. The fix's rows of FIX_NAV.csv, nested: `nav_id` ("NAVAID Identifier"), `nav_type`, `bearing` ("Bearing, Radial, Direction or Course depending on Facility Type") and `distance` ("DME Distance from Facility") [FIX layout]. Null where it has none. |
| `charting_types` | list<string> | Added by this mirror. The fix's rows of FIX_CHRT.csv as a list: `CHARTING_TYPE_DESC`, "Chart on Which Fix Is To Be Depicted" [FIX layout]. |
| `geometry` | binary | The fix's position, a Point from `LONG_DECIMAL` and `LAT_DECIMAL` in WGS84 (OGC:CRS84) [CSV README]. The degree, minute, second and hemisphere columns it repeats are dropped. |
| `bbox` | struct | Added by this mirror. The feature's bounding box (GeoParquet 1.1 covering), for fast spatial filters. |

## Provenance

- Source: [24_Dec_2026_FIX_CSV.zip](https://nfdc.faa.gov/webContent/28DaySub/extra/24_Dec_2026_FIX_CSV.zip) from the FAA's [28-day NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24),
  cycle 2026-12-24; Last-Modified Wed, 25 Nov 2026 06:46:17 GMT, 3,808,577 bytes, sha256 `86337e2eae6603cd94dad9c1e5afdabda49980a1fb124f7762ee5c344c6c967e`.
- Conversion: [`tools/build_data.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/build_data.py); column meanings and
  their sources in [`tools/columns.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/columns.py). PMTiles by tippecanoe.
- Metadata regenerated: 2026-12-25T14:17:31Z. A daily job checks the FAA's subscription page and
  rebuilds when a new cycle takes effect ([`tools/sync.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/sync.py)).

## License

A work of the US government: U.S. government works are not subject to copyright in the United States (17 U.S.C. 105) ([usa.gov](https://www.usa.gov/government-copyright)). The FAA's
subscription page states no licence of its own. Credit: U.S. Federal Aviation Administration, Aeronautical Information Services. See the
[root README](../README.md#license).
