"""Step 16 (Stage 5): draw the erosion map, the stream-power chart and the bank-material map.

Run:  python scripts/16_stage5_figures.py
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
from matplotlib.collections import LineCollection
from matplotlib.colors import LightSource
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.credits import save_figure
from floodrisk.config import BBOX, STREAM_POWER_CLASSES, TAFTON

RAW, DATA, FIGS = Path("data/raw"), Path("data/processed"), Path("docs/figures")
INK, GREY, WATER = "#111111", "#777777", "#9cc3e0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
LAT0 = np.radians((BBOX[1] + BBOX[3]) / 2)
lines_by_rank = {f["properties"]["rank"]: f["geometry"]["coordinates"]
                 for f in json.load(open(DATA / "stream_reaches.geojson"))["features"]}
E = pd.read_csv(DATA / "reach_erosion.csv")
E["miles"] = pd.read_csv(DATA / "reach_flows.csv").length_m / 1609.34
assessed = E[~E.in_lake & ~E.below_main_lake]
CLASS_COLOURS = ["#b9c7d3", "#e9b53b", "#d4601f", "#7a0f0f"]
CLASS_WIDTHS = [0.5, 1.2, 1.8, 2.4]
NAMES = [n for _, n in STREAM_POWER_CLASSES]
LIMITS = [lo for lo, _ in STREAM_POWER_CLASSES]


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
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.scatter(*TAFTON, s=110, marker="*", color="white", edgecolor=INK, lw=1, zorder=12)


def draw(ax, ranks, colour, width, z):
    ax.add_collection(LineCollection([lines_by_rank[r] for r in ranks], colors=colour, linewidths=width,
                                     capstyle="round", zorder=z))


# ---------------------------------------------------------------- Figure 12: erosion class map
def erosion_map():
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 7.4))
    for ax, y in zip(axes, (100, 500)):
        base_map(ax)
        draw(ax, E["rank"][E.in_lake | E.below_main_lake], "#ffffff", 0.4, 3)
        for k, (name, colour, width) in enumerate(zip(NAMES, CLASS_COLOURS, CLASS_WIDTHS)):
            draw(ax, assessed["rank"][assessed[f"erosion_class_{y}"] == name], colour, width, 4 + k)
        ax.set_title(f"{y}-year storm", fontsize=12)
        ax.set_xticks([]); ax.set_yticks([])
    handles = [Line2D([], [], color=c, lw=w + 1, label=f"{n} (over {lo} W/m²)" if lo else f"{n} (under 230 W/m²)")
               for n, c, w, lo in zip(NAMES, CLASS_COLOURS, CLASS_WIDTHS, LIMITS)]
    handles.append(Line2D([], [], color="#d0d0d0", lw=2, label="Not assessed (in a lake, or below the dam)"))
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9.5,
               title="Stream power at the flood peak, and what floods of that power did elsewhere "
                     "(Yochum et al. 2017). Most of the dark red is on steep (over 3%) streams, "
                     "whose boulder beds resist more than these thresholds assume.",
               title_fontsize=9.5, bbox_to_anchor=(0.5, -0.01))
    fig.suptitle("Where a flood has the power to tear out banks, widen channels and cut road fills",
                 x=0.01, ha="left", weight="bold", fontsize=13)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.15, wspace=0.04)
    save_figure(fig, FIGS / "12_erosion_class_map.png", dpi=170)
    plt.close(fig)
    print("  wrote 12_erosion_class_map.png")


# ---------------------------------------------------------------- Figure 13: stream power chart
def power_chart():
    fig, (left, right) = plt.subplots(1, 2, figsize=(14, 5.8), gridspec_kw=dict(width_ratios=[1.35, 1]))
    a = assessed
    for lo, hi, colour, label in ((0, 1, "#3f8fc4", "under 1%"), (1, 3, "#7f9a4a", "1 to 3%"),
                                  (3, 6, "#e9a13b", "3 to 6%"), (6, 100, "#7a0f0f", "over 6%")):
        m = (a.slope_pct > lo) & (a.slope_pct <= hi) if lo else a.slope_pct <= hi
        left.scatter(a.area_sq_mi[m], np.maximum(a.stream_power_wm2_100[m], 1), s=5, alpha=0.5, color=colour,
                     lw=0, label=f"Channel slope {label}")
    for lo, name in STREAM_POWER_CLASSES[1:]:
        left.axhline(lo, color=GREY, lw=0.8, ls="--")
        left.text(0.011, lo * 1.07, f"{lo} W/m²: {name.split(':')[0].lower()}", color=GREY, fontsize=8.5)
    left.set_xscale("log"); left.set_yscale("log")
    left.set_xlim(0.01, 200); left.set_ylim(1, 2e4)
    left.set_xlabel("Catchment (square miles)"); left.set_ylabel("Stream power at the 100-year peak (W/m²)")
    left.set_title("Steepness, not size, sets the power")
    left.legend(loc="upper right", markerscale=3, frameon=False, fontsize=8.5)
    # miles in each class, gentle and steep streams, for each storm
    s = json.load(open(DATA / "erosion_summary.json"))["storms"]
    labels, bottoms = [], []
    x = 0
    for y in ("10yr", "100yr", "500yr"):
        for part, tag in (("gentle", "≤3%"), ("steep", ">3%")):
            miles = s[y][f"miles_by_class_{part}"]
            base = 0
            for name, colour in zip(NAMES, CLASS_COLOURS):
                right.bar(x, miles[name], bottom=base, color=colour, width=0.8)
                base += miles[name]
            labels.append(f"{y[:-2]}-yr\n{tag}")
            x += 1
        x += 0.5
    pos = [0, 1, 2.5, 3.5, 5, 6]
    right.set_xticks(pos, labels, fontsize=8.5)
    right.set_ylabel("Miles of stream")
    right.set_title("Miles of stream in each class")
    right.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for c in CLASS_COLOURS],
                 labels=[n.split(":")[0] for n in NAMES], frameon=False, fontsize=8.5, loc="upper left", ncol=4)
    right.set_ylim(0, 470)
    fig.tight_layout()
    save_figure(fig, FIGS / "13_stream_power.png", dpi=170)
    plt.close(fig)
    print("  wrote 13_stream_power.png")


# ---------------------------------------------------------------- Figure 14: bank material map
def bank_map():
    from floodrisk.erosion import SOIL_MATERIALS
    order = [SOIL_MATERIALS[c][0] for c in (8, 7, 6, 5, 4, 3, 2, 1)]
    colours = ["#5b3a1e", "#d9b26f", "#b5651d", "#8c564b", "#9aa63a", "#4f8a3a", "#2f5f8a", "#3b3b3b"]
    fig, ax = plt.subplots(figsize=(13, 9.6))
    base_map(ax)
    handles = []
    for k, (label, colour) in enumerate(zip(order, colours)):
        ranks = E["rank"][(E.bank_material == label) & ~E.in_lake]
        draw(ax, ranks, colour, 1.3, 4 + k)
        pa = [v[1] for v in SOIL_MATERIALS.values() if v[0] == label][0]
        handles.append(Line2D([], [], color=colour, lw=3, label=f"{label} ({pa / 47.88:.2f} lb/ft²)"))
    ax.set_title("What the stream banks are made of (USDA soil survey), and the force each withstands")
    ax.set_xticks([]); ax.set_yticks([])
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9,
               title="Bank soil, and the force at which it starts to wash away (bare soil; "
                     "Fischenich 2001). Grass and tree roots raise it; see the README.",
               title_fontsize=9, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, FIGS / "14_bank_material_map.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("  wrote 14_bank_material_map.png")


erosion_map()
power_chart()
bank_map()
