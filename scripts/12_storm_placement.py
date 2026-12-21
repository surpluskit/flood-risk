"""Step 12 (Stage 4): what if the storm sits over ONE valley, or several, instead of everywhere?

Real storms have a footprint. A thunderstorm cell can drench one valley and
leave the next one dry; a tropical remnant soaks every valley at once. Rain
can straddle a ridge, but once it lands the runoff stays in its own valley.

This step takes the two local storm types in floodrisk/config.py and slides
each one across the map, a storm centre every 2.5 km. For every placement it
runs the flood model, and records
  - for EVERY reach and culvert: the placement that hits it hardest, and how
    that compares with the region-wide storm of scripts/11
  - for the main lake: how much water each placement delivers

A placement is a "what if", not a forecast: the model says what happens if a
storm of that size sits there, not how likely that is.

Run:  python scripts/12_storm_placement.py     (10-15 minutes)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import storms
from floodrisk.config import (ATLAS14, FT_PER_M, MAIN_LAKE, MAIN_LAKE_HOLDS, PLACEMENT_SPACING_KM, PROCESSED, RAW, ROUTE_STEP_MIN,
                              STORM_TYPES, UTM, WEIR_COEF)
from floodrisk.network import Network

RAW, OUT = RAW, PROCESSED
STORMS = ["100yr", "500yr"]
CFS, ACFT = 35.3147, 1233.48
AFTER_HOURS = 36                      # keep following the water this long after the rain stops

net = Network(RAW / "network.npz", WEIR_COEF, ROUTE_STEP_MIN)
table = pd.read_csv(OUT / f"{ATLAS14}.csv")
main = int(net.main)
lake_acres = net.lake_area_m2[main] / 4046.86
entry = np.flatnonzero(net.lake_entry == net.lake_no[main])
region = np.load(RAW / "stage4_unit_peaks.npz")
region_lake = json.load(open(OUT / "lake_routing_summary.json"))["storms"]

with rasterio.open(RAW / "dem_utm.tif") as src:
    left, bottom, right, top = src.bounds
spacing = PLACEMENT_SPACING_KM * 1000
xs = np.arange(left + spacing / 2, right, spacing)
ys = np.arange(bottom + spacing / 2, top, spacing)
centres = [(x, y) for y in ys for x in xs]
lons, lats = transform(UTM, "EPSG:4326", [c[0] for c in centres], [c[1] for c in centres])
in_lake_catchment = net.to_main
catchment_m2 = net.area_m2[in_lake_catchment].sum()

placements, worst, examples = [], {}, {}
summary = {"lake": MAIN_LAKE, "placements_tried": len(centres), "spacing_km": PLACEMENT_SPACING_KM, "types": {}}
for kind in ("one_valley", "several_valleys"):
    spec = STORM_TYPES[kind]
    radius = spec["half_radius_km"] * 1000
    for storm in STORMS:
        rain = storms.nested_storm(table, storm, spec["hours"], ROUTE_STEP_MIN)
        print(f"{spec['label']}, {storm}: {rain.sum():.2f} inches in {spec['hours']} hours at the centre; "
              f"trying {len(centres)} placements...")
        best_peak = np.zeros(net.n)
        best_place = np.zeros(net.n, dtype=np.int64)
        lake_rows = []
        for k, (cx, cy) in enumerate(centres):
            factor = net.unit_rain_factor(cx, cy, radius)
            flow, _, rise_m, main_in, _ = net.run(rain, factor, spec["hours"] + AFTER_HOURS)
            peak = flow.max(axis=1) * CFS
            better = peak > best_peak
            best_peak[better], best_place[better] = peak[better], k
            volume = main_in.sum() * net.dt / ACFT
            lake_rows.append(dict(
                storm_type=kind, storm=storm, centre_lon=round(lons[k], 4), centre_lat=round(lats[k], 4),
                rain_at_centre_in=round(float(rain.sum()), 2),
                avg_rain_over_lake_catchment_in=round(float(rain.sum() * (factor * net.area_m2)[in_lake_catchment].sum()
                                                            / catchment_m2), 2),
                lake_inflow_acft=round(float(volume)), lake_rise_ft=round(float(volume / lake_acres if MAIN_LAKE_HOLDS else rise_m[main] * FT_PER_M), 2),
                streams_peak_cfs=round(float(flow[entry].sum(axis=0).max() * CFS), -1)))
            if (k + 1) % 50 == 0:
                print(f"   ...{k + 1}")
        placements += lake_rows
        worst[kind, storm] = (best_peak, best_place)
        top_row = max(lake_rows, key=lambda r: r["lake_inflow_acft"])
        summary["types"].setdefault(kind, dict(label=spec["label"], hours=spec["hours"],
                                               half_radius_km=spec["half_radius_km"], storms={}))
        summary["types"][kind]["storms"][storm] = dict(
            rain_at_centre_in=top_row["rain_at_centre_in"],
            worst_for_lake=top_row,
            region_wide_inflow_acft=region_lake[storm]["inflow_acft_best"],
            share_of_region_wide_volume_pct=round(top_row["lake_inflow_acft"] / region_lake[storm]["inflow_acft_best"] * 100))
        if storm == "100yr":
            # keep the lake's worst placement to draw in the figures
            k = lake_rows.index(top_row)
            factor = net.unit_rain_factor(*centres[k], radius)
            flow = net.run(rain, factor, spec["hours"] + AFTER_HOURS)[0]
            examples[f"{kind}_peak_cfs"] = flow.max(axis=1) * CFS
            examples[f"{kind}_rain_share"] = factor
            examples[f"{kind}_centre"] = np.array([lons[k], lats[k]])
for kind, storm in worst:
    examples[f"worst_peak_cfs_{kind}_{storm}"] = worst[kind, storm][0]
    examples[f"worst_place_{kind}_{storm}"] = worst[kind, storm][1]
np.savez_compressed(RAW / "stage4_storm_placement.npz", centre_lon=np.array(lons), centre_lat=np.array(lats), **examples)
pd.DataFrame(placements).to_csv(OUT / "storm_placements.csv", index=False)

# ------------------------------------------------------------------ per reach and culvert
unit_of = np.full(net.cell.max() + 1, -1)
unit_of[net.cell] = np.arange(net.n)
lons, lats = np.array(lons), np.array(lats)


def worst_columns(cells):
    u = unit_of[np.asarray(cells)]
    t = pd.DataFrame(index=range(len(u)))
    for storm in STORMS:
        y = storm[:-2]
        t[f"region_peak_cfs_{y}"] = region[f"peak_cfs_{storm}"][u].round(0)
        for kind in ("one_valley", "several_valleys"):
            peak, place = worst[kind, storm]
            t[f"{kind}_worst_peak_cfs_{y}"] = peak[u].round(0)
            t[f"{kind}_pct_of_region_{y}"] = (peak[u] / np.maximum(region[f"peak_cfs_{storm}"][u], 1e-6) * 100).round(0)
            t[f"{kind}_worst_centre_lon_{y}"] = lons[place[u]].round(4)
            t[f"{kind}_worst_centre_lat_{y}"] = lats[place[u]].round(4)
    return t


R = pd.read_csv(OUT / "reach_routed.csv")
R = pd.concat([R[["rank", "name", "lon", "lat", "area_sq_mi", "area_is_minimum", "below_main_lake"]],
               worst_columns(R.cell)], axis=1)
R.to_csv(OUT / "reach_worst_storm.csv", index=False)
C = pd.read_csv(OUT / "culvert_routed.csv")
C = pd.concat([C[["pipe_id", "route", "lon", "lat", "area_acres"]], worst_columns(C.cell)], axis=1)
C.to_csv(OUT / "culvert_worst_storm.csv", index=False)

# How much of the region-wide peak can one local storm deliver, by stream size?
ok = R[~R.area_is_minimum & ~R.below_main_lake]
bands = [(0, 1, "under 1 sq mi"), (1, 5, "1 to 5 sq mi"), (5, 20, "5 to 20 sq mi"), (20, 100, "20 to 100 sq mi"),
         (100, 1e9, "over 100 sq mi")]
by_size = []
for lo, hi, label in bands:
    part = ok[(ok.area_sq_mi >= lo) & (ok.area_sq_mi < hi)]
    by_size.append({"catchment": label, "reaches": len(part),
                    **{f"{kind}_pct_of_region_{y}": float(part[f"{kind}_pct_of_region_{y}"].median())
                       for kind in ("one_valley", "several_valleys") for y in (100, 500)}})
summary["median_share_of_region_wide_peak_by_stream_size"] = by_size
json.dump(summary, open(OUT / "storm_type_summary.json", "w"), indent=2)
print(pd.DataFrame(by_size).to_string(index=False))
for kind in summary["types"]:
    for storm, v in summary["types"][kind]["storms"].items():
        w = v["worst_for_lake"]
        print(f"{kind} {storm}: worst for the lake at ({w['centre_lat']}, {w['centre_lon']}): "
              f"{w['lake_inflow_acft']:,} acre-feet = {v['share_of_region_wide_volume_pct']}% of the region-wide storm")
print("Done.")
