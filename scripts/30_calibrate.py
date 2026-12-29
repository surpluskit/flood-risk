"""Step 30 (calibration): tune how much rain runs off, and how fast it arrives, to match the gauges.

Stage 8 found the model's floods too big: 1.5x on large streams, 3-4x on small ones. Two settings
in the runoff maths are tuned (floodrisk/runoff.py):

  RUNOFF_STORAGE_FACTOR   x S, the rain the ground can soak up (Curve Number equation).
                          Above 1: less runoff. Mostly trims the smaller, more frequent floods.
  RESPONSE_TIME_FACTOR    x the lag and time of concentration (NRCS lag equation).
                          Above 1: water reaches the stream more slowly. Mostly trims small streams.

WHAT THEY ARE TUNED AGAINST. Only floods the model can make: RAIN floods (step 29 typed every
yearly flood at the gauges as rain or snowmelt/rain-on-snow). Three targets, each scored as the
squared log of model / measured, then averaged:
  1. The regional line for RAIN floods (step 29), 10- and 100-year, for model reaches inside the
     gauged range (pilot: 4.8 to 300 sq mi), in its size bands (pilot: two, so 4 scores).
  2. How much of the rain ran off in the historic floods (step 27's 8 natural gauge floods): 1 score.
The check gauge (pilot: Mill Brook, 4.84 sq mi, the only gauge with a record whose whole catchment
is in the model) is reported as a CHECK, not used as a target. For the pilot: its record sits at about 60% of the regional line
(no big storm fell on it in its 21 years), and as a target that one gauge drags the fit to a
19-times-slower response and more runoff than textbook, which the measured volumes contradict.
The settings are kept inside the grid (storage x1 to x2.5, response x1 to x12).
The model's design floods are the region-wide 24-hour storms of Stage 4, run exactly as there.

Every combination on a grid is run and saved (calibration_grid.csv), because several combinations
fit almost equally well. The best is then found between grid points (Nelder-Mead).

Writes to data/processed/: calibration_grid.csv, calibration_summary.json, calibration_check.csv
(the model against the targets before and after), calibration_reach_peaks.csv (every reach's
design floods with the textbook and the calibrated settings).

Needs data/raw/network.npz (step 10), and steps 27 and 29.
Run:  python scripts/30_calibrate.py     (about 5 minutes)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import history, runoff, storms
from floodrisk.config import (ATLAS14, CHECK_KEY, CHECK_NAME, CHECK_SITE, HISTORY_EVENTS, PROCESSED, RAW, RESPONSE_TIME_FACTOR,
                              ROUTE_STEP_MIN, RUNOFF_STORAGE_FACTOR, WEIR_COEF)
from floodrisk.network import Network

RAW, OUT = RAW, PROCESSED
CFS = 35.3147
MILL_BROOK = CHECK_SITE                      # the check gauge (None if the area has none)
BANDS, FIT_BANDS = history.gauged_bands(OUT)  # FIT_BANDS: the gauged range
MIN_BAND_REACHES = 5                            # a band needs this many model reaches to be scored
STORAGE_GRID = [1.0, 1.25, 1.5, 1.75, 2.0, 2.5]
RESPONSE_GRID = [1, 2, 3, 4, 5, 6, 8, 10, 12]
POOR_SCORE = 0.03                               # typically 1.5 times out (10 ** sqrt(0.03)): not a fit to rely on

net = Network(RAW / "network.npz", WEIR_COEF, ROUTE_STEP_MIN)
base_tp = net.tp_s / float(net.response_factor)          # textbook response, whatever the network was built with
mix = net.cn_mix.astype("float64")
cn_axis = np.arange(101, dtype="float64"); cn_axis[0] = 1
ATLAS = pd.read_csv(OUT / f"{ATLAS14}.csv")
share = float(runoff.areal_reduction(net.up_area_km2[int(net.main)] / 2.58999))
factor = net.unit_rain_factor(uniform=share)
design_rain = {T: storms.nested_storm(ATLAS, f"{T}yr", 24, ROUTE_STEP_MIN) for T in (10, 100, 500)}

REG = pd.read_csv(OUT / "regional_flood_curve_by_type.csv").set_index(["kind", "years"])


def line(kind, T, area):
    return 10 ** (REG.loc[(kind, T), "a"] + REG.loc[(kind, T), "b"] * np.log10(area))


unit_of = np.full(net.cell.max() + 1, -1)
unit_of[net.cell] = np.arange(net.n)
R = pd.read_csv(OUT / "reach_routed.csv")
R = R[~R.area_is_minimum & ~R.below_main_lake & (R.area_sq_mi >= 0.1)]
ru, ra = unit_of[R.cell.to_numpy()], R.area_sq_mi.to_numpy()
# Only the gauged size bands the model has streams in can be scored (an area can be smaller than its gauges)
FIT_BANDS = [(lo, hi) for lo, hi in FIT_BANDS if ((ra >= lo) & (ra < hi)).sum() >= MIN_BAND_REACHES]
GU = pd.read_csv(RAW / "gauge_units.csv", dtype={"site_no": str}).set_index("site_no")
FTF = pd.read_csv(OUT / "flood_type_frequency.csv", dtype={"site_no": str}).set_index("site_no")
HAVE_CHECK = bool(MILL_BROOK) and MILL_BROOK in GU.index and MILL_BROOK in FTF.index
mb_unit = int(GU.loc[MILL_BROOK, "unit"]) if HAVE_CHECK else None
MB = FTF.loc[MILL_BROOK] if HAVE_CHECK else None

# The historic floods whose volume step 27 could measure (natural flow, rain gauges caught the storm)
H = pd.read_csv(OUT / "historic_floods.csv", dtype={"site_no": str}).dropna(subset=["measured_runoff_in", "model_runoff_in"])
H = H[~H.flow_changed_by_dam.astype(bool) & ~H.rain_gauges_missed_storm.astype(bool)]
land = net.lake_area_m2 == 0


def runoff_table(storage_factor):
    per_cn = np.array([runoff.runoff_depth(np.maximum(p, 1e-9), cn_axis, storage_factor) for p in net.rain_axis])
    return (mix @ per_cn.T).astype("float32")


def volume_ratio(storage_factor):
    """Median over the historic floods of model runoff / measured runoff."""
    if H.empty:
        return float("nan")
    curve = np.average(runoff_table(storage_factor)[land], axis=0, weights=net.area_m2[land])
    return float(np.median(np.interp(H.basin_rain_in, net.rain_axis, curve) / H.measured_runoff_in))


def evaluate(storage_factor, response_factor, years=(10, 100), keep=None):
    """Score one combination. `keep`, if given, collects every reach's peak flow."""
    net.qtab = runoff_table(storage_factor)
    net.tp_s = base_tp * response_factor
    row = dict(storage_factor=round(storage_factor, 3), response_factor=round(response_factor, 3),
               volume_ratio=round(volume_ratio(storage_factor), 3))
    for T in years:
        peak = net.run(design_rain[T], factor, 96)[0].max(axis=1) * CFS
        ratio = peak[ru] / line("rain", T, ra)
        if keep is not None:
            keep[f"peak_cfs_{T}"] = peak[ru].round(0)
        for lo, hi in BANDS:
            these = ratio[(ra >= lo) & (ra < hi)]        # (none, if the area has no streams of that size)
            row[f"ratio_{T}yr_{lo:g}-{hi:g}"] = round(float(np.median(these)), 3) if len(these) else float("nan")
        if HAVE_CHECK:
            row[f"{CHECK_KEY}_{T}yr_cfs"] = round(float(peak[mb_unit]))
            if f"rain_q{T}_cfs" in MB and pd.notna(MB[f"rain_q{T}_cfs"]):
                row[f"{CHECK_KEY}_{T}yr_ratio"] = round(float(peak[mb_unit] / MB[f"rain_q{T}_cfs"]), 3)
    scores = [row[f"ratio_{T}yr_{lo:g}-{hi:g}"] for T in (10, 100) for lo, hi in FIT_BANDS]
    scores += [row["volume_ratio"]]
    scores = [x for x in scores if np.isfinite(x) and x > 0]    # an area can lack floods or streams of some size
    if not scores:
        raise SystemExit("There is nothing to calibrate against: no usable historic flood and no stream of a gauged size. "
                         "Give the runoff settings in a [calibration] table in the locale file (see locales/README.md).")
    row["score"] = round(float(np.mean(np.log10(scores) ** 2)), 5)
    return row


