"""Step 8 (Stage 3): turn the 100-year and 500-year storms into runoff and peak flow.

For every stream reach and every culvert this works out:
  - the Curve Number of its catchment (from soil + land cover)
  - how many inches of the storm run off, and the total volume
  - how quickly the water arrives (time of concentration)
  - the peak flow in cubic feet per second, with NOAA's uncertainty range

The formulas are explained in floodrisk/runoff.py.

Run:  python scripts/08_runoff_peakflow.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import runoff, sea
from floodrisk.config import ATLAS14, CELL_M, FT_PER_M, MAIN_LAKE, PROCESSED, RAW, UTM
from floodrisk.curve_numbers import CURVE_NUMBERS
from floodrisk.hydro import accumulate, longest_path, route

RAW, OUT = RAW, PROCESSED
STORMS = ["10yr", "100yr", "500yr"]
CELL_ACRES = CELL_M ** 2 / 4046.86
CELL_SQMI = CELL_M ** 2 / 2.58999e6

# ------------------------------------------------------------------ inputs
print("1/5  Loading terrain, soil and land cover; routing water...")
with rasterio.open(RAW / "dem_utm.tif") as src:
    dem, tf, profile = src.read(1), src.transform, src.profile
soil = rasterio.open(RAW / "soil_group.tif").read(1)
cover = rasterio.open(RAW / "land_cover.tif").read(1)
z, down, step, order = route(dem, CELL_M, sea.load(RAW))
del z                                            # whole-map grids are big: each goes as soon as it is done with


def upstream_sum(grid):
    """Add up a grid's values over everything upstream of each cell."""
    return accumulate(down, order, np.asarray(grid, dtype="float64").ravel())


cells_up = upstream_sum(np.ones(dem.shape))

# The cells whose results are wanted: every stream reach, every culvert, and the main lake's outlet.
# Everything after the upstream sums is worked out at these alone, not over the whole map.
R = pd.read_csv(OUT / "reach_ranking.csv")
C = pd.read_csv(OUT / "culvert_catchments.csv")
lake = [f for f in json.load(open(OUT / "waterbodies.geojson"))["features"]
        if f["properties"].get("GNIS_NAME") == MAIN_LAKE]
lake_mask = rasterize([(transform_geom("EPSG:4326", UTM, f["geometry"]), 1) for f in lake],
                      out_shape=dem.shape, transform=tf, dtype="uint8").astype(bool).ravel()
outlet = np.flatnonzero(lake_mask)[np.argmax(cells_up[lake_mask])]     # the dam
lake_acres = float(lake_mask.sum() * CELL_ACRES)
wanted = np.unique(np.concatenate([R.cell.to_numpy(), C.cell.to_numpy(), [outlet]]).astype("int64"))
cells_up = cells_up[wanted]


def at(cells):
    """Where these cells sit among the wanted ones."""
    return np.searchsorted(wanted, np.asarray(cells))

# 24-hour storm depths at Tafton: best estimate plus NOAA's 90% confidence range
rain = {}
for kind, suffix in (("best", ""), ("low", "_lower"), ("high", "_upper")):
    table = pd.read_csv(OUT / f"{ATLAS14}{suffix}.csv").set_index("duration")
    rain[kind] = {s: float(table.loc["24-hr", s]) for s in STORMS}

# ------------------------------------------------------------------ curve numbers
print("2/5  Giving every cell a Curve Number from its soil and land cover...")
cn = np.full(dem.shape, 79.0)                    # fallback: forest on soil D
for code, (_, a, b, c, d) in CURVE_NUMBERS.items():
    for soil_code, value in zip((1, 2, 3, 4), (a, b, c, d)):
        cn[(cover == code) & (soil == soil_code)] = value
path_ft = (longest_path(down, step, order)[wanted] + CELL_M) * FT_PER_M
del step
pond_pct = upstream_sum(np.isin(cover, (80, 90)))[wanted] / cells_up * 100      # open water and wetland
del cover, soil
cn_avg = upstream_sum(cn)[wanted] / cells_up
gy, gx = np.gradient(dem.astype("float64"), CELL_M)
land_slope = np.hypot(gx, gy) * 100              # percent
del gy, gx, dem
slope_avg = upstream_sum(land_slope)[wanted] / cells_up
del land_slope
area_sqmi = cells_up * CELL_SQMI
tc = runoff.time_of_concentration(path_ft, cn_avg, slope_avg)
arf = runoff.areal_reduction(area_sqmi)

