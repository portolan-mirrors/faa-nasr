# Special use airspace (restricted, prohibited, warning, alert, MOA, NSA)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/collection.json) · [Source repository](https://github.com/portolan-mirrors/faa-nasr) · [Report a problem](https://github.com/portolan-mirrors/faa-nasr/issues) · [Hosting repository](https://source.coop/portolan-mirrors/faa-nasr)

Restricted, prohibited, warning and alert areas, military operations areas and national security areas from the FAA's Special Activity Airspace subscriber files (AIXM 5.0) in the 28-day [NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24), cycle effective 2026-12-24. One row per airspace volume, with its vertical limits, its role in the airspace's shape (`BASE`, `UNION`, `SUBTR`), its schedule and its legal definition. GeoParquet with PMTiles. Read the [agent guide](AGENTS.md) for how volumes combine. Not for navigation. This is a copy of one 28-day cycle for analysis and mapping; it has no NOTAMs and no temporary flight restrictions. Pilots and drone operators use current FAA charts, NOTAMs and the FAA's own tools.

## This version

NASR cycle **2026-12-24** (effective 0901 UTC that day, for 28 days), **1,535 rows**
(`table:row_count`).

113 rows have a repaired geometry (`geometry_repaired`); the agent guide says how.

Rows by `sua_type`, measured at build time:

| `sua_type` | Rows |
|---|---|
| `MOA` | 702 |
| `RA` | 531 |
| `WA` | 211 |
| `AA` | 62 |
| `NSA` | 16 |
| `PA` | 13 |

Rows by `operation`, measured at build time:

| `operation` | Rows |
|---|---|
| `BASE` | 1,240 |
| `SUBTR` | 233 |
| `UNION` | 62 |

Earlier cycles stay in the bucket as `version-<cycle>` assets in `collection.json`: none yet; this is the first cycle mirrored.

## Quickstart

Restricted and prohibited areas that start at the surface, without the volumes cut out of them:

```sql
SELECT designator, name, sua_type, upper_limit, upper_limit_uom,
       upper_limit_reference, working_hours
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet')
WHERE sua_type IN ('RA', 'PA') AND operation <> 'SUBTR' AND lower_limit = 'GND'
ORDER BY designator
LIMIT 10;
```

More recipes, and the traps in the FAA's coding, are in the [agent guide](AGENTS.md).

## Files

