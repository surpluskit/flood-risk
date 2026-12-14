"""Step 2: download the terrain (elevation) for the study area.

Source: USGS 3DEP "1/3 arc-second" elevation model: one height value for
every ~10 m (33 ft) square of ground. The full file covers a huge area, so
we read only the window we need.

Run:  python scripts/02_fetch_terrain.py
"""
import sys
from pathlib import Path

import rasterio
from rasterio.windows import from_bounds

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import TERRAIN_BBOX

URL = ("https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/"
       "current/n42w076/USGS_13_n42w076.tif")
OUT = Path("data/raw/dem.tif")
OUT.parent.mkdir(parents=True, exist_ok=True)

print("Downloading elevation for the lake's whole watershed (a minute or two)...")
with rasterio.open(URL) as src:
    window = from_bounds(*TERRAIN_BBOX, transform=src.transform).round_offsets().round_lengths()
    elevation = src.read(1, window=window)          # metres above sea level
    profile = src.profile
    profile.update(height=elevation.shape[0], width=elevation.shape[1],
                   transform=src.window_transform(window),
                   compress="deflate", predictor=3, tiled=True)
with rasterio.open(OUT, "w", **profile) as dst:
    dst.write(elevation, 1)

print(f"  grid: {elevation.shape[1]} x {elevation.shape[0]} cells "
      f"({elevation.size/1e6:.1f} million height values)")
print(f"  lowest {elevation.min():.0f} m, highest {elevation.max():.0f} m -> {OUT}")
