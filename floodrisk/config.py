"""Settings for the study area. Change these to study a different place."""

# The study area as a rectangle: (west, south, east, north) in degrees.
# This box covers all of Lake Wallenpaupack (Pike + Wayne counties, PA)
# and the hills that drain into it.
BBOX = (-75.42, 41.28, -75.08, 41.50)

# A wider rectangle used ONLY for terrain. Water flowing into the lake starts
# well outside the study area, so the terrain must cover the lake's whole
# watershed or catchment sizes come out too small.
TERRAIN_BBOX = (-75.56, 41.13, -75.05, 41.52)

# The projected map system used for measuring in metres (UTM zone 18 North)
UTM = "EPSG:26918"
CELL_M = 10          # terrain grid cell size in metres

# A reference point: Tafton, PA (longitude, latitude)
TAFTON = (-75.1877, 41.3987)

# NOAA rain gauges near the lake: station id -> (name, longitude, latitude)
RAIN_STATIONS = {
    "USC00363758": ("Hawley 1 E", -75.1653, 41.4764),        # 1897-2017
    "USC00366762": ("Paupack 1 WSW", -75.2333, 41.4000),     # 1926-2000
    "USC00367186": ("Prompton Dam", -75.3303, 41.5889),      # 1968-today
}

# Unit conversions
MM_PER_INCH = 25.4
FT_PER_M = 3.28084

# ---------------------------------------------------------------- Stage 4 settings
# The large water body the study is about. Its level is reported hour by hour.
# It is treated as a MANAGED reservoir: the model holds all inflow (no release),
# because what the operator would release is a decision, not physics.
MAIN_LAKE = "Lake Wallenpaupack"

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
# Atlantic hurricane season and the winter storm track over Pennsylvania.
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
# Long, mostly natural stream gauges used to check the rain result against floods.
# (Wallenpaupack Creek at Wilsonville is left out: the dam has controlled it since 1926.)
ENSO_FLOW_GAUGES = {
    "01431500": "Lackawaxen River at Hawley (290 sq mi)",
    "01431000": "Middle Creek near Hawley (78 sq mi)",
    "01430500": "Lackawaxen River at West Hawley (206 sq mi)",
}
# Rain gauges: every NOAA gauge this close to Tafton with this many years. One gauge sees only
# 3 super El Niños, so gauges across the region are pooled (each against its own typical year).
ENSO_RAIN_RADIUS_KM = 60
ENSO_RAIN_MIN_YEARS = 40

# ---------------------------------------------------------------- Stage 6 settings: road crossings
# Culverts (FHWA HDS-5, 2012). PennDOT's pipe records give size, length and depth below the road,
# but their material codes are not published with the data, so every pipe is treated alike:
# corrugated metal (the commonest pipe on rural Pennsylvania roads), entrance with a headwall.
# ASSUMPTION, recorded in culvert_capacity.csv (pipe_material_assumed) and structures_summary.json.
# A concrete pipe would carry more wherever friction along the pipe limits the flow.
PIPE_MATERIAL_ASSUMED = "corrugated metal with headwall (assumed: PennDOT material code not decoded)"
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
# Bridges: the model flags a bridge where the 100-year flood is at least this many times wider
# than the bridge and carries the power that took out road fills in Colorado (480 W/m2, Stage 5).
BRIDGE_SQUEEZE = 2.0

# ---------------------------------------------------------------- Stage 7 settings: roads and houses
# Buildings and roads: Overture Maps (national open data on Amazon S3). Pin the release for repeatability.
OVERTURE_RELEASE = "2026-11-18.0"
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
CROSSING_SNAP_M = 40          # a road/stream crossing is matched to a PennDOT culvert or bridge this close
CROSSING_ZONE_M = 50          # road within this distance of a crossing is judged by the crossing, not the terrain
BUILDING_ROAD_M = 200         # a building is served by the nearest drivable road within this distance
NOT_DRIVABLE = ("footway", "path", "steps", "cycleway", "pedestrian", "bridleway")
MAJOR_ROADS = ("motorway", "trunk", "primary")   # unknown crossings on these are not estimated from state-road pipes
ON_STREAM_LINE_M = 10         # road points this close to a stream line running the same way are not judged

# ---------------------------------------------------------------- Stage 8 settings: check against history
# Every USGS gauge with a flood-peak record in this box is used (the Lackawaxen basin upstream of
# Hawley, and the hills around it), so the model is checked against more than the few gauges inside it.
HISTORY_BBOX = (-75.60, 41.10, -75.00, 41.70)
HISTORY_RAIN_RADIUS_KM = 50
# The three historic floods: (first day, last day of the window looked at, what happened).
# Each window starts a few days before the storms so the ground's wetness is known, and runs on
# a week or more after them so the flood's whole volume passes the gauges.
HISTORY_EVENTS = {
    "1955": ("1955-08-08", "1955-08-31", "Hurricanes Connie (Aug 12-13) and Diane (Aug 18-19)"),
    "2004": ("2004-09-05", "2004-09-30", "Remnants of Frances (Sep 8-9) and Ivan (Sep 17-18)"),
    "2006": ("2006-06-18", "2006-07-10", "Stalled front, June 23-28"),
}
# The storm that made each flood: (event, first and last day of its rain as the gauges report it;
# most read their gauge at 7-8 am, so a day's figure is mostly the previous day's rain).
HISTORY_STORMS = {
    "1955": ("1955-08-18", "1955-08-19", "Diane, a week after Connie had soaked the ground"),
    "2004": ("2004-09-17", "2004-09-19", "Ivan, nine days after Frances"),
    "2006": ("2006-06-24", "2006-06-29", "Five days of rain on a stalled front"),
}
# Gauges below the Lake Wallenpaupack dam and power plant: their floods are set by the operator.
HISTORY_BELOW_DAM = ("01432055", "01432110")
# Rain gauges this close to Tafton give the storm's rain over the modelled area.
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
RUNOFF_STORAGE_FACTOR = 1.25  # x the Curve Number's storage S: how much rain the ground soaks up
RESPONSE_TIME_FACTOR = 6.5    # x the lag and time of concentration: how slowly a catchment responds
