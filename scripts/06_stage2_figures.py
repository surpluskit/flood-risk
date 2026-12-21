"""Step 6 (Stage 2): draw the stream-energy map and the slope-vs-catchment chart.

Run:  python scripts/06_stage2_figures.py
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
from floodrisk.config import BBOX, FIGURES, PILOT, PROCESSED, RAW, REF_NAME, REF_POINT

DATA, FIGS = PROCESSED, FIGURES
INK, GREY, WATER = "#111111", "#777777", "#9cc3e0"
# One colour, light to dark: darker and thicker = more erosive energy
CLASSES = [("Lower half", 0.00, "#f3c9a5", 0.5),
           ("Upper half", 0.50, "#e08a4f", 0.9),
           ("Top 10%", 0.90, "#b5401c", 1.6),
           ("Top 2%", 0.98, "#6b1300", 2.8)]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})

reaches = json.load(open(DATA / "stream_reaches.geojson"))["features"]
R = pd.read_csv(DATA / "reach_ranking.csv")
cuts = [R.energy_index.quantile(q) for _, q, _, _ in CLASSES]


def pick_spread_out(table, n, min_km=1.5):
    """Take the top rows, skipping any within min_km of one already taken,
    so the labels show n different places rather than one stream n times."""
    chosen = []
    for row in table.itertuples():
        near = any(np.hypot((row.lon - c.lon) * 83.5, (row.lat - c.lat) * 111.2) < min_km for c in chosen)
        if not near:
            chosen.append(row)
        if len(chosen) == n:
            break
    return chosen


# Skip reaches hugging the map edge so every marker is fully visible
EDGE = 0.008
inside = ((R.lon > BBOX[0] + EDGE) & (R.lon < BBOX[2] - EDGE) &
          (R.lat > BBOX[1] + EDGE) & (R.lat < BBOX[3] - EDGE))
top = pick_spread_out(R[R.minor & inside], 10)
pd.DataFrame([{"label": i + 1, "stream": t.name if isinstance(t.name, str) else "Unnamed tributary",
               "slope_pct": t.slope_pct, "catchment_acres": int(t.area_acres), "drop_m": t.drop_m,
               "length_m": t.length_m, "energy_index": t.energy_index, "lon": t.lon, "lat": t.lat}
              for i, t in enumerate(top)]).to_csv(DATA / "top10_minor_streams.csv", index=False)


def number_marker(ax, x, y, n):
    ax.annotate(str(n), (x, y), ha="center", va="center", fontsize=8.5, weight="bold", color=INK,
                bbox=dict(boxstyle="circle,pad=0.25", fc="white", ec=INK, lw=1.2), zorder=10)


# ---------------------------------------------------------------- Figure 4: map
def energy_map():
    with rasterio.open(RAW / "dem.tif") as src:
        elev, b = src.read(1), src.bounds
    lat0 = np.radians((BBOX[1] + BBOX[3]) / 2)
    dy = 111_320 * (b.top - b.bottom) / elev.shape[0]
    dx = 111_320 * np.cos(lat0) * (b.right - b.left) / elev.shape[1]
    shade = LightSource(azdeg=315, altdeg=45).hillshade(elev, vert_exag=3, dx=dx, dy=dy)

    fig, ax = plt.subplots(figsize=(13, 9.6))
    ax.imshow(shade, extent=(b.left, b.right, b.bottom, b.top), cmap="gray", vmin=-0.6, vmax=1.15,
              aspect=1 / np.cos(lat0))
    for f in json.load(open(DATA / "waterbodies.geojson"))["features"]:
        if f["properties"].get("FTYPE") in (390, 436):
            g = f["geometry"]
            for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
                xy = np.array(poly[0])
                ax.fill(xy[:, 0], xy[:, 1], color=WATER, lw=0)
    for k, (label, _, colour, width) in enumerate(CLASSES):
        hi = cuts[k + 1] if k + 1 < len(cuts) else np.inf
        lines = [f["geometry"]["coordinates"] for f in reaches
                 if cuts[k] <= f["properties"]["energy_index"] < hi]
        ax.add_collection(LineCollection(lines, colors=colour, linewidths=width, capstyle="round",
                                         zorder=3 + k))
    for i, t in enumerate(top):
        number_marker(ax, t.lon, t.lat, i + 1)
    ax.scatter(*REF_POINT, s=150, marker="*", color="white", edgecolor=INK, lw=1, zorder=9)
    ax.annotate(REF_NAME, REF_POINT, xytext=(8, 6), textcoords="offset points", weight="bold",
                bbox=dict(fc="white", ec="none", alpha=0.8, pad=2), zorder=9)
    if PILOT:                                    # a pilot landmark
        ax.annotate("Gorge below the dam\n(flow controlled by the dam)", (-75.178, 41.466),
                    xytext=(-75.262, 41.489), fontsize=8.5,
                    arrowprops=dict(arrowstyle="-", color=INK, lw=0.8),
                    bbox=dict(fc="white", ec="none", alpha=0.85, pad=2), zorder=9)
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_title("Where stream channels have the most erosive energy (first-pass ranking)")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    handles = [Line2D([], [], color=c, lw=w + 0.6, label=l) for l, _, c, w in CLASSES]
    handles.append(Line2D([], [], marker="o", ls="", mfc="white", mec=INK, ms=11,
                          label="Top 10 minor streams (see table)"))
    fig.legend(handles=handles, title="Energy index = slope × √catchment area (darker and thicker = more)",
               loc="lower center", ncol=5, frameon=False, fontsize=9, title_fontsize=9,
               bbox_to_anchor=(0.5, 0.02))
    save_figure(fig, FIGS / "04_stream_energy_map.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("  wrote 04_stream_energy_map.png")


# ---------------------------------------------------------------- Figure 5: slope vs area
def slope_area_chart():
    fig, ax = plt.subplots(figsize=(11, 6.8))
    ok = R[R.slope_pct > 0]
    ax.scatter(ok.area_acres, ok.slope_pct, s=7, color="#b9b9b9", lw=0, label="One 300 m stream reach")
    ax.scatter([], [], s=42, color=CLASSES[3][2], edgecolor="white", lw=1.2, label="Top 10 minor streams (numbered)")
    xs = np.array([20, 3e5])
    for k, (label, _, colour, _) in enumerate(CLASSES[2:], start=2):
        # Line of equal energy index: slope = index / sqrt(area)
        ys = cuts[k] / np.sqrt(xs / 247.105) * 100
        ax.plot(xs, ys, color=colour, lw=1.4, ls="--", label=f"{label} energy threshold")
    ax.axvline(6400, color=GREY, lw=0.8)
    ax.text(6400 * 0.93, 0.031, "minor streams", ha="right", fontsize=8.5, color=GREY)
    ax.text(6400 * 1.08, 0.031, "larger creeks and rivers", fontsize=8.5, color=GREY)
    # Mark the top 10 with a dot at the true position and a number beside it.
    # Numbers that would sit on top of each other are nudged further right.
    placed = []
    for i, t in enumerate(top):
        ax.scatter(t.area_acres, t.slope_pct, s=42, color=CLASSES[3][2], edgecolor="white", lw=1.2, zorder=8)
        lx, ly = np.log10(t.area_acres) + 0.07, np.log10(t.slope_pct) + 0.05
        while any(abs(lx - px) < 0.09 and abs(ly - py) < 0.075 for px, py in placed):
            lx += 0.09
        placed.append((lx, ly))
        ax.plot([t.area_acres, 10 ** lx], [t.slope_pct, 10 ** ly], color=INK, lw=0.6, zorder=7)
        number_marker(ax, 10 ** lx, 10 ** ly, i + 1)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlim(20, 3e5); ax.set_ylim(0.025, 40)
    ax.set_xticks([25, 100, 640, 6400, 64000]); ax.set_xticklabels(
        ["25 acres", "100 acres", "1 sq mi", "10 sq mi", "100 sq mi"])
    ax.set_yticks([0.1, 0.5, 1, 2, 5, 10, 20]); ax.set_yticklabels(["0.1%", "0.5%", "1%", "2%", "5%", "10%", "20%"])
    ax.minorticks_off(); ax.grid(alpha=0.25)
    ax.set_xlabel("Catchment area draining to the reach")
    ax.set_ylabel("Channel slope")
    ax.set_title("Steep channels with big catchments carry the most erosive energy")
    ax.legend(loc="lower left", fontsize=9, framealpha=0.95)
    fig.tight_layout()
    save_figure(fig, FIGS / "05_slope_vs_catchment.png", dpi=170)
    plt.close(fig)
    print("  wrote 05_slope_vs_catchment.png")


if __name__ == "__main__":
    print("Drawing Stage 2 figures...")
    energy_map()
    slope_area_chart()
    print(pd.read_csv(DATA / "top10_minor_streams.csv").to_string(index=False))
