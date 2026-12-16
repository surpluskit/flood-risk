"""Step 9 (Stage 3): draw the runoff map and the peak-flow chart.

Run:  python scripts/09_stage3_figures.py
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
from matplotlib.colors import LinearSegmentedColormap
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.credits import save_figure
from floodrisk.config import ATLAS14, BBOX, FIGURES, MAIN_LAKE, PROCESSED, RAW, REF_NAME, REF_POINT

RAW, DATA, FIGS = RAW, PROCESSED, FIGURES
INK, GREY = "#111111", "#777777"
LIGHT, DARK = "#7fb3d9", "#0b4a8f"            # 100-year (lighter) and 500-year (darker)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlelocation": "left"})
rain100 = float(pd.read_csv(DATA / f"{ATLAS14}.csv").set_index("duration").loc["24-hr", "100yr"])
LAKE_WORDS = set(MAIN_LAKE.lower().split()) - {"lake", "reservoir", "pond", "the", "of"}


def same_name_as_lake(stream):
    """A stream named like the main lake flows in and out of it: the chart shows the part above."""
    return bool(LAKE_WORDS & (set(stream.lower().split()) - {"creek", "river", "brook", "run", "stream"}))


# ---------------------------------------------------------------- Figure 6: runoff map
def runoff_map():
    # Re-grid the runoff grid from metres to latitude/longitude for plotting
    w, s, e, n = BBOX
    width, height = 1700, int(1700 * (n - s) / (e - w) / np.cos(np.radians((s + n) / 2)))
    share = np.zeros((height, width), dtype="float32")
    with rasterio.open(RAW / "runoff_100yr.tif") as src:
        reproject(rasterio.band(src, 1), share, dst_transform=from_bounds(w, s, e, n, width, height),
                  dst_crs="EPSG:4326", resampling=Resampling.average)
    share = share / rain100 * 100                 # percent of the rain that runs off

    fig, ax = plt.subplots(figsize=(13, 9.2))
    ramp = LinearSegmentedColormap.from_list("runoff", ["#f4f7fb", "#a9cbe6", "#4b8fc7", "#0b4a8f", "#06254d"])
    im = ax.imshow(share, extent=(w, e, s, n), cmap=ramp, vmin=30, vmax=100,
                   aspect=1 / np.cos(np.radians((s + n) / 2)))
    for f in json.load(open(DATA / "waterbodies.geojson"))["features"]:
        if f["properties"].get("GNIS_NAME") == MAIN_LAKE:
            g = f["geometry"]
            for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
                xy = np.array(poly[0])
                ax.plot(xy[:, 0], xy[:, 1], color="white", lw=1.2)
    ax.scatter(*REF_POINT, s=150, marker="*", color="white", edgecolor=INK, lw=1, zorder=5)
    ax.annotate(REF_NAME, REF_POINT, xytext=(8, 6), textcoords="offset points", weight="bold",
                bbox=dict(fc="white", ec="none", alpha=0.85, pad=2))
    ax.set_xlim(w, e); ax.set_ylim(s, n)
    ax.set_title(f"How much of a 100-year storm ({rain100} inches in 24 hours) runs off the ground")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    bar = fig.colorbar(im, ax=ax, shrink=0.6, pad=0.015)
    bar.set_label("Share of the rain that becomes runoff")
    bar.set_ticks([30, 50, 70, 90, 100]); bar.set_ticklabels(["30% or less", "50%", "70%", "90%", "100%"])
    fig.text(0.125, 0.035, "Lighter = sandy, well-drained soil under forest. Darker = slow-draining soil, "
             "wetland, pavement and roofs. Open water counts as 100%.", fontsize=8.5, color=GREY)
    save_figure(fig, FIGS / "06_runoff_share_map.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("  wrote 06_runoff_share_map.png")


# ---------------------------------------------------------------- Figure 7: peak flows
def peak_flow_chart():
    R = pd.read_csv(DATA / "reach_flows.csv")
    # One row per named stream: its lowest reach (largest catchment) in the study area
    # Leave out streams that start beyond our terrain (their catchment is incomplete)
    cut_off = set(R[R.area_is_minimum & R.name.notna()].name)
    m = R[R.name.notna() & ~R.name.isin(cut_off) & R.peak_method_ok]
    m = m.sort_values("area_sq_mi", ascending=False).drop_duplicates("name").head(16).iloc[::-1]
    m.iloc[::-1].to_csv(DATA / "named_stream_peaks.csv", index=False)
    y = np.arange(len(m))
    fig, ax = plt.subplots(figsize=(11.5, 8.2))
    for offset, year, colour in ((0.2, "100", LIGHT), (-0.2, "500", DARK)):
        best = m[f"peak_cfs_{year}"].to_numpy()
        ax.barh(y + offset, best, height=0.36, color=colour, label=f"{year}-year storm")
        ax.errorbar(best, y + offset, xerr=[best - m[f"peak_cfs_{year}_low"], m[f"peak_cfs_{year}_high"] - best],
                    fmt="none", ecolor=INK, elinewidth=0.9, capsize=2.5)
        for yi, hi, b in zip(y + offset, m[f"peak_cfs_{year}_high"], best):
            ax.text(hi + 350, yi, f"{b:,.0f}", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{n}{' above the lake' if same_name_as_lake(n) else ''}  ({a:.1f} sq mi)"
                        for n, a in zip(m.name, m.area_sq_mi)])
    ax.set_xlabel("Peak flow, cubic feet per second (cfs)")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_xlim(0, m.peak_cfs_500_high.max() * 1.1)
    ax.grid(axis="x", alpha=0.25); ax.set_axisbelow(True)
    ax.set_title("Estimated peak flow of the named streams in a 100-year and a 500-year storm")
    ax.legend(loc="lower right", frameon=False)
    fig.text(0.01, 0.01, "Black whiskers: NOAA's 90% confidence range for the storm rainfall. "
             "SCS Curve Number and TR-55 methods, calibrated to the region's gauged rain floods (step 30).", fontsize=8.5, color=GREY)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    save_figure(fig, FIGS / "07_peak_flows.png", dpi=170)
    plt.close(fig)
    print("  wrote 07_peak_flows.png")


if __name__ == "__main__":
    print("Drawing Stage 3 figures...")
    runoff_map()
    peak_flow_chart()
