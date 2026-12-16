"""Step 7 (Stage 3): download soil types and land cover for the whole watershed.

  - SOILS: USDA soil survey (SSURGO). Each mapped soil has a "hydrologic
    group" A-D saying how fast it soaks up water.
  - LAND COVER: ESA WorldCover, a global 10 m satellite map (forest, grass,
    built-up, water, ...). Global coverage means the same step works anywhere.

Both are turned into grids that line up exactly with the terrain grid.

Run:  python scripts/07_fetch_soil_landcover.py     (a few minutes)
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject, transform_bounds, transform_geom
from shapely import wkt
from shapely.geometry import mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import PROCESSED, RAW
from floodrisk.curve_numbers import UNKNOWN_SOIL, soil_code

RAW, OUT = RAW, PROCESSED
SDA = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
TILE = 0.1          # ask for soils in 0.1 degree squares


def soil_query(sql):
    for attempt in range(5):
        try:
            r = requests.post(SDA, json={"format": "JSON", "query": sql}, timeout=300)
            r.raise_for_status()
            return r.json().get("Table", [])
        except Exception:
            if attempt == 4:
                raise
            time.sleep(3 * 2 ** attempt)


with rasterio.open(RAW / "dem_utm.tif") as src:
    grid = dict(shape=src.shape, transform=src.transform, crs=src.crs)
    profile = src.profile
    west, south, east, north = transform_bounds(src.crs, "EPSG:4326", *src.bounds)

# ------------------------------------------------------------------ soils
print("Downloading soil map polygons (USDA)...")
polygons = {}                                   # polygon id -> (soil map unit key, shape)
for x in np.arange(np.floor(west * 10) / 10, east, TILE):
    for y in np.arange(np.floor(south * 10) / 10, north, TILE):
        box = (f"POLYGON(({x:.3f} {y:.3f},{x+TILE:.3f} {y:.3f},{x+TILE:.3f} {y+TILE:.3f},"
               f"{x:.3f} {y+TILE:.3f},{x:.3f} {y:.3f}))")
        rows = soil_query(
            "SELECT P.mupolygonkey, P.mukey, P.mupolygongeo.STAsText() FROM mupolygon P "
            f"WHERE P.mupolygongeo.STIntersects(geometry::STGeomFromText('{box}',4326))=1")
        for key, mukey, shape in rows:
            polygons[key] = (mukey, shape)
    print(f"  ...{len(polygons):,} polygons so far")

print("Looking up each soil's hydrologic group...")
mukeys = sorted({m for m, _ in polygons.values()})
records = []
for i in range(0, len(mukeys), 400):
    chunk = ",".join(f"'{m}'" for m in mukeys[i:i + 400])
    # For each map unit, take its largest component that has a rating
    records += soil_query(
        "SELECT mu.mukey, mu.musym, mu.muname, c.compname, c.comppct_r, c.hydgrp "
        "FROM mapunit mu LEFT JOIN component c ON c.mukey = mu.mukey "
        f"WHERE mu.mukey IN ({chunk})")
S = pd.DataFrame(records, columns=["mukey", "symbol", "soil_name", "component", "percent", "hydgrp"])
S["percent"] = pd.to_numeric(S.percent).fillna(0)
rated = S[S.hydgrp.notna()].sort_values("percent", ascending=False).drop_duplicates("mukey")
S = S.drop_duplicates("mukey")[["mukey", "symbol", "soil_name"]].merge(
    rated[["mukey", "component", "percent", "hydgrp"]], on="mukey", how="left")
S["soil_code"] = [soil_code(h if isinstance(h, str) else None) for h in S.hydgrp]
S.to_csv(OUT / "soil_mapunits.csv", index=False)
code_of = dict(zip(S.mukey, S.soil_code))

print("Painting soils onto the terrain grid...")
shapes = []
for mukey, shape in polygons.values():
    geom = transform_geom("EPSG:4326", grid["crs"], mapping(wkt.loads(shape)))
    shapes.append((geom, code_of.get(mukey, UNKNOWN_SOIL)))
soil = rasterize(shapes, out_shape=grid["shape"], transform=grid["transform"],
                 fill=UNKNOWN_SOIL, dtype="uint8")
profile.update(dtype="uint8", nodata=0, compress="deflate")
with rasterio.open(RAW / "soil_group.tif", "w", **profile) as dst:
    dst.write(soil, 1)
# Also keep WHICH soil each cell is (its map unit key), for Stage 5's soil-strength lookup
mukey_grid = rasterize([(transform_geom("EPSG:4326", grid["crs"], mapping(wkt.loads(shape))), int(mukey))
                        for mukey, shape in polygons.values()],
                       out_shape=grid["shape"], transform=grid["transform"], fill=0, dtype="int32")
with rasterio.open(RAW / "soil_mukey.tif", "w", **{**profile, "dtype": "int32", "nodata": 0}) as dst:
    dst.write(mukey_grid, 1)
share = {g: round(float((soil == c).mean()) * 100, 1) for g, c in zip("ABCD", (1, 2, 3, 4))}
print(f"  {len(polygons):,} polygons, {len(mukeys)} soil types. Share of area by group: {share}")

# ------------------------------------------------------------------ land cover
print("Downloading land cover (ESA WorldCover 10 m)...")
# Tiles are 3x3 degrees, named by their south-west corner. Each tile the area touches is painted
# onto the grid in turn (0 = no data, so one tile never blanks another's cells).
cover = np.zeros(grid["shape"], dtype="uint8")
for lat0 in range(int(np.floor(south / 3) * 3), int(np.ceil(north / 3) * 3), 3):
    for lon0 in range(int(np.floor(west / 3) * 3), int(np.ceil(east / 3) * 3), 3):
        tile = f"{'N' if lat0 >= 0 else 'S'}{abs(lat0):02d}{'E' if lon0 >= 0 else 'W'}{abs(lon0):03d}"
        url = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
               f"ESA_WorldCover_10m_2021_v200_{tile}_Map.tif")
        with rasterio.open(url) as src:
            reproject(rasterio.band(src, 1), cover, dst_transform=grid["transform"], dst_crs=grid["crs"],
                      resampling=Resampling.nearest, src_nodata=0, dst_nodata=0, init_dest_nodata=False)
        print(f"  tile {tile}")
with rasterio.open(RAW / "land_cover.tif", "w", **profile) as dst:
    dst.write(cover, 1)
codes, counts = np.unique(cover, return_counts=True)
print("  share of area by land-cover code:",
      {int(c): round(float(n) / cover.size * 100, 1) for c, n in zip(codes, counts)})
print("Done.")
