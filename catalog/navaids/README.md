# Navigational aids (VOR, VORTAC, TACAN, DME, NDB)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/navaids/collection.json) · [Source repository](https://github.com/portolan-mirrors/faa-nasr) · [Report a problem](https://github.com/portolan-mirrors/faa-nasr/issues) · [Hosting repository](https://source.coop/portolan-mirrors/faa-nasr)

Radio navigation aids from the FAA's `NAV_BASE.csv` in the 28-day [NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24), cycle effective 2026-12-24: VORs, VORTACs, TACANs, DMEs, NDBs, VOR test facilities and fan markers, with frequency, channel, status, service volume and owner. Remarks and receiver checkpoints are nested on each navaid. Decommissioned navaids are not in the source. GeoParquet with PMTiles. See the [agent guide](AGENTS.md). Not for navigation. This is a copy of one 28-day cycle for analysis and mapping; it has no NOTAMs and no temporary flight restrictions. Pilots and drone operators use current FAA charts, NOTAMs and the FAA's own tools.

## This version

NASR cycle **2026-12-24** (effective 0901 UTC that day, for 28 days), **1,600 rows**
(`table:row_count`).

Rows by `nav_type`, measured at build time:

| `nav_type` | Rows |
|---|---|
| `VOR/DME` | 409 |
| `VORTAC` | 382 |
| `NDB` | 352 |
| `DME` | 164 |
| `TACAN` | 155 |
| `VOT` | 78 |
| `VOR` | 27 |
| `NDB/DME` | 21 |
| `FAN MARKER` | 11 |
| `MARINE NDB` | 1 |

Rows by `nav_status`, measured at build time:

| `nav_status` | Rows |
|---|---|
| `OPERATIONAL RESTRICTED` | 853 |
| `OPERATIONAL IFR` | 727 |
| `OPERATIONAL VFR ONLY` | 15 |
| `SHUTDOWN` | 5 |

Earlier cycles stay in the bucket as `version-<cycle>` assets in `collection.json`: none yet; this is the first cycle mirrored.

## Quickstart

VORTACs that are operational for IFR, with frequency and service volume:

```sql
SELECT nav_id, name, state_code, freq, chan, alt_code
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet')
WHERE nav_type = 'VORTAC' AND nav_status = 'OPERATIONAL IFR'
ORDER BY nav_id
LIMIT 10;
```

More recipes, and the traps in the FAA's coding, are in the [agent guide](AGENTS.md).

## Files

