# AGENTS.md: Navigational aids

Every claim here is quoted from a source or measured from the data with the
query beside it. The sources are "NAV DATA LAYOUT.pdf" ([layout]) and
"CSV_README.pdf" in the cycle's NAV CSV zip. Read the
[catalog guide](../AGENTS.md) first. Not for navigation.

## What a row is

One row of `NAV_BASE.csv`: one navigation aid. The remark rows
(`NAV_RMK.csv`) and the VOR receiver checkpoint rows (`NAV_CKPT.csv`) of a
navaid are nested on it as `remarks` and `checkpoints`, null where it has
none. The point is `LONG_DECIMAL`, `LAT_DECIMAL` in WGS84 (CSV README: "All US
coordinate information provided currently references WGS84"). The degree,
minute, second and hemisphere columns that repeat it are left out.

The key is (`nav_id`, `nav_type`, `country_code`, `city`). `nav_id` alone is
not unique: two-letter NDB identifiers repeat across states (`HO` is Hot
Springs, AR and Huron, SD).

<!-- claim-check: SELECT nav_id, nav_type, country_code, city FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') GROUP BY ALL HAVING count(*) > 1 -->
<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') WHERE nav_id = 'HO' AND nav_type = 'NDB') < 2 /* drift */ -->

## Recipes

VORTACs operational for IFR, with frequency and channel:

```sql
SELECT nav_id, name, state_code, freq, chan, alt_code
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet')
WHERE nav_type = 'VORTAC' AND nav_status = 'OPERATIONAL IFR'
ORDER BY nav_id;
```

The remarks of one navaid, unnested:

```sql
SELECT nav_id, nav_type, r.ref_col_name, r.remark
FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet'), unnest(remarks) AS t(r)
WHERE nav_id = 'SAV' AND nav_type = 'VORTAC';
```

## Traps

- `freq` has no unit in the layout. Measured: NDB values run from about 200 to
  530 (kHz range), VOR, DME and VOT values from 108 to 118 (MHz range). TACANs
  are tuned by `chan`.
- `elev` is feet MSL to a tenth ([layout]: "Elevation in Tenth of a Foot
  (MSL)"), a DOUBLE.
- `mag_varn`: [layout] "DME, VOT and FM NAVAID Types do not have MAG VAR. Any
  value in this column for those NAVAID Types should be ignored."
- `nav_status` is not just operational or not: `OPERATIONAL RESTRICTED` is
  the most common value. A few rows are `SHUTDOWN`; they are still in the file.
- Not every navaid is in the US: `country_code` also holds `CA`, `BS`,
  `MX` and others.

<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') WHERE nav_type = 'NDB' AND (freq < 190 OR freq > 535) -->
<!-- claim-check: SELECT * FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') WHERE nav_type IN ('VOR', 'VORTAC', 'VOR/DME', 'DME', 'VOT') AND (freq < 108 OR freq > 118) -->
<!-- claim-check: SELECT 1 WHERE (SELECT nav_status FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') GROUP BY 1 ORDER BY count(*) DESC LIMIT 1) <> 'OPERATIONAL RESTRICTED' /* drift */ -->
<!-- claim-check: SELECT 1 WHERE (SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/faa-nasr/navaids/navaids.parquet') WHERE country_code <> 'US') = 0 /* drift */ -->