used = H.event.astype(str).value_counts()
print("Historic floods in the fit: " + (", ".join(f"{ev} ({used[ev]} gauges)" for ev in HISTORY_EVENTS if ev in used) or "none"))
for ev in HISTORY_EVENTS:
    if ev not in used:
        print(f"  NOTE: the {ev} flood is NOT in the fit: no gauge has a usable runoff volume for it (see historic_floods.csv)")

print("1/3  Every combination on the grid...")
grid = [evaluate(s, r) for s in STORAGE_GRID for r in RESPONSE_GRID]
GRID = pd.DataFrame(grid).sort_values("score")
GRID.to_csv(OUT / "calibration_grid.csv", index=False)
print(GRID.head(10).to_string(index=False))

print("2/3  The best combination between grid points...")
best = GRID.iloc[0]
lo_, hi_ = np.log([min(STORAGE_GRID), min(RESPONSE_GRID)]), np.log([max(STORAGE_GRID), max(RESPONSE_GRID)])
fit = optimize.minimize(lambda x: evaluate(*np.exp(np.clip(x, lo_, hi_)))["score"] + float(np.sum((x - np.clip(x, lo_, hi_)) ** 2)),
                        np.log([best.storage_factor, best.response_factor]), method="Nelder-Mead",
                        options=dict(xatol=0.01, fatol=1e-5, maxiter=60))
