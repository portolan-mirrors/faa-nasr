"""What each column means, and where that meaning comes from.

Sources, cited by tag in the descriptions:
  [NAV layout]  "NAV DATA LAYOUT.pdf" in the cycle's NAV_CSV.zip
  [FIX layout]  "FIX DATA LAYOUT.pdf" in the cycle's FIX_CSV.zip
  [CSV README]  "CSV_README.pdf" in each CSV group zip
  [SAA IRD]     "AIM SIP IRD.doc" in aixm5.0.zip (the SAA subscriber interface
                requirements document)
  [FR 2020]     Federal Register 2020-04258, which names "Class E2, E4 and E5
                airspace designations ... published in paragraph 6002, 6004
                and 6005" of FAA Order JO 7400.11
Columns marked "undocumented" have no definition in the subscription; the
description says what the values are, measured from the data, and nothing more.

tools/build_data.py stops on a column that is not described here.
"""

MIRROR = "Added by this mirror. "
CYCLE = ("The 28-day NASR cycle's effective date. {how} It is the same on every row of a "
         "version; the archived versions keep their own.")

COLS: dict[str, dict[str, str]] = {}

# --- class airspace --------------------------------------------------------
COLS["class-airspace"] = {
    "source_index": MIRROR + "The record's 0-based position in `Class_Airspace.shp`. Unique "
                    "within a version, not stable across cycles.",
    "ident": "Source column `IDENT`, undocumented. A location identifier; on Class B, C and D "
             "rows it matches the airport in `name` (for example `MSY`, NEW ORLEANS CLASS B). "
             "Several rows share one `ident`: a Class B is drawn as several shelves.",
    "name": "Source column `NAME`, undocumented. The airspace's name, such as "
            "`NEW ORLEANS CLASS B` or `YUMA CLASS E2`.",
    "upper_desc": "Source column `UPPER_DESC`, undocumented code that qualifies the ceiling. "
                  "Values: `AA`, `TI`, `TNI`, `ANI`; `AA` comes with `upper_val` -9998. "
                  "See the agent guide for the counts.",
    "upper_val": "Source column `UPPER_VAL`, the ceiling as text, in `upper_uom` above "
                 "`upper_code`. -9998 is a placeholder with no numeric ceiling (it appears only "
                 "with `upper_desc` `AA` or `ANI`).",
    "upper_uom": "Source column `UPPER_UOM`: `FT` (feet); null on all but one row where `upper_val` "
                 "is -9998.",
    "upper_code": "Source column `UPPER_CODE`: `MSL` (above mean sea level), or null where "
                  "`upper_val` is -9998.",
    "lower_desc": "Source column `LOWER_DESC`, undocumented code that qualifies the floor; null "
                  "on almost every row, `ANI` on the rest.",
    "lower_val": "Source column `LOWER_VAL`, the floor as text, in `lower_uom` above "
                 "`lower_code`. `0` with `SFC` is the surface.",
    "lower_uom": "Source column `LOWER_UOM`: `FT` (feet).",
    "lower_code": "Source column `LOWER_CODE`: `SFC` (the value is height above the surface; "
                  "Class E5 floors of 700 ft are coded `700`, `SFC`, as paragraph 6005 of JO "
                  "7400.11 names E5 \"extending upward from 700 feet or more above the surface\" "
                  "[FR 2020]) or `MSL` (above mean sea level).",
    "type_code": "Source column `TYPE_CODE`: `CLASS` on every row.",
    "local_type": "Source column `LOCAL_TYPE`: `CLASS_B`, `CLASS_C`, `CLASS_D`, or a Class E "
                  "subtype `CLASS_E2` to `CLASS_E7`. E2, E4 and E5 are the designations of "
                  "paragraphs 6002 (surface areas), 6004 (extensions to a Class D or E surface "
                  "area) and 6005 (from 700 ft or more above the surface) of FAA Order JO "
                  "7400.11 [FR 2020]; the subscription does not define E3, E6 or E7.",
    "class": "Source column `CLASS`: the airspace class, `B`, `C`, `D` or `E`.",
    "mil_code": "Source column `MIL_CODE`, undocumented: `CIV` or `CIVIL`, two spellings in "
                "the source.",
    "comm_name": "Source column `COMM_NAME`, undocumented; null on every row of this version.",
    "level": "Source column `LEVEL`, undocumented: `L` on every row but one (null).",
    "sector": "Source column `SECTOR`, undocumented: the sector of a Class B or C, such as "
              "`AREA A`; null on most rows.",
    "onshore": "Source column `ONSHORE`, undocumented: `1` or `0`; the `0` rows are offshore "
               "areas such as HAWAIIAN ISLANDS LOW.",
    "exclusion": "Source column `EXCLUSION`, undocumented: `1` or `0`.",
    "wkhr_code": "Source column `WKHR_CODE`, undocumented working-hours code: `H24`, `NOTAM` or "
                 "`RMK` (see `wkhr_rmk`).",
    "wkhr_rmk": "Source column `WKHR_RMK`, working-hours remark, such as \"Legal description "
                "references NOTAM\". Two rows hold the literal text `<Null>`, copied as published.",
    "dst": "Source column `DST`, undocumented; null on every row of this version.",
    "gmtoffset": "Source column `GMTOFFSET`, undocumented; null on every row of this version.",
    "eff_date": CYCLE.format(how="Added by this mirror; the shapefile carries no date."),
    "geometry_repaired": MIRROR + "True where the source polygon was invalid and was repaired "
                         "with ST_MakeValid.",
    "geometry": "The lateral boundary, a Polygon or MultiPolygon, in NAD83 (EPSG:4269) as the "
                "shapefile's .prj states, longitude then latitude. The source's Z of 0 is "
                "dropped.",
}

