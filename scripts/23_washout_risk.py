"""Step 23 (Stage 7): the buildings and roads in the path of the flood, with a washout-risk score.

For every building footprint and every road in the study area, for the 10-,
100- and 500-year region-wide storms and the 100-year storm in a super La Niña
year, this works out (method in floodrisk/exposure.py):

  1. Which stream its ground drains to, and how far above that stream it sits.
  2. Whether the flood reaches it (Stage 5's water level), how deep, how fast,
     and what that water does to a building, a car or a person (AIDR hazard class).
  3. Whether it stands on a bank the flood is tearing out (Stage 5 force and power).
  4. Whether it sits just below a road fill the flood is likely to cut (Stage 6).
  5. For roads, every place they cross a stream: the PennDOT culvert or bridge
     there (Stage 6) or, on township and private roads, a crossing PennDOT does
     not record.
  6. A washout level for each storm and one 0-100 washout-risk score.

Buildings around Lake Wallenpaupack are counted separately by how high they
sit above the lake, since the lake's rise is the dam operator's decision.

FEMA's official flood maps are compared at the end, as an independent check.

Run:  python scripts/23_washout_risk.py      (needs data/raw/dem.tif from step 2 and step 22; a few minutes)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import shapely
import shapely.ops
from rasterio.features import rasterize
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform, transform_geom
from scipy import ndimage
from shapely.geometry import shape
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import (BANK_REACH_ABOVE_M, BANK_STRIP_M, BBOX, BREACH_DOWNSTREAM_M, CELL_M, CROSSING_CLASSES,
                              BACKWATER_M, CROSSING_SNAP_M, CROSSING_ZONE_M, FT_PER_M, LAKESHORE_FEMA_LEVEL_FT,
                              LAKESHORE_RISES_FT, MAIN_LAKE,
                              MIN_BUILDING_M2, RISK_BANDS, ROAD_CLASSES_SKIPPED, ROAD_SAMPLE_M, STORM_WEIGHTS, UTM)
from floodrisk.enso import interp_loglog
from floodrisk.exposure import (LEVEL_NAMES, aidr_class, drains_to, level_from_bank, level_from_water, risk_class,
                                washout_score)
from floodrisk.hydro import accumulate, route

RAW, OUT = Path("data/raw"), Path("data/processed")
STREAM_MIN_KM2 = 0.10                    # the same channel definition as Stages 2 and 4
CELL_KM2 = (CELL_M / 1000) ** 2
STORMS = ["10", "100", "500", "100_super_la_nina"]
WEIGHTS = {**STORM_WEIGHTS, "100_super_la_nina": STORM_WEIGHTS["100"]}
SCORED = ["10", "100", "500"]            # the score uses the all-years storms; La Niña is reported beside it


def to_utm(lon, lat):
    x, y = transform("EPSG:4326", UTM, list(lon), list(lat))
    return np.array(x), np.array(y)


# ------------------------------------------------------------------ 1. terrain and where each cell drains
print("1/7  Terrain: height of every cell above the stream it drains to...")
if not (RAW / "dem_utm.tif").exists():          # the same metre grid step 5 makes
    with rasterio.open(RAW / "dem.tif") as src:
        tf, w, h = calculate_default_transform(src.crs, UTM, src.width, src.height, *src.bounds, resolution=CELL_M)
        grid = np.full((h, w), np.nan, dtype="float32")
        reproject(rasterio.band(src, 1), grid, dst_transform=tf, dst_crs=UTM, dst_nodata=np.nan,
                  resampling=Resampling.bilinear)
    TRIM = 60
    grid, tf = grid[TRIM:-TRIM, TRIM:-TRIM], tf * rasterio.Affine.translation(TRIM, TRIM)
    with rasterio.open(RAW / "dem_utm.tif", "w", driver="GTiff", height=grid.shape[0], width=grid.shape[1], count=1,
                       crs=UTM, transform=tf, dtype="float32", nodata=-9999, compress="deflate", tiled=True) as dst:
        dst.write(grid, 1)
with rasterio.open(RAW / "dem_utm.tif") as src:
    dem, tf = src.read(1), src.transform
nrow, ncol = dem.shape
z, down, step, order = route(dem, CELL_M)
zf = z.ravel()
acc = accumulate(down, order, np.ones(z.size))
is_stream = acc * CELL_KM2 >= STREAM_MIN_KM2
target = drains_to(down, order, is_stream)
hand = zf - zf[target]                                         # metres above the stream

# Stage 2's reach lines tell each stream cell which reach it belongs to
R = pd.read_csv(OUT / "reach_ranking.csv")
assert np.allclose(np.c_[to_utm(R.lon, R.lat)].T,
                   np.c_[tf * (R.cell % ncol + 0.5, R.cell // ncol + 0.5)].T, atol=400), "grid differs from Stage 2"
reach_feats = json.load(open(OUT / "stream_reaches.geojson"))["features"]
reach_lines = {f["properties"]["rank"]: shapely.LineString(np.c_[to_utm(*zip(*f["geometry"]["coordinates"]))])
               for f in reach_feats}
on_line = rasterize([(shapely.geometry.mapping(g), r) for r, g in reach_lines.items()], out_shape=dem.shape,
                    transform=tf, fill=0, dtype="int32", all_touched=True)
dist_px, (ri, ci) = ndimage.distance_transform_edt(on_line == 0, return_indices=True)
stream_rank = np.where(is_stream & (dist_px.ravel() * CELL_M <= 30), on_line[ri, ci].ravel(), 0)
del dist_px, ri, ci


def cell_of(x, y):
    c, r = ~tf * (np.asarray(x), np.asarray(y))
    r, c = np.clip(np.floor(r).astype(int), 0, nrow - 1), np.clip(np.floor(c).astype(int), 0, ncol - 1)
    return r * ncol + c


# ------------------------------------------------------------------ 2. the flood in every reach, every storm
print("2/7  The flood in every reach (Stage 5) and the super La Niña storm...")
E = pd.read_csv(OUT / "reach_erosion.csv").set_index("rank")
EN = pd.read_csv(OUT / "reach_erosion_enso.csv").set_index("rank").reindex(E.index)
Y = ("10", "100", "500")
q_pts = np.vstack([E[f"peak_cfs_{y}"] for y in Y])
q_sln = EN["peak_cfs_100_super_la_nina"].to_numpy()
flood = {}
for y in Y:
    flood[y] = pd.DataFrame({
        "over_bank_m": E[f"over_bank_ft_{y}"] / FT_PER_M, "valley_speed_ms": E[f"valley_speed_fps_{y}"] / FT_PER_M,
        "width_m": E[f"flood_width_ft_{y}"] / FT_PER_M, "power": E[f"stream_power_wm2_{y}"],
        "bank_ratio": E[f"bank_force_ratio_{y}"]}, index=E.index)
bank_height_ft = (E.depth_ft_100 - E.over_bank_ft_100).clip(lower=0)


def at_sln(col):
    return interp_loglog(q_sln, q_pts, np.vstack([E[f"{col}_{y}"].clip(lower=0.01) for y in Y]))


flood["100_super_la_nina"] = pd.DataFrame({
    "over_bank_m": np.maximum(at_sln("depth_ft") - bank_height_ft, 0) / FT_PER_M,
    "valley_speed_ms": at_sln("valley_speed_fps") / FT_PER_M, "width_m": at_sln("flood_width_ft") / FT_PER_M,
    "power": EN["stream_power_wm2_100_super_la_nina"], "bank_ratio": at_sln("bank_force_ratio")}, index=E.index)
assessed = ~(E.in_lake | E.below_main_lake)


def downstream_path(cells):
    """The stream cells each cell's water passes through in its first BACKWATER_M of channel.

    A tributary's last stretch floods to the level of the larger stream it joins
    ("backwater"), so a point is judged against the highest water surface on this path,
    not only against the small channel it drains into first.
    """
    first = target[cells]
    uniq, inv = np.unique(first, return_inverse=True)
    n_steps = int(BACKWATER_M / CELL_M) + 1
    path = np.full((uniq.size, n_steps), -1, dtype=np.int64)
    cur, travelled = uniq.copy(), np.zeros(uniq.size)
    for k in range(n_steps):
        alive = travelled <= BACKWATER_M
        path[alive, k] = cur[alive]
        nxt = down[cur]
        travelled += np.where(nxt != cur, step[cur], np.inf)
        cur = nxt
    return path[inv]


OB = {s: np.r_[np.nan, flood[s].over_bank_m.reindex(np.arange(1, E.index.max() + 1)).to_numpy()] for s in STORMS}
OK_RANK = np.r_[False, assessed.reindex(np.arange(1, E.index.max() + 1), fill_value=False).to_numpy()]


def hazard_at(cell, dist_m):
    """For points on the ground (terrain cell, distance from the reach line they drain to):
    the reach that sets the water level there, depth, AIDR class, level from water, level from
    banks, for every storm."""
    own = stream_rank[target[cell]]
    height = zf[cell] - zf[target[cell]]
    path = downstream_path(cell)
    p_rank = np.where(path >= 0, stream_rank[np.maximum(path, 0)], 0)
    out = {}
    for s in STORMS:
        wse = np.where(OK_RANK[p_rank], zf[np.maximum(path, 0)] + np.nan_to_num(OB[s][p_rank], nan=-1e9), -np.inf)
        k = np.argmax(wse, axis=1)
        rows = np.arange(len(cell))
        gov = np.where(np.isfinite(wse[rows, k]), p_rank[rows, k], 0)
        ok = gov > 0
        f = flood[s].reindex(gov)
        depth = np.where(ok, np.maximum(wse[rows, k] - zf[cell], 0), 0)
        haz = aidr_class(depth, np.nan_to_num(f.valley_speed_ms.to_numpy()))
        # Bank erosion is judged on the stream the point stands beside
        fo = flood[s].reindex(own)
        own_ok = OK_RANK[own]
        on_bank = own_ok & (dist_m <= BANK_STRIP_M) & (height <= fo.over_bank_m.to_numpy() + BANK_REACH_ABOVE_M)
        lvl_bank = level_from_bank(on_bank, np.nan_to_num(fo.bank_ratio.to_numpy()) > 1,
                                   np.nan_to_num(fo.power.to_numpy()), depth > 0)
        out[s] = dict(depth_m=depth, hazard=haz, level=np.maximum(level_from_water(haz), lvl_bank),
                      bank=lvl_bank > 0, governing=gov)
    return OK_RANK[own] | (out["500"]["governing"] > 0), out


# ------------------------------------------------------------------ 3. below road fills likely to be cut (Stage 6)
print("3/7  Streams just below road fills the flood is likely to cut...")
CC = pd.read_csv(OUT / "culvert_capacity.csv")
CC = CC.merge(pd.read_csv(OUT / "culvert_catchments.csv")[["pipe_id", "cell"]], on="pipe_id", how="left")
CUT = CROSSING_CLASSES[-1]
below_cut = {}
for s in STORMS:
    ranks = set()
    for c0 in CC.cell[CC[f"crossing_class_{s}"] == CUT].dropna().astype(int):
        c, travelled = c0, 0.0
        while travelled < BREACH_DOWNSTREAM_M and down[c] != c:
            travelled += step[c]
            c = down[c]
            if stream_rank[c] > 0:
                ranks.add(int(stream_rank[c]))
    below_cut[s] = ranks
    print(f"     {s}: {int((CC[f'crossing_class_{s}'] == CUT).sum())} fills cut; {len(ranks)} reaches below them")

# ------------------------------------------------------------------ 4. buildings
print("4/7  Buildings...")
feats = json.load(open(RAW / "buildings.geojson"))["features"]
polys = [shapely.ops.transform(lambda x, y: to_utm(x, y), shape(f["geometry"])) for f in feats]
B = pd.DataFrame([f["properties"] for f in feats])[["id", "subtype", "class", "source"]]
cent = shapely.centroid(polys)
B["lon"], B["lat"] = transform(UTM, "EPSG:4326", list(shapely.get_x(cent)), list(shapely.get_y(cent)))
B["area_m2"] = np.round(shapely.area(polys), 0)
B["kind"] = B["class"].fillna(B.subtype).fillna("not recorded")
# The lowest corner of each footprint decides when water reaches it
low_cell, low_h = np.zeros(len(polys), dtype=np.int64), np.zeros(len(polys))
for i, p in enumerate(polys):
    xy = np.vstack([shapely.get_coordinates(p), shapely.get_coordinates(cent[i])])
    cells = cell_of(xy[:, 0], xy[:, 1])
    k = np.argmin(hand[cells])
    low_cell[i], low_h[i] = cells[k], hand[cells[k]]
b_rank = stream_rank[target[low_cell]]
b_dist = np.array([polys[i].distance(reach_lines[r]) if r > 0 else np.inf for i, r in enumerate(b_rank)])
b_ok, b_haz = hazard_at(low_cell, b_dist)
gov100 = np.where(b_haz["100"]["governing"] > 0, b_haz["100"]["governing"], b_rank)   # the stream that floods it
B["stream_rank"] = gov100
B["stream"] = E.name.reindex(gov100).fillna("").replace("", "Unnamed tributary").to_numpy()
B["stream_catchment_sq_mi"] = E.area_sq_mi.reindex(gov100).to_numpy()
B["steep_stream"] = E.steep_channel.reindex(gov100).fillna(False).to_numpy(dtype=bool)
B["stream_slope_pct"] = E.slope_pct.reindex(gov100).to_numpy()     # under 0.1%: depth there is unreliable
B["height_above_stream_ft"] = np.round(low_h * FT_PER_M, 1)
B["distance_to_stream_ft"] = np.round(np.where(np.isfinite(b_dist), b_dist * FT_PER_M, np.nan), 0)
B["assessed"] = b_ok
levels = {}
for s in STORMS:
    h = b_haz[s]
    lvl = h["level"].copy()
    surge = np.isin(b_rank, list(below_cut[s])) & (h["depth_m"] > 0)
    lvl = np.where(surge, np.minimum(lvl + 1, 4), lvl)
    levels[s] = lvl
    B[f"depth_ft_{s}"] = np.round(h["depth_m"] * FT_PER_M, 1)
    B[f"hazard_{s}"] = np.where(h["hazard"] > 0, "H" + h["hazard"].astype(str), "")
    B[f"on_eroding_bank_{s}"] = h["bank"]
    B[f"below_cut_road_{s}"] = surge
    B[f"level_{s}"] = lvl
B["score"] = washout_score({s: levels[s] for s in SCORED}, WEIGHTS)
B["score_super_la_nina"] = washout_score({"10": levels["10"], "100": levels["100_super_la_nina"],
                                          "500": levels["500"]}, WEIGHTS)
B["risk"] = risk_class(B.score.to_numpy(), RISK_BANDS)

# Around Lake Wallenpaupack: height above the lake
lake = [f for f in json.load(open(OUT / "waterbodies.geojson"))["features"] if f["properties"].get("GNIS_NAME") == MAIN_LAKE]
lake_utm = shapely.ops.transform(lambda x, y: to_utm(x, y), shape(lake[0]["geometry"]))
lake_mask = rasterize([(shapely.geometry.mapping(lake_utm), 1)], out_shape=dem.shape, transform=tf, dtype="uint8")
lake_level = float(np.median(dem[lake_mask == 1]))
near_lake = shapely.distance(np.array(polys, dtype=object), lake_utm) <= 200
ground = dem.ravel()[low_cell]
B["above_main_lake_ft"] = np.where(near_lake, np.round((ground - lake_level) * FT_PER_M, 1), np.nan)

# FEMA's flood zones (the independent check)
zones = [f for f in json.load(open(RAW / "fema_flood_zones.geojson"))["features"] if f.get("geometry")]
zgeom = [shapely.ops.transform(lambda x, y: to_utm(x, y), shape(f["geometry"])) for f in zones]
zname = []
for f in zones:
    p = f["properties"]
    zname.append("1% (100-year)" if p["SFHA_TF"] == "T" else
                 "0.2% (500-year)" if "0.2 PCT" in (p.get("ZONE_SUBTY") or "") else "minimal")
ztree = STRtree(zgeom)
rank_of = {"1% (100-year)": 2, "0.2% (500-year)": 1, "minimal": 0}
fz = np.full(len(polys), "", dtype=object)
bi, zi = ztree.query(polys, predicate="intersects")
for b, zk in zip(bi, zi):
    if fz[b] == "" or rank_of[zname[zk]] > rank_of[fz[b]]:
        fz[b] = zname[zk]
fema_mapped = shapely.unary_union([g for g in zgeom]).buffer(0)
B["fema_zone"] = np.where(fz == "", np.where(shapely.intersects(fema_mapped, polys), "minimal", "not mapped"), fz)
B["fema_zone"] = B.fema_zone.replace("minimal", "outside the 0.2% zone")

# ------------------------------------------------------------------ 5. road crossings
print("5/7  Roads: every crossing of a stream...")
RF = [f for f in json.load(open(OUT / "roads.geojson"))["features"] if f["properties"]["class"] not in ROAD_CLASSES_SKIPPED]
road_geom = [shapely.ops.transform(lambda x, y: to_utm(x, y), shape(f["geometry"])) for f in RF]
RD = pd.DataFrame([f["properties"] for f in RF])
RD["length_m"] = shapely.length(road_geom)
rank_list = list(reach_lines)
rtree = STRtree([reach_lines[r] for r in rank_list])
crossings = []
for si, g in enumerate(road_geom):
    for k in rtree.query(g, predicate="intersects"):
        inter = g.intersection(reach_lines[rank_list[k]])
        for pt in getattr(inter, "geoms", [inter]):
            if pt.geom_type == "Point":
                crossings.append(dict(segment=si, rank=rank_list[k], x=pt.x, y=pt.y))
X = pd.DataFrame(crossings)
# Reach lines are cut every ~300 m and a road can touch two at a joint: keep one crossing per 25 m per road
X["cluster"] = (X.x // 25).astype(int).astype(str) + "_" + (X.y // 25).astype(int).astype(str) + "_" + X.segment.astype(str)
X = X.sort_values("rank").drop_duplicates("cluster").reset_index(drop=True)
X = X[assessed.reindex(X["rank"]).to_numpy()].reset_index(drop=True)

CC["x"], CC["y"] = to_utm(CC.lon, CC.lat)
BR = pd.read_csv(OUT / "bridge_check.csv")
BR["x"], BR["y"] = to_utm(BR.lon, BR.lat)


def nearest_within(px, py, table, limit):
    d = np.hypot(table.x.to_numpy()[None, :] - px[:, None], table.y.to_numpy()[None, :] - py[:, None])
    k = d.argmin(axis=1)
    return np.where(d[np.arange(len(px)), k] <= limit, k, -1)


X["culvert"] = nearest_within(X.x.to_numpy(), X.y.to_numpy(), CC, CROSSING_SNAP_M)
X["bridge"] = nearest_within(X.x.to_numpy(), X.y.to_numpy(), BR, CROSSING_SNAP_M)
# Overture marks bridge parts of roads (many PennDOT does not list: interstates, local bridges)
map_bridge_len = np.zeros(len(X))
for i, (si, x, y) in enumerate(zip(X.segment, X.x, X.y)):
    g = road_geom[si]
    at = g.project(shapely.Point(x, y)) / max(g.length, 1e-9)
    for a, b in RF[si]["properties"].get("bridge_parts") or []:
        if a - 0.02 <= at <= b + 0.02:
            map_bridge_len[i] = (b - a) * g.length
culvert_level = {c: l for c, l in zip(CROSSING_CLASSES, (0, 1, 2, 3, 4))}
X["structure"] = np.select([X.bridge >= 0, X.culvert >= 0, map_bridge_len > 0],
                           ["PennDOT bridge", "PennDOT culvert", "Bridge (map only)"], "Not in PennDOT data")
X["structure_id"] = np.select([X.bridge >= 0, X.culvert >= 0],
                              [BR.brkey.reindex(X.bridge).astype("Int64").astype(str).to_numpy(),
                               CC.pipe_id.reindex(X.culvert).astype("Int64").astype(str).to_numpy()], "")
xlev = {}
for s in STORMS:
    f = flood[s].reindex(X["rank"])
    power, width = f.power.to_numpy(), f.width_m.to_numpy() * FT_PER_M
    # Unrecorded crossings: Stage 6 found 388 of 425 state-road pipes overtopped in a 10-year storm, and local
    # pipes are usually smaller, so the road is taken as overtopped; the flood's power says how badly.
    lvl = np.select([power >= 700, power >= 480], [4, 3], 2)
    # Bridges: squeeze (flood width / bridge length) and power, as in Stage 6
    blen = np.where(X.bridge >= 0, BR.length_ft.reindex(X.bridge).to_numpy(), map_bridge_len * FT_PER_M)
    squeeze = width / np.maximum(np.nan_to_num(blen, nan=1.0), 1.0)
    bl = np.select([(squeeze >= 2) & (power >= 480), squeeze >= 2, squeeze > 1], [3, 2, 1], 0)
    pen = np.where(X.bridge >= 0, BR.penndot_flags.reindex(X.bridge).fillna(False).to_numpy(dtype=bool), False)
    bl = np.where(pen & (bl >= 2), 4, bl)
    lvl = np.where(X.structure.str.contains("ridge"), bl, lvl)
    cls = CC[f"crossing_class_{s}"].reindex(X.culvert).map(culvert_level).to_numpy()
    lvl = np.where(X.structure == "PennDOT culvert", cls, lvl)
    xlev[s] = lvl.astype(int)
    X[f"level_{s}"] = xlev[s]
    X[f"stream_power_wm2_{s}"] = np.round(power, 0)
X["score"] = washout_score({s: xlev[s] for s in SCORED}, WEIGHTS)
X["score_super_la_nina"] = washout_score({"10": xlev["10"], "100": xlev["100_super_la_nina"], "500": xlev["500"]}, WEIGHTS)
X["risk"] = risk_class(X.score.to_numpy(), RISK_BANDS)
X["lon"], X["lat"] = transform(UTM, "EPSG:4326", list(X.x), list(X.y))
X["road"] = RD.name.reindex(X.segment).fillna("").to_numpy()
X["road_class"] = RD["class"].reindex(X.segment).to_numpy()
X["road_id"] = RD.id.reindex(X.segment).to_numpy()
X["stream"] = E.name.reindex(X["rank"]).fillna("").replace("", "Unnamed tributary").to_numpy()
X["catchment_acres"] = np.round(E.area_sq_mi.reindex(X["rank"]).to_numpy() * 640, 0)
X["steep_stream"] = E.steep_channel.reindex(X["rank"]).to_numpy(dtype=bool)

# ------------------------------------------------------------------ 6. roads along streams
print("6/7  Roads: stretches along streams and across valley floors...")
pts, seg_of = [], []
for si, g in enumerate(road_geom):
    n = max(int(g.length // ROAD_SAMPLE_M), 1)
    d = (np.arange(n) + 0.5) * g.length / n
    pts.append(shapely.get_coordinates(shapely.line_interpolate_point(g, d)))
    seg_of.append(np.full(n, si))
pts, seg_of = np.vstack(pts), np.concatenate(seg_of)
pc_ = cell_of(pts[:, 0], pts[:, 1])
p_rank = stream_rank[target[pc_]]
p_h = hand[pc_]
p_dist = np.full(len(pts), np.inf)
for r in np.unique(p_rank[p_rank > 0]):
    m = p_rank == r
    p_dist[m] = shapely.distance(shapely.points(pts[m]), reach_lines[r])
# Points next to a crossing belong to the crossing (the terrain smooths road fills into the valley there)
near_x = np.zeros(len(pts), dtype=bool)
if len(X):
    xt = STRtree(shapely.points(X[["x", "y"]].to_numpy()))
    near_x[np.unique(xt.query(shapely.points(pts), predicate="dwithin", distance=CROSSING_ZONE_M)[0])] = True
p_ok, p_haz = hazard_at(pc_, p_dist)
seg_level, wet_len, dmg_len = {}, {}, {}
for s in STORMS:
    lvl = np.where(near_x, 0, p_haz[s]["level"])
    seg_level[s] = np.zeros(len(RD), dtype=int)
    np.maximum.at(seg_level[s], seg_of, lvl)
    per_point = RD.length_m.to_numpy() / np.bincount(seg_of, minlength=len(RD))     # metres each point stands for
    wet_len[s] = np.bincount(seg_of, ((p_haz[s]["depth_m"] > 0) & ~near_x).astype(float), len(RD)) * per_point
    dmg_len[s] = np.bincount(seg_of, (lvl >= 3).astype(float), len(RD)) * per_point
    # crossings on the segment count too
    np.maximum.at(seg_level[s], X.segment.to_numpy().astype(int), X[f"level_{s}"].to_numpy())
    RD[f"level_{s}"] = seg_level[s]
    RD[f"flooded_m_{s}"] = np.round(wet_len[s], 0)
    RD[f"damaged_m_{s}"] = np.round(dmg_len[s], 0)
RD["crossings"] = np.bincount(X.segment.astype(int), minlength=len(RD))
RD["score"] = washout_score({s: seg_level[s] for s in SCORED}, WEIGHTS)
RD["score_super_la_nina"] = washout_score({"10": seg_level["10"], "100": seg_level["100_super_la_nina"],
                                           "500": seg_level["500"]}, WEIGHTS)
RD["risk"] = risk_class(RD.score.to_numpy(), RISK_BANDS)

# ------------------------------------------------------------------ 7. save and summarise
print("7/7  Saving...")
B.drop(columns=["subtype", "class"]).to_csv(OUT / "building_risk.csv", index=False)
# Where two road segments meet at a stream the crossing appears on both: one row per place in the list
X["place"] = (X.x // 20).astype(int).astype(str) + "_" + (X.y // 20).astype(int).astype(str)
X = X.sort_values("score", ascending=False).drop_duplicates("place").reset_index(drop=True)
xcols = ["road_id", "road", "road_class", "lon", "lat", "rank", "stream", "catchment_acres", "steep_stream",
         "structure", "structure_id"] + \
    [f"level_{s}" for s in STORMS] + [f"stream_power_wm2_{s}" for s in STORMS] + ["score", "score_super_la_nina", "risk"]
X["lon"], X["lat"] = X.lon.round(5), X.lat.round(5)
X[xcols].sort_values("score", ascending=False).to_csv(OUT / "crossing_risk.csv", index=False)
RD.drop(columns=["bridge_parts", "subclass"]).assign(length_m=RD.length_m.round(0)).to_csv(OUT / "road_risk.csv", index=False)
keep = np.flatnonzero(RD.score.to_numpy() > 0)
json.dump({"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": RF[i]["geometry"],
     "properties": {"id": RD.id[i], "name": RD.name[i], "class": RD["class"][i], "score": int(RD.score[i]),
                    "risk": RD.risk[i], **{f"level_{s}": int(RD[f"level_{s}"][i]) for s in STORMS}}}
    for i in keep]}, open(OUT / "road_risk.geojson", "w"))

house = (B.area_m2 >= MIN_BUILDING_M2).to_numpy()
miles = 1 / 1609.34
summary = {
    "buildings": int(len(B)), "buildings_house_sized": int(house.sum()),
    "buildings_assessed": int((house & b_ok).sum()),
    "road_segments": int(len(RD)), "road_miles": round(float(RD.length_m.sum() * miles), 1),
    "crossings": int(len(X)), "crossings_by_structure": X.structure.value_counts().to_dict(),
    "level_names": LEVEL_NAMES, "risk_bands": RISK_BANDS, "storm_weights": WEIGHTS,
    "lake_level_ft": round(lake_level * FT_PER_M, 1), "storms": {}}
for s in STORMS:
    summary["storms"][s] = {
        "buildings_by_level": {LEVEL_NAMES[k]: int(((B[f"level_{s}"] == k) & house).sum()) for k in range(5)},
        "buildings_reached": int(((B[f"depth_ft_{s}"] > 0) & house).sum()),
        "buildings_on_eroding_bank": int((B[f"on_eroding_bank_{s}"] & house).sum()),
        "buildings_below_cut_road": int((B[f"below_cut_road_{s}"] & house).sum()),
        "crossings_by_level": {LEVEL_NAMES[k]: int((X[f"level_{s}"] == k).sum()) for k in range(5)},
        "crossings_by_level_and_structure": {st: {LEVEL_NAMES[k]: int(((X[f"level_{s}"] == k) & (X.structure == st)).sum())
                                                  for k in range(5)} for st in X.structure.unique()},
        "road_miles_flooded": round(float(RD[f"flooded_m_{s}"].sum() * miles), 1),
        "road_miles_damaged": round(float(RD[f"damaged_m_{s}"].sum() * miles), 1),
        "road_segments_by_level": {LEVEL_NAMES[k]: int((RD[f"level_{s}"] == k).sum()) for k in range(5)}}
summary["buildings_on_flat_reaches_deeper_than_10ft_100yr"] = int(((B.stream_slope_pct < 0.1) & (B.depth_ft_100 > 10) & house).sum())
summary["very_high_on_steep_streams"] = int(((B.risk == "Very high") & B.steep_stream & house).sum())
summary["buildings_by_risk"] = {n: int(((B.risk == n) & house).sum()) for _, n in RISK_BANDS}
summary["buildings_by_risk_super_la_nina"] = {
    n: int(((risk_class(B.score_super_la_nina.to_numpy(), RISK_BANDS) == n) & house).sum()) for _, n in RISK_BANDS}
summary["crossings_by_risk"] = {n: int((X.risk == n).sum()) for _, n in RISK_BANDS}
summary["road_segments_by_risk"] = {n: int((RD.risk == n).sum()) for _, n in RISK_BANDS}
summary["lakeshore"] = {f"within_{r}_ft": int(((B.above_main_lake_ft <= r) & house).sum()) for r in LAKESHORE_RISES_FT}
fema_rise = LAKESHORE_FEMA_LEVEL_FT - lake_level * FT_PER_M
summary["lakeshore"]["fema_100yr_level_ft"] = LAKESHORE_FEMA_LEVEL_FT
summary["lakeshore"]["fema_100yr_rise_ft"] = round(fema_rise, 1)
summary["lakeshore"]["below_fema_100yr_level"] = int(((B.above_main_lake_ft <= fema_rise) & house).sum())
summary["lakeshore"]["within_2ft_of_fema_100yr_level"] = int(((B.above_main_lake_ft <= fema_rise + 2) & house).sum())
summary["lakeshore"]["near_lake"] = int((near_lake & house).sum())
# The check against FEMA, on house-sized buildings where FEMA has mapped
m = house & (B.fema_zone != "not mapped").to_numpy()
mod100 = (B.depth_ft_100 > 0).to_numpy()
fema100 = (B.fema_zone == "1% (100-year)").to_numpy()
mod500, fema500 = (B.depth_ft_500 > 0).to_numpy(), B.fema_zone.isin(["1% (100-year)", "0.2% (500-year)"]).to_numpy()
summary["fema_check"] = {
    "buildings_in_mapped_area": int(m.sum()),
    "100yr": {"both": int((m & mod100 & fema100).sum()), "model_only": int((m & mod100 & ~fema100).sum()),
              "fema_only": int((m & ~mod100 & fema100).sum()), "neither": int((m & ~mod100 & ~fema100).sum())},
    "500yr": {"both": int((m & mod500 & fema500).sum()), "model_only": int((m & mod500 & ~fema500).sum()),
              "fema_only": int((m & ~mod500 & fema500).sum()), "neither": int((m & ~mod500 & ~fema500).sum())},
    "fema_only_near_lake": int((m & ~mod100 & fema100 & near_lake).sum()),
    "fema_only_not_assessed": int((m & ~mod100 & fema100 & ~b_ok).sum())}
json.dump(summary, open(OUT / "exposure_summary.json", "w"), indent=2, default=str)
print(json.dumps(summary, indent=2, default=str))
print("Done.")
