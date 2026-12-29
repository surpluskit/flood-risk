"""Step 34: the storm animation. Rain, flood and washout risk, half hour by half hour.

Builds docs/.../animation/index.html: one self-contained page that plays the 100- and 500-year
region-wide storms over the area at LOW RESOLUTION: one picture per half hour, one colour per
~300 m stream reach.

  rain      the design storm of Stage 4 (the same rain over the whole area)
  flood     how far the water stands over the banks of every reach (Stage 5 hydraulics, run on the
            Stage 4 flow of each half hour instead of on the peak alone)
  washout   the stream-power class of every reach in that half hour, and the buildings and road
            crossings of Stage 7 as the flood gets to them

It also builds animation/3d.html: the same storms, half hours and colours on the area's terrain, in a viewer that
turns, tilts and zooms (floodrisk/terrain3d.py). It is left out if the terrain (step 02) is not on this PC.

Nothing is recalibrated here: at the flood's peak each reach and building has the class steps 15 and
23 gave it (checked below). Damage does not undo itself, so a building or crossing stays marked.
Two simplifications, said on the page too: a road crossing is marked when its stream comes within
5% of its peak, and so is a building by a pond (other than the main lake) or below a road fill.

Run:  python scripts/34_storm_animation.py     (under a minute; needs steps 10-23)
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely
import shapely.geometry

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import runoff, storms, terrain3d
from floodrisk.config import (ATLAS14, BBOX, BUILDING_FAIL_WM2, CHANNEL_ROUGHNESS, FT_PER_M, ID_COL, MAIN_LAKE,
                              MAIN_LAKE_HOLDS, MAP_DIR, NOT_DRIVABLE, PLACE, PROCESSED, RAW, REF_NAME, REF_POINT,
                              ROAD_FILL_FAIL_WM2, ROUTE_STEP_MIN, STORM_TYPES, STREAM_POWER_CLASSES, VALLEY_ROUGHNESS,
                              WEIR_COEF, flow_note)
from floodrisk.credits import SOURCES, STRUCTURES
from floodrisk.erosion import flood_hydraulics
from floodrisk.exposure import hazard_class, local_speed
from floodrisk.network import Network

OUT = MAP_DIR.parent / "animation"
TEMPLATE = Path("floodrisk/storm_template.html")
YEARS = ("100", "500")
SHOW_HOURS, RUN_HOURS = 48, 96
FRAMES = SHOW_HOURS * 2 + 1
PER_FRAME = 30 // ROUTE_STEP_MIN
CFS = 35.3147
CLOSE_KM = 1.6                       # half the width of the close-up round the reference point
OVER_BANK_FT = [0.01, 1, 3, 6]       # flood shades
NEAR_PEAK = 0.95
LINK_3D = '<p><a href="3d.html">See the same storm in 3D</a>, on the area\'s terrain, from any side.</p>\n'
CLASS_NO = {"Flooded": 2, "High": 3, "Severe": 4}


def runs(a):
    """[3,3,3,5,5] -> [0,3, 3,5]: the frame each value starts at, then the value."""
    a = np.asarray(a, int)
    at = np.flatnonzero(np.r_[True, a[1:] != a[:-1]])
    return [int(v) for k in at for v in (k, a[k])]


def pt(lon, lat, digits=5):
    return [round(float(lon), digits), round(float(lat), digits)]


# ------------------------------------------------------------------ the model's pieces
net = Network(RAW / "network.npz", WEIR_COEF, ROUTE_STEP_MIN)
main = int(net.main)
share = float(runoff.areal_reduction(net.up_area_km2[main] / 2.58999))
table = pd.read_csv(PROCESSED / f"{ATLAS14}.csv")
E = pd.read_csv(PROCESSED / "reach_erosion.csv").set_index("rank", drop=False)
RF = pd.read_csv(PROCESSED / "reach_flows.csv").set_index("rank").loc[E.index]
unit_of = np.full(int(net.cell.max()) + 1, -1)
unit_of[net.cell] = np.arange(net.n)
u = unit_of[RF.cell.to_numpy()]
row = pd.Series(np.arange(len(E)), index=E.index)
w, bank, step = net.channel_width_m[u], net.bank_height_m[u], float(net.level_step_m)
levels = np.arange(net.section_m2.shape[1]) * step
valley_area = np.maximum(net.section_m2[u] - w[:, None] * (bank[:, None] + levels[None, :]), 0)
valley_width = net.top_width_m[u].astype("float64")
slope = np.clip(RF.slope_pct.to_numpy() / 100, 0.0005, 0.30)          # as in step 15
assessed = ~(E.in_lake | E.below_main_lake).to_numpy()
limits = np.array([lo for lo, _ in STREAM_POWER_CLASSES])
names = [label for _, label in STREAM_POWER_CLASSES]

B = pd.read_csv(PROCESSED / "building_risk.csv", low_memory=False)
short = lambda c: CLASS_NO.get(str(c).split(":")[0], 0)
for y in YEARS:
    B[f"c{y}"] = B[f"washout_class_{y}"].map(short)
B = B[(B.c100 > 0) | (B.c500 > 0)].reset_index(drop=True)
X = pd.read_csv(PROCESSED / "road_crossings.csv")
X["road"] = X.road.fillna("Unnamed road")
hourly = pd.read_csv(PROCESSED / "lake_hourly.csv").set_index("hour")

# The stream shown in the close-up's chart: the one the reference road crosses, else the nearest reach
mine = X[X.road.str.contains(REF_NAME, regex=False) & X.reach_rank.isin(E.index)].sort_values("catchment_acres", ascending=False)
if len(mine):
    focus_rank, focus_at = int(mine.reach_rank.iloc[0]), f"at {REF_NAME}"
else:
    d = np.hypot((E.lon - REF_POINT[0]) * np.cos(np.radians(REF_POINT[1])), E.lat - REF_POINT[1]).where(assessed)
    focus_rank, focus_at = int(d.idxmin()), f"near {REF_NAME}"
focus_name = E.loc[focus_rank, "name"] if isinstance(E.loc[focus_rank, "name"], str) else "The nearest stream"

# ------------------------------------------------------------------ run both storms and take a picture every half hour
data = {"storms": {}}
reach_runs, building_runs, crossing_on, flows = {}, {}, {}, {}
for y in YEARS:
    storm = f"{y}yr"
    hours = STORM_TYPES["region"]["hours"]
    rain = storms.nested_storm(table, storm, hours, ROUTE_STEP_MIN)
    flow = net.run(rain, net.unit_rain_factor(uniform=share), RUN_HOURS)[0][u].astype("float64")
    peak = flow.max(axis=1)
    peak_frame = np.minimum(np.ceil(flow.argmax(axis=1) / PER_FRAME).astype(int), FRAMES - 1)
    # Each picture shows the highest flow of the half hour before it, so no peak falls between two pictures
    Q = np.stack([flow[:, max(0, (f - 1) * PER_FRAME + 1):f * PER_FRAME + 1].max(axis=1) for f in range(FRAMES)], axis=1)
    flows[y] = np.where(assessed[:, None], Q * CFS, 0)
    H = [flood_hydraulics(np.maximum(Q[:, f], 1e-3), slope, w, bank, valley_area, valley_width, step,
                          CHANNEL_ROUGHNESS, VALLEY_ROUGHNESS) for f in range(FRAMES)]
    over_ft = np.stack([h["over_bank_m"] for h in H], axis=1) * FT_PER_M
    power = np.stack([h["stream_power_wm2"] for h in H], axis=1)
    flood = np.searchsorted(OVER_BANK_FT, over_ft, side="right")
    washout = np.searchsorted(limits, power, side="right") - 1
    flood[~assessed] = 0
    washout[~assessed] = 0
    published = E[f"erosion_class_{y}"].map({n: k for k, n in enumerate(names)}).fillna(0).to_numpy()
    at_peak = washout[np.arange(len(E)), peak_frame]
    agree = (at_peak == published)[assessed].mean()
    print(f"  {y}-year: {agree:.1%} of reaches have step 15's class at their peak")
    assert agree > 0.98, "the animation and step 15 disagree"
    reach_runs[y] = [runs(c) for c in flood * 4 + washout]

    # Buildings: wet when the water stands higher than their lowest corner; damage classes by step 23's rules
    r = row.reindex(B.reach_rank).fillna(-1).astype(int).to_numpy()
    near = row.reindex(B.nearest_reach_rank).fillna(-1).astype(int).to_numpy()
    by_main = B.by_main_lake.to_numpy(bool)
    by_pond = B.drains_to.str.startswith("lake").to_numpy() & ~by_main
    lake_ft = hourly[f"rise_ft_{y}"].reindex(np.arange(FRAMES) / 2).to_numpy()
    level = np.where(by_main[:, None], lake_ft[None, :], np.where((r >= 0)[:, None], over_ft[np.maximum(r, 0)], -9.0))
    depth = np.maximum(level - B.height_above_stream_or_lake_ft.to_numpy()[:, None], 0) / FT_PER_M
    depth[by_pond] = 0
    speed = np.where(by_main[:, None], 0, local_speed(depth, slope[np.maximum(r, 0)][:, None], VALLEY_ROUGHNESS))
    haz = hazard_class(depth, speed)
    at_bank = B[f"bank_power_wm2_{y}"].notna().to_numpy() & (near >= 0)
    bp = np.where(at_bank[:, None], power[np.maximum(near, 0)], 0)
    s = np.where(depth > 0, 2, 0)
    s = np.where((haz == 5) | (bp >= ROAD_FILL_FAIL_WM2), 3, s)
    s = np.where((haz == 6) | ((bp >= BUILDING_FAIL_WM2) & ~B.nearest_stream_steep.to_numpy(bool)[:, None]), 4, s)
    final = B[f"c{y}"].to_numpy()
    s = np.maximum.accumulate(np.minimum(s, final[:, None]), axis=1)
    # From the flood's peak on: exactly the class step 23 published. (The main lake is still rising at the end.)
    ctrl = np.where(r >= 0, r, near)
    done = np.where(ctrl >= 0, peak_frame[np.maximum(ctrl, 0)], FRAMES - 1)
    done = np.where(at_bank, np.maximum(done, peak_frame[np.maximum(near, 0)]), done)
    after = (np.arange(FRAMES)[None, :] >= done[:, None]) & ~by_main[:, None]
    s = np.where(after, final[:, None], s)
    assert (s[~by_main, -1] == final[~by_main]).all()
    building_runs[y] = [runs(c) for c in s]

    # Crossings: marked when the stream comes within 5% of its peak
    xr = row.reindex(X.reach_rank).fillna(-1).astype(int).to_numpy()
    first = (Q[np.maximum(xr, 0)] >= NEAR_PEAK * peak[np.maximum(xr, 0)][:, None]).argmax(axis=1)
    crossing_on[y] = np.where(X[f"closed_{y}"] & (xr >= 0), first, -1)

    k = row[focus_rank]
    rate = np.add.reduceat(np.r_[rain, np.zeros(SHOW_HOURS * 12 - len(rain))] * share, np.arange(0, SHOW_HOURS * 12, PER_FRAME))
    # Whole-area totals use step 23's rows of buildings by streams; the lakeside ones are drawn but not counted
    stream_side = s[~by_main]
    miles = RF.length_m.to_numpy() / 1609.34
    data["storms"][y] = {
        "rain": [0.0] + [round(float(v), 3) for v in rate],                    # inches in the half hour before
        "creek": [round(float(v) * CFS, 1) for v in Q[k]],
        "lake": [round(float(v), 2) for v in lake_ft],
        "wet": (stream_side >= 2).sum(axis=0).tolist(), "bad": (stream_side >= 3).sum(axis=0).tolist(),
        "roads": [int(((crossing_on[y] >= 0) & (crossing_on[y] <= f)).sum()) for f in range(FRAMES)],
        "miles": [round(float(miles[washout[:, f] >= 2].sum()), 1) for f in range(FRAMES)]}

# ------------------------------------------------------------------ the map, simplified
geo = {f["properties"]["rank"]: f["geometry"]["coordinates"]
       for f in json.load(open(PROCESSED / "stream_reaches.geojson"))["features"]}
order = E.sort_values("area_sq_mi").index                                     # big streams drawn last
data["reaches"] = [dict(n=E.loc[k, "name"] if isinstance(E.loc[k, "name"], str) else "", a=round(float(E.loc[k, "area_sq_mi"]), 2),
                        x=0 if assessed[row[k]] else 1, q=[int(E.loc[k, f"peak_cfs_{y}"]) for y in YEARS],
                        s=[reach_runs[y][row[k]] for y in YEARS],
                        g=[pt(*c) for c in shapely.simplify(shapely.LineString(geo[k]), 0.0001).coords])
                   for k in order if k in geo]
data["buildings"] = [[*pt(b.lon, b.lat), building_runs["100"][i], building_runs["500"][i]] for i, b in enumerate(B.itertuples())]
seen = (crossing_on["100"] >= 0) | (crossing_on["500"] >= 0) | X.index.isin(mine.index)
data["crossings"] = [dict(p=pt(X.lon[i], X.lat[i]), r=X.road[i], w=X.stream[i] if isinstance(X.stream[i], str) else "",
                          k=X.structure[i], t=[int(crossing_on[y][i]) for y in YEARS],
                          d=[None if pd.isna(X[f"over_road_depth_ft_{y}"][i]) else round(float(X[f"over_road_depth_ft_{y}"][i]), 2) for y in YEARS],
                          e=int(X["over_road_estimated_100"][i]), m=int(i in mine.index)) for i in np.flatnonzero(seen)]
data["lakes"], main_shapes = [], []
for f in json.load(open(PROCESSED / "waterbodies.geojson"))["features"]:
    if f["properties"].get("FTYPE") in (390, 436) and (f["properties"].get("AREASQKM") or 0) >= 0.02:
        g = shapely.simplify(shapely.geometry.shape(f["geometry"]), 0.0001)
        data["lakes"] += [[pt(*c[:2]) for c in p.exterior.coords] for p in getattr(g, "geoms", [g]) if not p.is_empty]
        if f["properties"].get("GNIS_NAME") == MAIN_LAKE:
            main_shapes.append(g)
dlat = CLOSE_KM / 111.32
dlon = dlat / np.cos(np.radians(REF_POINT[1]))
close = [REF_POINT[0] - dlon, REF_POINT[1] - dlat, REF_POINT[0] + dlon, REF_POINT[1] + dlat]
T = pq.read_table(RAW / "overture_roads.parquet").to_pandas()
T = T[~T["class"].isin(NOT_DRIVABLE)]
lines = shapely.from_wkb(T.geometry)
near_box = shapely.intersects(lines, shapely.box(*close).buffer(dlat))
data["roads"] = []
for g, c, n, nb in zip(lines, T["class"], T.names, near_box):
    big = c in ("motorway", "trunk", "primary", "secondary", "tertiary")
    if big or nb:
        n = (n.get("primary") if isinstance(n, dict) else None) or ""
        data["roads"].append([2 if n == REF_NAME else 1 if big else 0, n if nb else "",
                              [pt(*p[:2]) for p in shapely.simplify(g, 0.00005 if nb else 0.0003).coords]])
data |= dict(place=PLACE, ref=REF_NAME, refp=pt(*REF_POINT), bbox=list(BBOX), close=[round(v, 5) for v in close], lake=MAIN_LAKE,
             creek=focus_name, creekAt=focus_at, creekSqMi=round(float(E.loc[focus_rank, "area_sq_mi"]), 2),
             lakeNote="if the dam releases nothing" if MAIN_LAKE_HOLDS else "spilling over its outlet",
             note=flow_note("", "").strip(),
             credits=" ".join(SOURCES[k] for k in ("3dep", "nhd", "atlas14", "ssurgo", "esa", STRUCTURES, "overture")))

# ------------------------------------------------------------------ the pages
OUT.mkdir(parents=True, exist_ok=True)
ground = terrain3d.terrain(RAW, BBOX)
if ground is None:
    print("  NOTE: no 3D view: this area's terrain is not on this PC (step 02 fetches it)")
    (OUT / "3d.html").unlink(missing_ok=True)
else:
    drawn = [row[k] for k in order if k in geo]
    middle = max(main_shapes, key=shapely.area).representative_point() if main_shapes else None
    page = terrain3d.page(PLACE, data | dict(lakeAt=middle and pt(middle.x, middle.y)), np.stack([flows[y][drawn] for y in YEARS]), ground)
    (OUT / "3d.html").write_text(page, encoding="utf-8")
    print(f"wrote {OUT / '3d.html'} ({len(page.encode()) / 1e6:.1f} MB): {ground[0].shape[1]} x {ground[0].shape[0]} heights, "
          f"{'with' if ground[1] is not None else 'no'} sea")

page = TEMPLATE.read_text()
payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
assert "/*DATA*/null" in page and "<!--LINK3D-->" in page
page = page.replace("<!--LINK3D-->", LINK_3D if ground is not None else "")
page = page.replace("{{PLACE}}", re.sub(r"[<>&]", "", PLACE)).replace("/*DATA*/null", payload)
(OUT / "index.html").write_text(page)
print(f"wrote {OUT / 'index.html'} ({len(page) / 1e6:.1f} MB): {len(data['reaches'])} reaches, {len(B)} buildings, "
      f"{len(data['crossings'])} crossings, {FRAMES} pictures per storm; chart stream: {focus_name} {focus_at}")
