"""Where the sea is. Rivers end there: it has no streams, sheds no runoff and is not a lake.

Without this, the flat water of a sound or bay is traced as if it were land. New London, the first area on a
coast, got over 900 false streams on Long Island Sound, carrying floods 20 times too big, and the calibration
slowed every real stream to make up for them.

The sea is open water in the satellite land-cover map, no higher than SEA_MAX_M, in one connected body of
SEA_MIN_KM2 or more. That takes in the wide tidal ends of rivers, whose level the sea sets.
"""
import numpy as np
import rasterio
from scipy import ndimage

from . import library

SEA_MAX_M = 1.0                                          # above the terrain's zero (NAVD88), near mean sea level
SEA_MIN_KM2 = 5.0
WATER = 80                                               # "open water" in ESA WorldCover
FILE = "sea.tif"                                         # in the area's raw folder


def find(dem, cell_m, cover):
    """The sea cells of a terrain grid (True/False). cover() gives the land cover on the same grid; it is asked
    for only where there is enough ground this low, so inland areas skip it."""
    need = SEA_MIN_KM2 * 1e6 / cell_m ** 2
    low = dem <= SEA_MAX_M
    if low.sum() < need:
        return np.zeros(dem.shape, dtype=bool)
    groups, _ = ndimage.label(low & (cover() == WATER), structure=np.ones((3, 3)))
    size = np.bincount(groups.ravel())
    size[0] = 0                                          # group 0 is everything else
    return (size >= need)[groups]


def make(raw, dem, transform, crs):
    """Find the sea and save it beside the area's other grids (step 5)."""
    cell = transform.a
    sea = find(dem, cell, lambda: library.cover_grid(dem.shape, transform, crs))
    with rasterio.open(raw / FILE, "w", driver="GTiff", height=dem.shape[0], width=dem.shape[1], count=1, dtype="uint8",
                       crs=crs, transform=transform, compress="deflate", tiled=True) as dst:
        dst.write(sea.astype("uint8"), 1)
    return sea


def load(raw):
    """The sea cells step 5 saved, or None if there are none (or the area was run before this was kept)."""
    if not (raw / FILE).exists():
        return None
    with rasterio.open(raw / FILE) as src:
        sea = src.read(1) > 0
    return sea if sea.any() else None
