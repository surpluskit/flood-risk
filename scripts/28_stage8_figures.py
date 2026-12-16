"""Step 28 (Stage 8): charts of the model against the floods that actually happened.

Run:  python scripts/28_stage8_figures.py
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import history
from floodrisk.config import (CHECK_KEY, CHECK_NAME, CHECK_RAIN, CHECK_SITE, CHECK_SLUG, FIGURE_CHOICES, FIGURES,
                              FREQ_MIN_YEARS, HISTORY_STORMS, NOTES, PROCESSED, RAIN_STATIONS, RAW)
from floodrisk.credits import save_figure
from floodrisk.names import gauge_name, short_gauge as short

RAW, DATA, FIGS = RAW, PROCESSED, FIGURES
INK, GREY, MODEL, GAUGE, DAM = "#111111", "#777777", "#c4462b", "#1f5f99", "#9aa9b8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
FF = pd.read_csv(DATA / "flood_frequency.csv", dtype={"site_no": str})
REG = pd.read_csv(DATA / "regional_flood_curve.csv").set_index("years")
REACH = pd.read_csv(DATA / "reach_routed.csv")
H = pd.read_csv(DATA / "historic_floods.csv", dtype={"site_no": str, "event": str})
HAVE_CHECK = bool(CHECK_SITE) and (DATA / f"{CHECK_SLUG}_floods.csv").exists()
MB = pd.read_csv(DATA / f"{CHECK_SLUG}_floods.csv", parse_dates=["date"]) if HAVE_CHECK else None
EVENTS = list(HISTORY_STORMS)
NUMBER = {1: "one", 2: "two", 3: "three", 4: "four"}
S = json.load(open(DATA / "history_summary.json"))
P = pd.read_csv(DATA / "history_peaks.csv", dtype={"site_no": str, "codes": str})
OK = ~REACH.area_is_minimum & ~REACH.below_main_lake & (REACH.area_sq_mi >= 0.1)
SMALLEST = FF.usgs_sq_mi.min()
HG = pd.read_csv(DATA / "history_gauges.csv", dtype={"site_no": str})
# Gauges labelled on the 100-year chart: the locale's choice, else the three smallest and three largest
_by_size = FF.sort_values("usgs_sq_mi").site_no.tolist()
LABELLED = set(FIGURE_CHOICES.get("label_gauges", _by_size[:3] + _by_size[-3:]))


def regional(T, a):
    return 10 ** (REG.loc[T, "a"] + REG.loc[T, "b"] * np.log10(a))


def km(lat1, lon1, lat2, lon2):
    return 6371 * np.hypot(np.radians(lat2 - lat1), np.radians(lon2 - lon1) * np.cos(np.radians(lat1)))


def log_range(values, lo_pad=1.0, hi_pad=1.0):
    v = np.asarray(values, float)
    return 10 ** np.floor(np.log10(v.min() / lo_pad)), 10 ** np.ceil(np.log10(v.max() * hi_pad))


# ---------------------------------------------------------------- Figure 25: flood frequency
def frequency_chart():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(14.5, 6.0), gridspec_kw=dict(width_ratios=[1, 1.25]))
    # left: the check gauge (or, without one, the longest natural record)
    site = CHECK_SITE if HAVE_CHECK else FF.sort_values("natural_years").site_no.iloc[-1]
    mb = FF[FF.site_no == site].iloc[0]
    pk = P[(P.site_no == site) & P.peak_cfs.notna()].peak_cfs.to_numpy()
    x, T = history.plotting_position(pk)
    a1.scatter(T, x, s=26, color=GAUGE, zorder=5, label=f"Measured yearly floods, {int(mb.first_year)}-{int(mb.last_year)}")
    Ts = np.logspace(np.log10(1.05), np.log10(500), 80)
    lo, hi = history.lp3_interval(pk, S["regional_skew"], Ts)
    a1.fill_between(Ts, lo, hi, color=GAUGE, alpha=0.12, lw=0, label="Gauge curve, 90% range")
    a1.plot(Ts, history.lp3_quantile(mb.log_mean, mb.log_sd, mb.skew_used, Ts), color=GAUGE, lw=1.8,
            label="Gauge curve (log-Pearson III)")
    reg_pts = [regional(T_, mb.usgs_sq_mi) for T_ in (10, 100, 500)]
    a1.plot([10, 100, 500], reg_pts, "s--", color=GREY, ms=6, lw=1,
            label=f"Regional line, {len(FF)} gauges ({FF.usgs_sq_mi.min():.1f}-{FF.usgs_sq_mi.max():g} sq mi)")
    mq = [S[CHECK_KEY][f"model_q{T_}"] for T_ in (10, 100, 500)] if HAVE_CHECK else []
    if HAVE_CHECK:
        a1.plot([10, 100, 500], mq, "D-", color=MODEL, ms=8, lw=1.5, label="Model design floods (Stage 4)")
    for T_, q in zip((10, 100, 500), mq):
        a1.annotate(f"{q:,.0f}", (T_, q), textcoords="offset points", xytext=(6, 4), fontsize=9, color=MODEL)
    for T_, q in zip((10, 100, 500), [mb.q10_cfs, mb.q100_cfs, mb.q500_cfs]):
        a1.annotate(f"{q:,.0f}", (T_, q), textcoords="offset points", xytext=(6, -12), fontsize=9, color=GAUGE)
    a1.set_xscale("log"); a1.set_yscale("log")
    a1.set_xticks([1, 2, 5, 10, 25, 100, 500], ["1", "2", "5", "10", "25", "100", "500"])
    a1.set_xlabel("Return period (years)"); a1.set_ylabel("Peak flow (cfs)")
    a1.set_title(f"{gauge_name(mb['name'])}, {mb.usgs_sq_mi:g} sq mi, "
                 + ("all in the model" if HAVE_CHECK else "the longest natural record"))
    a1.legend(frameon=False, fontsize=8.5, loc="upper left")
    a1.set_ylim(*FIGURE_CHOICES.get("check_gauge_ylim", log_range(np.r_[pk, mq, mb.q500_high], 1.6, 1.5)))

    # right: 100-year flood against catchment size
    r = REACH[OK]
    a2.scatter(r.area_sq_mi, r.routed_peak_cfs_100, s=3, color=MODEL, alpha=0.25, lw=0, zorder=2)
    a2.axvspan(0.1, SMALLEST, color="#f2f2f2", zorder=0)
    a2.text(0.12, 40, "smaller than any gauged catchment:\nthe line is extended here", fontsize=8.5, color=GREY,
            va="bottom")
    A = np.logspace(-1, np.log10(600), 50)
    se = REG.loc[100, "std_error_log10"]
    a2.plot(A, regional(100, A), color=GAUGE, lw=1.6, zorder=4)
    a2.fill_between(A, regional(100, A) / 10 ** se, regional(100, A) * 10 ** se, color=GAUGE, alpha=0.12, lw=0)
    a2.errorbar(FF.usgs_sq_mi, FF.q100_cfs, yerr=[FF.q100_cfs - FF.q100_low, FF.q100_high - FF.q100_cfs],
                fmt="o", color=GAUGE, ms=6, mec="white", capsize=2, lw=1, zorder=6)
    for _, g in FF.iterrows():
        if g.site_no in LABELLED:
            a2.annotate(short(g["name"]).split(" near")[0].split(" at ")[0], (g.usgs_sq_mi, g.q100_cfs),
                        textcoords="offset points", xytext=(6, -10), fontsize=7.5, color=GAUGE)
    a2.set_xscale("log"); a2.set_yscale("log")
    a2.set_xlabel("Catchment area (sq mi)"); a2.set_ylabel("100-year flood (cfs)")
    a2.set_xlim(0.1, 600); a2.set_ylim(30, 1.2e5)
    rows = {r_["area_band_sq_mi"]: r_ for r_ in S["regional_comparison"]}
    txt = "\n".join(f"{k} sq mi: model {v['median_ratio_100']:.1f}x the line" for k, v in rows.items())
    a2.text(0.98, 0.04, "Median, model 100-year flood vs. regional line\n" + txt, transform=a2.transAxes,
            ha="right", va="bottom", fontsize=8.5, color=INK,
            bbox=dict(facecolor="white", edgecolor="#cccccc", boxstyle="round,pad=0.4"))
    a2.set_title("100-year flood: every stream reach against the gauges")
    handles = [Line2D([], [], ls="", marker="o", ms=4, color=MODEL, alpha=0.6, label="Model, each stream reach"),
               Line2D([], [], ls="", marker="o", ms=6, color=GAUGE, mec="white",
                      label=f"USGS gauge ({FREQ_MIN_YEARS}+ natural years), 90% range"),
               Line2D([], [], color=GAUGE, lw=1.6, label="Regional line through the gauges (band: typical scatter)")]
    a2.legend(handles=handles, frameon=False, fontsize=8.5, loc="upper left")
    fig.suptitle("Stage 8: the model's design floods against the gauges' own flood records",
                 x=0.01, ha="left", weight="bold", fontsize=13)
    fig.subplots_adjust(left=0.06, right=0.99, top=0.88, bottom=0.11, wspace=0.18)
    save_figure(fig, FIGS / "25_flood_frequency_check.png", dpi=170)
    plt.close(fig)
    print("  wrote 25_flood_frequency_check.png")


# ---------------------------------------------------------------- Figure 26: the three historic floods
def historic_chart():
    ev_peaks = np.load(RAW / "stage8_event_peaks.npz")
    unit = ev_peaks["reach_unit"]
    fig, axes = plt.subplots(1, len(EVENTS), figsize=(5 * len(EVENTS), 5.6), sharey=True, squeeze=False)
    axes = axes[0]
    for ax, ev in zip(axes, EVENTS):
        rs = S[f"rain_{ev}"]
        p = ev_peaks[f"peak_{ev}"][unit]
        ax.scatter(REACH.area_sq_mi[OK], (p / REACH.area_sq_mi)[OK], s=3, color=MODEL, alpha=0.25, lw=0)
        h = H[(H.event == ev) & H.measured_peak_cfs.notna()]
        dam = h.peak_changed_by_dam.astype(str) == "True"
        ax.scatter(h.usgs_sq_mi[~dam], h.measured_cfs_per_sq_mi[~dam], s=55, color=GAUGE, edgecolor="white", zorder=5)
        ax.scatter(h.usgs_sq_mi[dam], h.measured_cfs_per_sq_mi[dam], s=55, facecolor="white", edgecolor=DAM, lw=1.5,
                   zorder=5)
        nat = h[~dam].sort_values("measured_cfs_per_sq_mi", ascending=False).reset_index(drop=True)
        for i, g in nat.iterrows():
            lab = short(g["name"]).split(" near")[0].split(" at ")[0].split(" above")[0]
            rp = f" ~{g.return_period_yr:.0f} yr" if pd.notna(g.return_period_yr) else ""
            ax.annotate(f"{lab}{rp}", (g.usgs_sq_mi, g.measured_cfs_per_sq_mi), xytext=(1.3, 75 / 1.3 ** i),
                        fontsize=7.3, color=GAUGE,
                        arrowprops=dict(arrowstyle="-", color=GAUGE, lw=0.5, alpha=0.6))
        ax.set_xscale("log"); ax.set_yscale("log")
        ax.set_xlim(0.1, 600); ax.set_ylim(10, 2e4)
        ax.axvspan(0.1, SMALLEST, color="#f4f4f4", zorder=0)
        ax.set_xlabel("Catchment area (sq mi)")
        ax.set_title(f"{ev}: {HISTORY_STORMS[ev][2].split(',')[0]}", fontsize=11)
        ax.text(0.98, 0.97, f"Rain on the modelled area: {rs['area_rain_in']:.1f} in over {rs['days'][5:10]} to "
                            f"{rs['days'][-5:]}\nas rare as a ~{rs['return_period_storm_total_yr']:.0f}-year storm "
                            f"(wettest day ~{rs['return_period_wettest_day_yr']:.0f}-year)",
                transform=ax.transAxes, ha="right", va="top", fontsize=8.3,
                bbox=dict(facecolor="white", edgecolor="#cccccc", boxstyle="round,pad=0.35"))
    axes[0].set_ylabel("Peak flow per square mile (cfs / sq mi)")
    handles = [Line2D([], [], ls="", marker="o", ms=4, color=MODEL, alpha=0.6,
                      label="Model rerun with the rain that fell, each stream reach"),
               Line2D([], [], ls="", marker="o", ms=7, color=GAUGE, mec="white",
                      label="Measured peak, natural flow (with its return period at that gauge)"),
               Line2D([], [], ls="", marker="o", ms=7, mfc="white", mec=DAM, mew=1.5,
                      label="Measured peak, held back by flood-control dams")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle(f"The {NUMBER.get(len(EVENTS), len(EVENTS))} historic floods: measured peaks at the gauges and the "
                 "model rerun with the measured rain",
                 x=0.01, ha="left", weight="bold", fontsize=13)
    fig.text(0.01, 0.93, NOTES.get("historic_floods_chart", "Most gauges drain land outside the modelled area, "
                                    "which got different rain: compare the levels, not single points."),
             fontsize=9, color=GREY)
    fig.subplots_adjust(left=0.06, right=0.99, top=0.86, bottom=0.18, wspace=0.08)
    save_figure(fig, FIGS / "26_historic_floods.png", dpi=170)
    plt.close(fig)
    print("  wrote 26_historic_floods.png")


# ---------------------------------------------------------------- Figure 27: volume, and the check gauge's floods
def runoff_chart():
    fig, axes = plt.subplots(1, 2 if HAVE_CHECK else 1, figsize=(14 if HAVE_CHECK else 7.5, 5.8), squeeze=False)
    a1 = axes[0][0]
    net = np.load(RAW / "network.npz")
    land = net["lake_area_m2"] == 0
    curve = np.average(net["qtab"][land], axis=0, weights=net["area_m2"][land])
    rain = np.arange(curve.size) * float(net["qtab_step"])
    a1.plot(rain, curve, color=MODEL, lw=2, label="Model: runoff from the soils and land cover (Curve Numbers)")
    a1.plot([0, 12], [0, 12], color=GREY, lw=0.8, ls=":", label="All the rain runs off")
    d = H.dropna(subset=["measured_runoff_in", "basin_rain_in"])
    for _, g in d.iterrows():
        dam = str(g.flow_changed_by_dam) == "True"
        missed = str(g.get("rain_gauges_missed_storm")) == "True"
        style = dict(s=55, zorder=5)
        if dam or missed:
            style.update(facecolor="white", edgecolor=DAM, lw=1.5)
        else:
            style.update(color=GAUGE, edgecolor="white")
        a1.scatter(g.basin_rain_in, g.measured_runoff_in, **style)
        if not (dam or missed):
            a1.annotate(f"{g.event} {short(g['name']).split(' near')[0].split(' at ')[0]}",
                        (g.basin_rain_in, g.measured_runoff_in), textcoords="offset points", xytext=(6, -3),
                        fontsize=7.3, color=GAUGE)
    a1.set_xlim(0, 12); a1.set_ylim(0, 14)
    a1.set_xlabel("Rain on the catchment during the storm (inches, nearest rain gauges)")
    a1.set_ylabel("Water that ran off past the gauge (inches over the catchment)")
    rv = S["runoff_volume"]
    a1.set_title(f"How much ran off: the model's volume is about {rv['median_model_over_measured']:.1f}x the measured")
    handles = a1.get_legend_handles_labels()[0] + [
        Line2D([], [], ls="", marker="o", ms=7, color=GAUGE, mec="white", label="Measured, natural flow"),
        Line2D([], [], ls="", marker="o", ms=7, mfc="white", mec=DAM, mew=1.5,
               label="Measured, but dams held water back, or more ran off than the rain gauges caught")]
    a1.legend(handles=handles, frameon=False, fontsize=8.3, loc="upper left")

    if HAVE_CHECK:
        check_gauge_floods(axes[0][1])
    fig.suptitle(NOTES.get("runoff_check_chart", "How much of the rain ran off, and the check gauge's floods one by one"),
                 x=0.01, ha="left", weight="bold", fontsize=13)
    fig.subplots_adjust(left=0.06 if HAVE_CHECK else 0.1, right=0.99, top=0.88, bottom=0.1, wspace=0.18)
    save_figure(fig, FIGS / "27_runoff_check.png", dpi=170)
    plt.close(fig)
    print("  wrote 27_runoff_check.png")


def check_gauge_floods(a2):
    """Right panel of figure 27: each yearly flood at the check gauge, rerun with the rain measured beside it."""
    winter = MB.season.str.startswith("winter")
    a2.scatter(MB.measured_cfs[winter], MB.model_cfs[winter].clip(lower=1), s=40, facecolor="white",
               edgecolor=DAM, lw=1.5, label="Winter and spring floods (snowmelt: the model has no snow)")
    a2.scatter(MB.measured_cfs[~winter], MB.model_cfs[~winter].clip(lower=1), s=60, color=MODEL, edgecolor="white",
               label="Summer and autumn floods (rain)", zorder=5)
    for _, g in MB.iterrows():
        a2.annotate(f"{g.date:%b %Y}\n{g.rain_4day_in:.1f} in", (g.measured_cfs, max(g.model_cfs, 1)),
                    textcoords="offset points", xytext=(5, -4), fontsize=6.8, color=GREY if g.season.startswith("w")
                    else MODEL)
    lo, hi = log_range(MB.measured_cfs)
    top = 5 * hi if MB.model_cfs.max() < 5 * hi else 10 ** np.ceil(np.log10(MB.model_cfs.max() * 1.5))
    lim = [1, top]
    a2.plot(lim, lim, color=INK, lw=0.8)
    a2.text(0.6 * hi, 0.45 * hi, "model = measured", fontsize=8, color=INK)
    a2.set_xscale("log"); a2.set_yscale("log")
    a2.set_xlim(lo, hi); a2.set_ylim(1, top)
    g = HG.set_index("site_no").loc[CHECK_SITE]
    st = RAIN_STATIONS.get(CHECK_RAIN)
    away = f" {km(float(g.lat), float(g.lon), st[2], st[1]):.0f} km away" if st else " nearby"
    a2.set_xlabel("Measured peak (cfs)"); a2.set_ylabel(f"Model peak with the rain measured{away} (cfs)")
    a2.set_title(f"{CHECK_NAME}, each year's flood rerun through the model")
    a2.legend(frameon=False, fontsize=8.3, loc="upper left")


frequency_chart()
historic_chart()
runoff_chart()
