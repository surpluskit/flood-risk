"""Settings. The study area ("locale") comes from one settings file in locales/; the rest are
the method's constants, the same everywhere.

Which locale: the FLOODRISK_LOCALE environment variable, either a name ("ludlow" means
locales/ludlow.toml) or a path to a .toml file. Unset means the Lake Wallenpaupack pilot.
scripts/run_locale.py sets it for you.

A locale file needs only a name, a place name, a bounding box and a reference point. The rest
(terrain box, map projection, rain gauges, stream gauges, historic floods...) is worked out from
national datasets by scripts/00_setup_locale.py and saved as locale_settings.json next to the
results; anything given under [derived] in the locale file wins over what step 00 works out.
The two calibration settings come from [calibration] in the file, else from step 30's
calibration_summary.json, else the textbook values (1.0).
"""
import json
import math
import os
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def locale_path(name=None):
    """The settings file for a locale name or path (default: FLOODRISK_LOCALE, else the pilot)."""
    name = name or os.environ.get("FLOODRISK_LOCALE") or "wallenpaupack"
    p = Path(name)
    if p.suffix == ".toml":
        return p if p.is_absolute() else (Path.cwd() / p)
    return ROOT / "locales" / f"{name}.toml"


LOCALE_FILE = locale_path()
LOCALE = tomllib.loads(LOCALE_FILE.read_text(encoding="utf-8"))
NAME = LOCALE["name"]
assert re.fullmatch(r"[a-z0-9_]+", NAME), "a locale name is lower-case letters, digits and _ only"
PLACE = LOCALE["place"]                                  # "Lake Wallenpaupack"
PLACE_LONG = LOCALE.get("place_long", PLACE)
PILOT = NAME == "wallenpaupack"

# Where results go (paths relative to the repository root; the scripts are run from there)
_out = {"processed": f"data/locales/{NAME}/processed", "raw": f"data/locales/{NAME}/raw",
        "figures": f"docs/locales/{NAME}/figures", "map": f"docs/locales/{NAME}/map",
        "report": f"docs/locales/{NAME}/REPORT.md"} | LOCALE.get("outputs", {})
PROCESSED, RAW, FIGURES, MAP_DIR, REPORT = (Path(_out[k]) for k in ("processed", "raw", "figures", "map", "report"))

# The study area as a rectangle: (west, south, east, north) in degrees.
BBOX = tuple(LOCALE["bbox"])
assert BBOX[0] < BBOX[2] and BBOX[1] < BBOX[3], "bbox is west, south, east, north"

# A reference point (a town in the area): marked on the maps; distances to rain gauges are measured from it
_ref = LOCALE["reference_point"]
REF_NAME = _ref["name"]
REF_STATE = _ref.get("state", "")
REF_POINT = (float(_ref["lon"]), float(_ref["lat"]))
REF_SLUG = re.sub(r"[^a-z0-9]+", "_", REF_NAME.lower()).strip("_")
KM_FROM_REF = f"km_from_{REF_SLUG}"                      # column name in the rain gauge tables
ATLAS14 = f"atlas14_{REF_SLUG}"                          # NOAA Atlas 14 files: {ATLAS14}.csv, _upper, _lower

# State data used in place of national data where a state publishes more (only "penndot" so far)
STATE_DATA = LOCALE.get("state_data", {}).get("source")
SIZE_ASSUMED = STATE_DATA is None      # no culvert records: every pipe is sized by a design rule
INSPECTORS = "PennDOT's" if STATE_DATA == "penndot" else "the NBI's"   # whose bridge ratings, in figure text
# How the structures are labelled in tables, maps and the report
# and the names of two columns: the structure's id in its source, and "the inspectors flag it"
if STATE_DATA == "penndot":
    CULVERT_LABEL, BRIDGE_LABEL, STRUCTURE_SOURCE = "PennDOT culvert", "PennDOT bridge", "PennDOT"
    ID_COL, FLAGS_COL = "penndot_id", "penndot_flags"
else:
    CULVERT_LABEL, BRIDGE_LABEL, STRUCTURE_SOURCE = "Culvert (size assumed)", "NBI bridge", "the National Bridge Inventory"
    ID_COL, FLAGS_COL = "structure_id", "inspection_flags"

