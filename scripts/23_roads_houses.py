"""Step 23 (Stage 7): which buildings and roads stand in the flood's way, and how badly.

For the 100- and 500-year region-wide storms (Stage 4 flows, Stage 5 water levels):

BUILDINGS (Overture Maps outlines, step 22):
  - how deep and fast the water is at the building's lowest corner
  - its flood hazard class (H1-H6, AIDR 2017) and whether it sits at a bank
    the flood overpowers (Stage 5), or just below a road crossing that may wash out (Stage 6)
  - a washout class and a washout index for ranking

ROADS (every drivable road, Overture Maps, step 22), checked every 10 m:
  - stretches under water, and how deep and fast
  - stretches at a bank the flood overpowers, with its stream power
  - every place a road crosses a stream: inventoried culverts and bridges use the
    Stage 6 result (outside Pennsylvania culvert sizes come from a design rule);
    township and private crossings, which have no pipe data,
    get the depth over the road typical of the known pipes with the same catchment
  - which roads close, and which buildings are then cut off from the roads
    that lead out of the area

The method is in floodrisk/exposure.py.

Run:  python scripts/23_roads_houses.py   (needs data/raw/dem_utm.tif from steps 2 and 5,
                                          and step 22's downloads; about two minutes)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import rasterio
import shapely
import shapely.ops
from rasterio.features import rasterize
from rasterio.warp import transform
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import (BANKFULL_WIDTH, BANK_ZONE_M, BANK_ZONE_RISE_M, BBOX, BREACH_REACH_M, BRIDGE_LABEL,
                              BRIDGE_SQUEEZE, BUILDING_FAIL_WM2, BUILDING_ROAD_M, CELL_M, CROSSING_SNAP_M,
                              CROSSING_ZONE_M, CULVERT_LABEL, EDGE_MARGIN_M, FT_PER_M, GRAVITY, ID_COL, MAIN_LAKE,
                              MAIN_LAKE_HOLDS, MAJOR_ROADS, MIN_BUILDING_M2, NOT_DRIVABLE, ON_STREAM_LINE_M,
                              OVERTURE_RELEASE, PROCESSED, RAW, ROAD_FILL_FAIL_WM2, ROAD_SAMPLE_M, SIZE_ASSUMED,
                              STAGE7_STORMS, STREAM_MIN_KM2, STRUCTURE_SOURCE, UTM, VALLEY_ROUGHNESS, flow_note)
from floodrisk.exposure import HAZARD_MEANS, drain_points, hazard_class, local_speed, washout_index
from floodrisk import sea
from floodrisk.hydro import cells_upstream, route

RAW, OUT = RAW, PROCESSED
YEARS = STAGE7_STORMS
NOTES = [
    flow_note("", "Read classes and the washout index as a ranking of places to look at, not as predictions."),
    "Water levels are carried across the valley on 10 m terrain, which smooths road fills and small banks "
    "and has errors of a foot or more: any one building or road can be wrong.",
    (f"{MAIN_LAKE} is assumed to hold the whole flood with no release from the dam (Stage 4), "
     "so its rise is an upper bound; lakeside buildings are reported apart." if MAIN_LAKE_HOLDS else
     f"{MAIN_LAKE} spills over its outlet, taken as a spillway as wide as the stream below it (Stage 4); "
     "lakeside buildings are reported apart."),
    "Screening tool only: not an engineering study; not for safety, insurance or construction decisions on its own.",
]
WASHOUT_CLASSES = ["Not reached", "At the flood's edge", "Flooded", "High: structural damage possible",
                   "Severe: could be destroyed or undermined"]
FT = FT_PER_M


def to_utm(lon, lat):
    x, y = transform("EPSG:4326", UTM, list(np.ravel(lon)), list(np.ravel(lat)))
    return np.array(x), np.array(y)


def to_lonlat(x, y):
    lo, la = transform(UTM, "EPSG:4326", list(np.ravel(x)), list(np.ravel(y)))
    return np.round(lo, 5), np.round(la, 5)


def geoms_to_utm(geoms):
    """Reproject shapely geometries (lon/lat) to UTM, all coordinates in one call."""
    xy = shapely.get_coordinates(geoms)
    x, y = to_utm(xy[:, 0], xy[:, 1])
    return shapely.set_coordinates(np.array(geoms, dtype=object).copy(), np.column_stack([x, y]))


def direction(lines, x, y):
    """Compass direction (0-180 degrees) of each line where it passes (x, y), over about 40 m."""
    s = shapely.line_locate_point(lines, shapely.points(x, y))
    a = shapely.line_interpolate_point(lines, np.maximum(s - 20, 0))
    b = shapely.line_interpolate_point(lines, s + 20)
    return np.degrees(np.arctan2(shapely.get_y(b) - shapely.get_y(a), shapely.get_x(b) - shapely.get_x(a))) % 180


def angle_between(a, b):
    d = np.abs(a - b)
    return np.minimum(d, 180 - d)


# ------------------------------------------------------------------ 1. height above the nearest stream or lake
print("1/6  Tracing where every patch of ground drains...")
with rasterio.open(RAW / "dem_utm.tif") as src:
    dem, tf = src.read(1).astype("float64"), src.transform
nrow, ncol = dem.shape
at_sea = sea.load(RAW)
zf, down, step, order = route(dem, CELL_M, at_sea)
acc = cells_upstream(down, order, at_sea)
is_stream = acc * (CELL_M / 1000) ** 2 >= STREAM_MIN_KM2

# Stream reaches (Stage 2 lines) and their floods (Stage 5)
E = pd.read_csv(OUT / "reach_erosion.csv").set_index("rank")
RF = pd.read_csv(OUT / "reach_flows.csv").set_index("rank")
feats = json.load(open(OUT / "stream_reaches.geojson"))["features"]
ranks = np.array([f["properties"]["rank"] for f in feats])
reach_lines = geoms_to_utm([shapely.geometry.shape(f["geometry"]) for f in feats])
reach_tree = STRtree(reach_lines)
E = E.loc[ranks]
area_km2 = RF.loc[ranks, "area_km2"].to_numpy()
half_width = BANKFULL_WIDTH[0] * area_km2 ** BANKFULL_WIDTH[1] / 2
slope = np.clip(E.slope_pct.to_numpy() / 100, 0.0005, 0.30)
assessed = ~E.below_main_lake.to_numpy()          # below the dam, flows are set by the dam (Stage 5)

line_grid = rasterize([(g, i + 1) for i, g in enumerate(reach_lines)], out_shape=dem.shape, transform=tf,
                      fill=0, dtype="int32")
dist, (ri, ci) = ndimage.distance_transform_edt(line_grid == 0, return_indices=True)
reach_of_cell = np.where(dist * CELL_M <= 1.5 * CELL_M, line_grid[ri, ci], 0).ravel() - 1   # -1: no reach
del dist, ri, ci

# Lakes the flood model routed (Stage 4), found in the USGS lake outlines
LR = pd.read_csv(OUT / "lakes_routed.csv")
lx, ly = to_utm(LR.outlet_lon, LR.outlet_lat)
lake_polys, lake_row = [], []
for f in json.load(open(OUT / "waterbodies.geojson"))["features"]:
    if f["properties"].get("FTYPE") not in (390, 436):
        continue
    g = geoms_to_utm([shapely.geometry.shape(f["geometry"])])[0]
    d = shapely.distance(g, shapely.points(lx, ly))
    if d.min() <= 100:
        lake_polys.append(g); lake_row.append(int(np.argmin(d)))
lake_grid = rasterize([(g, k + 1) for k, g in enumerate(lake_polys)], out_shape=dem.shape, transform=tf,
                      fill=0, dtype="int32").ravel()
lake_of_cell = np.where(lake_grid > 0, np.array([-1] + lake_row)[lake_grid], -1)
is_base = is_stream | (lake_of_cell >= 0)
to = drain_points(down, order, is_base)
# Heights are measured on the real ground, not the dip-filled surface used for routing: the
# filled surface raises the ground behind every road embankment to the top of the road
# (the terrain cannot see the pipe through it), which would put whole embankments at stream level.
zr = dem.ravel()
hand = np.where(to >= 0, zr - zr[np.maximum(to, 0)], np.nan)
del zf
print(f"     {len(lake_polys)} routed lakes matched; {int(is_stream.sum()):,} stream cells")


def flood_at(x, y):
    """Water depth (m), speed (m/s) and what the water comes from, at UTM points, for each storm."""
    c = np.floor(~tf * (x, y)).astype(int)
    col, row = c[0], c[1]
    ok = (row >= 0) & (row < nrow) & (col >= 0) & (col < ncol)
    cell = np.where(ok, row * ncol + col, 0)
    base = np.where(ok, to[cell], -1)
    h = np.where(ok & (base >= 0), hand[cell], np.nan)
    reach = np.where(base >= 0, reach_of_cell[np.maximum(base, 0)], -1)
    lake = np.where(base >= 0, lake_of_cell[np.maximum(base, 0)], -1)
    out = dict(hand_m=h, reach=reach, lake=lake)
    use_reach = (lake < 0) & (reach >= 0)
    use_reach &= assessed[np.maximum(reach, 0)]
    for y in YEARS:
        level = np.full(x.size, np.nan)
        level[use_reach] = E[f"over_bank_ft_{y}"].to_numpy()[reach[use_reach]] / FT
        level[lake >= 0] = LR[f"rise_ft_{y}"].to_numpy()[lake[lake >= 0]] / FT
        depth = level - h
        s = np.where(use_reach, slope[np.maximum(reach, 0)], 0.0)
        out[f"level_m_{y}"] = level
        out[f"depth_m_{y}"] = depth
        out[f"speed_ms_{y}"] = np.where(lake >= 0, 0.0, local_speed(depth, s, VALLEY_ROUGHNESS))
    return out


def bank_check(geoms, hand_m, levels):
    """For each geometry: nearest reach, its distance, and the stream power that bears on it
    if it is at a bank the flood overpowers (NaN if not)."""
    idx = reach_tree.query_nearest(geoms, return_distance=True, all_matches=False)
    (gi, rj), d = idx
    nearest = np.full(len(geoms), -1); nearest[gi] = rj
    dist_m = np.full(len(geoms), np.inf); dist_m[gi] = d
    res = dict(near_reach=nearest, near_reach_m=dist_m)
    r = np.maximum(nearest, 0)
    zone = (nearest >= 0) & (dist_m <= half_width[r] + BANK_ZONE_M) & assessed[r]
    for y in YEARS:
        low = hand_m <= levels[y] + BANK_ZONE_RISE_M
        over = E[f"bank_force_ratio_{y}"].to_numpy()[r] > 1
        res[f"bank_power_{y}"] = np.where(zone & over & np.nan_to_num(low), E[f"stream_power_wm2_{y}"].to_numpy()[r], np.nan)
    return res


# ------------------------------------------------------------------ 2. where each reach goes next (for breach flags)
end_x = np.array([g.coords[-1][0] for g in reach_lines]); end_y = np.array([g.coords[-1][1] for g in reach_lines])
c = np.floor(~tf * (end_x, end_y)).astype(int)
end_cell = c[1] * ncol + c[0]
nxt_cell = down[end_cell]
next_reach = reach_of_cell[nxt_cell]
next_reach = np.where(next_reach == np.arange(len(ranks)), reach_of_cell[down[nxt_cell]], next_reach)
length_m = RF.loc[ranks, "length_m"].to_numpy()
row_of_rank = pd.Series(np.arange(len(ranks)), index=ranks)

C = pd.read_csv(OUT / "culvert_capacity.csv")
B = pd.read_csv(OUT / "bridge_check.csv")
below_breach = {}
for y in YEARS:
    flag = np.zeros(len(ranks), dtype=bool)
    for rk in C.reach_rank[C[f"over_road_depth_ft_{y}"] > 1.0].dropna().astype(int):
        r, run = row_of_rank.get(rk, -1), 0.0
        while r >= 0 and run < BREACH_REACH_M:
            flag[r] = True
            run += length_m[r]
            r = next_reach[r]
    below_breach[y] = flag

# ------------------------------------------------------------------ 3. buildings
print("2/6  Buildings...")
Bt = pq.read_table(RAW / "overture_buildings.parquet").to_pandas()
geo = geoms_to_utm(shapely.from_wkb(Bt.geometry))
Bt["area_m2"] = shapely.area(geo)
keep = Bt.area_m2 >= MIN_BUILDING_M2
cen = shapely.centroid(geo)
cx, cy = shapely.get_x(cen), shapely.get_y(cen)
inside = (shapely.contains_xy(shapely.box(*np.concatenate(to_utm(BBOX[::2], BBOX[1::2]))[[0, 2, 1, 3]]), cx, cy))
geo, Bt, cx, cy = geo[keep & inside], Bt[keep & inside].reset_index(drop=True), cx[keep & inside], cy[keep & inside]
# Sample each outline at its corners and centre; the lowest point decides when the water reaches it
pts = shapely.get_coordinates(shapely.get_exterior_ring(shapely.make_valid(shapely.force_2d(geo))))
owner = shapely.get_num_coordinates(shapely.get_exterior_ring(shapely.make_valid(shapely.force_2d(geo))))
owner = np.repeat(np.arange(len(geo)), owner)
px = np.concatenate([pts[:, 0], cx]); py = np.concatenate([pts[:, 1], cy])
owner = np.concatenate([owner, np.arange(len(geo))])
F = flood_at(px, py)
hand_pt = np.nan_to_num(F["hand_m"], nan=1e9)
lowest = pd.DataFrame({"o": owner, "h": hand_pt}).groupby("o").h.idxmin().to_numpy()
G = {k: v[lowest] for k, v in F.items()}
lon, lat = to_lonlat(cx, cy)
bld = pd.DataFrame({"building_id": Bt.id, "lon": lon, "lat": lat, "area_sqft": (Bt.area_m2 * FT ** 2).round(0),
                    "height_above_stream_or_lake_ft": (G["hand_m"] * FT).round(1)})
bld["drains_to"] = np.where(G["lake"] >= 0, "lake: " + LR.name.fillna("unnamed").to_numpy()[np.maximum(G["lake"], 0)],
                            np.where(G["reach"] >= 0, "stream", "none"))
bld["reach_rank"] = np.where(G["reach"] >= 0, ranks[np.maximum(G["reach"], 0)], -1)
bld["stream"] = np.where(G["reach"] >= 0, E.name.fillna("").to_numpy()[np.maximum(G["reach"], 0)], "")
bld["by_main_lake"] = bld.drains_to == f"lake: {MAIN_LAKE}"
levels = {y: np.nan_to_num(G[f"level_m_{y}"], nan=-1e9) for y in YEARS}
BK = bank_check(geo, np.nan_to_num(G["hand_m"], nan=1e9), levels)
bld["nearest_reach_rank"] = np.where(BK["near_reach"] >= 0, ranks[np.maximum(BK["near_reach"], 0)], -1)
bld["distance_to_stream_ft"] = (BK["near_reach_m"] * FT).round(0)
# Every building, reached or not, for the comparison with FEMA's flood maps (step 35)
pd.DataFrame({"building_id": Bt.id, "reach_rank": bld.reach_rank, "lake": G["lake"] >= 0, "by_main_lake": bld.by_main_lake,
              **{f"assessed_{y}": ~np.isnan(G[f"level_m_{y}"]) for y in YEARS},
              **{f"wet_{y}": np.nan_to_num(G[f"depth_m_{y}"]) > 0 for y in YEARS}}).to_parquet(RAW / "buildings_all.parquet")
# The stream power thresholds were set on channels under 3% slope (Stage 5); steeper beds are armoured
# by boulders. At a steep stream the bank test can raise a building to "High", not to "Severe".
steep_near = E.steep_channel.to_numpy()[np.maximum(BK["near_reach"], 0)] & (BK["near_reach"] >= 0)
bld["nearest_stream_steep"] = steep_near
bld["check_location"] = BK["near_reach_m"] < 5

for y in YEARS:
    d = G[f"depth_m_{y}"]; v = G[f"speed_ms_{y}"]
    wet = np.nan_to_num(d) > 0
    haz = hazard_class(np.where(wet, d, 0), np.where(wet, v, 0))
    bp = BK[f"bank_power_{y}"]
    breach = wet & (G["reach"] >= 0) & below_breach[y][np.maximum(G["reach"], 0)] & (G["lake"] < 0)
    cls = np.where(np.nan_to_num(d, nan=-9) > -EDGE_MARGIN_M, 1, 0)
    cls = np.where(wet, 2, cls)
    cls = np.where((haz == 5) | (np.nan_to_num(bp) >= ROAD_FILL_FAIL_WM2) | breach, 3, cls)
    cls = np.where((haz == 6) | ((np.nan_to_num(bp) >= BUILDING_FAIL_WM2) & ~steep_near), 4, cls)
    bld[f"depth_ft_{y}"] = np.where(wet, d * FT, 0).round(1)
    bld[f"speed_fps_{y}"] = np.where(wet, v * FT, 0).round(1)
    bld[f"hazard_{y}"] = [HAZARD_MEANS[k] for k in haz]
    bld[f"bank_power_wm2_{y}"] = np.round(bp, 0)
    bld[f"below_road_breach_{y}"] = breach
    bld[f"washout_index_{y}"] = np.where(cls > 0, washout_index(np.where(wet, d, 0), np.where(wet, v, 0), bp,
                                                               BUILDING_FAIL_WM2), 0).round(0)
    bld[f"washout_class_{y}"] = np.array(WASHOUT_CLASSES)[cls]
    why = [[] for _ in range(len(bld))]
    for k in np.flatnonzero(haz >= 5):
        why[k].append(f"{HAZARD_MEANS[haz[k]]} ({d[k] * FT:.1f} ft deep, {v[k] * FT:.1f} ft/s)")
    for k in np.flatnonzero(np.nan_to_num(bp) >= ROAD_FILL_FAIL_WM2):
        why[k].append(f"overpowered bank within {BANK_ZONE_M * FT:.0f} ft, {bp[k]:,.0f} W/m2"
                      + (" (steep stream)" if steep_near[k] else ""))
    for k in np.flatnonzero(breach):
        why[k].append("below a road crossing with over 1 ft of water over the road")
    bld[f"why_{y}"] = ["; ".join(w) for w in why]
print(f"     {len(bld):,} buildings of {MIN_BUILDING_M2 * FT ** 2:.0f} sq ft or more")

# ------------------------------------------------------------------ 4. roads, every 10 m
print("3/6  Roads...")
Rt = pq.read_table(RAW / "overture_roads.parquet").to_pandas()
Rt = Rt[~Rt["class"].isin(NOT_DRIVABLE)].reset_index(drop=True)
rgeo = geoms_to_utm(shapely.from_wkb(Rt.geometry))


def road_name(row):
    n = row["names"]["primary"] if isinstance(row["names"], dict) and row["names"].get("primary") else ""
    refs = [f"{'PA' if (r.get('network') or '').startswith('US:PA') else 'US' if r.get('network') == 'US:US' else ''} "
            f"{r['ref']}".strip() for r in (row["routes"] if row["routes"] is not None else []) if r.get("ref")]
    return " / ".join(dict.fromkeys([*refs, n] if n else refs)) or f"({row['class']} road, unnamed)"


edges = []   # one per stretch between two junctions
for k, row in Rt.iterrows():
    con = sorted([(c["at"], c["connector_id"]) for c in row["connectors"]])
    if not con or con[0][0] > 0:
        con = [(0.0, f"{row['id']}:start")] + con
    if con[-1][0] < 1:
        con = con + [(1.0, f"{row['id']}:end")]
    bridges = [tuple(f["between"]) if f["between"] is not None else (0.0, 1.0)
               for f in (row["road_flags"] if row["road_flags"] is not None else []) if "is_bridge" in list(f["values"])]
    for (a0, n0), (a1, n1) in zip(con[:-1], con[1:]):
        if a1 > a0:
            edges.append(dict(seg=k, a0=a0, a1=a1, n0=n0, n1=n1, bridges=bridges))
Ed = pd.DataFrame(edges)
Ed["geom"] = [shapely.ops.substring(rgeo[s], a0, a1, normalized=True) for s, a0, a1 in zip(Ed.seg, Ed.a0, Ed.a1)]
Ed["length_m"] = shapely.length(Ed.geom.to_numpy())
Ed["name"] = [road_name(Rt.loc[s]) for s in Ed.seg]
Ed["road_class"] = Rt["class"].to_numpy()[Ed.seg]
Ed["segment_id"] = Rt.id.to_numpy()[Ed.seg]
box = shapely.box(*np.concatenate(to_utm(BBOX[::2], BBOX[1::2]))[[0, 2, 1, 3]])
Ed["in_area"] = shapely.intersects(Ed.geom.to_numpy(), box)

# Samples every 10 m
samples = []
for e, (g, L, a0, a1, br) in enumerate(zip(Ed.geom, Ed.length_m, Ed.a0, Ed.a1, Ed.bridges)):
    n = max(int(np.ceil(L / ROAD_SAMPLE_M)), 1)
    f = (np.arange(n) + 0.5) / n
    p = shapely.line_interpolate_point(g, f, normalized=True)
    a = a0 + f * (a1 - a0)
    on_bridge = np.zeros(n, dtype=bool)
    for b0, b1 in br:
        on_bridge |= (a >= b0) & (a <= b1)
    samples.append(pd.DataFrame({"edge": e, "x": shapely.get_x(p), "y": shapely.get_y(p), "bridge": on_bridge,
                                 "len": L / n}))
S = pd.concat(samples, ignore_index=True)
S = S[shapely.contains_xy(box, S.x, S.y)].reset_index(drop=True)

# ------------------------------------------------------------------ 5. road / stream crossings
print("4/6  Road / stream crossings...")
gi, rj = reach_tree.query(Ed.geom[Ed.in_area].to_numpy(), predicate="intersects")
ein = np.flatnonzero(Ed.in_area.to_numpy())[gi]
X = []
for e, r in zip(ein, rj):
    pts = shapely.get_coordinates(shapely.intersection(Ed.geom[e], reach_lines[r]))
    for x, y in pts[:1]:                       # one crossing per road stretch and reach
        X.append(dict(edge=e, reach=r, x=x, y=y))
X = pd.DataFrame(X)
# Two reaches meeting under one road are one crossing: keep the bigger catchment
X["area"] = area_km2[X.reach]
X = X.sort_values("area", ascending=False)
X["key"] = list(zip(X.edge, (X.x // 30).astype(int), (X.y // 30).astype(int)))
X = X.drop_duplicates("key").drop(columns="key").reset_index(drop=True)



X["road_stream_angle"] = np.round(angle_between(direction(Ed.geom.to_numpy()[X.edge], X.x, X.y),
                                                 direction(np.array(reach_lines)[X.reach], X.x, X.y)), 0)
# A road that meets the stream line at a shallow angle most likely runs beside the stream: the stream
# line, traced on 10 m terrain, wanders across it. Those are not crossings (same 30 degree test as Stage 6).
n_parallel = int((X.road_stream_angle < 30).sum())
X = X[X.road_stream_angle >= 30].reset_index(drop=True)
cux, cuy = to_utm(C.lon, C.lat)
bux, buy = to_utm(B.lon, B.lat)
d_c, i_c = cKDTree(np.column_stack([cux, cuy])).query(X[["x", "y"]].to_numpy())
d_b, i_b = cKDTree(np.column_stack([bux, buy])).query(X[["x", "y"]].to_numpy())
br_s = S[S.bridge]
d_o, _ = cKDTree(br_s[["x", "y"]].to_numpy()).query(X[["x", "y"]].to_numpy()) if len(br_s) else (np.full(len(X), np.inf), None)
X["structure"] = np.select([d_b <= CROSSING_SNAP_M, d_c <= CROSSING_SNAP_M, d_o <= CROSSING_SNAP_M],
                           [BRIDGE_LABEL, CULVERT_LABEL, "Bridge (no inspection data)"],
                           "Pipe or ford (no data)")
X[ID_COL] = np.where(X.structure == CULVERT_LABEL, C.pipe_id.to_numpy()[i_c].astype(str),
                           np.where(X.structure == BRIDGE_LABEL, B.brkey.to_numpy()[i_b].astype(str), ""))
X["road"] = Ed.name.to_numpy()[X.edge]
X["road_class"] = Ed.road_class.to_numpy()[X.edge]
X["reach_rank"] = ranks[X.reach]
X["stream"] = E.name.fillna("").to_numpy()[X.reach]
X["catchment_acres"] = (area_km2[X.reach] * 247.105).round(0)
X["lon"], X["lat"] = to_lonlat(X.x, X.y)
X["assessed"] = assessed[X.reach] & ~E.in_lake.to_numpy()[X.reach]

# What a township or private pipe probably does: the depth over the road typical of the known pipes
# with a catchment of the same size (median by size band)
size_bins = [0, 50, 200, 1000, 1e9]
size_labels = ["under 50 acres", "50 to 200 acres", "200 to 1,000 acres", "over 1,000 acres"]
C["size_bin"] = pd.cut(C.area_acres, size_bins, labels=False)
X["size_bin"] = pd.cut(X.catchment_acres, size_bins, labels=False)
typical = {y: C.groupby("size_bin")[f"over_road_depth_ft_{y}"].median() for y in YEARS}


def over_road_hazard(depth_ft):
    """AIDR hazard of water pouring over a road: it crosses at critical depth (2/3 of the head)."""
    h = np.maximum(np.asarray(depth_ft, float), 0) / FT
    dc = 2 / 3 * h
    return hazard_class(dc, np.sqrt(GRAVITY * dc))


for y in YEARS:
    over = np.full(len(X), np.nan)
    m = X.structure == CULVERT_LABEL
    over[m] = C[f"over_road_depth_ft_{y}"].to_numpy()[i_c[m]]
    # Interstates and main highways are built to far higher standards than typical state-road pipes: not estimated
    m2 = (X.structure == "Pipe or ford (no data)") & ~X.road_class.isin(MAJOR_ROADS)
    over[m2] = X.size_bin[m2].map(typical[y]).to_numpy()
    power = E[f"stream_power_wm2_{y}"].to_numpy()[X.reach]
    width_ft = E[f"flood_width_ft_{y}"].to_numpy()[X.reach]
    squeeze = np.full(len(X), np.nan)
    mb = X.structure == BRIDGE_LABEL
    squeeze[mb] = B[f"squeeze_{y}"].to_numpy()[i_b[mb]] if f"squeeze_{y}" in B else np.nan
    X[f"peak_cfs_{y}"] = E[f"peak_cfs_{y}"].to_numpy()[X.reach]
    X[f"stream_power_wm2_{y}"] = power
    X[f"over_road_depth_ft_{y}"] = np.round(over, 2)
    # Without pipe records every culvert's size is itself an assumption: its depth is an estimate too
    est = m2 | (m & SIZE_ASSUMED)
    X[f"over_road_estimated_{y}"] = est.to_numpy()
    X[f"bridge_squeeze_{y}"] = np.round(squeeze, 1)
    idx_pipe = 100 * np.nan_to_num(over) / 1.0                      # 1 ft over the road = 100
    idx_bridge = np.where(np.nan_to_num(squeeze) >= BRIDGE_SQUEEZE, 100 * power / ROAD_FILL_FAIL_WM2, 0)
    X[f"washout_index_{y}"] = np.where(X.assessed, np.where(mb, idx_bridge, idx_pipe), np.nan).round(0)
    X[f"closed_{y}"] = X.assessed & (over_road_hazard(np.nan_to_num(over)) >= 2)
    X[f"closed_firm_{y}"] = X[f"closed_{y}"] & ~est

# ------------------------------------------------------------------ 6. road stretches along the streams
print("5/6  Flooded and undercut road stretches...")
near_x = np.zeros(len(S), dtype=bool)
if len(X):
    dd, _ = cKDTree(X[["x", "y"]].to_numpy()).query(S[["x", "y"]].to_numpy())
    near_x = dd <= CROSSING_ZONE_M
RS = flood_at(S.x.to_numpy(), S.y.to_numpy())
lev = {y: np.nan_to_num(RS[f"level_m_{y}"], nan=-1e9) for y in YEARS}
RB = bank_check(shapely.points(S.x, S.y), np.nan_to_num(RS["hand_m"], nan=1e9), lev)
# Where a stream line runs right along the road, the 10 m terrain cannot tell the road from the channel
# (often the "stream" is the roadside ditch): the road's height above the stream means nothing there.
on_line = RB["near_reach_m"] <= ON_STREAM_LINE_M
along = np.zeros(len(S), dtype=bool)
k = np.flatnonzero(on_line)
along[k] = angle_between(direction(Ed.geom.to_numpy()[S.edge.to_numpy()[k]], S.x.to_numpy()[k], S.y.to_numpy()[k]),
                         direction(np.array(reach_lines)[RB["near_reach"][k]], S.x.to_numpy()[k], S.y.to_numpy()[k])) < 30
S["in_stream_line"] = along
judged = ~S.bridge.to_numpy() & ~near_x & ~along
for y in YEARS:
    d = np.where(judged, np.nan_to_num(RS[f"depth_m_{y}"], nan=-9), -9)
    v = RS[f"speed_ms_{y}"]
    wet = d > 0
    haz = hazard_class(np.where(wet, d, 0), np.where(wet, v, 0))
    bp = np.where(judged, RB[f"bank_power_{y}"], np.nan)
    S[f"depth_m_{y}"] = np.where(wet, d, 0)
    S[f"speed_ms_{y}"] = np.where(wet, v, 0)
    S[f"hazard_{y}"] = haz
    S[f"bank_power_{y}"] = bp
    S[f"index_{y}"] = washout_index(S[f"depth_m_{y}"], S[f"speed_ms_{y}"], bp, ROAD_FILL_FAIL_WM2)

# Roll up to stretches between junctions
R = S.groupby("edge").agg(checked_m=("len", "sum")).reindex(range(len(Ed)), fill_value=0)
R["name"], R["road_class"], R["segment_id"] = Ed.name, Ed.road_class, Ed.segment_id
R["length_ft"] = (Ed.length_m * FT).round(0)
for y in YEARS:
    g = S.groupby("edge")
    R[f"flooded_ft_{y}"] = (g.apply(lambda s: s.len[s[f"depth_m_{y}"] > 0].sum(), include_groups=False) * FT).round(0)
    R[f"max_depth_ft_{y}"] = (g[f"depth_m_{y}"].max() * FT).round(1)
    R[f"max_hazard_{y}"] = g[f"hazard_{y}"].max()
    R[f"undercut_ft_{y}"] = (g.apply(lambda s: s.len[s[f"bank_power_{y}"].notna()].sum(), include_groups=False) * FT).round(0)
    R[f"bank_power_wm2_{y}"] = g[f"bank_power_{y}"].max().round(0)
    R[f"stretch_index_{y}"] = g[f"index_{y}"].max()
    xi = X.groupby("edge")[f"washout_index_{y}"].max()
    R[f"crossing_index_{y}"] = xi
    R[f"washout_index_{y}"] = np.fmax(R[f"stretch_index_{y}"], R[f"crossing_index_{y}"]).round(0)
    flooded_shut = R[f"max_hazard_{y}"].fillna(0) >= 2
    R[f"closed_{y}"] = flooded_shut | X.groupby("edge")[f"closed_{y}"].any().reindex(R.index, fill_value=False)
    R[f"closed_firm_{y}"] = flooded_shut | X.groupby("edge")[f"closed_firm_{y}"].any().reindex(R.index, fill_value=False)
    R[["flooded_ft_" + str(y), "undercut_ft_" + str(y)]] = R[["flooded_ft_" + str(y), "undercut_ft_" + str(y)]].fillna(0)
# Where the worst point is
worst = S.loc[S.groupby("edge")[f"index_{YEARS[0]}"].idxmax()]
R["lon"], R["lat"] = np.nan, np.nan
wl, wa = to_lonlat(worst.x, worst.y)
R.loc[worst.edge.to_numpy(), "lon"], R.loc[worst.edge.to_numpy(), "lat"] = wl, wa
xl = X.sort_values(f"washout_index_{YEARS[0]}").drop_duplicates("edge", keep="last").set_index("edge")
has_x = R.index.isin(xl.index) & (R[f"crossing_index_{YEARS[0]}"] >= R[f"stretch_index_{YEARS[0]}"].fillna(0))
R.loc[has_x, "lon"] = xl.lon.reindex(R.index[has_x]).to_numpy()
R.loc[has_x, "lat"] = xl.lat.reindex(R.index[has_x]).to_numpy()

# ------------------------------------------------------------------ 7. cut off
print("6/6  Who is cut off when the roads close...")
nodes = pd.Index(pd.unique(pd.concat([Ed.n0, Ed.n1])))
u, v = nodes.get_indexer(Ed.n0), nodes.get_indexer(Ed.n1)
exits = np.zeros(len(nodes), dtype=bool)
crosses_edge = Ed.in_area.to_numpy() & ~shapely.within(Ed.geom.to_numpy(), box)
exits[u[crosses_edge]] = True; exits[v[crosses_edge]] = True
exits[u[~Ed.in_area.to_numpy()]] = True; exits[v[~Ed.in_area.to_numpy()]] = True
etree = STRtree(Ed.geom.to_numpy())
(bi, ej), bd = etree.query_nearest(shapely.points(cx, cy), return_distance=True, all_matches=False,
                                   max_distance=BUILDING_ROAD_M)
serving = np.full(len(bld), -1); serving[bi] = ej
bld["has_road_within_650ft"] = serving >= 0
for y in YEARS:
    s = np.maximum(serving, 0)
    for tag in ("", "_firm"):
        open_ = ~R[f"closed{tag}_{y}"].to_numpy()
        A = coo_matrix((np.ones(open_.sum()), (u[open_], v[open_])), shape=(len(nodes),) * 2)
        _, comp = connected_components(A, directed=False)
        comp_out = np.zeros(comp.max() + 1, dtype=bool)
        comp_out[comp[exits]] = True
        ok_edge = open_ & comp_out[comp[u]]
        bld[f"road_closed{tag}_{y}"] = (serving >= 0) & ~open_[s]
        bld[f"cut_off{tag}_{y}"] = (serving >= 0) & ~ok_edge[s]

# Which single closures matter most: buildings that lose every road out if ONLY this stretch closes
print("     testing each closed stretch on its own...")
all_open = np.ones(len(Ed), dtype=bool)


def reachable(open_):
    A = coo_matrix((np.ones(open_.sum()), (u[open_], v[open_])), shape=(len(nodes),) * 2)
    _, comp = connected_components(A, directed=False)
    out = np.zeros(comp.max() + 1, dtype=bool)
    out[comp[exits]] = True
    return open_ & out[comp[u]]


base_ok = reachable(all_open)
served = serving >= 0
alone = np.zeros(len(Ed), dtype=np.int64)
hangs_on = {}                     # edge -> buildings that lose their way out if only it closes
ever_closed = R[[f"closed_{y}" for y in YEARS]].any(axis=1).to_numpy()
for e in np.flatnonzero(ever_closed):
    o = all_open.copy(); o[e] = False
    ok = reachable(o)
    lost = served & base_ok[np.maximum(serving, 0)] & ~ok[np.maximum(serving, 0)]
    alone[e] = int(lost.sum())
    if alone[e]:
        hangs_on[e] = lost
for y in YEARS:
    single = np.zeros(len(bld), dtype=bool)
    for e, lost in hangs_on.items():
        if R[f"closed_{y}"].iat[e]:
            single |= lost
    bld[f"hangs_on_one_closure_{y}"] = single
R["cut_off_if_only_this_closes"] = alone
R["closes_in"] = np.select([R[f"closed_{YEARS[0]}"], R[f"closed_{YEARS[1]}"]],
                           [f"{YEARS[0]}-yr and up", f"{YEARS[1]}-yr only"], "")

# ------------------------------------------------------------------ save
show = (bld[[f"washout_class_{y}" for y in YEARS]] != WASHOUT_CLASSES[0]).any(axis=1) | \
       bld[[f"cut_off_{y}" for y in YEARS]].any(axis=1)
bld = bld.sort_values(f"washout_index_{YEARS[0]}", ascending=False)
bld[show.reindex(bld.index)].to_csv(OUT / "building_risk.csv", index=False)
rshow = (R[[f"washout_index_{y}" for y in YEARS]].fillna(0) > 0).any(axis=1) | R[[f"closed_{y}" for y in YEARS]].any(axis=1)
rcols = ["name", "road_class", "segment_id", "lon", "lat", "length_ft"] + \
        [f"{k}_{y}" for y in YEARS for k in ("flooded_ft", "max_depth_ft", "max_hazard", "undercut_ft",
                                             "bank_power_wm2", "crossing_index", "washout_index", "closed", "closed_firm")] + ["cut_off_if_only_this_closes", "closes_in"]
R[rshow].sort_values(f"washout_index_{YEARS[0]}", ascending=False)[rcols].to_csv(OUT / "road_risk.csv", index_label="stretch")
xcols = ["lon", "lat", "road", "road_class", "structure", ID_COL, "stream", "reach_rank", "catchment_acres",
         "assessed"] + [f"{k}_{y}" for y in YEARS for k in ("peak_cfs", "stream_power_wm2", "over_road_depth_ft",
                                                            "over_road_estimated", "bridge_squeeze", "washout_index", "closed")] + ["road_stream_angle"]
X.sort_values(f"washout_index_{YEARS[0]}", ascending=False)[xcols].to_csv(OUT / "road_crossings.csv", index=False)

# Hot spots: groups of buildings at High or Severe within 1,000 ft of each other (100-year storm)
HOT_M = 300
hot = bld[bld[f"washout_class_{YEARS[0]}"].isin(WASHOUT_CLASSES[3:]) & ~bld.by_main_lake].copy()
hx, hy = to_utm(hot.lon, hot.lat)
pairs = cKDTree(np.column_stack([hx, hy])).query_pairs(HOT_M, output_type="ndarray")
A = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(hot),) * 2)
hot["spot"] = connected_components(A, directed=False)[1]
named = E.name.fillna("")
hot["named_stream"] = named.reindex(hot.nearest_reach_rank).to_numpy()
y0, y1 = YEARS


def main_reason(w):
    w = " ".join(w)
    return ", ".join(t for t, key in (("deep or fast water", "H5"), ("deep or fast water", "H6"),
                                      ("overpowered banks", "bank"), ("below a road crossing", "crossing"))
                     if key in w) or "-"


H = hot.groupby("spot").agg(buildings=("lon", "size"), lon=("lon", "mean"), lat=("lat", "mean"),
                            severe=(f"washout_class_{y0}", lambda c: int((c == WASHOUT_CLASSES[4]).sum())),
                            median_depth_ft=(f"depth_ft_{y0}", "median"), max_index=(f"washout_index_{y0}", "max"),
                            stream=("named_stream", lambda n: ", ".join(sorted({x for x in n if x})) or "(unnamed)"),
                            reasons=(f"why_{y0}", main_reason))
H["reasons"] = [", ".join(dict.fromkeys(r.split(", "))) for r in H.reasons]
H["lon"], H["lat"] = H.lon.round(4), H.lat.round(4)
H = H[H.buildings >= 3].sort_values(["buildings", "max_index"], ascending=False)
H.to_csv(OUT / "hot_spots.csv", index=False)
print(H.head(12).to_string())

# ------------------------------------------------------------------ summary
MI = 1 / 5280
summ = {"notes": NOTES, "overture_release": OVERTURE_RELEASE,
        "assumptions": {
            "hazard_curves": "AIDR (2017) Guideline 7-3 combined flood hazard curves, H1-H6",
            "screening_choices": {"edge_margin_ft": round(EDGE_MARGIN_M * FT, 1), "bank_zone_ft_beyond_bank": round(BANK_ZONE_M * FT),
                                  "bank_zone_max_ft_above_flood": round(BANK_ZONE_RISE_M * FT, 1),
                                  "building_fail_wm2": BUILDING_FAIL_WM2, "road_fill_fail_wm2": ROAD_FILL_FAIL_WM2,
                                  "below_breach_ft": round(BREACH_REACH_M * FT), "min_building_sqft": round(MIN_BUILDING_M2 * FT ** 2)},
            "local_crossings": (f"township and private pipes: median depth over the road of {STRUCTURE_SOURCE} pipes with the same catchment size band"
                                + (", themselves sized by a design rule" if SIZE_ASSUMED else "")),
            "washout_index": "100 = failure threshold: H6 flood (4 m, 4 m/s or 4 m2/s), or bank stream power "
                             f"{BUILDING_FAIL_WM2} W/m2 (buildings) / {ROAD_FILL_FAIL_WM2} W/m2 (roads), or 1 ft of water over a road crossing. Ranking only."},
        "buildings": int(len(bld)), "buildings_by_main_lake_band": {},
        "road_miles_checked": round(float(S.len.sum() * FT * MI), 1),
        "road_miles_not_judged_stream_line_along_road": round(float(S.len[S.in_stream_line].sum() * FT * MI), 1),
        "road_miles_on_bridges": round(float(S.len[S.bridge].sum() * FT * MI), 1), "crossings": int(len(X)), "crossings_dropped_road_beside_stream": n_parallel,
        "crossings_by_structure": X.structure.value_counts().to_dict(),
        "typical_over_road_ft_by_catchment": {str(y): {size_labels[int(k)]: round(float(v), 2) for k, v in typical[y].items()} for y in YEARS},
        "storms": {}}
lakeside = bld[bld.by_main_lake]
for lo, hi, lab in [(-1e9, 2, "under 2 ft"), (2, 5, "2 to 5 ft"), (5, 10, "5 to 10 ft"), (10, 15, "10 to 15 ft")]:
    h = lakeside.height_above_stream_or_lake_ft
    summ["buildings_by_main_lake_band"][lab] = int(((h >= lo) & (h < hi)).sum())
for y in YEARS:
    st = bld.by_main_lake
    s = {"buildings_by_class_streams": bld[~st][f"washout_class_{y}"].value_counts().reindex(WASHOUT_CLASSES, fill_value=0).to_dict(),
         "buildings_by_class_main_lake": bld[st][f"washout_class_{y}"].value_counts().reindex(WASHOUT_CLASSES, fill_value=0).to_dict(),
         "buildings_by_hazard_streams": bld[~st & (bld[f"depth_ft_{y}"] > 0)][f"hazard_{y}"].value_counts().to_dict(),
         "buildings_at_overpowered_bank": int(bld[f"bank_power_wm2_{y}"].notna().sum()),
         "buildings_below_road_breach": int(bld[f"below_road_breach_{y}"].sum()),
         "buildings_cut_off": int(bld[f"cut_off_{y}"].sum()),
         "buildings_cut_off_firm_closures_only": int(bld[f"cut_off_firm_{y}"].sum()),
         "buildings_whose_own_road_closes_firm": int(bld[f"road_closed_firm_{y}"].sum()),
         "buildings_whose_own_road_closes": int(bld[f"road_closed_{y}"].sum()),
         "road_miles_flooded": round(float(R[f"flooded_ft_{y}"].sum() * MI), 1),
         "road_miles_hazard_h2_plus": round(float(S.len[S[f"hazard_{y}"] >= 2].sum() * FT * MI), 1),
         "road_miles_at_overpowered_bank": round(float(R[f"undercut_ft_{y}"].sum() * MI), 1),
         "road_miles_at_bank_over_480": round(float(S.len[S[f"bank_power_{y}"] >= ROAD_FILL_FAIL_WM2].sum() * FT * MI), 1),
         "stretches_closed": int(R[f"closed_{y}"].sum()),
         "stretches_that_alone_cut_off_buildings": int(((R.cut_off_if_only_this_closes > 0) & R[f"closed_{y}"]).sum()),
         "buildings_any_one_closure_would_cut_off": int(bld[f"hangs_on_one_closure_{y}"].sum()),
         "crossings_closed_by_structure": X[X[f"closed_{y}"]].structure.value_counts().to_dict(),
         "crossings_index_100_plus_by_structure": X[X[f"washout_index_{y}"] >= 100].structure.value_counts().to_dict()}
    summ["storms"][f"{y}yr"] = s
json.dump(summ, open(OUT / "exposure_summary.json", "w"), indent=2, default=int)
print(json.dumps(summ, indent=2, default=int))
print("Done.")
