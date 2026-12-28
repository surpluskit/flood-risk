"""Curve Numbers: how much rain runs off each kind of ground.

The "Curve Number" (CN) is the US Soil Conservation Service's 0-100 score for
a patch of ground. Low CN = rain soaks in (sandy forest). High CN = rain runs
off (pavement, clay, water). It depends on two things:

  LAND COVER  what is on the surface (forest, grass, buildings, ...)
  SOIL GROUP  how fast the soil soaks up water:
                A = fast (sand, gravel)   B = moderate
                C = slow                  D = very slow (clay, shallow rock, wet)

Values below follow the SCS TR-55 tables (average moisture conditions),
matched to the land-cover classes of the ESA WorldCover satellite map.
These are the main "tuning knobs" of the runoff model.
"""

# land-cover code: (name, CN for soil A, B, C, D)
CURVE_NUMBERS = {
    10: ("Tree cover",         36, 60, 73, 79),   # woods, fair condition
    20: ("Shrubland",          35, 56, 70, 77),   # brush, fair
    30: ("Grassland",          49, 69, 79, 84),   # pasture or lawn, fair
    40: ("Cropland",           67, 78, 85, 89),   # row crops, good
    50: ("Built-up",           89, 92, 94, 95),   # roofs and pavement
    60: ("Bare ground",        77, 86, 91, 94),
    70: ("Snow and ice",       98, 98, 98, 98),
    80: ("Open water",         98, 98, 98, 98),   # rain on water all "runs off"
    90: ("Wetland",            90, 90, 90, 90),   # already saturated
    95: ("Mangroves",          90, 90, 90, 90),
    100: ("Moss and lichen",   77, 86, 91, 94),
}

# Soil groups as stored in our soil grid
SOIL_CODES = {"A": 1, "B": 2, "C": 3, "D": 4}
UNKNOWN_SOIL = 4       # no rating (rock outcrop, pits, urban land): assume D, the cautious choice


def soil_code(hydgrp):
    """Turn the soil survey's rating into a code 1-4.
    Dual ratings like 'C/D' mean "C if artificially drained, D if not";
    we take the undrained (second) letter."""
    if not hydgrp:
        return UNKNOWN_SOIL
    return SOIL_CODES.get(hydgrp.split("/")[-1].strip(), UNKNOWN_SOIL)    # a new rating is noted by schema.py