# ------------------------------------------------------------------ settings worked out by step 00
LOCALE_SETTINGS = PROCESSED / "locale_settings.json"
_derived = json.loads(LOCALE_SETTINGS.read_text()) if LOCALE_SETTINGS.exists() else {}
_derived |= LOCALE.get("derived", {})


def _need(key):
    if key not in _derived:
        raise KeyError(f"'{key}' is not set for locale {NAME}: run scripts/00_setup_locale.py first "
                       f"(or give it under [derived] in {LOCALE_FILE.name})")
    return _derived[key]


def _utm_for(lon, lat):
    """The NAD83 UTM zone (EPSG:269xx) of a point in the lower 48 states."""
    return f"EPSG:{26900 + int(math.floor((lon + 180) / 6)) + 1}"


def record_setting(key, value):
    """Save a value a step worked out (e.g. which NBI year was used) into locale_settings.json."""
    d = json.loads(LOCALE_SETTINGS.read_text()) if LOCALE_SETTINGS.exists() else {}
    d[key] = value
    LOCALE_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    LOCALE_SETTINGS.write_text(json.dumps(d, indent=2) + "\n")


# States the area touches (for state-by-state national files such as the NBI)
STATES = list(LOCALE.get("states") or _derived.get("states") or ([REF_STATE] if REF_STATE else []))
NBI_YEAR = _derived.get("nbi_year")

# A wider rectangle used ONLY for terrain. Water flowing into the area starts outside it, so the
# terrain must cover the whole watershed or catchment sizes come out too small.
TERRAIN_BBOX = tuple(_derived.get("terrain_bbox", BBOX))
# The projected map system used for measuring in metres (UTM, NAD83)
UTM = _derived.get("utm", _utm_for((BBOX[0] + BBOX[2]) / 2, (BBOX[1] + BBOX[3]) / 2))
CELL_M = 10          # terrain grid cell size in metres

# NOAA rain gauges near the area: station id -> (name, longitude, latitude)
RAIN_STATIONS = {r["id"]: (r["name"], r["lon"], r["lat"]) for r in _derived.get("rain_stations", [])}

# The large water body the study is about. Its level is reported hour by hour.
# It is treated as a MANAGED reservoir: the model holds all inflow (no release),
# because what the operator would release is a decision, not physics.
MAIN_LAKE = LOCALE.get("main_lake") or _derived.get("main_lake", "")
MAIN_LAKE_OPERATOR = LOCALE.get("main_lake_operator", "the lake's owner or operator")
# A reservoir run by a dam operator (the pilot) is modelled holding the whole flood back: the upper
# bound on its rise, with nothing passed downstream. Any other main lake spills over its outlet like
# every other pond (set main_lake_holds = true in the locale file to treat it as a held reservoir).
MAIN_LAKE_HOLDS = bool(LOCALE.get("main_lake_holds", "main_lake_operator" in LOCALE))

# Presentation choices for the figures, and short notes that only make sense for one area
# (both optional; [figures] and [notes] in the locale file)
FIGURE_CHOICES = LOCALE.get("figures", {})
NOTES = LOCALE.get("notes", {})

# Unit conversions
MM_PER_INCH = 25.4
FT_PER_M = 3.28084

# ---------------------------------------------------------------- Stage 4 settings

# Flood routing ("tuning knobs" to be checked against measured floods in Stage 8)
ROUTE_STEP_MIN = 5            # time step of the flood simulation, minutes
CHANNEL_ROUGHNESS = 0.05      # Manning's n inside the banks (rough, bouldery streams)
VALLEY_ROUGHNESS = 0.10       # Manning's n over the valley floor (woods and brush)
# Channel size from catchment size (Bieger et al. 2015, fitted to streams across the US):
BANKFULL_WIDTH = (2.70, 0.352)   # width (m) = a * catchment(km2)^b
BANKFULL_DEPTH = (0.30, 0.213)   # bank height (m) = a * catchment(km2)^b
LAKE_MIN_HA = 4               # ponds smaller than this (10 acres) are not modelled one by one
WEIR_COEF = 1.7               # spillway formula: outflow = coef * width * depth^1.5  (metric)

