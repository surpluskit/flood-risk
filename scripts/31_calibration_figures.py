"""Step 31 (calibration): charts of rain floods vs snow floods, and of the calibration.

Run:  python scripts/31_calibration_figures.py
"""
import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import FIGURES, PROCESSED
from floodrisk import history
from floodrisk.history import band_label
from floodrisk.names import gauge_name, two_lines
from floodrisk.credits import save_figure

DATA, FIGS = PROCESSED, FIGURES
INK, GREY, RAIN, SNOW, BOTH, OLD, NEW = "#111111", "#777777", "#1f5f99", "#7fb2d9", "#111111", "#c4462b", "#2a8c55"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
FT = pd.read_csv(DATA / "flood_types.csv", dtype={"site_no": str}, parse_dates=["date"])
FTF = pd.read_csv(DATA / "flood_type_frequency.csv", dtype={"site_no": str})
REGT = pd.read_csv(DATA / "regional_flood_curve_by_type.csv").set_index(["kind", "years"])
SKEW = json.load(open(DATA / "history_summary.json"))["regional_skew"]
TS = json.load(open(DATA / "flood_types_summary.json"))
CAL = json.load(open(DATA / "calibration_summary.json"))
GRID = pd.read_csv(DATA / "calibration_grid.csv")
PEAKS = pd.read_csv(DATA / "calibration_reach_peaks.csv")
MONTHS = "Oct Nov Dec Jan Feb Mar Apr May Jun Jul Aug Sep".split()
# The example gauge: the smallest with 30+ years and 10+ floods of each kind (pilot: Mill Creek at Mountainhome)
_ok = FTF[(FTF.years >= 30) & (FTF.rain_years >= 10) & (FTF.snow_years >= 10)]
EXAMPLE = (_ok if len(_ok) else FTF.sort_values("years", ascending=False).head(1)).sort_values("usgs_sq_mi").site_no.iloc[0]
N_GAUGES = len(FTF)
BANDS = [band_label(b) for b in history.gauged_bands(DATA)[0]]


def line(kind, T, a):
    return 10 ** (REGT.loc[(kind, T), "a"] + REGT.loc[(kind, T), "b"] * np.log10(a))