# ------------------------------------------------------------------ runoff and peaks
print("3/5  Running the storms...")
results = {}                                     # (storm, kind) -> results at the wanted cells
for storm in STORMS:
    for kind in ("best", "low", "high"):
        p = rain[kind][storm]
        # Runoff worked out cell by cell, then averaged over the catchment.
        # (More faithful than one average CN: wet patches run off far more.)
        q_cells = runoff.runoff_depth(p, cn)
        q_avg = upstream_sum(q_cells)[wanted] / cells_up
        # Large catchments get slightly less rain on average than a single point
        thin = runoff.runoff_depth(p * arf, cn_avg) / np.maximum(runoff.runoff_depth(p, cn_avg), 1e-9)
        q_avg = q_avg * thin
        peak = runoff.peak_flow(p * arf, area_sqmi, cn_avg, tc, pond_pct, runoff_in=q_avg)
        results[storm, kind] = dict(runoff_in=q_avg, peak_cfs=peak,
                                    volume_acft=q_avg / 12 * cells_up * CELL_ACRES)
        if kind == "best":
            with rasterio.open(RAW / f"runoff_{storm}.tif", "w", **{**profile, "dtype": "float32"}) as dst:
                dst.write(q_cells.astype("float32"), 1)
with rasterio.open(RAW / "curve_number.tif", "w", **{**profile, "dtype": "float32"}) as dst:
    dst.write(cn.astype("float32"), 1)


def table_for(cells):
    """Collect every result at the given grid cells into a table."""
    cells = at(cells)
    t = pd.DataFrame({
        "curve_number": cn_avg[cells].round(1),
        "tc_hours": tc[cells].round(2),
        "ponds_wetlands_pct": pond_pct[cells].round(2),
        # TR-55 peaks are only valid for Tc up to 10 hours. Bigger basins and
        # lake outlets need the flood-routing of Stage 4.
        "peak_method_ok": tc[cells] <= runoff.TC_MAX,
    })
    for storm in STORMS:
        y = storm[:-2]
        t[f"runoff_in_{y}"] = results[storm, "best"]["runoff_in"][cells].round(2)
        t[f"volume_acft_{y}"] = results[storm, "best"]["volume_acft"][cells].round(1)
        t[f"peak_cfs_{y}"] = results[storm, "best"]["peak_cfs"][cells].round(0)
        t[f"peak_cfs_{y}_low"] = results[storm, "low"]["peak_cfs"][cells].round(0)
        t[f"peak_cfs_{y}_high"] = results[storm, "high"]["peak_cfs"][cells].round(0)
    return t


print("4/5  Reading off results at every stream reach and culvert...")
R = pd.concat([R, table_for(R.cell)], axis=1)
R["area_sq_mi"] = (R.area_km2 / 2.58999).round(3)
R.to_csv(OUT / "reach_flows.csv", index=False)
# Add the flows to the map file too
reaches = json.load(open(OUT / "stream_reaches.geojson"))
by_rank = R.set_index("rank")
for f in reaches["features"]:
    row = by_rank.loc[f["properties"]["rank"]]
    for k in ("curve_number", "tc_hours", "peak_method_ok", "runoff_in_100", "volume_acft_100",
              "peak_cfs_100", "runoff_in_500", "volume_acft_500", "peak_cfs_500"):
        v = row[k]
        f["properties"][k] = bool(v) if k == "peak_method_ok" else float(v)
json.dump(reaches, open(OUT / "stream_reaches.geojson", "w"))

C = pd.concat([C, table_for(C.cell)], axis=1)
C.to_csv(OUT / "culvert_flows.csv", index=False)

# ------------------------------------------------------------------ the lake
print(f"5/5  Adding up what flows into {MAIN_LAKE}...")
outlet = int(at(outlet))
summary = {"lake_surface_acres": round(lake_acres), "catchment_sq_mi": round(float(area_sqmi[outlet]), 1),
           "catchment_curve_number": round(float(cn_avg[outlet]), 1), "storms": {}}
for storm in STORMS:
    entry = {"rain_in": rain["best"][storm], "rain_in_range": [rain["low"][storm], rain["high"][storm]]}
    for kind in ("best", "low", "high"):
        vol = float(results[storm, kind]["volume_acft"][outlet])
        entry[f"inflow_acft_{kind}"] = round(vol)
        # If the dam released nothing and the lake kept its present surface area
        entry[f"lake_rise_ft_{kind}"] = round(vol / lake_acres, 1)
    entry["runoff_in"] = round(float(results[storm, "best"]["runoff_in"][outlet]), 2)
    summary["storms"][storm] = entry
json.dump(summary, open(OUT / "lake_inflow_summary.json", "w"), indent=2)
print(json.dumps(summary, indent=2))
print("Done.")