# --- special use airspace ----------------------------------------------------
LIMIT = ("Source `{el}` of the AirspaceVolume, as text: a number, or a word such as `GND` "
         "or `UNL`. [SAA IRD]: \"{quote}\"")
COLS["special-use-airspace"] = {
    "source_file": MIRROR + "The XML file in `Saa_Sub_File.zip` the row comes from, one per "
                   "airspace. (One file, R-4812's, also carries copies of the two airspaces "
                   "it takes shapes from; each is kept once, from its own file.)",
    "airspace_id": "The Airspace feature's `gml:identifier` (codeSpace "
                   "http://www.faa.gov/nasr), a UUID. Rows of one airspace share it.",
    "designator": "Source `designator`, such as `R2508`.",
    "name": "Source `name`, such as `R-2508 CHINA LAKE, CA`.",
    "sua_type": "Source `suaType` (SUA extension), \"The SUA Type\" [SAA IRD]. Values: `RA` "
                "restricted area, `PA` prohibited area, `WA` warning area, `AA` alert area, "
                "`MOA` military operations area, `NSA` national security area (the source "
                "file names spell these out, for example `R-`, `P-`, `W-`, `A-`, `... MOA`, "
                "`... NSA`).",
    "saa_type": "Source `saaType` (SAA extension): `SUA` on every row.",
    "administrative_area": "Source `administrativeArea`, the state or area, such as "
                           "`CALIFORNIA` or `OFFSHORE GULF` [SAA IRD code list].",
    "city": "Source `city`, \"The city the SAA is located\" [SAA IRD]; often null.",
    "sequence_number": "Source time-slice `sequenceNumber`, the AIXM version of the feature.",
    "component_index": MIRROR + "The component's 0-based position among the airspace's "
                       "geometry components, in document order.",
    "component_count": MIRROR + "How many geometry components (rows) the airspace has.",
    "operation": "Source `operation`: \"A code indicating how the component participates in "
                 "the aggregation, such as addition, subtraction or intersection\" [SAA IRD]: "
                 "`BASE`, `UNION`, `SUBTR`. A `SUBTR` volume is cut out of the airspace; it is "
                 "not airspace of this type itself.",
    "operation_sequence": "Source `operationSequence`: \"A number indicating the order of the "
                          "component in the aggregation\" [SAA IRD].",
    "upper_limit": LIMIT.format(el="upperLimit", quote="The vertical position of the airspace "
                                "ceiling."),
    "upper_limit_uom": "The `uom` of `upperLimit`: `FT`, `FL` (flight level) or `OTHER`.",
    "upper_limit_reference": "Source `upperLimitReference`: \"The reference surface used for "
                             "the value of the upper limit. For example, Mean Sea Level, "
                             "Ground, standard pressure, etc.\" [SAA IRD]: `MSL`, `SFC`, `STD`, "
                             "`OTHER`; null on some rows.",
    "upper_limit_note": "The `INCLUSIVE` or `EXCLUSIVE` annotation on `upperLimit` [SAA IRD]: "
                        "whether the ceiling itself belongs to the airspace.",
    "upper_ft": MIRROR + "`upper_limit` as a number of feet: `FT` as is, `FL` times 100. Null "
                "for `UNL` and other words. Its datum is `upper_limit_reference`.",
    "lower_limit": LIMIT.format(el="lowerLimit", quote="The vertical position of the airspace "
                                "floor."),
    "lower_limit_uom": "The `uom` of `lowerLimit`: `FT` or `FL`.",
    "lower_limit_reference": "Source `lowerLimitReference`, as for the upper limit: `MSL`, "
                             "`SFC`, `STD`, `OTHER`; null on some rows (the source gives "
                             "none).",
    "lower_limit_note": "The `INCLUSIVE` or `EXCLUSIVE` annotation on `lowerLimit` [SAA IRD].",
    "lower_ft": MIRROR + "`lower_limit` as a number of feet, as `upper_ft`. Null for `GND` "
                "(the surface).",
    "minimum_limit": "Source `minimumLimit`: \"When specified, the minimum limit overrides the "
                     "lower limit, in those parts of the airspace where the lower limit is "
                     "situated below the minimum limit\" [SAA IRD]. Usually null.",
    "minimum_limit_uom": "The `uom` of `minimumLimit`.",
    "minimum_limit_reference": "Source `minimumLimitReference`.",
    "minimum_limit_note": "The `INCLUSIVE` or `EXCLUSIVE` annotation on `minimumLimit`.",
    "maximum_limit": "Source `maximumLimit`: \"When specified, the maximum limit overrides the "
                     "upper limit, in those parts of the airspace where the upper limit is "
                     "situated below the maximum limit\" [SAA IRD]. Usually null.",
    "maximum_limit_uom": "The `uom` of `maximumLimit`.",
    "maximum_limit_reference": "Source `maximumLimitReference`.",
    "maximum_limit_note": "The `INCLUSIVE` or `EXCLUSIVE` annotation on `maximumLimit`.",
    "horizontal_projection_from": MIRROR + "Set where the volume has no shape of its own and "
                                  "names another airspace in the same file "
                                  "(AirspaceVolumeDependency `HORZ_PROJECTION`): the designator "
                                  "of that airspace, whose shape the row takes.",
    "conditional_exclusion": "Source `conditionalExclusion`: \"If there is a conditional "
                             "exclusion associated with this SAA\" [SAA IRD], `YES` or `NO`.",
    "conditional_exclusion_note": "The annotation that \"will describe the exclusion\" [SAA "
                                  "IRD].",
    "legal_definition_type": "Source `legalDefinitionType`: \"Whether the legal definition is "
                             "generated from the data by a system, or entered by a person\" "
                             "[SAA IRD], `GENERATED` or `HUMAN`.",
    "legal_definition": "The legal definition, the note on the Airspace for "
                        "`legalDefinitionType` [SAA IRD]: the boundary in words, such as "
                        "\"Beginning at lat. 37°12'00\"N ...\".",
    "activity": "Source `activity` of the airspace's usage: \"The primary situation or reason "
                "on the ground or in the air, which may have an impact on air traffic\" [SAA "
                "IRD], such as `MILOPS`.",
    "status_activation": "Source `statusActivation`: \"The activation status of the airspace "
                         "block\" [SAA IRD], such as `AVBL_FOR_ACTIVATION` or `ACTIVE`.",
    "traffic_allowed": "Source `trafficAllowed`: \"The specific users in terms of civil or "
                       "military allowed to use the designated airspace when active\" [SAA "
                       "IRD].",
    "working_hours": "Source `workingHours` of the usage timetables: `H24`, `TIMSH` (by "
                     "timesheet, see `usage`) or `NOTAM`. [SAA IRD]: with no timesheets, "
                     "`NOTAM` means \"other times by NOTAM\"; with timesheets, \"the specified "
                     "times are by NOTAM\".",
    "daylight_savings": "Source `daylightSavings` (usage extension), `YES` or `NO`.",
    "valid_from": "Source `validTime` begin of the Airspace time slice; [SAA IRD]: \"The start "
                  "time for an Airspace BASELINE timeslice must be 09:01\".",
    "usage": MIRROR + "Every AirspaceLayerUsage of the airspace as JSON, element for element: "
             "levels, timetables and timesheets (`day`, `dayTil`, `startTime`, `endTime`, "
             "`timeReference`, `timeOffset`, events). [SAA IRD]: \"If timeReference is not "
             "present, the time is in local time.\"",
    "eff_date": CYCLE.format(how="Added by this mirror; the files carry the AIXM valid times "
                             "instead."),
    "geometry_repaired": MIRROR + "True where a ring was not closed in the source (closed by "
                         "repeating its first point) or the shape was invalid (repaired with "
                         "ST_MakeValid).",
    "geometry": "The volume's horizontal projection, a Polygon or MultiPolygon in OGC:CRS84 as "
                "the files' srsName states. Arcs and circles are turned into vertices by "
                "GDAL's GML reader.",
}