# ---------------------------------------------------------------- Figure 28: rain floods and snow floods
def flood_types_chart():
    fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(16, 5.4), gridspec_kw=dict(width_ratios=[1.1, 1.2, 1]))
    m = FT.date.dt.month
    order = [10, 11, 12, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    rain = [((m == k) & (FT.flood_type == "rain")).sum() for k in order]
    snow = [((m == k) & (FT.flood_type == "snow")).sum() for k in order]
    a1.bar(MONTHS, rain, color=RAIN, label="Rain flood (no snow on the ground)")
    a1.bar(MONTHS, snow, bottom=rain, color=SNOW, label="Snowmelt or rain-on-snow flood")
    a1.set_ylabel("Yearly floods (the biggest of each year)")
    a1.set_title(f"Each year's biggest flood, by month\n({TS['yearly_floods']} floods at {FT.site_no.nunique()} gauges)")
    a1.legend(frameon=False, fontsize=8.5, loc="upper left")
    a1.tick_params(axis="x", labelsize=8.5)

    # middle: one gauge, the two kinds and the curve joining them
    t = FT[FT.site_no == EXAMPLE]
    row = FTF.set_index("site_no").loc[EXAMPLE]
    q_all = t.sort_values("peak_cfs", ascending=False)
    T_all = (len(q_all) + 1) / np.arange(1, len(q_all) + 1)
    for kind, col, lab in (("rain", RAIN, "rain flood"), ("snow", SNOW, "snow flood")):
        sel = (q_all.flood_type == kind).to_numpy()
        a2.scatter(T_all[sel], q_all.peak_cfs.to_numpy()[sel], s=24, color=col, edgecolor="white", lw=0.4,
                   zorder=5, label=f"Measured yearly flood: {lab}")
    parts = {}
    for kind in ("rain", "snow"):
        x = t[t.flood_type == kind].peak_cfs.to_numpy()
        mm, sd, _, w, _ = history.lp3_moments(x, SKEW)
        parts[kind] = (len(x) / len(t), mm, sd, w)
    grid_q = np.logspace(2, 4, 300)
    cdf = {k: w * history.stats.pearson3.cdf((np.log10(grid_q) - mm) / sd, g) for k, (w, mm, sd, g) in parts.items()}
    joined = cdf["rain"] + cdf["snow"]
    rain_only = cdf["rain"] + parts["snow"][0]
    snow_only = cdf["snow"] + parts["rain"][0]
    for c, col, ls, lab in ((snow_only, SNOW, "-", "Snow floods alone"), (rain_only, RAIN, "-", "Rain floods alone"),
                            (joined, BOTH, "--", "All floods: the two joined")):
        ok = c < 0.999
        a2.plot(1 / (1 - c[ok]), grid_q[ok], color=col, lw=2 if col != BOTH else 1.6, ls=ls, label=lab)
    a2.set_xscale("log"); a2.set_yscale("log"); a2.set_xlim(1, 500); a2.set_ylim(100, 5000)
    a2.set_xticks([1, 2, 5, 10, 25, 100, 500], ["1", "2", "5", "10", "25", "100", "500"])
    a2.set_xlabel("Return period (years)"); a2.set_ylabel("Peak flow (cfs)")
    a2.set_title(f"Joining the two kinds: {two_lines(gauge_name(row['name']))} ({row.usgs_sq_mi:g} sq mi, {int(row.years)} years)")
    a2.legend(frameon=False, fontsize=8.2, loc="upper left")

    # right: rain floods' share of the T-year flood at every gauge
    Tlist = [2, 10, 100, 500]
    for _, r in FTF.iterrows():
        y = [r.get(f"rain_q{T}_cfs", np.nan) / r[f"all_q{T}_cfs"] if pd.notna(r.get(f"rain_q{T}_cfs")) else 0
             for T in Tlist]
        a3.plot(Tlist, y, "-o", color=RAIN, alpha=0.35, ms=3, lw=1)
    med = [np.median([(r.get(f"rain_q{T}_cfs") if pd.notna(r.get(f"rain_q{T}_cfs")) else 0) / r[f"all_q{T}_cfs"]
                      for _, r in FTF.iterrows()]) for T in Tlist]
    a3.plot(Tlist, med, "-o", color=INK, lw=2.2, ms=6, label=f"Median of {N_GAUGES} gauges")
    for T, v in zip(Tlist, med):
        a3.annotate(f"{v:.2f}", (T, v), textcoords="offset points", xytext=(4, -14), fontsize=9)
    a3.set_xscale("log"); a3.set_xticks(Tlist, [str(T) for T in Tlist]); a3.set_ylim(0, 1.12)
    a3.set_xlabel("Return period (years)")
    a3.set_ylabel("Rain floods alone / all floods")
    a3.set_title("Rain floods alone, as a share of\nthe T-year flood, at each gauge")
    a3.legend(frameon=False, fontsize=8.5, loc="lower right")
    fig.tight_layout()
    save_figure(fig, FIGS / "28_flood_types.png", dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------- Figure 29: calibration
def calibration_chart():
    fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(16.5, 5.6), gridspec_kw=dict(width_ratios=[1.25, 1.15, 0.9]))
    A = np.logspace(-1, np.log10(400), 60)
    a1.scatter(PEAKS.area_sq_mi, PEAKS.textbook_peak_cfs_100, s=3, color=OLD, alpha=0.18, lw=0)
    a1.scatter(PEAKS.area_sq_mi, PEAKS.calibrated_peak_cfs_100, s=3, color=NEW, alpha=0.25, lw=0)
    smallest = REGT.loc[("rain", 100), "smallest_sq_mi"]
    a1.axvspan(0.1, smallest, color="#f2f2f2", zorder=0)
    a1.plot(A, line("rain", 100, A), color=RAIN, lw=2.2, label=f"Gauges: 100-year RAIN flood (line through {int(REGT.loc[('rain', 100), 'gauges'])})")
    se = REGT.loc[("rain", 100), "factor_of_scatter"]
    a1.fill_between(A, line("rain", 100, A) / se, line("rain", 100, A) * se, color=RAIN, alpha=0.12, lw=0,
                    label=f"Gauges' scatter ({se:.2f}x either way)")
    a1.plot([], [], "o", color=OLD, label="Model, textbook settings (Stages 3-8)")
    a1.plot([], [], "o", color=NEW, label="Model, calibrated")
    a1.text(0.12, 25, "smaller than any gauged\ncatchment: line extended", fontsize=8.5, color=GREY)
    a1.set_xscale("log"); a1.set_yscale("log"); a1.set_xlim(0.1, 400); a1.set_ylim(15, 2e5)
    a1.set_xlabel("Catchment (sq mi)"); a1.set_ylabel("100-year peak flow (cfs)")
    a1.set_title("Every stream reach: 100-year flood")
    a1.legend(frameon=False, fontsize=8.3, loc="upper left", markerscale=2.5)

    # middle: median ratio by size band and storm, before and after
    bands = BANDS
    labels = [re.sub(r"(\d+\.\d)\d+", r"\1", b) for b in bands]       # 4.84 -> 4.8
    xs = np.arange(len(bands))
    for i, (T, mk) in enumerate(((10, "o"), (100, "s"), (500, "^"))):
        b = [CAL["before"][f"ratio_{T}yr_{k}"] for k in bands]
        a = [CAL["after"][f"ratio_{T}yr_{k}"] for k in bands]
        off = (i - 1) * 0.22
        a2.scatter(xs + off, b, marker=mk, color=OLD, s=40, zorder=4)
        a2.scatter(xs + off, a, marker=mk, color=NEW, s=40, zorder=5)
        for x_, b_, a_ in zip(xs + off, b, a):
            a2.annotate("", (x_, a_), (x_, b_), arrowprops=dict(arrowstyle="->", color=GREY, lw=0.8))
        a2.scatter([], [], marker=mk, color=GREY, label=f"{T}-year flood")
    a2.axhline(1, color=RAIN, lw=1.5)
    a2.axhspan(1 / 1.37, 1.37, color=RAIN, alpha=0.1, lw=0)
    a2.axvspan(-0.5, len(bands) - len(history.gauged_bands(DATA)[1]) - 0.5, color="#f2f2f2", zorder=0)
    a2.set_yscale("log"); a2.set_yticks([0.5, 1, 2, 4, 8], ["0.5", "1", "2", "4", "8"])
    a2.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    a2.set_xticks(xs, labels); a2.set_xlim(-0.5, len(bands) - 0.5)
    a2.set_xlabel("Catchment (sq mi); grey = below the smallest gauge")
    a2.set_ylabel("Model / gauges' rain-flood line (median)")
    a2.set_title("Before (red) and after (green)")
    a2.legend(frameon=False, fontsize=8.5, loc="upper right")

    # right: the grid of settings
    piv = GRID.pivot(index="storage_factor", columns="response_factor", values="score")
    im = a3.imshow(np.sqrt(piv.to_numpy()), origin="lower", cmap="Greys_r", aspect="auto",
                   vmax=np.sqrt(piv.to_numpy()).min() * 4)
    a3.set_xticks(range(len(piv.columns)), [f"{c:g}" for c in piv.columns])
    a3.set_yticks(range(len(piv.index)), [f"{c:g}" for c in piv.index])
    cx = np.interp(CAL["use_response_factor"], piv.columns, range(len(piv.columns)))
    cy = np.interp(CAL["use_storage_factor"], piv.index, range(len(piv.index)))
    a3.plot(cx, cy, "*", color=NEW, ms=16, mec="white")
    a3.annotate(f"chosen: x{CAL['use_storage_factor']:g} storage,\nx{CAL['use_response_factor']:g} response",
                (cx, cy), textcoords="offset points", xytext=(-95, 30), fontsize=8.5, color=INK, weight="bold",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=NEW), arrowprops=dict(arrowstyle="-", color=NEW))
    a3.set_xlabel("Response time x (slower ->)"); a3.set_ylabel("Soil storage x (less runoff ->)")
    a3.set_title("Fit of each setting (darker = better;\nwhite = far off)")
    cb = fig.colorbar(im, ax=a3, fraction=0.05, pad=0.03, extend="max")
    cb.set_label("typical misfit (log10 units)")
    fig.tight_layout()
    save_figure(fig, FIGS / "29_calibration.png", dpi=130)
    plt.close(fig)


flood_types_chart()
calibration_chart()
print("Done.")