# Storm types. A real storm has a footprint: heaviest at its centre, fading
# outward. Small thunderstorm cells are short and local; big storms are long
# and cover everything.
#   hours          how long the storm lasts
#   half_radius_km distance from the centre at which the rain depth has halved
#                  (None = the same rain over the whole region)
STORM_TYPES = {
    "one_valley":      dict(label="One-valley storm (a single thunderstorm cell)", hours=3, half_radius_km=5),
    "several_valleys": dict(label="Several-valley storm (a cluster of cells)", hours=6, half_radius_km=12),
    "region":          dict(label="Region-wide storm (e.g. a tropical remnant)", hours=24, half_radius_km=None),
}
PLACEMENT_SPACING_KM = 2.5    # the "worst placement" search tries a storm centre every 2.5 km

# ---------------------------------------------------------------- Stage 5 settings
# Erosive force. Water weighs 9,810 N per m3; stone (quartz sandstone) is 2.65 times as dense.
WATER_DENSITY, STONE_DENSITY, GRAVITY = 1000.0, 2650.0, 9.81
MAX_FROUDE = 1.0      # natural channels rarely carry flow faster than "critical" (Froude 1; Grant 1997)
BANK_SHEAR_SHARE = 0.75   # force on a bank as a share of the force on the bed (Lane 1955, trapezoidal channel)
BANK_STRIP_M = 15         # the banks: ground within 15 m of the stream line
FLOODPLAIN_MAX_M = 150    # the floodplain looked at: out to half the flood width, at most 150 m

# Stream power classes (watts per m2 of flooded width), from what large floods actually did
# to 531 reaches in the 2013 Colorado Front Range flood (Yochum et al. 2017, Geomorphology 292):
#   above 230: substantial channel widening becomes credible
#   above 480: avulsions (the stream jumps course), braiding, loss of road embankments
#   above 700: eroded banks very likely
STREAM_POWER_CLASSES = [(0, "Low"), (230, "Widening likely"), (480, "Major: road fills at risk"),
                        (700, "Severe: banks very likely torn out")]

# ---------------------------------------------------------------- Stage 5 settings: El Niño and La Niña
# The tropical Pacific swings between warm (El Niño) and cool (La Niña) phases every 2-7 years.
# Phases are set from the Niño 3.4 sea-surface temperature anomaly (NOAA's Oceanic Niño Index,
# a 3-month average), at its peak between August and February: the months when it steers the
# Atlantic hurricane season and the winter storm track over the eastern US.
# (label, lowest peak anomaly in C, highest). NOAA's own thresholds are 0.5 (an event) and
# 1.5 (strong). "Super" El Niño is the usual name for events at 2.0 or more (1982-83, 1997-98
# and 2015-16 in the official record; 2023-24 peaked just short, at 1.99). Only one La Niña has
# reached -2.0 (1973-74, at -2.04), so a "super" La Niña here means NOAA's strong class,
# -1.5 or below (1973-74, 1988-89, 2007-08, 2010-11...).
ENSO_PHASES = [
    ("Super La Niña", -99.0, -1.5),
    ("La Niña", -1.5, -0.5),
    ("Neutral", -0.5, 0.5),
    ("El Niño", 0.5, 2.0),
    ("Super El Niño", 2.0, 99.0),
]
ENSO_MIN_SEASONS = 5      # NOAA: an event needs 5 overlapping 3-month seasons past +/-0.5 C
# An "ENSO year" runs June to May: summer and autumn, when an event grows and governs the
# hurricane season, then the winter and spring when it peaks and fades.
ENSO_YEAR_START_MONTH = 6
# Long, mostly natural stream gauges used to check the rain result against floods
# (step 00 picks them: the longest records whose floods dams have not changed). The first is the
# one the figures show.
ENSO_FLOW_GAUGES = {g["site"]: g["name"] for g in _derived.get("enso_flow_gauges", [])}
ENSO_FLOW_SHORT = {g["site"]: g.get("short", g["name"]) for g in _derived.get("enso_flow_gauges", [])}
_main = (_derived.get("enso_flow_gauges") or [{"site": "", "name": "", "short": ""}])[0]
ENSO_MAIN_SITE = _main["site"]                            # "01431500"
ENSO_MAIN_SHORT = _main.get("short", _main["name"])       # "Lackawaxen River at Hawley"
ENSO_MAIN_CHART = _main.get("chart", ENSO_MAIN_SHORT)     # shorter, for a chart axis
ENSO_MAIN_TOWN = re.split(r" (?:at|near|above|below) ", ENSO_MAIN_SHORT)[-1]        # "Hawley"
ENSO_MAIN_SLUG = re.sub(r"[^a-z0-9]+", "_", ENSO_MAIN_TOWN.lower()).strip("_")      # "hawley"
# Rain gauges: every NOAA gauge this close to the reference point with this many years. One gauge sees only
# 3 super El Niños, so gauges across the region are pooled (each against its own typical year).
ENSO_RAIN_RADIUS_KM = 60
ENSO_RAIN_MIN_YEARS = 40

