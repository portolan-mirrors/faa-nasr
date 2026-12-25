# FAA NASR airspace, navaids and fixes

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/catalog.json) · [Source repository](https://github.com/portolan-mirrors/faa-nasr) · [Report a problem](https://github.com/portolan-mirrors/faa-nasr/issues) · [Hosting repository](https://source.coop/portolan-mirrors/faa-nasr)

Mirror of the US Federal Aviation Administration's 28-day [NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/): Class B, C, D and E airspace, special use airspace, navaids and fixes, as GeoParquet with PMTiles, one cycle at a time (now the cycle effective 2026-12-24). Earlier cycles are kept as archived versions. A work of the US government, in the public domain in the United States. Not for navigation. This is a copy of one 28-day cycle for analysis and mapping; it has no NOTAMs and no temporary flight restrictions. Pilots and drone operators use current FAA charts, NOTAMs and the FAA's own tools. Start with the [agent guide](AGENTS.md).

## Collections

| Collection | Rows | Docs |
|---|---|---|
| [Class B, C, D and E airspace](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/class-airspace/collection.json) | 5,625 | [README](class-airspace/README.md) · [agent guide](class-airspace/AGENTS.md) |
| [Special use airspace (restricted, prohibited, warning, alert, MOA, NSA)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/special-use-airspace/collection.json) | 1,535 | [README](special-use-airspace/README.md) · [agent guide](special-use-airspace/AGENTS.md) |
| [Navigational aids (VOR, VORTAC, TACAN, DME, NDB)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/navaids/collection.json) | 1,600 | [README](navaids/README.md) · [agent guide](navaids/AGENTS.md) |
| [Airspace fixes (waypoints and reporting points)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/faa-nasr/fixes/collection.json) | 70,170 | [README](fixes/README.md) · [agent guide](fixes/AGENTS.md) |

## The source

The FAA's Aeronautical Information Services publish the National Airspace System Resources
(NASR) subscription every 28 days, on the AIRAC cycle. Each cycle has a [page](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24)
with the files; the FAA lists the next cycle there about four weeks before it takes effect. This
mirror converts four of them: the Class B, C, D and E airspace shapefile, the special activity
airspace files in AIXM 5.0, and the navaid and fix CSV groups. It holds the cycle in effect
(**2026-12-24**), and a daily job switches to the next cycle on its effective date. Airports
are not here: the [us-federal-data](https://source.coop/portolan-mirrors/us-federal-data) catalog
mirrors FAA airports.

The source zips are copied beside the data, under `<collection>/sources/<cycle>/`, because
nfdc.faa.gov does not send the CORS headers a browser needs.

## License

U.S. government works are not subject to copyright in the United States (17 U.S.C. 105); see [usa.gov](https://www.usa.gov/government-copyright). The FAA's subscription page states no
licence of its own. Credit: U.S. Federal Aviation Administration, Aeronautical Information Services. The thumbnails draw the data over the
Esri World Light Gray Base basemap: Esri, HERE, Garmin, (c) OpenStreetMap contributors, and the GIS user community; that basemap is Esri's, under Esri's terms.

## Contact

The mirror is maintained in [portolan-mirrors/faa-nasr](https://github.com/portolan-mirrors/faa-nasr). Report a
problem in its [issue tracker](https://github.com/portolan-mirrors/faa-nasr/issues), or write to nissim@radiant.earth. Questions about the data
itself go to the FAA's Aeronautical Information Services.
