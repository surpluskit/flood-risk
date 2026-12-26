"""Step 24 (Stage 7): maps and charts of the buildings and roads at risk of washing out.

Run:  python scripts/24_stage7_figures.py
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
from floodrisk.config import BBOX, MIN_BUILDING_M2, TAFTON
from floodrisk.exposure import LEVEL_NAMES

RAW, DATA, FIGS = Path("data/raw"), Path("data/processed"), Path("docs/figures")
INK, GREY, WATER = "#111111", "#777777", "#9cc3e0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
LAT0 = np.radians((BBOX[1] + BBOX[3]) / 2)
B = pd.read_csv(DATA / "building_risk.csv")
B = B[B.area_m2 >= MIN_BUILDING_M2]
X = pd.read_csv(DATA / "crossing_risk.csv")
S = json.load(open(DATA / "exposure_summary.json"))
RISK = ["Low", "Moderate", "High", "Very high"]
RISK_COLOURS = {"Low": "#e9d98b", "Moderate": "#e9b53b", "High": "#d4601f", "Very high": "#7a0f0f"}
LEVEL_COLOURS = ["#d9d9d9", "#e9d98b", "#e9b53b", "#d4601f", "#7a0f0f"]
STORM_LABEL = {"10": "10-year", "100": "100-year", "500": "500-year", "100_super_la_nina": "100-year,\nsuper La Niña"}


def base_map(ax, extent=BBOX):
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
        if f["properties"]["area_km2"] >= 0.5:
            xy = np.array(f["geometry"]["coordinates"])
            ax.plot(xy[:, 0], xy[:, 1], color="#5b8db8", lw=0.4 if f["properties"]["area_km2"] < 2.6 else 0.8, zorder=3)
    ax.set_xlim(extent[0], extent[2]); ax.set_ylim(extent[1], extent[3])
    ax.set_xticks([]); ax.set_yticks([])


def draw_roads(ax, lw=1.0):
    for f in json.load(open(DATA / "road_risk.geojson"))["features"]:
        r = f["properties"]["risk"]
        if r not in ("High", "Very high"):
            continue
        g = f["geometry"]
        for line in (g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]):
            xy = np.array(line)
            ax.plot(xy[:, 0], xy[:, 1], color=RISK_COLOURS[r], lw=lw * (1.4 if r == "Very high" else 0.9),
                    zorder=6 if r == "Very high" else 5, solid_capstyle="round")


# ---------------------------------------------------------------- Figure 22: map of risk
def risk_map():
    fig, ax = plt.subplots(figsize=(13, 8.6))
    base_map(ax)
    draw_roads(ax)
    for r in RISK:
        m = B.risk == r
        ax.scatter(B.lon[m], B.lat[m], s={"Low": 5, "Moderate": 8, "High": 16, "Very high": 24}[r],
                   color=RISK_COLOURS[r], edgecolor=INK if r in ("High", "Very high") else "none", lw=0.3,
                   zorder=8 + RISK.index(r))
    ax.scatter(*TAFTON, s=110, marker="*", color="white", edgecolor=INK, lw=1, zorder=13)
    handles = [Line2D([], [], ls="", marker="o", ms=6, color=RISK_COLOURS[r], mec=INK, mew=0.3,
                      label=f"Building, {r.lower()} ({S['buildings_by_risk'][r]:,})") for r in RISK]
    handles += [Line2D([], [], color=RISK_COLOURS[r], lw=2, label=f"Road, {r.lower()} ({S['road_segments_by_risk'][r]:,} segments)")
                for r in ("High", "Very high")]
    ax.legend(handles=handles, loc="lower left", fontsize=9, framealpha=0.95).set_zorder(20)
    ax.set_title("Washout risk to buildings and roads: 10-, 100- and 500-year storms combined", fontsize=13)
    fig.text(0.01, 0.01, "Buildings of 40 m² (430 sq ft) or more. Score weights each storm's washout level by how "
             "often it comes. Lake Wallenpaupack shore and below the dam are judged separately. "
             "Screening only: uncalibrated flows (Stage 8 pending).", fontsize=8, color=GREY)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(FIGS / "22_washout_risk_map.png", dpi=170)
    plt.close(fig)


# ---------------------------------------------------------------- Figure 23: counts by storm
def counts_by_storm():
    storms = list(STORM_LABEL)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, key, title in ((axes[0], "buildings_by_level", "Buildings (40 m² and up)"),
                           (axes[1], "crossings_by_level", "Road-stream crossings")):
        bottom = np.zeros(len(storms))
        for k in range(1, 5):
            v = np.array([S["storms"][s][key][LEVEL_NAMES[k]] for s in storms])
            ax.bar(range(len(storms)), v, bottom=bottom, color=LEVEL_COLOURS[k], edgecolor="white", lw=0.5,
                   label=LEVEL_NAMES[k])
            for i, (b0, vv) in enumerate(zip(bottom, v)):
                if vv >= (40 if key.startswith("b") else 60):
                    ax.text(i, b0 + vv / 2, f"{vv:,}", ha="center", va="center", fontsize=8.5,
                            color="white" if k >= 3 else INK)
            bottom += v
        ax.set_xticks(range(len(storms)), [STORM_LABEL[s] for s in storms])
        ax.set_title(title)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.3)
    axes[0].legend(title="Washout level at the flood peak", fontsize=9, frameon=False, loc="upper left")
    axes[1].set_ylabel("")
    fig.text(0.01, 0.005, "Crossings on township and private roads have no culvert record; they are taken as "
             "overtopped (Stage 6: 91% of state-road pipes are, in a 10-year storm) and graded by the flood's power.",
             fontsize=8, color=GREY)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIGS / "23_washout_by_storm.png", dpi=170)
    plt.close(fig)


# ---------------------------------------------------------------- Figure 24: check against FEMA
def fema_check():
    f = S["fema_check"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1, 1.25]})
    ax = axes[0]
    labels = ["Both", "Model only", "FEMA only"]
    for i, y in enumerate(("100yr", "500yr")):
        v = [f[y]["both"], f[y]["model_only"], f[y]["fema_only"]]
        ax.barh(np.arange(3) + i * 0.38, v, height=0.36, color=["#4f8a3a", "#d4601f", "#5b8db8"],
                alpha=1 if i == 0 else 0.55, label=("100-year flood / FEMA 1% zone" if i == 0 else
                                                     "500-year flood / FEMA 0.2% zone"))
        for k, vv in enumerate(v):
            ax.text(vv + 8, k + i * 0.38, f"{vv}", va="center", fontsize=8.5)
    ax.set_yticks(np.arange(3) + 0.19, labels)
    ax.invert_yaxis()
    ax.set_title("Buildings the flood reaches: model vs FEMA flood maps")
    ax.legend(fontsize=8.5, frameon=False, loc="upper right")
    ax = axes[1]
    zones = ["1% (100-year)", "0.2% (500-year)", "outside the 0.2% zone"]
    zc = ["#5b8db8", "#9cc3e0", "#d9d9d9"]
    left = np.zeros(len(RISK))
    for z, c in zip(zones, zc):
        v = np.array([((B.risk == r) & (B.fema_zone == z)).sum() for r in RISK])
        ax.barh(range(len(RISK)), v, left=left, color=c, label=f"FEMA: {z}", edgecolor="white", lw=0.5)
        left += v
    ax.set_yticks(range(len(RISK)), [f"{r} washout risk" for r in RISK])
    ax.set_title("Where the model's at-risk buildings fall on FEMA's maps")
    ax.legend(fontsize=8.5, frameon=False, loc="lower right")
    fig.text(0.01, 0.01, "FEMA studies streams draining about a square mile or more; most of the model's "
             "high-risk buildings sit on smaller, steeper streams, and FEMA maps do not show bank erosion.",
             fontsize=8, color=GREY)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIGS / "24_fema_check.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    risk_map()
    counts_by_storm()
    fema_check()
    print("Figures saved to docs/figures/ (22-24).")