# ---------------------------------------------------------------- Stage 6 settings: road crossings
# Culverts (FHWA HDS-5, 2012). PennDOT's pipe records give size, length and depth below the road,
# but their material codes are not published with the data, so every pipe is treated alike:
# corrugated metal (the commonest pipe on rural Pennsylvania roads), entrance with a headwall.
# ASSUMPTION, recorded in culvert_capacity.csv (pipe_material_assumed) and structures_summary.json.
# A concrete pipe would carry more wherever friction along the pipe limits the flow.
PIPE_MATERIAL_ASSUMED = ("corrugated metal with headwall (assumed: PennDOT material code not decoded)"
                         if STATE_DATA == "penndot" else "corrugated metal with headwall (assumed: no pipe records)")
PIPE_ROUGHNESS = 0.024        # Manning's n, corrugated metal (concrete would be 0.012)
PIPE_ENTRANCE_LOSS = 0.5      # ke, corrugated metal pipe in a headwall (HDS-5 entrance loss table)
PIPE_DEFAULT_LENGTH_FT = 40   # where PennDOT's length is missing or under 20 ft
ROAD_WEIR_COEF = 2.9          # Cw, flow over a paved road embankment (HDS-5, cfs per ft^1.5 per ft)
ROAD_PROFILE_M = 150          # road height is read from the terrain this far each side of the crossing
ROAD_PROFILE_STEP_M = 5
ROAD_NEIGHBOUR_M = 300        # the road's direction comes from other pipes on the same route this close
# Depth of water over the road at the flood peak, in bands for comparing crossings.
# THESE BANDS ARE SCREENING CHOICES MADE FOR THIS PROJECT, NOT ENGINEERING STANDARDS OR DESIGN
# CRITERIA, and they do not predict damage at any one crossing. Background only: pavement protects
# the top of a fill, and damage tends to start where the water pours down its downstream face,
# growing with depth and duration (Clopper and Chen 1988, FHWA-RD-88-181). The US National Weather
# Service warns that 6 inches of moving water can stall and push a car and 1 foot can float many.
CROSSING_CLASSES = [
    "Carries the flood",                              # water stays below the top of the pipe
    "Water ponds against the road fill",              # pipe under pressure, road still dry
    "Water over the road, under 6 in",
    "Water over the road, 6 in to 1 ft",
    "Water over the road, over 1 ft",
]
OVERTOP_DEPTHS_FT = (0.5, 1.0)  # the boundaries between the last three classes
# Culverts where no state records exist (every area but the pilot). There is no national inventory
# of road pipes, so every place a road crosses a stream that the National Bridge Inventory does not
# list is given the pipe a designer following common US practice would have chosen for it: the
# smallest standard pipe that passes the design flood with the water at the pipe's mouth no higher
# than CULVERT_DESIGN_HW_D times the pipe's height (inlet control, HDS-5), sized on the model's own
# (calibrated) flows. Design floods by road class follow the usual pattern of state drainage manuals
# (bigger roads, rarer floods), but THEY ARE SCREENING ASSUMPTIONS, NOT ANY AGENCY'S STANDARD: real
# pipes may be older, smaller, blocked or bigger. Every such crossing is marked "size assumed".
CULVERT_DESIGN_YEARS = {"motorway": 100, "trunk": 50, "primary": 50, "secondary": 25, "tertiary": 25}
CULVERT_DESIGN_YEARS_OTHER = 10          # residential, unclassified, service and other local roads
CULVERT_DESIGN_HW_D = 1.2
# Standard round pipe sizes (inches). Bigger openings: concrete box, 6 ft high, widened in 2 ft steps.
STANDARD_PIPES_IN = [15, 18, 24, 30, 36, 42, 48, 54, 60, 66, 72, 84, 96, 108, 120]
BOX_HEIGHT_IN, BOX_WIDTH_STEP_IN, BOX_MAX_WIDTH_IN = 72, 24, 480
# Bridges: the model flags a bridge where the 100-year flood is at least this many times wider
# than the bridge and carries the power that took out road fills in Colorado (480 W/m2, Stage 5).
BRIDGE_SQUEEZE = 2.0

