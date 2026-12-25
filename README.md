# FAA NASR airspace, navaids and fixes: Portolan mirror

A [Portolan](https://www.portolan-sdi.org/) catalog of four parts of the US Federal Aviation
Administration's 28-day [NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/)
(National Airspace System Resources): Class B, C, D and E airspace, special use airspace,
navaids and fixes, as GeoParquet with PMTiles, STAC metadata, styles, thumbnails and agent
guides. It holds the cycle in effect and keeps earlier cycles as archived versions.

Not for navigation: no NOTAMs, no temporary flight restrictions, one cycle at a time.

- Catalog: <https://data.source.coop/portolan-mirrors/faa-nasr/catalog.json>
- Hosting page: <https://source.coop/portolan-mirrors/faa-nasr>
- Data browser: <https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/catalog.json>
- Request: [portolan-data#212](https://github.com/portolan-sdi/portolan-data/issues/212)
- Contact: nissim@radiant.earth

| Collection | Source file in each cycle |
|---|---|
| `class-airspace` | `class_airspace_shape_files.zip` (ESRI shapefile, NAD83) |
| `special-use-airspace` | `aixm5.0.zip` (Special Activity Airspace subscriber files, AIXM 5.0) |
| `navaids` | `<DD_Mon_YYYY>_NAV_CSV.zip` (`NAV_BASE`, `NAV_RMK`, `NAV_CKPT`) |
| `fixes` | `<DD_Mon_YYYY>_FIX_CSV.zip` (`FIX_BASE`, `FIX_NAV`, `FIX_CHRT`) |

Airports are not here: [portolan-data#97](https://github.com/portolan-sdi/portolan-data/issues/97)
covers them, and the [us-federal-data](https://source.coop/portolan-mirrors/us-federal-data)
catalog mirrors FAA airports. Navaids come from one source only, the NASR CSV group (not the
AIXM or the ADDS web layer).

## Why a catalog of its own

The triage suggested `portolan-mirrors/us-federal-data` as a home. That catalog is maintained by
someone else, has its own contact and refresh, and holds FAA airports only. NASR changes on a
fixed 28-day cycle with its own effective date, archive and sync, so it is a standalone mirror.

## What the conversion does

- **Class airspace**: every shapefile record, attributes kept as published (text trimmed,
  column names lower-cased), the Z of 0 dropped, NAD83 (EPSG:4269) kept as the `.prj` states.
  One invalid polygon is repaired and flagged (`geometry_repaired`).
- **Special use airspace**: the 1,240 AIXM 5.0 XML files parsed with lxml, one row per
  airspace volume, with its vertical limits as published plus `upper_ft` and `lower_ft`, its
  role in the airspace's shape (`operation`: `BASE`, `UNION`, `SUBTR`), its schedule and its legal
  definition. GML arcs and circles become vertices with GDAL's GML reader. Rings the source leaves
  open are closed and flagged.
- **Navaids and fixes**: the `_BASE` table, one row per navaid or fix, with the remark,
  checkpoint, radial and chart tables nested as lists, and a point from the decimal
  coordinates (WGS84, as the CSV README says).
- Every file: GeoParquet 1.1 with a `bbox` covering column, rows in Hilbert order, checked by
  `gpio check all`; `eff_date` names the cycle. PMTiles from tippecanoe, zoom 0 to 12, no feature
  dropped. Every column's meaning, and its source, is in [`tools/columns.py`](tools/columns.py).
- The source zips are copied beside the data (`<collection>/sources/<cycle>/`), because
  nfdc.faa.gov sends no CORS headers.

## License

The NASR subscription is a work of the US government, which is not subject to copyright in the
United States (17 U.S.C. 105; see [usa.gov](https://www.usa.gov/government-copyright)). The
FAA's subscription page states no licence of its own; the STAC records use `license: other`
with that statement linked. Credit the U.S. Federal Aviation Administration, Aeronautical
Information Services. The thumbnails draw the data over the Esri World Light Gray Base basemap
(Esri, HERE, Garmin, (c) OpenStreetMap contributors, and the GIS user community), which is
Esri's, under Esri's terms.

The code in `tools/` and `tests/` is under the Apache License 2.0 in [LICENSE](LICENSE).

## How this mirror stays current

The FAA publishes a cycle every 28 days and lists the next one about four weeks before it takes
effect, at 0901 UTC on its effective date. The [Sync workflow](.github/workflows/sync.yml) runs
daily at 10:23 UTC, with no person or agent involved:

1. **Probe**: read the NASR index page, pick the newest cycle in effect, read its page for the
   four source links, and ask nfdc.faa.gov for each file's size and Last-Modified with a
   one-byte ranged GET (nfdc answers HEAD with 503 and sends no ETag). Compare with
   [`tools/upstream.json`](tools/upstream.json). On 27 days of 28 the run stops here.
2. **New cycle, or a file replaced within the cycle**: download the files, rebuild, and
   compare each collection's row hash. A new cycle republishes all four (every row carries
   `eff_date`); a file replaced within a cycle republishes only the collections whose rows
   changed. The build's guards stop the run on a new column (it needs a researched
   description) or a new code the styles have no colour for.
3. **Publish**: every outgoing GeoParquet and PMTiles is checked against its `file:checksum`
   and archived under `<collection>/versions/<cycle>/`, and the new source zip copied under
   `<collection>/sources/<cycle>/`, both written create-only; then the new data, then the
   metadata, with the portolan-mirrors org OIDC role (no stored secrets). A separate job
   commits the new metadata.
4. **The FAA's pages change shape** (no cycle in effect, a link missing or doubled): the run
   fails and opens an issue for a person.

The schedule re-enables itself through the API, so GitHub's 60-day inactivity rule does not
switch it off. A [Docs check](.github/workflows/docs-check.yml) runs every documented query and
claim check against the bucket each week, runs rashid on the published catalog, checks that the
bucket matches `main`, and opens an issue when any of them fails.

## Working on it

See [AGENTS.md](AGENTS.md) for the generators, the rebuild commands and the publish path, and
[docs/conformance.md](docs/conformance.md) for the validator gate.
