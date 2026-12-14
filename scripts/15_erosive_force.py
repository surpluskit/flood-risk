"""Step 15 (Stage 5): erosive force in every stream reach, against what the ground can take.

For each of the 4,007 reaches, at the peak of the 10-, 100- and 500-year
region-wide storms (Stage 4), this works out:
  - how deep the water is, how far over the banks, how wide the flood
  - how fast it runs in the channel and over the valley floor
  - the force on the bed, the banks and the valley floor
  - the stream power, and what flood studies say that power does
  - the largest stone the flood can roll
and compares the force with what the banks and floodplain are made of:
soil from the USDA soil survey (step 14) and plant cover from the satellite
land-cover map. The method is in floodrisk/erosion.py.

Run:  python scripts/15_erosive_force.py     (about a minute)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import (BANK_SHEAR_SHARE, BANK_STRIP_M, CELL_M, CHANNEL_ROUGHNESS, FLOODPLAIN_MAX_M,
                              FT_PER_M, STREAM_POWER_CLASSES, UTM, VALLEY_ROUGHNESS)
from floodrisk.erosion import COVER_RESISTANCE, LB_FT2, SOIL_MATERIALS, flood_hydraulics

RAW, OUT = Path("data/raw"), Path("data/processed")
YEARS = (10, 100, 500)
CFS = 35.3147
MILES_PER_M = 1 / 1609.34

# ------------------------------------------------------------------ reaches and their valleys
R = pd.read_csv(OUT / "reach_flows.csv")[["rank", "name", "lon", "lat", "area_sq_mi", "area_is_minimum",
                                          "slope_pct", "length_m", "cell"]]
F = pd.read_csv(OUT / "reach_routed.csv")
assert (F["rank"] == R["rank"]).all()
net = np.load(RAW / "network.npz")
unit_of = np.full(int(net["cell"].max()) + 1, -1)
unit_of[net["cell"]] = np.arange(net["cell"].size)
u = unit_of[R.cell.to_numpy()]
assert (u >= 0).all(), "every reach should end at a network unit"
w, bank = net["channel_width_m"][u], net["bank_height_m"][u]
step = float(net["level_step_m"])
levels = np.arange(net["section_m2"].shape[1]) * step
valley_area = np.maximum(net["section_m2"][u] - w[:, None] * (bank[:, None] + levels[None, :]), 0)
valley_width = net["top_width_m"][u].astype("float64")
# Slope from Stage 2 (measured over the reach itself). Flat reaches through ponds get a small floor.
slope = np.clip(R.slope_pct.to_numpy() / 100, 0.0005, 0.30)

# ------------------------------------------------------------------ what the banks and floodplain are made of
print("Reading soils and plant cover along every reach...")
with rasterio.open(RAW / "soil_material.tif") as src:
    material, tf, shape = src.read(1), src.transform, src.shape
cover = rasterio.open(RAW / "land_cover.tif").read(1)
soil_force = np.zeros(256); cover_force = np.zeros(256)
for code, (_, pa, _) in SOIL_MATERIALS.items():
    soil_force[code] = pa
for code, (_, pa) in COVER_RESISTANCE.items():
    cover_force[code] = pa
surface_force = np.maximum(soil_force[material], cover_force[cover])        # plants protect weak soil
lines = [(transform_geom("EPSG:4326", UTM, f["geometry"]), f["properties"]["rank"])
         for f in json.load(open(OUT / "stream_reaches.geojson"))["features"]]
on_line = rasterize(lines, out_shape=shape, transform=tf, fill=0, dtype="int32", all_touched=True)
dist, (ri, ci) = ndimage.distance_transform_edt(on_line == 0, return_indices=True)
dist *= CELL_M
nearest = on_line[ri, ci]                                                     # nearest reach of every cell
land = (cover != 80) & (material > 0)


def per_reach(mask, values, how="median"):
    """Median (or most common) value of the land cells in `mask`, for each reach rank."""
    df = pd.DataFrame({"rank": nearest[mask], "v": values[mask]})
    g = df.groupby("rank").v
    return g.median() if how == "median" else g.agg(lambda s: s.mode().iloc[0])


banks = land & (dist <= BANK_STRIP_M)
R["bank_material"] = R["rank"].map(per_reach(banks, material, "mode")).fillna(9).astype(int)
R["streamside_cover"] = R["rank"].map(per_reach(banks, cover, "mode")).fillna(80).astype(int)
R["bank_resists_pa"] = R["rank"].map(per_reach(banks, surface_force))
R["in_lake"] = cover.ravel()[R.cell.to_numpy()] == 80
R["below_main_lake"] = F.below_main_lake

# ------------------------------------------------------------------ the flood in every reach
out = R[["rank", "name", "lon", "lat", "area_sq_mi", "slope_pct", "in_lake", "below_main_lake"]].copy()
# Yochum et al. set their thresholds on channels under 3% slope; steeper beds are armoured
# by boulders and resist more, so steep reaches are flagged and reported apart.
out["steep_channel"] = R.slope_pct > 3
out["bank_material"] = [SOIL_MATERIALS[c][0] for c in R.bank_material]
out["streamside_cover"] = [COVER_RESISTANCE.get(c, ("Other", 0))[0] for c in R.streamside_cover]
H = {}
for y in YEARS:
    q = F[f"routed_peak_cfs_{y}"].to_numpy() / CFS
    H[y] = flood_hydraulics(np.maximum(q, 1e-3), slope, w, bank, valley_area, valley_width, step,
                            CHANNEL_ROUGHNESS, VALLEY_ROUGHNESS)
# The floodplain looked at: out to half the 100-year flood width (at most 150 m)
half = pd.Series(np.minimum(H[100]["flood_width_m"] / 2, FLOODPLAIN_MAX_M), index=R["rank"])
fp_mask = land & (dist > BANK_STRIP_M) & (dist <= half.reindex(nearest.ravel()).fillna(0).to_numpy().reshape(shape))
R["floodplain_resists_pa"] = R["rank"].map(per_reach(fp_mask, surface_force)).fillna(R.bank_resists_pa)
R["bank_resists_pa"] = R.bank_resists_pa.fillna(SOIL_MATERIALS[9][1])
R["floodplain_resists_pa"] = R.floodplain_resists_pa.fillna(R.bank_resists_pa)
out["bank_resists_lb_ft2"] = (R.bank_resists_pa / LB_FT2).round(2)
out["floodplain_resists_lb_ft2"] = (R.floodplain_resists_pa / LB_FT2).round(2)

limits = np.array([lo for lo, _ in STREAM_POWER_CLASSES])
names = [label for _, label in STREAM_POWER_CLASSES]
valid = ~(R.in_lake | R.below_main_lake).to_numpy()
for y in YEARS:
    h = H[y]
    power = h["stream_power_wm2"]
    cls = np.searchsorted(limits, power, side="right") - 1
    out[f"peak_cfs_{y}"] = F[f"routed_peak_cfs_{y}"]
    out[f"depth_ft_{y}"] = (h["depth_m"] * FT_PER_M).round(1)
    out[f"over_bank_ft_{y}"] = (h["over_bank_m"] * FT_PER_M).round(1)
    out[f"flood_width_ft_{y}"] = (h["flood_width_m"] * FT_PER_M).round(0)
    out[f"channel_speed_fps_{y}"] = (h["channel_speed_ms"] * FT_PER_M).round(1)
    out[f"valley_speed_fps_{y}"] = (h["valley_speed_ms"] * FT_PER_M).round(1)
    out[f"bed_force_lb_ft2_{y}"] = (h["bed_force_pa"] / LB_FT2).round(2)
    out[f"bank_force_ratio_{y}"] = (BANK_SHEAR_SHARE * h["bed_force_pa"] / R.bank_resists_pa).round(1)
    out[f"floodplain_force_ratio_{y}"] = np.where(h["over_bank_m"] > 0,
                                                  h["valley_force_pa"] / R.floodplain_resists_pa, 0).round(1)
    out[f"stream_power_wm2_{y}"] = power.round(0)
    out[f"stone_moved_in_{y}"] = (h["stone_moved_m"] * 39.37).round(0)
    out[f"erosion_class_{y}"] = np.where(valid, np.array(names)[cls], "Not assessed (lake or below dam)")
    out[f"beyond_valley_table_{y}"] = h["beyond_valley_table"]
out.to_csv(OUT / "reach_erosion.csv", index=False)

# ------------------------------------------------------------------ summary
length_mi = R.length_m.to_numpy() * MILES_PER_M
size_bins = [(0, 1, "under 1 sq mi"), (1, 5, "1 to 5 sq mi"), (5, 20, "5 to 20 sq mi"),
             (20, 100, "20 to 100 sq mi"), (100, 1e9, "over 100 sq mi")]
summary = {"reaches_assessed": int(valid.sum()), "miles_assessed": round(float(length_mi[valid].sum()), 1),
           "classes": names, "storms": {}}
for y in YEARS:
    cls = out[f"erosion_class_{y}"]
    steep = out.steep_channel.to_numpy()
    s = {"miles_by_class": {n: round(float(length_mi[(cls == n).to_numpy()].sum()), 1) for n in names},
         "miles_by_class_gentle": {n: round(float(length_mi[(cls == n).to_numpy() & ~steep].sum()), 1) for n in names},
         "miles_by_class_steep": {n: round(float(length_mi[(cls == n).to_numpy() & steep].sum()), 1) for n in names},
         "share_over_bank": round(float((out[f"over_bank_ft_{y}"][valid] > 0).mean()), 3),
         "median_bank_force_ratio": float(out[f"bank_force_ratio_{y}"][valid].median()),
         "share_banks_overpowered": round(float((out[f"bank_force_ratio_{y}"][valid] > 1).mean()), 3),
         "by_catchment": {}}
    for lo, hi, label in size_bins:
        m = valid & (R.area_sq_mi >= lo).to_numpy() & (R.area_sq_mi < hi).to_numpy()
        s["by_catchment"][label] = dict(
            reaches=int(m.sum()),
            median_stream_power_wm2=round(float(np.median(out[f"stream_power_wm2_{y}"][m])), 0),
            median_depth_ft=round(float(np.median(out[f"depth_ft_{y}"][m])), 1),
            median_channel_speed_fps=round(float(np.median(out[f"channel_speed_fps_{y}"][m])), 1),
            median_stone_moved_in=round(float(np.median(out[f"stone_moved_in_{y}"][m])), 0),
            share_above_480=round(float((out[f"stream_power_wm2_{y}"][m] > 480).mean()), 3))
    summary["storms"][f"{y}yr"] = s
mat = pd.DataFrame({"m": out.bank_material[valid], "mi": length_mi[valid]}).groupby("m").mi.sum()
summary["bank_material_miles"] = {k: round(float(v), 1) for k, v in mat.sort_values(ascending=False).items()}
json.dump(summary, open(OUT / "erosion_summary.json", "w"), indent=2)
print(json.dumps(summary, indent=2))
print("Done.")