# ---------------------------------------------------------------- Stage 7 settings: roads and houses
# Buildings and roads: Overture Maps (national open data on Amazon S3). Pin the release for repeatability.
# Overture keeps only its last two or so releases online: step 22 uses this one while it can, else the
# newest, and records which it used.
OVERTURE_PINNED = "2026-11-18.0"
OVERTURE_RELEASE = _derived.get("overture_release", OVERTURE_PINNED)
STAGE7_STORMS = (100, 500)    # lakes were routed for these two (Stage 4)
STREAM_MIN_KM2 = 0.10         # a channel "starts" once 0.10 km2 (25 acres) drains to it (as in Stage 2)
MIN_BUILDING_M2 = 50          # outlines smaller than this (540 sq ft: sheds, small garages) are not counted
# These distances and margins are SCREENING CHOICES MADE FOR THIS PROJECT, not engineering standards.
EDGE_MARGIN_M = 0.3           # "at the flood's edge": ground within 1 ft above the water (terrain is not exact)
BANK_ZONE_M = 15              # "at the bank": within this distance of the bank top (half the channel width
                              # + this, from the stream line), on ground no more than BANK_ZONE_RISE_M above the flood
BANK_ZONE_RISE_M = 1.0
BUILDING_FAIL_WM2 = 700       # stream power at which eroded banks are very likely (Yochum et al. 2017)
ROAD_FILL_FAIL_WM2 = 480      # stream power at which road fills were lost (Yochum et al. 2017)
BREACH_REACH_M = 1000         # how far below a crossing with over 1 ft of water over the road to flag buildings
ROAD_SAMPLE_M = 10            # roads are checked every 10 m
CROSSING_SNAP_M = 40          # a road/stream crossing is matched to a recorded culvert or bridge this close
CROSSING_ZONE_M = 50          # road within this distance of a crossing is judged by the crossing, not the terrain
BUILDING_ROAD_M = 200         # a building is served by the nearest drivable road within this distance
NOT_DRIVABLE = ("footway", "path", "steps", "cycleway", "pedestrian", "bridleway")
MAJOR_ROADS = ("motorway", "trunk", "primary")   # unknown crossings on these are not estimated from state-road pipes
ON_STREAM_LINE_M = 10         # road points this close to a stream line running the same way are not judged

# ---------------------------------------------------------------- Stage 8 settings: check against history
# Every USGS gauge with a flood-peak record in this box is used (the study area, its watershed and
# the hills around it), so the model is checked against more than the few gauges inside it.
HISTORY_BBOX = tuple(_derived.get("history_bbox", TERRAIN_BBOX))
HISTORY_RAIN_RADIUS_KM = 50
# The historic floods (step 00 finds the biggest rain floods that most gauges here felt):
# (first day, last day of the window looked at, what happened). Each window starts a few days
# before the storms so the ground's wetness is known, and runs on a week or more after them so
# the flood's whole volume passes the gauges.
_events = _derived.get("history_events", [])
HISTORY_EVENTS = {e["id"]: (*e["window"], e["story"]) for e in _events}
# The storm that made each flood: (first and last day of its rain as the gauges report it;
# most read their gauge at 7-8 am, so a day's figure is mostly the previous day's rain).
HISTORY_STORMS = {e["id"]: (*e["storm"], e["storm_story"]) for e in _events}
# Gauges below a dam: their floods are set by the operator, whatever USGS's codes say.
HISTORY_BELOW_DAM = tuple(_derived.get("history_below_dam", []))
# The gauge checked flood by flood (step 27): its whole catchment in the model, a flood record,
# and a rain gauge beside it. Chosen by step 26 unless the locale file names one.
CHECK_GAUGE = _derived.get("check_gauge") or {}
_cg_file = PROCESSED / "check_gauge.json"                 # step 26's choice
if not CHECK_GAUGE and _cg_file.exists():
    CHECK_GAUGE = json.loads(_cg_file.read_text())
