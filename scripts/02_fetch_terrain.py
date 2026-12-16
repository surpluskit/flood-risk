"""Step 2: download the terrain (elevation) for the study area.

Source: USGS 3DEP "1/3 arc-second" elevation model: one height value for
every ~10 m (33 ft) square of ground. It comes in 1 x 1 degree tiles, each a
huge file, so we read only the window we need from each tile the area touches
and join them.

Run:  python scripts/02_fetch_terrain.py
"""
import math
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window, from_bounds

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import RAW, TERRAIN_BBOX

BASE = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current"
OUT = RAW / "dem.tif"
OUT.parent.mkdir(parents=True, exist_ok=True)


def tile_url(lat_top, lon_left):
    """3DEP tiles are named by their north-west corner, e.g. n42w076 covers 41-42 N, 76-75 W."""
    return f"{BASE}/n{lat_top:02d}w{-lon_left:03d}/USGS_13_n{lat_top:02d}w{-lon_left:03d}.tif"


west, south, east, north = TERRAIN_BBOX
tiles = [(lat, lon) for lat in range(math.floor(south) + 1, math.ceil(north) + 1)
         for lon in range(math.floor(west), math.ceil(east))]
print(f"Downloading elevation for the whole watershed from {len(tiles)} tile(s) (a minute or two each)...")
elevation = None
for lat_top, lon_left in tiles:
    with rasterio.open(tile_url(lat_top, lon_left)) as src:
        if elevation is None:
            # The grid: the box, on the first tile's cells (all tiles share one lattice)
            window = from_bounds(*TERRAIN_BBOX, transform=src.transform).round_offsets().round_lengths()
            transform = src.window_transform(window)
            nodata = src.nodata
            elevation = np.full((window.height, window.width), nodata, dtype=src.dtypes[0])
            profile = src.profile
            profile.update(height=window.height, width=window.width, transform=transform,
                           compress="deflate", predictor=3, tiled=True)
        # The same grid in this tile's own cell numbers; cells off the tile come back as "no data"
        res = src.res[0]
        win = Window(round((transform.c - src.transform.c) / res), round((src.transform.f - transform.f) / res),
                     elevation.shape[1], elevation.shape[0])
        data = src.read(1, window=win, boundless=True, fill_value=nodata)
        got = data != nodata
        elevation[got] = data[got]
        print(f"  n{lat_top:02d}w{-lon_left:03d}: {got.mean():.0%} of the grid")
missing = elevation == nodata
if missing.any():
    print(f"  NOTE: {missing.mean():.2%} of cells have no height (sea, or outside the US)")
with rasterio.open(OUT, "w", **profile) as dst:
    dst.write(elevation, 1)

print(f"  grid: {elevation.shape[1]} x {elevation.shape[0]} cells "
      f"({elevation.size/1e6:.1f} million height values)")
print(f"  lowest {elevation[~missing].min():.0f} m, highest {elevation[~missing].max():.0f} m -> {OUT}")
