"""Step 21 (Stage 6): maps and charts of culverts and bridges against the flood.

Run:  python scripts/21_stage6_figures.py
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import LightSource
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.credits import save_figure
from floodrisk.config import (BBOX, BRIDGE_SQUEEZE, CROSSING_CLASSES, FIGURES, INSPECTORS, PILOT, PROCESSED, RAW,
                              REF_POINT, SIZE_ASSUMED, flow_note)

RAW, DATA, FIGS = RAW, PROCESSED, FIGURES
INK, GREY, WATER = "#111111", "#777777", "#9cc3e0"
# The pilot has the state's pipe records (state roads only); elsewhere pipes are placed and sized by a rule
ROADS_NOTE = "pipe sizes assumed from a design rule" if SIZE_ASSUMED else "state roads only"
ON_ROADS = "" if SIZE_ASSUMED else " on state roads"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
LAT0 = np.radians((BBOX[1] + BBOX[3]) / 2)
C = pd.read_csv(DATA / "culvert_capacity.csv")
B = pd.read_csv(DATA / "bridge_check.csv", dtype={"waterway_adequacy": str})   # rating codes: text
S = json.load(open(DATA / "structures_summary.json"))
CLASS_COLOURS = ["#4f8a3a", "#b9c7d3", "#e9b53b", "#d4601f", "#7a0f0f"]
SHORT = ["Carries the flood", "Ponds against the fill", "Over road < 6 in", "Over road 6 in-1 ft", "Over road > 1 ft"]
NOTE = ("Note: flows are calibrated to the region's gauged rain floods (about 1.4x scatter either way; streams under 5 sq mi "
        "are below the smallest gauge); read as a ranking, not a prediction. Depth bands are screening choices, not engineering standards.")
if not PILOT:
    NOTE = "Note: " + flow_note("", "Read as a ranking, not a prediction. Depth bands are screening choices, "
                                "not engineering standards.").replace("Flows", "flows", 1)


def footnote(fig):
    fig.text(0.01, 0.005, NOTE, fontsize=8, color=GREY, ha="left", va="bottom", style="italic")
CONCERN = {"Low": "#b9c7d3", "Medium: one": "#e9b53b", "High: both": "#7a0f0f"}


def base_map(ax):
    with rasterio.open(RAW / "dem.tif") as src:
        elev, b = src.read(1), src.bounds
    dy = 111_320 * (b.top - b.bottom) / elev.shape[0]
    dx = 111_320 * np.cos(LAT0) * (b.right - b.left) / elev.shape[1]
    shade = LightSource(azdeg=315, altdeg=45).hillshade(elev, vert_exag=3, dx=dx, dy=dy)
    ax.imshow(shade, extent=(b.left, b.right, b.bottom, b.top), cmap="gray", vmin=-0.9, vmax=1.1,
              aspect=1 / np.cos(LAT0))
    for f in json.load(open(DATA / "waterbodies.geojson"))["features"]:
        if f["properties"].get("FTYPE") in (390, 436):
            g = f["geometry"]
            for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
                xy = np.array(poly[0])
                ax.fill(xy[:, 0], xy[:, 1], color=WATER, lw=0, zorder=2)
    for f in json.load(open(DATA / "stream_reaches.geojson"))["features"]:
        if f["properties"]["area_km2"] >= 2.6:
            xy = np.array(f["geometry"]["coordinates"])
            ax.plot(xy[:, 0], xy[:, 1], color="#5b8db8", lw=0.5, zorder=3)
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.scatter(*REF_POINT, s=110, marker="*", color="white", edgecolor=INK, lw=1, zorder=12)
    ax.set_xticks([]); ax.set_yticks([])


# ---------------------------------------------------------------- Figure 19: map
def crossing_map():
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 7.6))
    for ax, y in zip(axes, (10, 100)):
        base_map(ax)
        for k, (name, colour) in enumerate(zip(CROSSING_CLASSES, CLASS_COLOURS)):
            m = C[f"crossing_class_{y}"] == name
            good, check = m & ~C.check_match, m & C.check_match
            ax.scatter(C.lon[check], C.lat[check], s=14 + 5 * k, facecolor="none", edgecolor=colour, lw=0.9, zorder=5 + k)
            ax.scatter(C.lon[good], C.lat[good], s=14 + 5 * k, color=colour, edgecolor=INK, lw=0.3, zorder=5 + k)
        for name, colour in CONCERN.items():
            m = B.concern == name
            ax.scatter(B.lon[m], B.lat[m], s=46 if name != "Low" else 22, marker="s", color=colour,
                       edgecolor=INK, lw=0.6, zorder=11)
        ax.set_title(f"{y}-year storm", fontsize=12)
    handles = [Line2D([], [], ls="", marker="o", ms=7, color=c, mec=INK, mew=0.3, label=f"Culvert: {s}")
               for c, s in zip(CLASS_COLOURS, SHORT)]
    handles.append(Line2D([], [], ls="", marker="o", ms=7, mfc="none", mec=GREY, label="Hollow: pipe may not be the stream crossing"))
    handles += [Line2D([], [], ls="", marker="s", ms=7, color=c, mec=INK, label=f"Bridge, concern {n.split(':')[0].lower()}")
                for n, c in CONCERN.items()]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False, fontsize=9,
               title=f"Culverts: depth of water over the road at the flood peak, in screening bands ({ROADS_NOTE}).\n"
                     "Bridges: high = flagged both by the model (flood 2x wider than the bridge, over 480 W/m²) "
                     f"and by {INSPECTORS} inspection ratings.",
               title_fontsize=9.5, bbox_to_anchor=(0.5, -0.01))
    fig.suptitle(f"Where floods top the roads: culverts and bridges{ON_ROADS}", x=0.01, ha="left",
                 weight="bold", fontsize=13)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.18, wspace=0.04)
    fig.legends[0].set_bbox_to_anchor((0.5, 0.02))
    footnote(fig)
    save_figure(fig, FIGS / "19_crossing_map.png", dpi=170)
    plt.close(fig)
    print("  wrote 19_crossing_map.png")


# ---------------------------------------------------------------- Figure 20: culvert capacity
def capacity_chart():
    fig, (left, right) = plt.subplots(1, 2, figsize=(14, 5.8), gridspec_kw=dict(width_ratios=[1.2, 1]))
    sizes = [(0, 20, "#7a0f0f", "under 20 in"), (20, 30, "#d4601f", "20 to 29 in"), (30, 47, "#e9b53b", "30 to 46 in"),
             (47, 999, "#3f8fc4", "4 ft and over")]
    for lo, hi, colour, label in sizes:
        m = (C.height_in >= lo) & (C.height_in < hi)
        left.scatter(C.peak_cfs_100[m & ~C.check_match], C.capacity_cfs[m & ~C.check_match], s=16, color=colour,
                     lw=0, alpha=0.85, label=f"Pipe {label}")
        left.scatter(C.peak_cfs_100[m & C.check_match], C.capacity_cfs[m & C.check_match], s=14, facecolor="none",
                     edgecolor=colour, lw=0.7, alpha=0.7)
    xs = np.array([20, 5000])
    for f, t in ((1, "pipe carries the 100-year peak"), (0.5, "half of it"), (0.1, "a tenth")):
        left.plot(xs, xs * f, color=GREY, lw=0.8, ls="--" if f < 1 else "-")
        left.text(min(3500, 1400 / f), min(3500, 1400 / f) * f * 1.15, t, color=GREY, fontsize=8.5, ha="right")
    left.set_xscale("log"); left.set_yscale("log")
    left.set_xlim(40, 5000); left.set_ylim(2, 2000)
    left.set_xlabel("Peak flow arriving at the culvert, 100-year storm (cfs)")
    left.set_ylabel("What the pipe carries with water at road level (cfs)")
    left.set_title("Most pipes carry a small share of a large flood")
    left.legend(frameon=False, fontsize=8.5, loc="upper left", title="Filled: pipe matched to the stream well;\n"
                "hollow: may be a roadside drain", title_fontsize=8)
    groups = [("10", "10-yr"), ("100", "100-yr"), ("500", "500-yr"), ("100_super_la_nina", "100-yr\nsuper\nLa Niña")]
    x = 0
    ticks, labels = [], []
    for key, label in groups:
        for part, tag in (("culvert_classes", "all"), ("culvert_classes_well_matched", "well\nmatched")):
            counts = S[part][key]
            total = sum(counts.values())
            base = 0
            for name, colour in zip(CROSSING_CLASSES, CLASS_COLOURS):
                share = 100 * counts[name] / total
                right.bar(x, share, bottom=base, color=colour, width=0.8)
                base += share
            ticks.append(x); labels.append(tag)
            x += 1
        right.text(x - 1.5, -9, label, ha="center", va="top", fontsize=8.5, weight="bold")
        x += 0.6
    right.set_xticks(ticks, labels, fontsize=7.5)
    right.tick_params(axis="x", length=0)
    right.set_ylabel("Share of culverts (%)")
    right.set_title("What happens at the crossing")
    right.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for c in CLASS_COLOURS][::-1],
                 labels=SHORT[::-1], frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    right.set_ylim(0, 100)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    footnote(fig)
    save_figure(fig, FIGS / "20_culvert_capacity.png", dpi=170)
    plt.close(fig)
    print("  wrote 20_culvert_capacity.png")


# ---------------------------------------------------------------- Figure 21: bridges
def bridge_chart():
    a = B[B.reach_rank >= 0]
    fig, (left, right) = plt.subplots(1, 2, figsize=(14, 5.6), gridspec_kw=dict(width_ratios=[1, 1.3]))
    order = [("9", "9: remote"), ("8", "8: remote"), ("7", "7: slight"), ("6", "6 or below")]
    rng = np.random.default_rng(1)
    for i, (code, label) in enumerate(order):
        m = a.waterway_adequacy.isin(["6", "5", "4", "3", "2"]) if code == "6" else a.waterway_adequacy == code
        v = a.squeeze_100[m]
        if not len(v):                                  # no bridge with this rating here
            continue
        left.scatter(i + rng.uniform(-0.18, 0.18, len(v)), v, s=14, color="#3f8fc4", alpha=0.7, lw=0)
        left.hlines(v.median(), i - 0.3, i + 0.3, color=INK, lw=2)
        left.text(i + 0.32, v.median(), f"{v.median():.1f}x", va="center", fontsize=9)
    left.set_yscale("log")
    left.set_xticks(range(len(order)), [lab for _, lab in order])
    left.set_xlabel(f"{INSPECTORS} waterway adequacy rating: chance the bridge or its approaches flood")
    left.set_ylabel("100-year flood width ÷ bridge length")
    left.set_title(f"The model ranks bridges as {INSPECTORS} inspectors do")
    for name, colour in CONCERN.items():
        m = a.concern == name
        right.scatter(a.squeeze_100[m], np.maximum(a.stream_power_wm2_100[m], 1), s=26 if name != "Low" else 14,
                      color=colour, edgecolor=INK, lw=0.4, label=f"Concern: {name.split(':')[0].lower()}", zorder=3)
    right.axhline(480, color=GREY, lw=0.8, ls="--")
    right.axvline(BRIDGE_SQUEEZE, color=GREY, lw=0.8, ls="--")
    right.text(70, 520, "480 W/m²: road fills lost (Stage 5)", color=GREY, fontsize=8.5, ha="right")
    right.set_xscale("log"); right.set_yscale("log")
    right.set_xlim(0.3, 80); right.set_ylim(5, 2e4)
    right.set_xlabel("100-year flood width ÷ bridge length")
    right.set_ylabel("Stream power at the bridge, 100-year peak (W/m²)")
    right.set_title("Bridges where a powerful flood is squeezed")
    right.legend(frameon=False, fontsize=8.5, loc="upper left")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    footnote(fig)
    save_figure(fig, FIGS / "21_bridge_check.png", dpi=170)
    plt.close(fig)
    print("  wrote 21_bridge_check.png")


crossing_map()
capacity_chart()
bridge_chart()
