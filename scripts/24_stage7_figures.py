"""Step 24 (Stage 7): maps and charts of the roads and houses in the flood's way.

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
from floodrisk.credits import save_figure
from floodrisk.config import (BBOX, FIGURES, MAIN_LAKE, MAIN_LAKE_HOLDS, PILOT, PROCESSED, RAW, REF_POINT, SIZE_ASSUMED,
                              flow_note)

RAW, DATA, FIGS = RAW, PROCESSED, FIGURES
INK, GREY, WATER = "#111111", "#777777", "#9cc3e0"
if SIZE_ASSUMED:      # no pipe records: only flooding seen in the terrain is firm
    FIRM_LABEL, EST_LABEL = "Closed: road under water", "Closed: water over an assumed pipe (estimated)"
    FIRM_BAR, EST_BAR = "Closure from the terrain", "Crossing with an assumed pipe: depth estimated"
else:
    FIRM_LABEL, EST_LABEL = "Closed: flooded road, or PennDOT pipe overtopped", "Closed: township/private crossing (estimated)"
    FIRM_BAR, EST_BAR = "Closure from the terrain or a PennDOT pipe", "Township/private crossing: depth estimated"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
LAT0 = np.radians((BBOX[1] + BBOX[3]) / 2)
BLD = pd.read_csv(DATA / "building_risk.csv", low_memory=False)
RD = pd.read_csv(DATA / "road_risk.csv")
X = pd.read_csv(DATA / "road_crossings.csv")
S = json.load(open(DATA / "exposure_summary.json"))
CLASSES = ["At the flood's edge", "Flooded", "High: structural damage possible", "Severe: could be destroyed or undermined"]
SHORT = ["At the flood's edge (within 1 ft)", "Flooded", "High: structural damage possible", "Severe: could be destroyed or undermined"]
COLOURS = ["#b9c7d3", "#3f8fc4", "#d4601f", "#7a0f0f"]
NOTE = ("Note: flows are calibrated to the region's gauged rain floods, extrapolated below 5 sq mi; "
        "10 m terrain. Read as places to look at first, not as a prediction for any one building or road.")
if not PILOT:
    NOTE = "Note: " + flow_note("", "10 m terrain. Read as places to look at first, not as a prediction for any one "
                                "building or road.").replace("Flows", "flows", 1)


def footnote(fig):
    fig.text(0.01, 0.005, NOTE, fontsize=8, color=GREY, ha="left", va="bottom", style="italic")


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


# ---------------------------------------------------------------- Figure 22: buildings map
def building_map():
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 7.6))
    for ax, y in zip(axes, (100, 500)):
        base_map(ax)
        for k, (name, colour) in enumerate(zip(CLASSES, COLOURS)):
            m = BLD[f"washout_class_{y}"] == name
            ax.scatter(BLD.lon[m], BLD.lat[m], s=5 + 6 * k, color=colour, edgecolor=INK, lw=0.2, zorder=5 + k)
        counts = S["storms"][f"{y}yr"]["buildings_by_class_streams"]
        lake = S["storms"][f"{y}yr"]["buildings_by_class_main_lake"]
        n = {c: counts[c] + lake[c] for c in CLASSES}
        ax.set_title(f"{y}-year storm: {n[CLASSES[3]]} severe, {n[CLASSES[2]]} high, {n[CLASSES[1]]} flooded",
                     fontsize=11.5)
    handles = [Line2D([], [], ls="", marker="o", ms=4 + 1.5 * k, color=c, mec=INK, mew=0.3, label=s)
               for k, (c, s) in enumerate(zip(COLOURS, SHORT))]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=9.5, bbox_to_anchor=(0.5, 0.03),
               title="Buildings of 540 sq ft or more. High / severe: deep, fast water (flood hazard H5 / H6), "
                     "an overpowered stream bank within 50 ft, or just below a road crossing likely to wash out.",
               title_fontsize=9.5)
    fig.suptitle("Buildings in the flood's way", x=0.01, ha="left", weight="bold", fontsize=13)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.14, wspace=0.04)
    footnote(fig)
    save_figure(fig, FIGS / "22_building_risk_map.png", dpi=170)
    plt.close(fig)
    print("  wrote 22_building_risk_map.png")


# ---------------------------------------------------------------- Figure 23: counts
def count_chart():
    fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(15, 5.4), gridspec_kw=dict(width_ratios=[0.8, 1, 1.2]))
    # buildings by class, streams
    for i, y in enumerate((100, 500)):
        c = S["storms"][f"{y}yr"]["buildings_by_class_streams"]
        base = 0
        for name, colour in zip(CLASSES[::-1], COLOURS[::-1]):
            a1.bar(i, c[name], bottom=base, color=colour, width=0.6)
            if c[name] >= 15:
                a1.text(i, base + c[name] / 2, f"{c[name]}", ha="center", va="center", fontsize=8.5,
                        color="white" if name != CLASSES[0] else INK)
            base += c[name]
    a1.set_xticks([0, 1], ["100-year", "500-year"])
    a1.set_ylabel("Buildings")
    a1.set_title("Buildings by streams")
    a1.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for c in COLOURS[::-1]],
              labels=["Severe", "High", "Flooded", "At the edge"], frameon=False, fontsize=8.5, loc="upper left")
    # lakeside: buildings by height above the lake
    lb = S["buildings_by_main_lake_band"]
    labels = list(lb)
    a2.bar(range(len(labels)), [lb[k] for k in labels], color="#3f8fc4", width=0.6)
    a2.set_xticks(range(len(labels)), [k.replace(" ft", "\nft") for k in labels])
    a2.set_xlabel(f"Ground at the building, height above {MAIN_LAKE}'s surface")
    a2.set_ylabel("Buildings")
    a2.set_title("Lakeside: how far the lake must rise")
    lr = json.load(open(DATA / "lake_routing_summary.json"))["storms"]
    for y, ls in ((100, "--"), (500, ":")):
        rise = lr[f"{y}yr"]["lake_rise_ft_best"] if f"{y}yr" in lr else None
        if rise:
            pos = np.interp(rise, [0, 2, 5, 10, 15], [-0.5, 0.5, 1.5, 2.5, 3.5])
            a2.axvline(pos, color=INK, lw=1, ls=ls)
            a2.text(pos - 0.05, a2.get_ylim()[1] * (0.95 if y == 100 else 0.75), f"{y}-yr rise,\n{'no release' if MAIN_LAKE_HOLDS else 'spilling'}\n({rise:.1f} ft)",
                    fontsize=8, ha="right", va="top", backgroundcolor="white")
    # roads
    keys = [("road_miles_flooded", "Under water"),
            ("road_miles_hazard_h2_plus", "Too deep or fast\nto drive (H2+)"),
            ("road_miles_at_overpowered_bank", "At an overpowered\nbank")]
    w = 0.38
    for j, y in enumerate((100, 500)):
        vals = [S["storms"][f"{y}yr"][k] for k, _ in keys]
        a3.barh(np.arange(len(keys)) + (j - 0.5) * w, vals, height=w, color=["#3f8fc4", "#7a0f0f"][j],
                label=f"{y}-year")
        for i, v in enumerate(vals):
            a3.text(v + 0.3, i + (j - 0.5) * w, f"{v:.1f}", va="center", fontsize=8.5)
    a3.set_yticks(range(len(keys)), [lab for _, lab in keys])
    a3.invert_yaxis()
    a3.set_title("Miles of road (all roads)")
    a3.set_xlabel("Miles")
    a3.legend(frameon=False, fontsize=8.5, loc="lower right")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    footnote(fig)
    save_figure(fig, FIGS / "23_exposure_counts.png", dpi=170)
    plt.close(fig)
    print("  wrote 23_exposure_counts.png")


# ---------------------------------------------------------------- Figure 24: closures that cut people off
def closure_map():
    fig, (ax, bar) = plt.subplots(1, 2, figsize=(14.5, 7.6), gridspec_kw=dict(width_ratios=[1.35, 1]))
    base_map(ax)
    closed = RD[RD.closed_100]
    firm = closed.closed_firm_100
    ax.scatter(closed.lon[firm], closed.lat[firm], s=9, marker="x", color=INK, lw=0.8, zorder=6)
    ax.scatter(closed.lon[~firm], closed.lat[~firm], s=9, marker="x", color=GREY, lw=0.8, zorder=6)
    crit = closed[closed.cut_off_if_only_this_closes >= 5].sort_values("cut_off_if_only_this_closes")
    ax.scatter(crit.lon, crit.lat, s=crit.cut_off_if_only_this_closes * 3, facecolor="#d4601f", alpha=0.75,
               edgecolor=INK, lw=0.6, zorder=8)
    ax.set_title("Road closures in a 100-year storm, and the ones that cut people off", fontsize=11.5)
    handles = [Line2D([], [], ls="", marker="x", ms=6, color=INK, label=FIRM_LABEL),
               Line2D([], [], ls="", marker="x", ms=6, color=GREY, label=EST_LABEL),
               Line2D([], [], ls="", marker="o", ms=9, color="#d4601f", mec=INK, label="This closure alone cuts off\n"
                      "buildings (size = how many)")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=2, fontsize=8.5, frameon=False)
    top = crit.sort_values("cut_off_if_only_this_closes", ascending=False).head(15)[::-1]
    labels = [f"{n[:34]}  ({lat:.4f}, {lon:.4f})" for n, lat, lon in zip(top.name, top.lat, top.lon)]
    colours = [INK if f else GREY for f in top.closed_firm_100]
    bar.barh(range(len(top)), top.cut_off_if_only_this_closes, color=colours)
    bar.set_yticks(range(len(top)), labels, fontsize=8.5)
    bar.set_xlabel("Buildings with no road out if only this stretch closes")
    bar.set_title("Single points of failure (100-year storm)")
    bar.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=INK), plt.Rectangle((0, 0), 1, 1, color=GREY)],
               labels=[FIRM_BAR, EST_BAR],
               frameon=False, fontsize=8.5, loc="lower right")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    footnote(fig)
    save_figure(fig, FIGS / "24_road_closures.png", dpi=170)
    plt.close(fig)
    print("  wrote 24_road_closures.png")


building_map()
count_chart()
closure_map()
