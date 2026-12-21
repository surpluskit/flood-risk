"""Step 13 (Stage 4): draw the lake-inflow chart, the flood-timing map and the storm-footprint maps.

Run:  python scripts/13_stage4_figures.py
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
from matplotlib.patches import Circle
from rasterio.warp import transform

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.credits import save_figure
from floodrisk.config import (BBOX, CALIBRATED, FIGURES, MAIN_LAKE, MAIN_LAKE_HOLDS, PROCESSED, RAW, REF_NAME, REF_POINT,
                              STORM_TYPES, UTM)

RAW, DATA, FIGS = RAW, PROCESSED, FIGURES
INK, GREY, WATER = "#111111", "#777777", "#9cc3e0"
LIGHT, DARK = "#7fb3d9", "#0b4a8f"            # 100-year (lighter) and 500-year (darker)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
LAT0 = np.radians((BBOX[1] + BBOX[3]) / 2)
reaches = json.load(open(DATA / "stream_reaches.geojson"))["features"]
lines_by_rank = {f["properties"]["rank"]: f["geometry"]["coordinates"] for f in reaches}
lake_summary = json.load(open(DATA / "lake_routing_summary.json"))
thousands = matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}")


def base_map(ax, lakes=True):
    """Grey shaded terrain with the lakes on top."""
    with rasterio.open(RAW / "dem.tif") as src:
        elev, b = src.read(1), src.bounds
    dy = 111_320 * (b.top - b.bottom) / elev.shape[0]
    dx = 111_320 * np.cos(LAT0) * (b.right - b.left) / elev.shape[1]
    shade = LightSource(azdeg=315, altdeg=45).hillshade(elev, vert_exag=3, dx=dx, dy=dy)
    ax.imshow(shade, extent=(b.left, b.right, b.bottom, b.top), cmap="gray", vmin=-0.9, vmax=1.1,
              aspect=1 / np.cos(LAT0))
    if lakes:
        for f in json.load(open(DATA / "waterbodies.geojson"))["features"]:
            if f["properties"].get("FTYPE") in (390, 436):
                g = f["geometry"]
                for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
                    xy = np.array(poly[0])
                    ax.fill(xy[:, 0], xy[:, 1], color=WATER, lw=0, zorder=2)
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])


def draw_classes(ax, table, column, classes):
    """Draw every reach, coloured and sized by which class its value falls in.
    classes: (label, lower limit, colour, line width), lowest first."""
    for k, (_, lo, colour, width) in enumerate(classes):
        hi = classes[k + 1][1] if k + 1 < len(classes) else np.inf
        ranks = table["rank"][(table[column] >= lo) & (table[column] < hi)]
        ax.add_collection(LineCollection([lines_by_rank[r] for r in ranks], colors=colour, linewidths=width,
                                         capstyle="round", zorder=3 + k))
    return [Line2D([], [], color=c, lw=w + 0.8, label=l) for l, _, c, w in classes]


def ref_point(ax, label=True):
    ax.scatter(*REF_POINT, s=130, marker="*", color="white", edgecolor=INK, lw=1, zorder=12)
    if label:
        ax.annotate(REF_NAME, REF_POINT, xytext=(8, 6), textcoords="offset points", weight="bold",
                    bbox=dict(fc="white", ec="none", alpha=0.8, pad=2), zorder=12)


# ---------------------------------------------------------------- Figure 8: the lake, hour by hour
def lake_chart():
    H = pd.read_csv(DATA / "lake_hourly.csv")
    H = H[H.hour <= 60]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(11.5, 8.6), sharex=True,
                                      gridspec_kw=dict(height_ratios=[1.25, 1], hspace=0.16))
    # rain, hanging from the top of the upper panel
    rain_ax = top.twinx()
    per_hour = np.diff(H.rain_in_100, prepend=0) / np.diff(H.hour, prepend=-0.5)
    rain_ax.bar(H.hour, per_hour, width=0.5, color="#b9bfc7", align="edge")
    rain_ax.set_ylim(per_hour.max() * 4.2, 0)
    rain_ax.set_yticks([0, 1, 2])
    rain_ax.set_ylabel("Rain, inches per hour\n(100-year storm)", color=GREY, loc="top", fontsize=9)
    rain_ax.tick_params(colors=GREY); rain_ax.spines["right"].set_visible(True); rain_ax.spines["right"].set_color("#cccccc")
    for year, colour, text in (("500", DARK, DARK), ("100", LIGHT, "#3f7fb5")):
        top.plot(H.hour, H[f"streams_cfs_{year}"], color=colour, lw=2.4)
        s = lake_summary["storms"][f"{year}yr"]
        at = H[f"streams_cfs_{year}"][H.hour == 21].iloc[0]
        top.annotate(f"{year}-year storm: peak {s['streams_peak_cfs']:,.0f} cfs", (21, at), xytext=(14, 16),
                     textcoords="offset points", color=text, weight="bold", va="center")
    top.set_ylabel("Flow from streams into the lake (cfs)")
    top.yaxis.set_major_formatter(thousands)
    top.set_ylim(0, H.streams_cfs_500.max() * 1.7)
    top.grid(axis="y", alpha=0.25)
    top.set_title(f"{MAIN_LAKE}: what flows in, and how fast the lake would rise")

    for year, colour in (("500", DARK), ("100", LIGHT)):
        s = lake_summary["storms"][f"{year}yr"]
        rise = H[f"rise_ft_{year}"]
        bottom.fill_between(H.hour, rise * s["lake_rise_ft_low"] / s["lake_rise_ft_best"],
                            rise * s["lake_rise_ft_high"] / s["lake_rise_ft_best"], color=colour, alpha=0.22, lw=0)
        bottom.plot(H.hour, rise, color=colour, lw=2.4)
        bottom.annotate(f"{year}-year storm: {s['lake_rise_ft_best']} ft " + ("after four days" if MAIN_LAKE_HOLDS else "at its highest"),
                        (37, rise.iloc[-1]) if MAIN_LAKE_HOLDS else (H.hour[rise.idxmax()] + 3, rise.max()), xytext=(0, 9),
                        textcoords="offset points", color=DARK if year == "500" else "#3f7fb5", weight="bold")
    bottom.set_ylabel("Rise in lake level (feet)\n" + ("if the dam released nothing" if MAIN_LAKE_HOLDS else "spilling over its outlet"))
    bottom.set_xlabel("Hours since the storm began (heaviest rain at hour 12)")
    bottom.set_xticks(range(0, 61, 6)); bottom.set_xlim(0, 60)
    bottom.set_ylim(0, None)
    bottom.grid(axis="y", alpha=0.25)
    fig.text(0.01, 0.005, "Shaded bands: NOAA's 90% confidence range for the storm rainfall. " +
             ("The lake is a managed reservoir; the real rise depends on what the operator releases.\n"
              if MAIN_LAKE_HOLDS else "The outlet is taken as a spillway as wide as the stream below it; "
              "its real shape sets the rise.\n") +
             ("Calibrated to the region's gauged rain floods (step 30)." if CALIBRATED else
              "Textbook runoff settings (not yet calibrated)."), fontsize=8.5, color=GREY)
    fig.subplots_adjust(left=0.09, right=0.92, top=0.95, bottom=0.11)
    save_figure(fig, FIGS / "08_lake_inflow_and_rise.png", dpi=170)
    plt.close(fig)
    print("  wrote 08_lake_inflow_and_rise.png")


# ---------------------------------------------------------------- Figure 9: when the peak arrives
def timing_map():
    R = pd.read_csv(DATA / "reach_routed.csv")
    R = R[~R.below_main_lake]
    R = R[~R.area_is_minimum]                  # streams that start beyond our terrain are not timed
    classes = [("Under 30 minutes", -99, "#6b1300", 0.6),
               ("30 to 60 minutes", 0.5, "#c8521f", 1.0),
               ("1 to 2 hours", 1, "#e9a13b", 1.6),
               ("2 to 4 hours", 2, "#3f8fc4", 2.3),
               ("Over 4 hours", 4, "#0b3d78", 3.0)]
    fig, ax = plt.subplots(figsize=(13, 9.6))
    base_map(ax)
    handles = draw_classes(ax, R, "hours_to_peak_100", classes)
    ref_point(ax)
    ax.set_title("How soon after the heaviest rain each stream peaks (100-year region-wide storm)")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    fig.legend(handles=handles, title="Time from the heaviest burst of rain to the peak flow "
               "(red = flash-flood streams, blue = slower, larger streams)", loc="lower center", ncol=5,
               frameon=False, fontsize=9, title_fontsize=9, bbox_to_anchor=(0.5, 0.02))
    save_figure(fig, FIGS / "09_flood_timing_map.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("  wrote 09_flood_timing_map.png")


# ---------------------------------------------------------------- Figure 10: three kinds of storm
SHARE_CLASSES = [("Under 10%", -1, "#d9d9d9", 0.5),
                 ("10% to 50%", 10, "#f0b27a", 0.9),
                 ("50% to 90%", 50, "#d2601a", 1.4),
                 ("90% or more", 90, "#6b1300", 1.9)]


def storm_types():
    P = np.load(RAW / "stage4_storm_placement.npz")
    N = np.load(RAW / "network.npz")
    S = json.load(open(DATA / "storm_type_summary.json"))
    R = pd.read_csv(DATA / "reach_routed.csv")
    unit_of = np.full(N["cell"].max() + 1, -1); unit_of[N["cell"]] = np.arange(N["cell"].size)
    u = unit_of[R.cell]
    region_peak = np.load(RAW / "stage4_unit_peaks.npz")["peak_cfs_100yr"]
    fig, axes = plt.subplots(1, 3, figsize=(17, 6.6))
    for ax, kind in zip(axes, ("one_valley", "several_valleys", "region")):
        spec = STORM_TYPES[kind]
        base_map(ax)
        if kind == "region":
            R["share"] = 100.0
            rain = lake_summary["storms"]["100yr"]["rain_in"]
            volume, rise = (lake_summary["storms"]["100yr"][k] for k in ("inflow_acft_best", "lake_rise_ft_best"))
            where = f"{rain:.1f} in. everywhere, over {spec['hours']} hours"
        else:
            R["share"] = P[f"{kind}_peak_cfs"][u] / np.maximum(region_peak[u], 1e-6) * 100
            w = S["types"][kind]["storms"]["100yr"]["worst_for_lake"]
            volume, rise = w["lake_inflow_acft"], w["lake_rise_ft"]
            where = f"{w['rain_at_centre_in']:.1f} in. at the centre, over {spec['hours']} hours"
            cx, cy = P[f"{kind}_centre"]
            # rings where the rain depth is 75%, 50% and 25% of the centre depth
            for share in (0.75, 0.5, 0.25):
                r_km = spec["half_radius_km"] * np.sqrt(np.log(share) / np.log(0.5))
                ring = np.radians(np.linspace(0, 360, 181))
                ax.plot(cx + r_km / (111.32 * np.cos(LAT0)) * np.cos(ring), cy + r_km / 111.32 * np.sin(ring),
                        color="#1f4e9c", lw=1.3, ls=(0, (4, 2)), zorder=11)
                ax.annotate(f"{share:.0%}", (cx, cy + r_km / 111.32), ha="center", va="bottom", fontsize=8,
                            color="#1f4e9c", weight="bold", zorder=11, annotation_clip=True,
                            bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.8))
            ax.scatter(cx, cy, marker="+", s=120, color="#1f4e9c", lw=2, zorder=11)
        handles = draw_classes(ax, R[~R.below_main_lake], "share", SHARE_CLASSES)
        ref_point(ax, label=False)
        ax.set_title(spec["label"].split(" (")[0], fontsize=12)
        ax.set_xticks([]); ax.set_yticks([])
        for side in ax.spines.values():
            side.set_visible(False)
        ax.text(0, -0.03, f"{where}\nInto the lake: {volume:,.0f} acre-feet (a rise of {rise:.1f} ft "
                f"{'with no release' if MAIN_LAKE_HOLDS else 'spilling over its outlet'})", transform=ax.transAxes, va="top", fontsize=9.5)
    handles.append(Line2D([], [], color="#1f4e9c", lw=1.3, ls=(0, (4, 2)),
                          label="Rain depth as a share of the storm centre"))
    fig.legend(handles=handles, title="Each stream's peak flow, as a share of its peak in the region-wide storm",
               loc="lower center", ncol=5, frameon=False, fontsize=9.5, title_fontsize=9.5,
               bbox_to_anchor=(0.5, -0.005))
    fig.suptitle("The same 100-year rainfall as three kinds of storm (local storms shown where they "
                 "send the most water to the lake)", x=0.012, ha="left", weight="bold", fontsize=13)
    fig.subplots_adjust(left=0.012, right=0.988, top=0.9, bottom=0.2, wspace=0.03)
    save_figure(fig, FIGS / "10_storm_types.png", dpi=170)
    plt.close(fig)
    print("  wrote 10_storm_types.png")


# ---------------------------------------------------------------- Figure 11: worst placement
def worst_placement_map():
    W = pd.read_csv(DATA / "reach_worst_storm.csv")
    W = W[~W.below_main_lake]
    fig, ax = plt.subplots(figsize=(13, 9.6))
    base_map(ax)
    classes = [("Under 25%", -1, "#d9d9d9", 0.6),
               ("25% to 50%", 25, "#f0b27a", 1.0),
               ("50% to 70%", 50, "#d2601a", 1.2),
               ("70% or more", 70, "#6b1300", 1.6)]
    handles = draw_classes(ax, W, "one_valley_pct_of_region_100", classes)
    ref_point(ax)
    ax.set_title("How hard a single one-valley storm can hit each stream, if it sits in the worst place for it")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    fig.legend(handles=handles, title="Peak flow from the worst-placed 100-year one-valley storm, as a share of the "
               "peak from the 100-year region-wide storm", loc="lower center", ncol=4, frameon=False,
               fontsize=9, title_fontsize=9, bbox_to_anchor=(0.5, 0.02))
    save_figure(fig, FIGS / "11_worst_placement_map.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("  wrote 11_worst_placement_map.png")


if __name__ == "__main__":
    print("Drawing Stage 4 figures...")
    lake_chart()
    timing_map()
    storm_types()
    worst_placement_map()