| Asset | File |
|---|---|
| GeoParquet | [`navaids.parquet`](https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet) |
| PMTiles | [`navaids.pmtiles`](https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.pmtiles) |
| Source zip (copy) | [`24_Dec_2026_NAV_CSV.zip`](https://data.source.coop/portolan-mirrors/faa-nasr/navaids/sources/2026-12-24/24_Dec_2026_NAV_CSV.zip) |

## Styles

| Style | What it shows |
|---|---|
| Navaids by facility type (default) | Navaid type (`nav_type`): VOR family in blues, TACAN and DME in purples, NDBs in browns. |
| Navaids by status | Navaid status (`nav_status`): operational IFR, restricted, VFR only, shut down. |

## Schema

| Column | Type | Description |
|---|---|---|
| `nav_id` | string | `NAV_ID`, "NAVAID Facility Identifier" [NAV layout]. |
| `nav_type` | string | `NAV_TYPE`, "NAVAID Facility Type" [NAV layout]: VOR, VORTAC, VOR/DME, TACAN, DME, NDB, NDB/DME, VOT ("A FAA VOR Test Facility"), FAN MARKER, MARINE NDB and others the layout lists. |
| `state_code` | string | `STATE_CODE`, "Associated State Post Office Code" [NAV layout]. |
| `city` | string | `CITY`, "NAVAID Associated City Name" [NAV layout]. |
| `country_code` | string | `COUNTRY_CODE`, "Country Post Office Code NAVAID Located" [NAV layout]. |
| `nav_status` | string | `NAV_STATUS`, "Navigation Aid Status" [NAV layout], such as `OPERATIONAL IFR`, `OPERATIONAL RESTRICTED`, `OPERATIONAL VFR ONLY`, `SHUTDOWN`. |
| `name` | string | `NAME`, "Name of NAVAID" [NAV layout]. |
| `state_name` | string | `STATE_NAME`, "Associated State Name" [NAV layout]. |
| `region_code` | string | `REGION_CODE`, "FAA Region responsible for NAVAID" [NAV layout]: AAL Alaska, ACE Central, AEA Eastern, AGL Great Lakes, ANE New England, ANM Northwest Mountain, ASO Southern, ASW Southwest, AWP Western-Pacific. |
| `country_name` | string | `COUNTRY_NAME`, "Country Name NAVAID Located" [NAV layout]. |
| `fan_marker` | string | `FAN_MARKER`, "Name of FAN MARKER" [NAV layout]. |
| `owner` | string | `OWNER`, "A Concatenation of the NAVAID OWNER CODE - NAVAID OWNER NAME" [NAV layout]. |
| `operator` | string | `OPERATOR`, "A Concatenation of the NAVAID OPERATOR CODE - NAVAID OPERATOR NAME" [NAV layout]. |
| `nas_use_flag` | string | `NAS_USE_FLAG`, "Common System Usage (Y or N)" [NAV layout]. |
| `public_use_flag` | string | `PUBLIC_USE_FLAG`, "NAVAID PUBLIC USE (Y or N)" [NAV layout]. |
| `ndb_class_code` | string | `NDB_CLASS_CODE`, "Class of NDB" [NAV layout], such as `H`, `HH`, `MH`, `MHW/LOM`; the layout lists the codes. |
| `oper_hours` | string | `OPER_HOURS`, "HOURS of Operation of NAVAID" [NAV layout]. |
| `high_alt_artcc_id` | string | `HIGH_ALT_ARTCC_ID`, "Identifier of ARTCC with High Altitude Boundary That the NAVAID Falls Within" [NAV layout]. |
| `high_artcc_name` | string | `HIGH_ARTCC_NAME`, the name of that ARTCC [NAV layout]. |
| `low_alt_artcc_id` | string | `LOW_ALT_ARTCC_ID`, "Identifier of ARTCC with Low Altitude Boundary That the NAVAID Falls Within" [NAV layout]. |
| `low_artcc_name` | string | `LOW_ARTCC_NAME`, the name of that ARTCC [NAV layout]. |
| `survey_accuracy_code` | string | `SURVEY_ACCURACY_CODE`, "Latitude/Longitude Survey Accuracy" [NAV layout]: 0 unknown, 1 degree, 2 10 minutes, 3 1 minute, 4 10 seconds, 5 1 second or better, 6 NOS, 7 3rd order triangulation. |
| `tacan_dme_status` | string | `TACAN_DME_STATUS`, "Status of TACAN or DME Equipment" [NAV layout]. |
| `tacan_dme_lat_deg` | int64 | `TACAN_DME_LAT_DEG`, "Latitude Degrees of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_lat_min` | int64 | `TACAN_DME_LAT_MIN`, "Latitude Minutes of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_lat_sec` | float64 | `TACAN_DME_LAT_SEC`, "Latitude Seconds of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_lat_hemis` | string | `TACAN_DME_LAT_HEMIS`, "Latitude Hemisphere of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_lat_decimal` | float64 | `TACAN_DME_LAT_DECIMAL`, "Latitude in Decimal Format of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_long_deg` | int64 | `TACAN_DME_LONG_DEG`, "Longitude Degrees of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_long_min` | int64 | `TACAN_DME_LONG_MIN`, "Longitude Minutes of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_long_sec` | float64 | `TACAN_DME_LONG_SEC`, "Longitude Seconds of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_long_hemis` | string | `TACAN_DME_LONG_HEMIS`, "Longitude Hemisphere of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `tacan_dme_long_decimal` | float64 | `TACAN_DME_LONG_DECIMAL`, "Longitude in Decimal Format of TACAN Portion of VORTAC when TACAN is not sited with VOR" [NAV layout]. |
| `elev` | float64 | `ELEV`, "Elevation in Tenth of a Foot (MSL)" [NAV layout]: feet above mean sea level, to a tenth of a foot (for example 890.6). |
| `mag_varn` | int64 | `MAG_VARN`, "Magnetic Variation Degrees" [NAV layout]; "DME, VOT and FM NAVAID Types do not have MAG VAR. Any value in this column for those NAVAID Types should be ignored." |
| `mag_varn_hemis` | string | `MAG_VARN_HEMIS`, "Magnetic Variation Direction" [NAV layout], `E` or `W`. |
| `mag_varn_year` | int64 | `MAG_VARN_YEAR`, "Magnetic Variation Epoch Year" [NAV layout]. |
| `simul_voice_flag` | string | `SIMUL_VOICE_FLAG`, "Simultaneous Voice Feature" [NAV layout]. |
| `pwr_output` | int64 | `PWR_OUTPUT`, "Power Output (In Watts)" [NAV layout]. |
| `auto_voice_id_flag` | string | `AUTO_VOICE_ID_FLAG`, "Automatic Voice Identification Feature" [NAV layout]. |
| `mnt_cat_code` | string | `MNT_CAT_CODE`, "Monitoring Category" 1 to 4 [NAV layout]; the layout defines each. |
| `voice_call` | string | `VOICE_CALL`, "Radio Voice Call (Name) or Trans Signal" [NAV layout]. |
| `chan` | string | `CHAN`, "Channel (TACAN) NAVAID Transmits On" [NAV layout]. |
| `freq` | float64 | `FREQ`, "Frequency the NAVAID Transmits On (Except TACAN)" [NAV layout]. The layout gives no unit; measured, NDB values run from about 200 to 530 (kHz range) and VOR, DME and VOT values from 108.2 to 117.9 (MHz range). |
| `mkr_ident` | string | `MKR_IDENT`, "Transmitted Fan Marker/Marine Radio Beacon Identifier" [NAV layout]. |
| `mkr_shape` | string | `MKR_SHAPE`, "Fan Marker Type (E - ELLIPTICAL)" [NAV layout]. |
| `mkr_brg` | int64 | `MKR_BRG`, "True Bearing of Major Axis of Fan Marker" [NAV layout]. |
| `alt_code` | string | `ALT_CODE`, "VOR Standard Service Volume" [NAV layout]: H high, L low, T terminal, VH VOR high, VL VOR low; the layout gives each one's altitudes and range. |
| `dme_ssv` | string | `DME_SSV`, "DME Standard Service Volume" [NAV layout]: H, L, T, DH, DL. |
| `low_nav_on_high_chart_flag` | string | `LOW_NAV_ON_HIGH_CHART_FLAG`, "Low Altitude Facility Used in High Structure" [NAV layout]. |
| `z_mkr_flag` | string | `Z_MKR_FLAG`, "NAVAID Z Marker Available" [NAV layout]. |
| `fss_id` | string | `FSS_ID`, "Associated/Controlling FSS (IDENT)" [NAV layout]. |
| `fss_name` | string | `FSS_NAME`, "Associated/Controlling FSS (Name)" [NAV layout]. |
| `fss_hours` | string | `FSS_HOURS`, "Hours of Operation of Controlling FSS" [NAV layout]. |
| `notam_id` | string | `NOTAM_ID`, "NOTAM Accountability Code (IDENT)" [NAV layout]. |
| `quad_ident` | string | `QUAD_IDENT`, "Quadrant Identification and Range Leg Bearing (LFR Only)" [NAV layout]. |
| `pitch_flag` | string | `PITCH_FLAG`, "Pitch Flag" [NAV layout]. |
| `catch_flag` | string | `CATCH_FLAG`, "Catch Flag" [NAV layout]. |
| `sua_atcaa_flag` | string | `SUA_ATCAA_FLAG`, "SUA/ATCAA Flag" [NAV layout]. |
| `restriction_flag` | string | `RESTRICTION_FLAG`, "NAVAID Restriction Flag" [NAV layout]. |
| `hiwas_flag` | string | `HIWAS_FLAG`, "HIWAS Flag" [NAV layout]. |
| `eff_date` | date | The 28-day NASR cycle's effective date. `EFF_DATE`, "The 28 Day NASR Subscription Effective Date" [NAV layout], as a DATE. It is the same on every row of a version; the archived versions keep their own. |
| `remarks` | list<struct> | Added by this mirror. The navaid's rows of NAV_RMK.csv, nested: `tab_name` ("NASR table associated with Remark"), `ref_col_name` ("NASR Column name associated with Remark. Non-specific remarks are identified as GENERAL_REMARK"), `ref_col_seq_no` and `remark` (free text) [NAV layout]. Null where it has none. |
| `checkpoints` | list<struct> | Added by this mirror. The navaid's rows of NAV_CKPT.csv (VOR receiver checkpoints), nested: `air_gnd_code` ("A=AIR, G=GROUND, G1=GROUND ONE"), `brg` ("Bearing of Checkpoint"), `altitude` ("Altitude Only When Checkpoint is in Air"), `chk_desc`, `arpt_id` and `state_chk_code` [NAV layout]. Null where it has none. |
| `geometry` | binary | The navaid's position, a Point from `LONG_DECIMAL` and `LAT_DECIMAL` in WGS84 (OGC:CRS84): "All US coordinate information provided currently references WGS84" [CSV README]. The degree, minute, second and hemisphere columns it repeats are dropped. |
| `bbox` | struct | Added by this mirror. The feature's bounding box (GeoParquet 1.1 covering), for fast spatial filters. |

## Provenance

- Source: [24_Dec_2026_NAV_CSV.zip](https://nfdc.faa.gov/webContent/28DaySub/extra/24_Dec_2026_NAV_CSV.zip) from the FAA's [28-day NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24),
  cycle 2026-12-24; Last-Modified Wed, 25 Nov 2026 06:46:17 GMT, 660,995 bytes, sha256 `5497c81875e341db10b7eb611ecfe0398f299393917f2b9afb326e90ac92c842`.
- Conversion: [`tools/build_data.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/build_data.py); column meanings and
  their sources in [`tools/columns.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/columns.py). PMTiles by tippecanoe.
- Metadata regenerated: 2026-12-25T14:17:31Z. A daily job checks the FAA's subscription page and
  rebuilds when a new cycle takes effect ([`tools/sync.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/sync.py)).

## License

A work of the US government: U.S. government works are not subject to copyright in the United States (17 U.S.C. 105) ([usa.gov](https://www.usa.gov/government-copyright)). The FAA's
subscription page states no licence of its own. Credit: U.S. Federal Aviation Administration, Aeronautical Information Services. See the
[root README](../README.md#license).