# --- navaids -------------------------------------------------------------------
N = "[NAV layout]"
COLS["navaids"] = {
    "nav_id": f"`NAV_ID`, \"NAVAID Facility Identifier\" {N}.",
    "nav_type": f"`NAV_TYPE`, \"NAVAID Facility Type\" {N}: VOR, VORTAC, VOR/DME, TACAN, DME, "
                "NDB, NDB/DME, VOT (\"A FAA VOR Test Facility\"), FAN MARKER, MARINE NDB and "
                "others the layout lists.",
    "state_code": f"`STATE_CODE`, \"Associated State Post Office Code\" {N}.",
    "city": f"`CITY`, \"NAVAID Associated City Name\" {N}.",
    "country_code": f"`COUNTRY_CODE`, \"Country Post Office Code NAVAID Located\" {N}.",
    "nav_status": f"`NAV_STATUS`, \"Navigation Aid Status\" {N}, such as `OPERATIONAL IFR`, "
                  "`OPERATIONAL RESTRICTED`, `OPERATIONAL VFR ONLY`, `SHUTDOWN`.",
    "name": f"`NAME`, \"Name of NAVAID\" {N}.",
    "state_name": f"`STATE_NAME`, \"Associated State Name\" {N}.",
    "region_code": f"`REGION_CODE`, \"FAA Region responsible for NAVAID\" {N}: AAL Alaska, ACE "
                   "Central, AEA Eastern, AGL Great Lakes, ANE New England, ANM Northwest "
                   "Mountain, ASO Southern, ASW Southwest, AWP Western-Pacific.",
    "country_name": f"`COUNTRY_NAME`, \"Country Name NAVAID Located\" {N}.",
    "fan_marker": f"`FAN_MARKER`, \"Name of FAN MARKER\" {N}.",
    "owner": f"`OWNER`, \"A Concatenation of the NAVAID OWNER CODE - NAVAID OWNER NAME\" {N}.",
    "operator": f"`OPERATOR`, \"A Concatenation of the NAVAID OPERATOR CODE - NAVAID OPERATOR "
                f"NAME\" {N}.",
    "nas_use_flag": f"`NAS_USE_FLAG`, \"Common System Usage (Y or N)\" {N}.",
    "public_use_flag": f"`PUBLIC_USE_FLAG`, \"NAVAID PUBLIC USE (Y or N)\" {N}.",
    "ndb_class_code": f"`NDB_CLASS_CODE`, \"Class of NDB\" {N}, such as `H`, `HH`, `MH`, "
                      "`MHW/LOM`; the layout lists the codes.",
    "oper_hours": f"`OPER_HOURS`, \"HOURS of Operation of NAVAID\" {N}.",
    "high_alt_artcc_id": f"`HIGH_ALT_ARTCC_ID`, \"Identifier of ARTCC with High Altitude "
                         f"Boundary That the NAVAID Falls Within\" {N}.",
    "high_artcc_name": f"`HIGH_ARTCC_NAME`, the name of that ARTCC {N}.",
    "low_alt_artcc_id": f"`LOW_ALT_ARTCC_ID`, \"Identifier of ARTCC with Low Altitude "
                        f"Boundary That the NAVAID Falls Within\" {N}.",
    "low_artcc_name": f"`LOW_ARTCC_NAME`, the name of that ARTCC {N}.",
    "survey_accuracy_code": f"`SURVEY_ACCURACY_CODE`, \"Latitude/Longitude Survey Accuracy\" "
                            f"{N}: 0 unknown, 1 degree, 2 10 minutes, 3 1 minute, 4 10 seconds, "
                            "5 1 second or better, 6 NOS, 7 3rd order triangulation.",
    "tacan_dme_status": f"`TACAN_DME_STATUS`, \"Status of TACAN or DME Equipment\" {N}.",
    "eff_date": CYCLE.format(how="`EFF_DATE`, \"The 28 Day NASR Subscription Effective Date\" "
                             f"{N}, as a DATE."),
    "elev": f"`ELEV`, \"Elevation in Tenth of a Foot (MSL)\" {N}: feet above mean sea level, "
            "to a tenth of a foot (for example 890.6).",
    "mag_varn": f"`MAG_VARN`, \"Magnetic Variation Degrees\" {N}; \"DME, VOT and FM NAVAID "
                "Types do not have MAG VAR. Any value in this column for those NAVAID Types "
                "should be ignored.\"",
    "mag_varn_hemis": f"`MAG_VARN_HEMIS`, \"Magnetic Variation Direction\" {N}, `E` or `W`.",
    "mag_varn_year": f"`MAG_VARN_YEAR`, \"Magnetic Variation Epoch Year\" {N}.",
    "simul_voice_flag": f"`SIMUL_VOICE_FLAG`, \"Simultaneous Voice Feature\" {N}.",
    "pwr_output": f"`PWR_OUTPUT`, \"Power Output (In Watts)\" {N}.",
    "auto_voice_id_flag": f"`AUTO_VOICE_ID_FLAG`, \"Automatic Voice Identification Feature\" "
                          f"{N}.",
    "mnt_cat_code": f"`MNT_CAT_CODE`, \"Monitoring Category\" 1 to 4 {N}; the layout defines "
                    "each.",
    "voice_call": f"`VOICE_CALL`, \"Radio Voice Call (Name) or Trans Signal\" {N}.",
    "chan": f"`CHAN`, \"Channel (TACAN) NAVAID Transmits On\" {N}.",
    "freq": f"`FREQ`, \"Frequency the NAVAID Transmits On (Except TACAN)\" {N}. The layout "
            "gives no unit; measured, NDB values run from about 200 to 530 (kHz range) and VOR, "
            "DME and VOT values from 108.2 to 117.9 (MHz range).",
    "mkr_ident": f"`MKR_IDENT`, \"Transmitted Fan Marker/Marine Radio Beacon Identifier\" {N}.",
    "mkr_shape": f"`MKR_SHAPE`, \"Fan Marker Type (E - ELLIPTICAL)\" {N}.",
    "mkr_brg": f"`MKR_BRG`, \"True Bearing of Major Axis of Fan Marker\" {N}.",
    "alt_code": f"`ALT_CODE`, \"VOR Standard Service Volume\" {N}: H high, L low, T terminal, "
                "VH VOR high, VL VOR low; the layout gives each one's altitudes and range.",
    "dme_ssv": f"`DME_SSV`, \"DME Standard Service Volume\" {N}: H, L, T, DH, DL.",
    "low_nav_on_high_chart_flag": f"`LOW_NAV_ON_HIGH_CHART_FLAG`, \"Low Altitude Facility Used "
                                  f"in High Structure\" {N}.",
    "z_mkr_flag": f"`Z_MKR_FLAG`, \"NAVAID Z Marker Available\" {N}.",
    "fss_id": f"`FSS_ID`, \"Associated/Controlling FSS (IDENT)\" {N}.",
    "fss_name": f"`FSS_NAME`, \"Associated/Controlling FSS (Name)\" {N}.",
    "fss_hours": f"`FSS_HOURS`, \"Hours of Operation of Controlling FSS\" {N}.",
    "notam_id": f"`NOTAM_ID`, \"NOTAM Accountability Code (IDENT)\" {N}.",
    "quad_ident": f"`QUAD_IDENT`, \"Quadrant Identification and Range Leg Bearing (LFR Only)\" "
                  f"{N}.",
    "pitch_flag": f"`PITCH_FLAG`, \"Pitch Flag\" {N}.",
    "catch_flag": f"`CATCH_FLAG`, \"Catch Flag\" {N}.",
    "sua_atcaa_flag": f"`SUA_ATCAA_FLAG`, \"SUA/ATCAA Flag\" {N}.",
    "restriction_flag": f"`RESTRICTION_FLAG`, \"NAVAID Restriction Flag\" {N}.",
    "hiwas_flag": f"`HIWAS_FLAG`, \"HIWAS Flag\" {N}.",
    "remarks": MIRROR + "The navaid's rows of NAV_RMK.csv, nested: `tab_name` (\"NASR table "
               "associated with Remark\"), `ref_col_name` (\"NASR Column name associated with "
               "Remark. Non-specific remarks are identified as GENERAL_REMARK\"), "
               f"`ref_col_seq_no` and `remark` (free text) {N}. Null where it has none.",
    "checkpoints": MIRROR + "The navaid's rows of NAV_CKPT.csv (VOR receiver checkpoints), "
                   "nested: `air_gnd_code` (\"A=AIR, G=GROUND, G1=GROUND ONE\"), `brg` "
                   "(\"Bearing of Checkpoint\"), `altitude` (\"Altitude Only When Checkpoint "
                   "is in Air\"), `chk_desc`, `arpt_id` and `state_chk_code` "
                   f"{N}. Null where it has none.",
    "geometry": "The navaid's position, a Point from `LONG_DECIMAL` and `LAT_DECIMAL` in "
                "WGS84 (OGC:CRS84): \"All US coordinate information provided currently "
                "references WGS84\" [CSV README]. The degree, minute, second and hemisphere "
                "columns it repeats are dropped.",
}
for part, label in (("deg", "Degrees"), ("min", "Minutes"), ("sec", "Seconds"),
                    ("hemis", "Hemisphere"), ("decimal", "in Decimal Format")):
    for axis, word in (("lat", "Latitude"), ("long", "Longitude")):
        COLS["navaids"][f"tacan_dme_{axis}_{part}"] = (
            f"`TACAN_DME_{axis.upper()}_{part.upper()}`, \"{word} {label} of TACAN Portion of "
            f"VORTAC when TACAN is not sited with VOR\" {N}.")

