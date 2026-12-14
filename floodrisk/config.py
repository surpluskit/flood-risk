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
