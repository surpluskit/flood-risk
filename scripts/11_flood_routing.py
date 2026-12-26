"""Step 11 (Stage 4): follow the 10-, 100- and 500-year storms through the network, hour by hour.

This is the "region-wide storm" case: the whole area gets the 24-hour storm,
heaviest burst in the middle. For every stream reach, culvert and lake it gives
  - the peak flow, now with the flood wave's travel time and the hold-back of
    lakes and valley floors counted (Stage 3 could not do that)
  - WHEN the peak arrives
  - the total VOLUME of water passing
and for the main lake: the inflow and the rise in lake level, hour by hour.

The method is explained in floodrisk/network.py and floodrisk/storms.py.

Run:  python scripts/11_flood_routing.py     (about a minute)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import runoff, storms
from floodrisk.config import (ATLAS14, FT_PER_M, MAIN_LAKE, MAIN_LAKE_HOLDS, PROCESSED, RAW, ROUTE_STEP_MIN, STORM_TYPES,
                              WEIR_COEF)
from floodrisk.network import Network

RAW, OUT = RAW, PROCESSED
STORMS = ["10yr", "100yr", "500yr"]
CFS, ACFT = 35.3147, 1233.48          # cubic feet per second in 1 m3/s; m3 in 1 acre-foot
HOURS = STORM_TYPES["region"]["hours"]
RUN_HOURS = 96                        # follow the water for four days
LAKE_CAPS_FT = [1, 2, 3, 5]

net = Network(RAW / "network.npz", WEIR_COEF, ROUTE_STEP_MIN)
steps_per_hour = 60 // ROUTE_STEP_MIN
hours = np.arange(RUN_HOURS * steps_per_hour) / steps_per_hour
main = int(net.main)
lake_acres = net.lake_area_m2[main] / 4046.86
catchment_sq_mi = net.up_area_km2[main] / 2.58999
# No storm rains its point maximum on every valley at once ("areal reduction")
region_share = float(runoff.areal_reduction(catchment_sq_mi))
factor = net.unit_rain_factor(uniform=region_share)
entry = np.flatnonzero(net.lake_entry == net.lake_no[main])          # where streams enter the main lake

tables = {kind: pd.read_csv(OUT / f"{ATLAS14}{suffix}.csv")
          for kind, suffix in (("best", ""), ("low", "_lower"), ("high", "_upper"))}

print(f"Running the region-wide {HOURS}-hour storm ({region_share:.0%} of NOAA's point depth everywhere)...")
res = {}
for storm in STORMS:
    for kind in ("best", "low", "high"):
        rain = storms.nested_storm(tables[kind], storm, HOURS, ROUTE_STEP_MIN)
        flow, lake_peak_in, lake_rise, main_in, speed = net.run(rain, factor, RUN_HOURS)
        res[storm, kind] = dict(
            peak=flow.max(axis=1) * CFS,
            # hours from the heaviest burst of rain to the peak flow
            lag=flow.argmax(axis=1) / steps_per_hour - HOURS / 2,
            volume=flow.sum(axis=1) * net.dt / ACFT,
            lake_peak_in=lake_peak_in * CFS, lake_rise=lake_rise * FT_PER_M,
            main_in=main_in * CFS, streams_in=flow[entry].sum(axis=0) * CFS,
            rain=np.concatenate([rain, np.zeros(len(hours) - len(rain))]) * region_share, speed=speed)
        if kind == "best":
            res[storm, kind]["entry_flow"] = flow[entry] * CFS
    b = res[storm, "best"]
    print(f"  {storm}: {b['main_in'].sum() * net.dt / CFS / ACFT:,.0f} acre-feet into {MAIN_LAKE}, "
          f"streams peak at {b['streams_in'].max():,.0f} cfs")
np.savez_compressed(RAW / "stage4_unit_peaks.npz", **{f"peak_cfs_{s}": res[s, "best"]["peak"] for s in STORMS},
                    **{f"lag_hr_{s}": res[s, "best"]["lag"] for s in STORMS},
                    **{f"wave_speed_{s}": res[s, "best"]["speed"] for s in STORMS})

# ------------------------------------------------------------------ reaches, culverts, gauges
unit_of = np.full(net.cell.max() + 1, -1)
unit_of[net.cell] = np.arange(net.n)


def routed_columns(cells):
    u = unit_of[np.asarray(cells)]
    t = pd.DataFrame(index=range(len(u)))
    for storm in STORMS:
        y = storm[:-2]
        t[f"routed_peak_cfs_{y}"] = res[storm, "best"]["peak"][u].round(0)
        t[f"routed_peak_cfs_{y}_low"] = res[storm, "low"]["peak"][u].round(0)
        t[f"routed_peak_cfs_{y}_high"] = res[storm, "high"]["peak"][u].round(0)
        t[f"hours_to_peak_{y}"] = res[storm, "best"]["lag"][u].round(2)
        t[f"routed_volume_acft_{y}"] = res[storm, "best"]["volume"][u].round(1)
    t["drains_to_main_lake"] = net.to_main[u]
    t["below_main_lake"] = MAIN_LAKE_HOLDS & (net.up_area_km2[u] >= net.up_area_km2[main])   # flows set by the dam
    return t


R = pd.read_csv(OUT / "reach_flows.csv")
keep = ["rank", "name", "lon", "lat", "area_sq_mi", "area_is_minimum", "cell", "tc_hours",
        "peak_cfs_10", "peak_cfs_100", "peak_cfs_500"]
R = pd.concat([R[keep].rename(columns={f"peak_cfs_{y}": f"tr55_peak_cfs_{y}" for y in (10, 100, 500)}),
               routed_columns(R.cell)], axis=1)
R.to_csv(OUT / "reach_routed.csv", index=False)

C = pd.read_csv(OUT / "culvert_flows.csv")
C = C[unit_of[C.cell] >= 0].reset_index(drop=True)                    # the culverts on real channels
keep = ["pipe_id", "route", "lon", "lat", "height_in", "opening_sqft", "area_acres", "cell",
        "peak_cfs_10", "peak_cfs_100", "peak_cfs_500"]
C = pd.concat([C[keep].rename(columns={f"peak_cfs_{y}": f"tr55_peak_cfs_{y}" for y in (10, 100, 500)}),
               routed_columns(C.cell)], axis=1)
C.to_csv(OUT / "culvert_routed.csv", index=False)

G = pd.read_csv(RAW / "gauge_units.csv", dtype={"site_no": str})
G = pd.concat([G[["site_no", "name", "lat", "lon"]], routed_columns(G.cell)], axis=1)
G.insert(4, "model_area_sq_mi", (net.up_area_km2[unit_of[pd.read_csv(RAW / "gauge_units.csv").cell]] / 2.58999).round(2))
G.to_csv(OUT / "gauge_routed.csv", index=False)

# ------------------------------------------------------------------ every lake and pond
L = pd.read_csv(OUT / "lakes.csv")
for storm in ("100yr", "500yr"):
    y, b = storm[:-2], res[storm, "best"]
    L[f"peak_inflow_cfs_{y}"] = b["lake_peak_in"][L.unit].round(0)
    L[f"peak_outflow_cfs_{y}"] = b["peak"][L.unit].round(0)
    L[f"rise_ft_{y}"] = b["lake_rise"][L.unit].round(1)
    L[f"inflow_volume_acft_{y}"] = np.where(L.unit == main, b["main_in"].sum() * net.dt / CFS / ACFT,
                                            b["volume"][L.unit]).round(0)
L["managed"] = L.unit == main
L.sort_values("surface_acres", ascending=False).to_csv(OUT / "lakes_routed.csv", index=False)

# ------------------------------------------------------------------ the main lake, hour by hour
print(f"Working out the rise of {MAIN_LAKE}...")


def release_to_cap(volume_acft, cap_ft):
    """The steady release (cfs), started with the storm, that keeps the rise under cap_ft."""
    lo, hi = 0.0, 500000.0
    seconds = hours * 3600
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        rise = (volume_acft - mid * seconds / CFS / ACFT).max() / lake_acres
        lo, hi = (mid, hi) if rise > cap_ft else (lo, mid)
    return round(hi, -1)


def spill(inflow_cfs):
    """Lake level (ft above normal) and outflow (cfs) when the lake spills over its outlet: the same
    level-pool routing the network gives every pond (floodrisk/network.py), hour by hour."""
    area, width, dt = net.lake_area_m2[main], net.weir_width_m[main], net.dt
    q = np.asarray(inflow_cfs) / CFS
    h, out_prev, in_prev = 0.0, 0.0, 0.0
    level, outflow = np.zeros(len(q)), np.zeros(len(q))
    for t, qt in enumerate(q):
        inflow = 0.5 * (qt + in_prev)
        in_prev = qt
        lo, hi = 0.0, h + inflow * dt / area + 1e-9
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            if area * (mid - h) / dt - inflow + 0.5 * (WEIR_COEF * width * mid ** 1.5 + out_prev) > 0.0:
                hi = mid
            else:
                lo = mid
        h = 0.5 * (lo + hi)
        out_prev = WEIR_COEF * width * h ** 1.5
        level[t], outflow[t] = h * FT_PER_M, out_prev * CFS
    return level, outflow


hourly = pd.DataFrame({"hour": hours})
summary = {"lake": MAIN_LAKE, **({} if MAIN_LAKE_HOLDS else {"spills_over_outlet": True}), "lake_surface_acres": round(lake_acres), "catchment_sq_mi": round(catchment_sq_mi, 1),
           "storm_hours": HOURS, "share_of_point_rain": round(region_share, 2), "storms": {}}
for storm in STORMS:
    y = storm[:-2]
    entry_out = {}
    for kind in ("best", "low", "high"):
        r = res[storm, kind]
        volume = np.cumsum(r["main_in"]) * net.dt / CFS / ACFT
        if not MAIN_LAKE_HOLDS:                       # it spills: the rise is the level over the outlet
            level, outflow = spill(r["main_in"])
        direct = np.maximum(r["main_in"] - r["streams_in"], 0)            # rain on the lake and its shore
        if kind == "best":
            hourly[f"rain_in_{y}"] = np.cumsum(r["rain"]).round(2)
            hourly[f"streams_cfs_{y}"] = r["streams_in"].round(0)
            hourly[f"rain_on_lake_cfs_{y}"] = direct.round(0)
            hourly[f"volume_acft_{y}"] = volume.round(0)
            hourly[f"rise_ft_{y}"] = (volume / lake_acres if MAIN_LAKE_HOLDS else level).round(2)
            if not MAIN_LAKE_HOLDS:
                hourly[f"outflow_cfs_{y}"] = outflow.round(0)
            when = lambda share: float(hours[np.searchsorted(volume, share * volume[-1])])
            entry_out = {
                "rain_in": round(float(r["rain"].sum()), 2),
                "streams_peak_cfs": round(float(r["streams_in"].max()), -1),
                "streams_peak_hour": float(hours[r["streams_in"].argmax()]),
                "hours_from_burst_to_streams_peak": float(hours[r["streams_in"].argmax()]) - HOURS / 2,
                "volume_from_streams_acft": round(float(r["streams_in"].sum() * net.dt / CFS / ACFT)),
                "volume_rain_on_lake_acft": round(float(direct.sum() * net.dt / CFS / ACFT)),
                "hour_half_volume_in": when(0.5), "hour_90pct_volume_in": when(0.9),
                "fastest_rise_ft_per_hour": round(float(np.max(volume[steps_per_hour:] - volume[:-steps_per_hour]) / lake_acres), 2),
                "release_cfs_to_cap_rise": {f"{c}ft": release_to_cap(volume, c) for c in LAKE_CAPS_FT},
            }
            if not MAIN_LAKE_HOLDS:
                entry_out["fastest_rise_ft_per_hour"] = round(float(np.max(level[steps_per_hour:] - level[:-steps_per_hour])), 2)
                entry_out["peak_outflow_cfs"] = round(float(outflow.max()), -1)
                entry_out["release_cfs_to_cap_rise"] = None      # the outlet sets the release, not an operator
        entry_out[f"inflow_acft_{kind}"] = round(float(volume[-1]))
        entry_out[f"lake_rise_ft_{kind}"] = round(float(volume[-1] / lake_acres if MAIN_LAKE_HOLDS else level.max()), 1)
    summary["storms"][storm] = entry_out
hourly[hourly.hour % 0.5 == 0].to_csv(OUT / "lake_hourly.csv", index=False)

# Which streams bring the water, and when
T = pd.DataFrame({"stream": [n if n else "Unnamed streams" for n in net.name[entry]],
                  "catchment_sq_mi": net.up_area_km2[entry] / 2.58999})
rows = []
for stream, idx in T.groupby("stream").groups.items():
    row = {"stream": stream, "entry_points": len(idx), "catchment_sq_mi": round(T.catchment_sq_mi[idx].sum(), 1)}
    for storm in ("100yr", "500yr"):
        y = storm[:-2]
        q = res[storm, "best"]["entry_flow"][list(idx)].sum(axis=0)
        row[f"volume_acft_{y}"] = round(float(q.sum() * net.dt / CFS / ACFT))
        row[f"peak_cfs_{y}"] = round(float(q.max()), -1)
        row[f"hours_to_peak_{y}"] = round(float(hours[q.argmax()]) - HOURS / 2, 1)
    rows.append(row)
# (a small headwater lake can have no stream flowing in at all: then only the rain on it is listed)
T = pd.DataFrame(rows, columns=["stream", "entry_points", "catchment_sq_mi"]
                 + [f"{c}_{y}" for y in (100, 500) for c in ("volume_acft", "peak_cfs", "hours_to_peak")])
T = T.sort_values("volume_acft_100", ascending=False)
direct_row = {"stream": "Rain on the lake and its shoreline", "entry_points": 0,
              "catchment_sq_mi": round(catchment_sq_mi - T.catchment_sq_mi.sum(), 1)}
for storm in ("100yr", "500yr"):
    y = storm[:-2]
    direct_row[f"volume_acft_{y}"] = summary["storms"][storm]["volume_rain_on_lake_acft"]
T = pd.concat([T, pd.DataFrame([direct_row])], ignore_index=True) if len(T) else pd.DataFrame([direct_row], columns=T.columns)
for y in (100, 500):
    T[f"share_of_volume_{y}"] = (T[f"volume_acft_{y}"] / T[f"volume_acft_{y}"].sum() * 100).round(1)
T.to_csv(OUT / "lake_inflow_by_stream.csv", index=False)
json.dump(summary, open(OUT / "lake_routing_summary.json", "w"), indent=2)
print(json.dumps(summary["storms"]["100yr"], indent=2))
print(T.head(10).to_string(index=False))
print("Done.")
