"""Step 19 (Stage 5, El Niño / La Niña): draw the ENSO figures.

  15  the Pacific index since 1870, each year's phase, and the biggest floods at the main river gauge
  16  how much heavier or lighter each phase's worst storm and flood is, by season
  17  how often today's 100-year storm comes round in each phase, and the miles of
      stream in the Major and Severe erosion classes under each scenario
  18  map: reaches that move up into Major or Severe in a super La Niña 100-year storm

Run:  python scripts/19_enso_figures.py
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.credits import save_figure
from floodrisk import enso
from floodrisk.config import (BBOX, ENSO_MAIN_CHART, ENSO_MAIN_SHORT, ENSO_MAIN_SITE, ENSO_MAIN_SLUG,
                              ENSO_MAIN_TOWN, FIGURES, PROCESSED, REF_NAME, REF_POINT, STREAM_POWER_CLASSES)

DATA, FIGS = PROCESSED, FIGURES
INK, GREY, WATER = "#111111", "#777777", "#9cc3e0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
# Diverging: cool La Niña to warm El Niño, grey neutral (checked for colour-blind separation)
PHASE_COLOURS = dict(zip(enso.PHASE_NAMES, ["#24508f", "#4f8fdc", "#c9c9c9", "#ec8a4f", "#b8321a"]))
S = json.load(open(DATA / "enso_summary.json"))
years = pd.read_csv(DATA / "enso_years.csv")
idx = enso.long_index(pd.read_csv(DATA / "enso_oni.csv"), pd.read_csv(DATA / "enso_nino34_long.csv"))

# ------------------------------------------------------------------ 15: timeline
fig, (ax, ax2) = plt.subplots(2, 1, figsize=(12, 6.6), sharex=True, gridspec_kw=dict(height_ratios=[1.3, 1]))
t = idx.year + (idx.month - 0.5) / 12
ax.fill_between(t, 0, idx["index"], where=idx["index"] > 0, color=PHASE_COLOURS["El Niño"], lw=0)
ax.fill_between(t, 0, idx["index"], where=idx["index"] < 0, color=PHASE_COLOURS["La Niña"], lw=0)
for v, ls in ((2.0, "--"), (0.5, ":"), (-0.5, ":"), (-1.5, "--")):
    ax.axhline(v, color=GREY, lw=0.8, ls=ls)
ax.text(1900, 2.08, "super El Niño (2.0)", color=GREY, fontsize=8, va="bottom")
ax.text(1925, -1.58, "super La Niña (-1.5)", color=GREY, fontsize=8, va="top")
for _, r in years[years.phase.str.startswith("Super")].iterrows():
    if r.label == "1999-00":
        continue                                     # shares a dip with 1998-99
    lab = "1998-2000" if r.label == "1998-99" else r.label
    ax.text(r.enso_year + 0.9, r.peak_index + (0.12 if r.peak_index > 0 else -0.12), lab, fontsize=7,
            ha="center", va="bottom" if r.peak_index > 0 else "top", color=INK)
now = S["now"]
ax.annotate(f"now: {now['oni_c']:+.2f} C\n({now['season']})", xy=(2026.8, now["oni_c"]), xytext=(2000, 3.0),
            fontsize=8.5, color=INK, arrowprops=dict(arrowstyle="->", color=INK, lw=0.8))
ax.set_ylim(-2.7, 3.4)
ax.set_ylabel("Niño 3.4 sea temperature\nanomaly (C, 3-month)")
ax.set_title(f"The tropical Pacific since 1870, and the floods at {ENSO_MAIN_TOWN}")
for _, r in years.iterrows():
    ax2.axvspan(r.enso_year + 5 / 12, r.enso_year + 17 / 12, ymin=0, ymax=0.06, color=PHASE_COLOURS[r.phase], lw=0)
pk = pd.read_csv(DATA / "usgs_annual_peaks.csv", dtype={"site_no": str})
pk = pk[pk.site_no == ENSO_MAIN_SITE].dropna(subset=["peak_cfs"])
d = pd.to_datetime(pk.date.str.replace("-00", "-01"), errors="coerce")
ey = np.where(d.dt.month >= 6, d.dt.year, d.dt.year - 1)
ph = pd.Series(ey).map(years.set_index("enso_year").phase).fillna("Neutral")
x = d.dt.year + d.dt.dayofyear / 366
ax2.vlines(x, 0, pk.peak_cfs / 1000, color=[PHASE_COLOURS[p] for p in ph], lw=2.2)
for _, r in pd.DataFrame(S[f"biggest_floods_{ENSO_MAIN_SLUG}"]).head(6).iterrows():
    dd = pd.to_datetime(r.date.replace("-00", "-01"))
    ax2.text(dd.year + dd.dayofyear / 366, r.peak_cfs / 1000 + 1.2, f"{dd:%b %Y}", fontsize=7.5, ha="center")
top = pk.peak_cfs.max() / 1000
ax2.set_ylim(-3.5, 58 if top < 55 else top * 1.12)       # room for the labels over the biggest floods
ax2.set_ylabel(f"Yearly flood peak,\n{ENSO_MAIN_CHART}\n(1,000 cfs)")
ax2.set_xlim(1869, 2028)
ax2.set_xlabel("Bars: each year's flood peak. Colour strip along the bottom: phase of each June-May year.",
               fontsize=8.5, color=GREY)
handles = [Line2D([], [], color=PHASE_COLOURS[p], lw=6, label=p) for p in enso.PHASE_NAMES]
ax2.legend(handles=handles, loc="upper right" if top < 55 else "upper left", ncol=1, frameon=False, fontsize=8.5)
fig.tight_layout()
save_figure(fig, FIGS / "15_enso_timeline.png", dpi=150)
plt.close(fig)

# ------------------------------------------------------------------ 16: multipliers by phase
M = S["multipliers"]
panels = [("rain_1day", "Worst 1-day rain of the year\n(31 rain gauges)"),
          ("rain_1day_jun_nov", "Worst 1-day rain, June-November\n(hurricane season)"),
          ("rain_1day_dec_may", "Worst 1-day rain, December-May\n(winter and spring storms)"),
          (f"flow_daily_peak_{ENSO_MAIN_SLUG}", f"Highest daily flow of the year\n({ENSO_MAIN_SHORT})")]
fig, axes = plt.subplots(1, 4, figsize=(13, 4.4), sharey=True)
for ax, (key, title) in zip(axes, panels):
    tab = pd.DataFrame(M[key]).set_index("phase").reindex(enso.PHASE_NAMES)
    y = np.arange(len(tab))[::-1]
    ax.axvline(1, color=GREY, lw=0.8)
    ax.hlines(y, tab.low, tab.high, color=[PHASE_COLOURS[p] for p in tab.index], lw=3, alpha=0.6)
    ax.scatter(tab.multiplier, y, s=60, color=[PHASE_COLOURS[p] for p in tab.index], edgecolor="white",
               linewidth=1.5, zorder=3)
    for yy, (p, r) in zip(y, tab.iterrows()):
        flag = " *" if r.p_value < 0.05 else ""
        ax.text(max(r.high, r.multiplier) + 0.03, yy, f"{r.multiplier - 1:+.0%}{flag}  (n={int(r.years)})",
                va="center", fontsize=8, color=INK)
    ax.set_xlim(0.6, 1.95)
    ax.set_title(title, fontsize=9.5)
    ax.set_xlabel("vs. the average of all years")
axes[0].set_yticks(np.arange(5)[::-1], enso.PHASE_NAMES)
fig.suptitle("How much heavier or lighter the year's worst storm is, by phase", x=0.01, ha="left",
             fontweight="bold")
fig.text(0.01, 0.01, "Dot: average. Bar: 10-90% range from resampling the years. n: number of years. "
         "* clearly different from chance (p < 0.05).", fontsize=8, color=GREY)
fig.tight_layout(rect=(0, 0.04, 1, 0.96))
save_figure(fig, FIGS / "16_enso_storm_multipliers.png", dpi=150)
plt.close(fig)

# ------------------------------------------------------------------ 17: odds and erosion
odds = S["design_storm_odds_by_phase"]
scen = S["scenarios"]
fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw=dict(width_ratios=[1, 1.35]))
ph = list(odds)
y = np.arange(len(ph))[::-1]
best = [odds[p]["100yr"]["best"] for p in ph]
lo = [odds[p]["100yr"]["range"][0] for p in ph]
hi = [odds[p]["100yr"]["range"][1] for p in ph]
ax.barh(y, best, color=[PHASE_COLOURS[p] for p in ph], height=0.6)
ax.hlines(y, lo, hi, color=INK, lw=1)
for yy, b, h in zip(y, best, hi):
    ax.text(h + 4, yy, f"1 in {b} years", va="center", fontsize=9)
ax.axvline(100, color=GREY, lw=0.8, ls="--")
ax.set_yticks(y, ph)
ax.set_xlim(0, 270)
ax.set_xlabel("Years between storms this big (line: 10-90% range)")
ax.set_title("Today's 100-year storm (6.9 in in 24 hours)\ncomes round once in...", fontsize=10.5)

labels = [e["scenario"].replace(" (Stage 5 as published)", "\n(Stage 5)").replace(", wet or frozen ground",
                                                                                   ",\nwet or frozen ground")
          for e in scen]
colours = [PHASE_COLOURS.get(e["scenario"], "#7a0f0f" if "winter" in e["scenario"] else "#555555") for e in scen]
y = np.arange(len(scen))[::-1]
for k, (yr, off, alpha) in enumerate((("100yr", 0.18, 1.0), ("500yr", -0.18, 0.45))):
    b = [e["storms"][yr]["miles_major_or_severe_best"] for e in scen]
    l = [e["storms"][yr]["miles_major_or_severe_low"] for e in scen]
    h = [e["storms"][yr]["miles_major_or_severe_high"] for e in scen]
    ax2.barh(y + off, b, height=0.34, color=colours, alpha=alpha)
    ax2.hlines(y + off, l, h, color=INK, lw=1)
    for yy, bb, hh in zip(y, b, h):
        ax2.text(max(hh, bb) + 2, yy + off, f"{bb:.0f}", va="center", fontsize=8)
ax2.set_yticks(y, labels, fontsize=8.5)
ax2.set_xlim(0, 265)
ax2.set_xlabel("Miles of stream (of 662) in the Major or Severe erosion class")
ax2.set_title("Streams able to tear out banks and road fills", fontsize=10.5)
ax2.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=GREY, alpha=a) for a in (1.0, 0.45)],
           labels=["100-year storm", "500-year storm"], frameon=False, loc="center right", fontsize=8.5)
fig.tight_layout()
save_figure(fig, FIGS / "17_enso_odds_and_erosion.png", dpi=150)
plt.close(fig)

# ------------------------------------------------------------------ 18: map of reaches that move up
E = pd.read_csv(DATA / "reach_erosion.csv")
X = pd.read_csv(DATA / "reach_erosion_enso.csv")
names = [n for _, n in STREAM_POWER_CLASSES]
valid = ~(E.in_lake | E.below_main_lake)
base = E.erosion_class_100.map({n: i for i, n in enumerate(names)}).fillna(-1)
sln = X["erosion_class_100_super_la_nina"].map({n: i for i, n in enumerate(names)}).fillna(-1)
lines = {f["properties"]["rank"]: f["geometry"]["coordinates"]
         for f in json.load(open(DATA / "stream_reaches.geojson"))["features"]}
lat0 = np.radians((BBOX[1] + BBOX[3]) / 2)
fig, ax = plt.subplots(figsize=(10, 7.6))
for f in json.load(open(DATA / "waterbodies.geojson"))["features"]:
    g = f["geometry"]
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    for poly in polys:
        ring = np.array(poly[0])
        ax.fill(ring[:, 0], ring[:, 1], color=WATER, lw=0)
groups = [("Already Major or Severe in Stage 5", valid & (base >= 2), "#d9a99a", 1.0),
          ("Unchanged, below Major", valid & (base < 2) & (sln == base), "#c8ced4", 0.5),
          ("Moves up one class (below Major)", valid & (base < 2) & (sln > base) & (sln < 2), "#e9b53b", 1.6),
          ("Moves up into Major or Severe", valid & (base < 2) & (sln >= 2), "#7a0f0f", 2.6)]
handles = []
for label, m, c, lw in groups:
    segs = [np.array(lines[r]) for r in E["rank"][m] if r in lines]
    ax.add_collection(LineCollection(segs, colors=c, linewidths=lw))
    handles.append(Line2D([], [], color=c, lw=max(lw, 1.5), label=f"{label} ({int(m.sum())} reaches)"))
ax.plot(*REF_POINT, "k^", ms=6)
ax.text(REF_POINT[0] + 0.004, REF_POINT[1], REF_NAME, fontsize=8)
ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
ax.set_aspect(1 / np.cos(lat0))
ax.set_xticks([]); ax.set_yticks([])
for s in ax.spines.values():
    s.set_visible(False)
ax.legend(handles=handles, loc="lower left", frameon=True, fontsize=8.5, framealpha=0.9)
ax.set_title("Super La Niña, 100-year storm: where erosion gets a class worse than in Stage 5")
fig.tight_layout()
save_figure(fig, FIGS / "18_enso_super_la_nina_map.png", dpi=150)
plt.close(fig)
print("Saved figures 15-18.")
