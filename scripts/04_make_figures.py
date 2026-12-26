"""Step 4: draw the first maps and charts from the downloaded data.

Run:  python scripts/04_make_figures.py
Pictures are saved in docs/figures/.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.credits import save_figure
from floodrisk.config import (ATLAS14, BBOX, FIGURES, FT_PER_M, PLACE, PROCESSED, RAIN_STATIONS, RAW, REF_NAME,
                              REF_POINT, REF_STATE, SIZE_ASSUMED)

DATA = PROCESSED
FIGS = FIGURES
FIGS.mkdir(parents=True, exist_ok=True)

INK, GREY, RED, BLUE = "#111111", "#777777", "#e30613", "#1f6fb2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})


def load_geojson(name):
    path = DATA / name
    if not path.exists():
        print(f"  (skipping {name}: not downloaded yet)")
        return []
    return json.load(open(path))["features"]


def lines_of(feature):
    """Return the list of coordinate lines in a GeoJSON line/polygon feature."""
    g = feature.get("geometry") or {}
    t, c = g.get("type"), g.get("coordinates", [])
    if t == "LineString":
        return [c]
    if t in ("MultiLineString", "Polygon"):
        return c
    if t == "MultiPolygon":
        return [ring for poly in c for ring in poly]
    return []


# ---------------------------------------------------------------- Figure 1
def terrain_map():
    with rasterio.open(RAW / "dem.tif") as src:
        elev_ft = src.read(1) * FT_PER_M
        b = src.bounds
    extent = (b.left, b.right, b.bottom, b.top)
    # Real-world size of one grid cell, in metres (for realistic shading)
    lat = np.radians((b.top + b.bottom) / 2)
    dy = 111_320 * (b.top - b.bottom) / elev_ft.shape[0]
    dx = 111_320 * np.cos(lat) * (b.right - b.left) / elev_ft.shape[1]

    fig, ax = plt.subplots(figsize=(13, 9.2))
    shade = LightSource(azdeg=315, altdeg=45).shade(
        elev_ft, cmap=plt.cm.gist_earth, blend_mode="soft", vert_exag=4 / FT_PER_M,
        dx=dx, dy=dy, vmin=600, vmax=2200)
    ax.imshow(shade, extent=extent, aspect=1 / np.cos(lat))

    for f in load_geojson("waterbodies.geojson"):
        # ftype 390 = lake or pond, 436 = reservoir. (Swamps and marshes are left off.)
        if f["properties"].get("FTYPE") not in (390, 436):
            continue
        for ring in lines_of(f):
            xy = np.array(ring)
            ax.fill(xy[:, 0], xy[:, 1], color="#2b7bba", lw=0)
    for f in load_geojson("streams.geojson"):
        named = bool(f["properties"].get("gnis_name"))
        for line in lines_of(f):
            xy = np.array(line)
            ax.plot(xy[:, 0], xy[:, 1], color="#2b7bba", lw=1.1 if named else 0.45)

    culverts = load_geojson("culverts.geojson")
    if culverts:
        xy = np.array([f["geometry"]["coordinates"] for f in culverts if f.get("geometry")])
        ax.scatter(xy[:, 0], xy[:, 1], s=5, color=INK, lw=0,
                   label=(f"Stream crossings, pipes assumed ({len(xy)})" if SIZE_ASSUMED
                          else f"Culverts and pipes, state roads ({len(xy)})"))
    bridges = load_geojson("bridges_state.geojson") + load_geojson("bridges_local.geojson")
    if bridges:
        xy = np.array([f["geometry"]["coordinates"] for f in bridges if f.get("geometry")])
        ax.scatter(xy[:, 0], xy[:, 1], s=26, marker="s", color="white", edgecolor=INK,
                   lw=0.9, label=f"Bridges ({len(xy)})")
    if (DATA / "stream_gauges.csv").exists():
        g = pd.read_csv(DATA / "stream_gauges.csv")
        ax.scatter(g.lon, g.lat, s=70, marker="^", color=RED, edgecolor="white", lw=0.8,
                   label=f"USGS stream gauges ({len(g)})", zorder=5)
    for name, lon, la in RAIN_STATIONS.values():
        if BBOX[0] < lon < BBOX[2] and BBOX[1] < la < BBOX[3]:
            ax.scatter(lon, la, s=80, marker="v", color="#ffd400", edgecolor=INK, lw=0.8, zorder=5)
            left = lon < REF_POINT[0]      # keep the label clear of the reference point's marker
            ax.annotate(f"Rain gauge: {name}", (lon, la), xytext=(-8 if left else 7, -4),
                        ha="right" if left else "left",
                        textcoords="offset points", fontsize=8, weight="bold",
                        bbox=dict(fc="white", ec="none", alpha=0.75, pad=1.5))
    ax.scatter(*REF_POINT, s=160, marker="*", color=RED, edgecolor="white", lw=1, zorder=6)
    ax.annotate(REF_NAME, REF_POINT, xytext=(8, 6), textcoords="offset points", weight="bold",
                fontsize=11, bbox=dict(fc="white", ec="none", alpha=0.8, pad=2))

    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_title(f"{PLACE} study area: terrain, water, and road crossings")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    if ax.get_legend_handles_labels()[0]:
        ax.legend(loc="lower right", framealpha=0.92, fontsize=9)
    sm = plt.cm.ScalarMappable(cmap=plt.cm.gist_earth, norm=plt.Normalize(600, 2200))
    fig.colorbar(sm, ax=ax, shrink=0.6, pad=0.015, label="Elevation (feet above sea level)")
    save_figure(fig, FIGS / "01_study_area.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("  wrote 01_study_area.png")


# ---------------------------------------------------------------- Figure 2
def rain_history():
    atlas = pd.read_csv(DATA / f"{ATLAS14}.csv").set_index("duration")
    # Keep only gauges with a long record: at least 30 nearly complete years
    records, short = {}, {}
    for sid, (name, _, _) in RAIN_STATIONS.items():
        rain = pd.read_csv(DATA / f"daily_rain_{sid}.csv", parse_dates=["date"])
        yearly = rain.groupby(rain.date.dt.year).agg(top=("rain_in", "max"), n=("rain_in", "size"))
        yearly = yearly[yearly.n >= 300]        # only years with a nearly full record
        if len(yearly) >= 30:
            records[name] = (rain, yearly)
        else:
            short[name] = (rain, yearly)
            print(f"  (leaving {name} off the chart: only {len(yearly)} complete years)")
    if not records:                             # better the longest short record than no chart
        name = max(short, key=lambda n: len(short[n][1]))
        print(f"  (no gauge has 30 complete years: showing {name})")
        records[name] = short[name]
    fig, axes = plt.subplots(len(records), 1, figsize=(12, 3.2 * len(records) + 0.8),
                             sharex=True, sharey=True, squeeze=False)
    axes = axes[:, 0]
    for ax, (name, (rain, yearly)) in zip(axes, records.items()):
        ax.bar(yearly.index, yearly.top, color=BLUE, width=0.8)
        for label in ("2yr", "10yr", "100yr"):
            depth = atlas.loc["24-hr", label]
            ax.axhline(depth, color=RED if label == "100yr" else GREY, lw=1, ls="--")
            ax.text(2027.5, depth, f"{label[:-2]}-year storm\n{depth} in", va="center",
                    fontsize=8, color=RED if label == "100yr" else GREY)
        labelled = []
        for year, value in yearly.top.nlargest(2).items():
            day = rain[(rain.date.dt.year == year) & (rain.rain_in == value)].date.iloc[0]
            # If another labelled year is close by, put this label to the left of its bar
            crowded = any(abs(year - other) < 12 for other in labelled)
            ax.annotate(f"{day:%b %d, %Y}\n{value:.2f} in", (year, value),
                        xytext=(-6, -14) if crowded else (0, 4), textcoords="offset points",
                        ha="right" if crowded else "center", fontsize=7.5,
                        bbox=dict(fc="white", ec="none", alpha=0.85, pad=1))
            labelled.append(year)
        ax.set_title(f"{name}  ({yearly.index.min()}-{yearly.index.max()}, {len(yearly)} full years)",
                     fontsize=10)
        ax.set_ylabel("Inches")
    axes[0].set_ylim(0, 11.5); axes[0].set_xlim(1895, 2027)
    axes[-1].set_xlabel("Year")
    fig.suptitle(f"Wettest single day of each year at rain gauges near {PLACE}",
                 x=0.07, ha="left", weight="bold", fontsize=13)
    fig.text(0.07, 0.005, f"Dashed lines: NOAA Atlas 14 24-hour design storms at {REF_NAME}. A calendar-day "
             "reading can split one storm across two days, so true 24-hour totals run about 13% higher.",
             fontsize=8, color=GREY)
    fig.tight_layout(rect=(0, 0.02, 0.93, 0.97))
    save_figure(fig, FIGS / "02_rain_history.png", dpi=170)
    plt.close(fig)
    print("  wrote 02_rain_history.png")


# ---------------------------------------------------------------- Figure 3
def design_storms():
    atlas = pd.read_csv(DATA / f"{ATLAS14}.csv")
    atlas = atlas[atlas.hours <= 24]
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 5.4))
    picks = {"2yr": "#9ecae1", "10yr": "#4292c6", "25yr": "#2171b5", "100yr": INK, "500yr": RED}
    for col, color in picks.items():
        a.plot(atlas.hours, atlas[col], marker="o", ms=3.5, color=color)
        a.text(atlas.hours.iloc[-1] * 1.08, atlas[col].iloc[-1], f"{col[:-2]}-year", color=color,
               va="center", fontsize=9, weight="bold")
        intensity = atlas[col] / atlas.hours          # inches per hour
        b.plot(atlas.hours, intensity, marker="o", ms=3.5, color=color)
        b.text(atlas.hours.iloc[0] * 0.9, intensity.iloc[0], f"{col[:-2]}-yr", color=color,
               va="center", ha="right", fontsize=8.5, weight="bold")
    ticks = [5 / 60, 0.25, 1, 3, 6, 12, 24]
    for ax in (a, b):
        ax.set_xscale("log"); ax.set_xticks(ticks)
        ax.set_xticklabels(["5 min", "15 min", "1 hr", "3 hr", "6 hr", "12 hr", "24 hr"])
        ax.minorticks_off(); ax.grid(alpha=0.25); ax.set_xlabel("Storm duration")
    a.set_xlim(0.07, 45); b.set_xlim(0.05, 30)
    a.set_title("How much rain falls (depth)"); a.set_ylabel("Inches of rain")
    b.set_title("How hard it falls (intensity)"); b.set_ylabel("Inches per hour"); b.set_yscale("log")
    b.set_yticks([0.2, 0.5, 1, 2, 5, 10]); b.set_yticklabels(["0.2", "0.5", "1", "2", "5", "10"])
    fig.suptitle(f"Design storms at {REF_NAME}{", " + REF_STATE if REF_STATE else ""} (NOAA Atlas 14)", x=0.06, ha="left",
                 weight="bold", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    save_figure(fig, FIGS / "03_design_storms.png", dpi=170)
    plt.close(fig)
    print("  wrote 03_design_storms.png")


if __name__ == "__main__":
    print("Drawing figures...")
    rain_history()
    design_storms()
    terrain_map()