| Asset | File |
|---|---|
| GeoParquet | [`special-use-airspace.parquet`](https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.parquet) |
| PMTiles | [`special-use-airspace.pmtiles`](https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/special-use-airspace.pmtiles) |
| Source zip (copy) | [`aixm5.0.zip`](https://data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/sources/2026-12-24/aixm5.0.zip) |

## Styles

| Style | What it shows |
|---|---|
| Special use airspace by type (default) | Special use airspace type (`sua_type`): prohibited, restricted, warning and alert areas, military operations areas and national security areas, prohibited and restricted drawn on top. Volumes with `operation` `SUBTR` are cut out of their airspace, so they are not drawn. |
| Special use airspace by floor altitude | The floor of each volume: from the surface (`GND`, or 0), 1 to 4,999 ft, 5,000 to 17,999 ft, and 18,000 ft or flight level 180 and above, by the number in `lower_ft` whatever its datum (`lower_limit_reference`); grey where the floor is not a number. `SUBTR` volumes are not drawn. |

## Schema

| Column | Type | Description |
|---|---|---|
| `source_file` | string | Added by this mirror. The XML file in `Saa_Sub_File.zip` the row comes from, one per airspace. (One file, R-4812's, also carries copies of the two airspaces it takes shapes from; each is kept once, from its own file.) |
| `airspace_id` | string | The Airspace feature's `gml:identifier` (codeSpace http://www.faa.gov/nasr), a UUID. Rows of one airspace share it. |
| `designator` | string | Source `designator`, such as `R2508`. |
| `name` | string | Source `name`, such as `R-2508 CHINA LAKE, CA`. |
| `sua_type` | string | Source `suaType` (SUA extension), "The SUA Type" [SAA IRD]. Values: `RA` restricted area, `PA` prohibited area, `WA` warning area, `AA` alert area, `MOA` military operations area, `NSA` national security area (the source file names spell these out, for example `R-`, `P-`, `W-`, `A-`, `... MOA`, `... NSA`). |
| `saa_type` | string | Source `saaType` (SAA extension): `SUA` on every row. |
| `administrative_area` | string | Source `administrativeArea`, the state or area, such as `CALIFORNIA` or `OFFSHORE GULF` [SAA IRD code list]. |
| `city` | string | Source `city`, "The city the SAA is located" [SAA IRD]; often null. |
| `sequence_number` | int32 | Source time-slice `sequenceNumber`, the AIXM version of the feature. |
| `component_index` | int32 | Added by this mirror. The component's 0-based position among the airspace's geometry components, in document order. |
| `component_count` | int32 | Added by this mirror. How many geometry components (rows) the airspace has. |
| `operation` | string | Source `operation`: "A code indicating how the component participates in the aggregation, such as addition, subtraction or intersection" [SAA IRD]: `BASE`, `UNION`, `SUBTR`. A `SUBTR` volume is cut out of the airspace; it is not airspace of this type itself. |
| `operation_sequence` | int32 | Source `operationSequence`: "A number indicating the order of the component in the aggregation" [SAA IRD]. |
| `upper_limit` | string | Source `upperLimit` of the AirspaceVolume, as text: a number, or a word such as `GND` or `UNL`. [SAA IRD]: "The vertical position of the airspace ceiling." |
| `upper_limit_uom` | string | The `uom` of `upperLimit`: `FT`, `FL` (flight level) or `OTHER`. |
| `upper_limit_reference` | string | Source `upperLimitReference`: "The reference surface used for the value of the upper limit. For example, Mean Sea Level, Ground, standard pressure, etc." [SAA IRD]: `MSL`, `SFC`, `STD`, `OTHER`; null on some rows. |
| `upper_limit_note` | string | The `INCLUSIVE` or `EXCLUSIVE` annotation on `upperLimit` [SAA IRD]: whether the ceiling itself belongs to the airspace. |
| `upper_ft` | float64 | Added by this mirror. `upper_limit` as a number of feet: `FT` as is, `FL` times 100. Null for `UNL` and other words. Its datum is `upper_limit_reference`. |
| `lower_limit` | string | Source `lowerLimit` of the AirspaceVolume, as text: a number, or a word such as `GND` or `UNL`. [SAA IRD]: "The vertical position of the airspace floor." |
| `lower_limit_uom` | string | The `uom` of `lowerLimit`: `FT` or `FL`. |
| `lower_limit_reference` | string | Source `lowerLimitReference`, as for the upper limit: `MSL`, `SFC`, `STD`, `OTHER`; null on some rows (the source gives none). |
| `lower_limit_note` | string | The `INCLUSIVE` or `EXCLUSIVE` annotation on `lowerLimit` [SAA IRD]. |
| `lower_ft` | float64 | Added by this mirror. `lower_limit` as a number of feet, as `upper_ft`. Null for `GND` (the surface). |
| `minimum_limit` | string | Source `minimumLimit`: "When specified, the minimum limit overrides the lower limit, in those parts of the airspace where the lower limit is situated below the minimum limit" [SAA IRD]. Usually null. |
| `minimum_limit_uom` | string | The `uom` of `minimumLimit`. |
| `minimum_limit_reference` | string | Source `minimumLimitReference`. |
| `minimum_limit_note` | string | The `INCLUSIVE` or `EXCLUSIVE` annotation on `minimumLimit`. |
| `maximum_limit` | string | Source `maximumLimit`: "When specified, the maximum limit overrides the upper limit, in those parts of the airspace where the upper limit is situated below the maximum limit" [SAA IRD]. Usually null. |
| `maximum_limit_uom` | string | The `uom` of `maximumLimit`. |
| `maximum_limit_reference` | string | Source `maximumLimitReference`. |
| `maximum_limit_note` | string | The `INCLUSIVE` or `EXCLUSIVE` annotation on `maximumLimit`. |
| `horizontal_projection_from` | string | Added by this mirror. Set where the volume has no shape of its own and names another airspace in the same file (AirspaceVolumeDependency `HORZ_PROJECTION`): the designator of that airspace, whose shape the row takes. |
| `conditional_exclusion` | string | Source `conditionalExclusion`: "If there is a conditional exclusion associated with this SAA" [SAA IRD], `YES` or `NO`. |
| `conditional_exclusion_note` | string | The annotation that "will describe the exclusion" [SAA IRD]. |
| `legal_definition_type` | string | Source `legalDefinitionType`: "Whether the legal definition is generated from the data by a system, or entered by a person" [SAA IRD], `GENERATED` or `HUMAN`. |
| `legal_definition` | string | The legal definition, the note on the Airspace for `legalDefinitionType` [SAA IRD]: the boundary in words, such as "Beginning at lat. 37°12'00"N ...". |
| `activity` | list<string> | Source `activity` of the airspace's usage: "The primary situation or reason on the ground or in the air, which may have an impact on air traffic" [SAA IRD], such as `MILOPS`. |
| `status_activation` | list<string> | Source `statusActivation`: "The activation status of the airspace block" [SAA IRD], such as `AVBL_FOR_ACTIVATION` or `ACTIVE`. |
| `traffic_allowed` | list<string> | Source `trafficAllowed`: "The specific users in terms of civil or military allowed to use the designated airspace when active" [SAA IRD]. |
| `working_hours` | list<string> | Source `workingHours` of the usage timetables: `H24`, `TIMSH` (by timesheet, see `usage`) or `NOTAM`. [SAA IRD]: with no timesheets, `NOTAM` means "other times by NOTAM"; with timesheets, "the specified times are by NOTAM". |
| `daylight_savings` | string | Source `daylightSavings` (usage extension), `YES` or `NO`. |
| `valid_from` | datetime | Source `validTime` begin of the Airspace time slice; [SAA IRD]: "The start time for an Airspace BASELINE timeslice must be 09:01". |
| `usage` | json | Added by this mirror. Every AirspaceLayerUsage of the airspace as JSON, element for element: levels, timetables and timesheets (`day`, `dayTil`, `startTime`, `endTime`, `timeReference`, `timeOffset`, events). [SAA IRD]: "If timeReference is not present, the time is in local time." |
| `eff_date` | date | The 28-day NASR cycle's effective date. Added by this mirror; the files carry the AIXM valid times instead. It is the same on every row of a version; the archived versions keep their own. |
| `geometry_repaired` | boolean | Added by this mirror. True where a ring was not closed in the source (closed by repeating its first point) or the shape was invalid (repaired with ST_MakeValid). |
| `geometry` | binary | The volume's horizontal projection, a Polygon or MultiPolygon in OGC:CRS84 as the files' srsName states. Arcs and circles are turned into vertices by GDAL's GML reader. |
| `bbox` | struct | Added by this mirror. The feature's bounding box (GeoParquet 1.1 covering), for fast spatial filters. |

## Provenance

- Source: [aixm5.0.zip](https://nfdc.faa.gov/webContent/28DaySub/2026-12-24/aixm5.0.zip) from the FAA's [28-day NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24),
  cycle 2026-12-24; Last-Modified Wed, 25 Nov 2026 06:42:38 GMT, 4,949,486 bytes, sha256 `14c2ce2c8fd1e08450e5e8dfb4cd7f0cc3b4702b1c11898ee72d7fbf17e821d9`.
- Conversion: [`tools/build_data.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/build_data.py); column meanings and
  their sources in [`tools/columns.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/columns.py). PMTiles by tippecanoe.
- Metadata regenerated: 2026-12-25T14:17:31Z. A daily job checks the FAA's subscription page and
  rebuilds when a new cycle takes effect ([`tools/sync.py`](https://github.com/portolan-mirrors/faa-nasr/blob/main/tools/sync.py)).

## License

A work of the US government: U.S. government works are not subject to copyright in the United States (17 U.S.C. 105) ([usa.gov](https://www.usa.gov/government-copyright)). The FAA's
subscription page states no licence of its own. Credit: U.S. Federal Aviation Administration, Aeronautical Information Services. See the
[root README](../README.md#license).