s_best, r_best = np.exp(np.clip(fit.x, lo_, hi_))
# Rounded to what the data can tell apart (the score is nearly flat near the best)
s_use, r_use = round(s_best * 20) / 20, round(r_best * 4) / 4
print(f"     best: storage x{s_best:.3f}, response x{r_best:.3f}  ->  using x{s_use:.2f}, x{r_use:.2f}")

print("3/3  Before and after...")
kb, ka = {}, {}
before = evaluate(1.0, 1.0, years=(10, 100, 500), keep=kb)
after = evaluate(s_use, r_use, years=(10, 100, 500), keep=ka)
pd.DataFrame({"rank": R["rank"].to_numpy(), "area_sq_mi": ra, **{f"textbook_{k}": v for k, v in kb.items()},
              **{f"calibrated_{k}": v for k, v in ka.items()}}).to_csv(OUT / "calibration_reach_peaks.csv", index=False)
CHECK = pd.DataFrame([dict(setting="textbook (Stages 3-8)", **before), dict(setting="calibrated", **after)])
CHECK.to_csv(OUT / "calibration_check.csv", index=False)
print(CHECK.T.to_string())
near = GRID[GRID.score <= 1.5 * GRID.score.min()]
summary = dict(
    targets=(f"rain-flood regional line (10, 100 yr; {FIT_BANDS[0][0]:.1f}-{FIT_BANDS[-1][1]:g} sq mi) and historic "
             f"runoff volumes" + (f"; {CHECK_NAME} as a check" if HAVE_CHECK else "")),
    best_storage_factor=round(float(s_best), 3), best_response_factor=round(float(r_best), 3),
    use_storage_factor=s_use, use_response_factor=r_use, score_before=before["score"], score_after=after["score"],
    equally_good_on_grid=near[["storage_factor", "response_factor", "score"]].to_dict("records"),
    config_matches=bool(abs(RUNOFF_STORAGE_FACTOR - s_use) < 1e-9 and abs(RESPONSE_TIME_FACTOR - r_use) < 1e-9),
    bands_in_fit=[[float(lo), float(hi)] for lo, hi in FIT_BANDS],    # the gauged sizes this area has streams in
    before=before, after=after, poor_fit=bool(after["score"] > POOR_SCORE))
json.dump(summary, open(OUT / "calibration_summary.json", "w"), indent=2)
if summary["poor_fit"]:
    print(f"WARNING: the model does not match the gauges well here, even at its best (typically {10 ** after['score'] ** 0.5:.1f} "
          "times out). Do not rely on this area's results until the cause is found. Look for the size band that is furthest "
          "from 1 above.")
if not summary["config_matches"]:
    print(f"NOTE: the calibrated settings (storage x{s_use}, response x{r_use}) differ from the ones in use. "
          "Rerun steps 08 onwards (scripts/run_locale.py does this), or pin them under [calibration] in the "
          "locale file.")
print("Done.")