# --- fixes ---------------------------------------------------------------------
F = "[FIX layout]"
COLS["fixes"] = {
    "fix_id": f"`FIX_ID`, \"Fixed Geographical Position Identifier\" {F}.",
    "icao_region_code": f"`ICAO_REGION_CODE`, \"International Civil Aviation Organization "
                        "(ICAO) Code. In General, the First Letter of an ICAO Code refers to "
                        f"the Country. The Second Letter discerns the Region within the "
                        f"Country.\" {F} With `fix_id`, the unique key.",
    "state_code": f"`STATE_CODE`, \"Associated State Post Office Code\" {F}.",
    "country_code": f"`COUNTRY_CODE`, \"Country Post Office Code\" {F}.",
    "fix_id_old": f"`FIX_ID_OLD`, \"Previous Name(s) of the Fix before It was Renamed\" {F}.",
    "charting_remark": f"`CHARTING_REMARK`, \"Charting Information\" {F}.",
    "fix_use_code": f"`FIX_USE_CODE`, \"FIX Type\" {F}: CN computer navigation fix, MR "
                    "military reporting point, MW military waypoint, NRS NRS waypoint, RADAR, "
                    "RP reporting point, VFR VFR waypoint, WP waypoint.",
    "artcc_id_high": f"`ARTCC_ID_HIGH`, \"Denotes High ARTCC Area Of Jurisdiction\" {F}.",
    "artcc_id_low": f"`ARTCC_ID_LOW`, \"Denotes Low ARTCC Area Of Jurisdiction\" {F}.",
    "pitch_flag": f"`PITCH_FLAG`, \"Pitch (Y = YES or N = NO)\" {F}.",
    "catch_flag": f"`CATCH_FLAG`, \"Catch (Y = YES or N = NO)\" {F}.",
    "sua_atcaa_flag": f"`SUA_ATCAA_FLAG`, \"SUA/ATCAA (Y = YES or N = NO)\" {F}.",
    "min_recep_alt": f"`MIN_RECEP_ALT`, \"Fix Minimum Reception Altitude (MRA)\" {F}.",
    "compulsory": f"`COMPULSORY`, \"Compulsory FIX identified as HIGH or LOW or LOW/HIGH. Null "
                  f"in this field identifies Non-Compulsory FIX.\" {F}",
    "charts": f"`CHARTS`, \"Concatenated list of the information found in the FIX_CHRT file "
              f"separated by a comma\" {F}.",
    "eff_date": CYCLE.format(how="`EFF_DATE`, \"The 28 Day NASR Subscription Effective Date\" "
                             f"{F}, as a DATE."),
    "navaid_radials": MIRROR + "The fix's rows of FIX_NAV.csv, nested: `nav_id` (\"NAVAID "
                      "Identifier\"), `nav_type`, `bearing` (\"Bearing, Radial, Direction or "
                      "Course depending on Facility Type\") and `distance` (\"DME Distance from "
                      f"Facility\") {F}. Null where it has none.",
    "charting_types": MIRROR + "The fix's rows of FIX_CHRT.csv as a list: "
                      f"`CHARTING_TYPE_DESC`, \"Chart on Which Fix Is To Be Depicted\" {F}.",
    "geometry": "The fix's position, a Point from `LONG_DECIMAL` and `LAT_DECIMAL` in WGS84 "
                "(OGC:CRS84) [CSV README]. The degree, minute, second and hemisphere columns "
                "it repeats are dropped.",
}

for _c in COLS.values():
    _c["bbox"] = (MIRROR + "The feature's bounding box (GeoParquet 1.1 covering), for fast "
                  "spatial filters.")

# Columns carried into the PMTiles: enough for the styles and a useful popup.
TILE_COLUMNS = {
    "class-airspace": ["ident", "name", "class", "local_type", "upper_desc", "upper_val",
                       "upper_code", "lower_val", "lower_code", "wkhr_code"],
    "special-use-airspace": ["designator", "name", "sua_type", "operation", "upper_limit",
                             "upper_limit_uom", "upper_limit_reference", "lower_limit",
                             "lower_limit_uom", "lower_limit_reference", "lower_ft",
                             "working_hours"],
    "navaids": ["nav_id", "nav_type", "name", "nav_status", "freq", "chan", "public_use_flag"],
    "fixes": ["fix_id", "fix_use_code", "compulsory", "artcc_id_low"],
}