CHECK_SITE = CHECK_GAUGE.get("site")                       # "01431680"
CHECK_NAME = CHECK_GAUGE.get("name", "")                   # "Mill Brook"
CHECK_RAIN = CHECK_GAUGE.get("rain_station")               # "USC00366762"
CHECK_RAIN_NAME = CHECK_GAUGE.get("rain_name", "")         # "Paupack 1 WSW"
CHECK_SLUG = re.sub(r"[^a-z0-9]", "", CHECK_NAME.lower())               # file names: "millbrook"
CHECK_KEY = re.sub(r"[^a-z0-9]+", "_", CHECK_NAME.lower()).strip("_")   # summary keys: "mill_brook"
# Rain gauges this close to the reference point give the storm's rain over the modelled area.
HISTORY_AREA_RAIN_KM = 30
# Fewer years than this at a gauge and no 100-year flood is estimated there.
FREQ_MIN_YEARS = 15

# ---------------------------------------------------------------- Calibration: rain floods and snow floods
# Each yearly flood at a gauge is typed by the snow on the ground at the nearest NOAA stations
# (GHCN-Daily snow depth) on the peak day and the days before it (step 29).
SNOW_STATION_KM = 25          # snow stations this close to a gauge are used (up to 3, nearest first)
SNOW_LOOKBACK_DAYS = 3        # snow on the ground on the peak day or up to 3 days before
SNOW_MIN_IN = 1.0             # this much snow (median of the stations) makes it a snowmelt/rain-on-snow flood

# The two calibrated settings (step 30 fits them; 1.0 = textbook TR-55, as used through Stage 8).
#   RUNOFF_STORAGE_FACTOR   x the Curve Number's storage S: how much rain the ground soaks up
#   RESPONSE_TIME_FACTOR    x the lag and time of concentration: how slowly a catchment responds
# From the locale file's [calibration], else step 30's result, else textbook.
_cal_file = PROCESSED / "calibration_summary.json"
_cal = json.loads(_cal_file.read_text()) if _cal_file.exists() else {}
_cal = {"runoff_storage_factor": _cal.get("use_storage_factor", 1.0),
        "response_time_factor": _cal.get("use_response_factor", 1.0)} | LOCALE.get("calibration", {})
if os.environ.get("FLOODRISK_TEXTBOOK"):          # step 30's first pass: textbook settings
    _cal = {"runoff_storage_factor": 1.0, "response_time_factor": 1.0}
RUNOFF_STORAGE_FACTOR = float(_cal["runoff_storage_factor"])
RESPONSE_TIME_FACTOR = float(_cal["response_time_factor"])
CALIBRATED = RUNOFF_STORAGE_FACTOR != 1.0 or RESPONSE_TIME_FACTOR != 1.0


def flow_note(where="", tail=""):
    """The first note of the Stage 6 and 7 summaries: how far the flows have been checked.

    where: added after the small-stream clause (", where most crossings are"); tail: the closing advice."""
    if PILOT:
        return ("Flows are calibrated to the region's gauged rain floods (step 30): within the gauges' scatter "
                f"(about 1.4x either way) for 5-300 sq mi, extrapolated below 5 sq mi{where}. {tail}")
    freq = PROCESSED / "flood_frequency.csv"
    if CALIBRATED and freq.exists():
        from floodrisk.history import gauged_bands
        _, fit = gauged_bands(PROCESSED)
        lo, hi = fit[0][0], fit[-1][1]
        return (f"Flows are calibrated to the region's gauged rain floods (step 30) for {lo:g}-{hi:g} sq mi, the "
                f"gauges' range, and extrapolated below {lo:g} sq mi{where}. {tail}")
    return f"Flows use the textbook runoff settings: not yet checked against stream gauges. {tail}"
