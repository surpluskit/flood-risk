"""Step 20 (Stage 6): culverts and bridges against the flood. Where do roads go under?

For each culvert that sits on a real channel (Stage 2): in the pilot the 425 PennDOT state-road
pipes; elsewhere every road/stream crossing the National Bridge Inventory does not list, with the
pipe a designer would have chosen for it (CULVERT_DESIGN_* in config.py, an assumption),
at the peak of the 10-, 100- and 500-year region-wide storms (Stage 4):
  - how much the pipe can carry before the water reaches the road (FHWA HDS-5)
  - how high the water backs up, and whether the road is overtopped
  - if so, how deep the water is over the road, along how much of it,
    and how much of the flood goes over the road instead of through the pipe
The road's height along its length is read from the terrain (USGS 3DEP).
Its direction comes from the other PennDOT pipes on the same route (pilot) or the mapped road.

For each bridge over water it compares the flood's width with the bridge
opening and reports the flood's power there (Stage 5), beside the inspectors' own
ratings for flooding, scour and the channel (NBI items 71, 113, 61; PennDOT's copy in the pilot).

The super La Niña scenario (Stage 5, part 2) is run for the 100-year storm too.
The method is in floodrisk/structures.py.

Run:  python scripts/20_structures.py     (needs data/raw/dem.tif from step 2; about a minute)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform
from scipy.ndimage import map_coordinates
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import (BOX_HEIGHT_IN, BOX_MAX_WIDTH_IN, BOX_WIDTH_STEP_IN, BRIDGE_SQUEEZE,
                              CROSSING_CLASSES, CULVERT_DESIGN_HW_D, CULVERT_DESIGN_YEARS,
                              CULVERT_DESIGN_YEARS_OTHER, FLAGS_COL, FT_PER_M, OVERTOP_DEPTHS_FT,
                              PIPE_DEFAULT_LENGTH_FT, PIPE_ENTRANCE_LOSS, PIPE_MATERIAL_ASSUMED, PIPE_ROUGHNESS,
                              PROCESSED, RAW, ROAD_NEIGHBOUR_M, ROAD_PROFILE_M, ROAD_PROFILE_STEP_M,
                              ROAD_WEIR_COEF, STANDARD_PIPES_IN, STATE_DATA, STREAM_POWER_CLASSES,
                              STRUCTURE_SOURCE, UTM)
from floodrisk.bridges import load_bridges
from floodrisk.structures import (CHANNEL_RATING, SCOUR_CRITICAL, WATERWAY_ADEQUACY, culvert_flow, culvert_headwater,
                                  design_culvert, flow_at_return_period, outward_barrier, return_period_of,
                                  solve_crossing)

RAW, OUT = RAW, PROCESSED
NOTES = [
    "Flows are calibrated to the region's gauged rain floods (step 30): within the gauges' scatter (about 1.4x "
    "either way) for 5-300 sq mi, extrapolated below 5 sq mi, where most crossings are. Read depths and capacity "
    "shares as a ranking of crossings, not as predictions.",
    "Screening tool only: not an engineering study; not for safety or construction decisions on its own.",
]
YEARS = (10, 100, 500)
SCENARIOS = [(y, "") for y in YEARS] + [(100, "_super_la_nina")]
OFFSETS = np.arange(-ROAD_PROFILE_M, ROAD_PROFILE_M + 1, ROAD_PROFILE_STEP_M, dtype=float)
CENTRE = len(OFFSETS) // 2
DX_FT = ROAD_PROFILE_STEP_M * FT_PER_M

# ------------------------------------------------------------------ terrain sampler
with rasterio.open(RAW / "dem.tif") as src:
    DEM, INV = src.read(1).astype("float64"), ~src.transform


def ground_ft(x, y):
    """Ground height (ft) at UTM points, read off the terrain with bilinear interpolation."""
    shape = np.shape(x)
    lon, lat = transform(UTM, "EPSG:4326", list(np.ravel(x)), list(np.ravel(y)))
    col, row = INV * (np.array(lon), np.array(lat))
    z = map_coordinates(DEM, [row - 0.5, col - 0.5], order=1, mode="nearest")
    return z.reshape(shape) * FT_PER_M


def to_utm(lon, lat):
    x, y = transform("EPSG:4326", UTM, list(lon), list(lat))
    return np.array(x), np.array(y)


# ------------------------------------------------------------------ stream reaches (Stage 2 lines, Stage 5 results)
E = pd.read_csv(OUT / "reach_erosion.csv")
EN = pd.read_csv(OUT / "reach_erosion_enso.csv")
lines = []
for f in json.load(open(OUT / "stream_reaches.geojson"))["features"]:
    lo, la = zip(*f["geometry"]["coordinates"])
    lines.append((f["properties"]["rank"], LineString(zip(*to_utm(lo, la)))))
tree = STRtree([g for _, g in lines])


def nearest_reach(x, y):
    """Rank of the nearest reach, distance to it (m), and the stream's direction there (unit vector)."""
    ranks, dists, dirs = [], [], []
    for px, py in zip(x, y):
        p = Point(px, py)
        k = tree.nearest(p)
        rank, line = lines[k]
        s = line.project(p)
        a, b = line.interpolate(max(s - 15, 0)), line.interpolate(min(s + 15, line.length))
        v = np.array([b.x - a.x, b.y - a.y])
        ranks.append(rank); dists.append(line.distance(p)); dirs.append(v / max(np.hypot(*v), 1e-9))
    return np.array(ranks), np.array(dists), np.array(dirs)


def road_direction(x, y, county, route, pipes):
    """Direction of the road (unit vector) from other PennDOT pipes on the same route nearby.

    Returns NaN where there are none: then the road is taken as square to the stream.
    """
    out = np.full((len(x), 2), np.nan)
    for i, (px, py, cty, rt) in enumerate(zip(x, y, county, route)):
        m = pipes[(pipes.route == rt) & (pipes.county == cty)]
        d = np.hypot(m.x - px, m.y - py)
        near = m[(d > 20) & (d < ROAD_NEIGHBOUR_M)]
        if len(near) == 0:
            continue
        pts = np.column_stack([np.r_[px, near.x], np.r_[py, near.y]])
        pts = pts - pts.mean(axis=0)
        out[i] = np.linalg.svd(pts, full_matrices=False)[2][0]      # main axis of the points
    return out


def road_profiles(x, y, road_dir):
    """Ground height (ft) along the road, every 5 m, out to 150 m each side of the crossing."""
    px = x[:, None] + OFFSETS[None, :] * road_dir[:, 0:1]
    py = y[:, None] + OFFSETS[None, :] * road_dir[:, 1:2]
    return ground_ft(px, py)


pipes = pd.DataFrame([dict(pipe_id=f["properties"]["PIPE_ID"], county=f["properties"].get("CTY_CODE"),
                           route=f["properties"].get("ST_RT_NO"), invert_depth_ft=f["properties"].get("INVERT_DEPTH_FEET"),
                           road_bearing=f["properties"].get("ROAD_BEARING"), road_class=f["properties"].get("ROAD_CLASS"),
                           lon=f["geometry"]["coordinates"][0], lat=f["geometry"]["coordinates"][1])
                      for f in json.load(open(OUT / "culverts.geojson"))["features"] if f.get("geometry")])
pipes["invert_depth_ft"] = pd.to_numeric(pipes.invert_depth_ft, errors="coerce")
pipes["road_bearing"] = pd.to_numeric(pipes.road_bearing, errors="coerce")
pipes["x"], pipes["y"] = to_utm(pipes.lon, pipes.lat)

# ================================================================== CULVERTS
print("Culverts: reading the road over each pipe from the terrain...")
C = pd.read_csv(OUT / "culvert_routed.csv")
cat = pd.read_csv(OUT / "culvert_catchments.csv").drop_duplicates("pipe_id").set_index("pipe_id")
C = C.drop(columns=["route"]).merge(pipes.drop(columns=["lon", "lat"]).drop_duplicates("pipe_id"), on="pipe_id", how="left")
C["width_in"] = C.pipe_id.map(cat.width_in)
C["length_ft"] = C.pipe_id.map(cat.length_ft)
C["slope_pct"] = C.pipe_id.map(cat.slope_pct)
SIZE_ASSUMED = STATE_DATA is None              # no pipe records: every pipe is sized by the design rule
if SIZE_ASSUMED:
    # The design flood of each crossing's road class, from the model's 10/100/500-year peaks
    T_design = C.road_class.map(CULVERT_DESIGN_YEARS).fillna(CULVERT_DESIGN_YEARS_OTHER).to_numpy(float)
    q_design = flow_at_return_period(T_design, *(C[f"routed_peak_cfs_{y}"].to_numpy(float) for y in (10, 100, 500)))
    h_in, w_in, _ = design_culvert(q_design, np.clip(C.slope_pct.fillna(1).to_numpy() / 100, 0.001, 0.10),
                                   np.full(len(C), float(PIPE_DEFAULT_LENGTH_FT)), PIPE_ROUGHNESS, PIPE_ENTRANCE_LOSS,
                                   CULVERT_DESIGN_HW_D, STANDARD_PIPES_IN, BOX_HEIGHT_IN, BOX_WIDTH_STEP_IN,
                                   BOX_MAX_WIDTH_IN)
    C["design_years"], C["design_cfs"] = T_design.astype(int), q_design.round(0)
    C["height_in"], C["width_in"] = h_in, w_in
n_unknown_size = int(C.height_in.isna().sum())
C = C[C.height_in.notna()].reset_index(drop=True)                 # pipe size not recorded: cannot assess
n = len(C)
x, y = C.x.to_numpy(), C.y.to_numpy()
rank, rdist, sdir = nearest_reach(x, y)
if SIZE_ASSUMED:                               # the mapped road's own direction (Overture)
    rad = np.radians(C.road_bearing.to_numpy(float))
    rdir = np.column_stack([np.cos(rad), np.sin(rad)])
    C["road_dir_from"] = np.where(np.isnan(rad), "square to stream", "mapped road")
else:
    rdir = road_direction(x, y, C.county, C.route, pipes)
    C["road_dir_from"] = np.where(np.isnan(rdir[:, 0]), "square to stream", "PennDOT pipes on the route")
rdir = np.where(np.isnan(rdir), np.column_stack([-sdir[:, 1], sdir[:, 0]]), rdir)
# Angle between road and stream: a pipe whose road runs along the stream is probably a
# roadside drain credited with the stream's catchment (Stage 2 known limit).
C["road_stream_angle"] = np.degrees(np.arccos(np.abs((rdir * sdir).sum(axis=1)))).round(0)

prof = road_profiles(x, y, rdir)
crest = prof[:, CENTRE - 3:CENTRE + 4].min(axis=1)              # lowest road point within 15 m of the pipe
# Stream bed just upstream and downstream of the road, from the terrain (for a check, below)
bed = ground_ft(x[:, None] + np.array([-30, -25, 25, 30])[None, :] * sdir[:, 0:1],
                y[:, None] + np.array([-30, -25, 25, 30])[None, :] * sdir[:, 1:2]).min(axis=1)

d = C.height_in.to_numpy() / 12
b = np.where(C.width_in.notna(), C.width_in.fillna(0) / 12, d)
is_box = np.abs(b - d) > 0.01
b = np.where(is_box, b, d)
length = np.where(C.length_ft.fillna(0) >= 20, C.length_ft.fillna(0), PIPE_DEFAULT_LENGTH_FT)
slope = np.clip(C.slope_pct.fillna(1).to_numpy() / 100, 0.001, 0.10)
inv = C.invert_depth_ft.to_numpy(dtype=float)
# PennDOT: depth of the pipe floor below the road. Missing or impossible values: pipe + 2 ft of cover.
good = (inv >= d) & (inv <= 60)
C["fill_height_from"] = np.where(good, STRUCTURE_SOURCE, "assumed (pipe + 2 ft)")
fill = np.where(good, inv, d + 2)
C["fill_height_ft"] = fill.round(1)
C["terrain_fill_height_ft"] = (crest - bed).round(1)
zrel = prof - (crest - fill)[:, None]                            # road height above the pipe floor (ft)
sag = CENTRE - 3 + np.argmin(prof[:, CENTRE - 3:CENTRE + 4], axis=1)   # the road's low point at the crossing
barrier = outward_barrier(zrel, sag)
# Most roads dip to cross a stream and climb out on both sides, so the overtopped stretch is
# the dip. Where the road keeps falling on one side, water that tops it runs off down the road
# (a common way roads wash out). On such a side the model lets water over the road only
# within half the stream's flood width (Stage 5) of the low point, as if the road were level there.
rise_left = np.array([zrel[k, :sag[k]].max(initial=-np.inf) for k in range(n)]) > fill + 1
rise_right = np.array([zrel[k, sag[k] + 1:].max(initial=-np.inf) for k in range(n)]) > fill + 1
C["road_slopes_away"] = ~(rise_left & rise_right)
from_sag = OFFSETS[None, :] - OFFSETS[sag][:, None]              # metres along the road from the low point

# Tailwater: the stream's depth below the road (Stage 5 depth at the reach, scaled to the pipe's own flow)
reach = E.set_index("rank").loc[rank]
matched = rdist <= 50
C["reach_rank"] = np.where(matched, rank, -1)

print("Culverts: solving the water level at every crossing...")
args = (d, b, is_box, length, slope)
res = {}
for y_, tag in SCENARIOS:
    q = C[f"routed_peak_cfs_{y_}"].to_numpy(dtype=float)
    if tag:
        ratio = (EN.set_index("rank").loc[rank, f"peak_cfs_{y_}{tag}"].to_numpy()
                 / np.maximum(reach[f"peak_cfs_{y_}"].to_numpy(), 1e-6))
        ratio = np.where(matched & np.isfinite(ratio) & (ratio > 0), ratio, np.nan)
        q = q * np.where(np.isnan(ratio), np.nanmedian(ratio), ratio)
    q_r = np.maximum(reach[f"peak_cfs_{y_}"].to_numpy(dtype=float), 1.0)
    depth_r = reach[f"depth_ft_{y_}"].to_numpy(dtype=float)

    def tailwater(qq, q_r=q_r, depth_r=depth_r):
        return np.where(matched, depth_r * (np.maximum(qq, 0) / q_r) ** 0.4, 0.0)

    def pipe_q(hw):
        return culvert_flow(hw, *args, tailwater, PIPE_ROUGHNESS, PIPE_ENTRANCE_LOSS)

    half_w = np.where(matched, reach[f"flood_width_ft_{y_}"].to_numpy(float) / FT_PER_M / 2, 15)[:, None]
    allowed = (((from_sag < 0) & rise_left[:, None]) | ((from_sag > 0) & rise_right[:, None])
               | (np.abs(from_sag) <= np.maximum(half_w, 10)))
    road = np.where(allowed, barrier, np.inf)                    # a road point counts at its barrier height
    level, q_pipe, q_road, wet, beyond = solve_crossing(q, pipe_q, road, road, DX_FT, ROAD_WEIR_COEF,
                                                         top=fill + 30)
    _, control = culvert_headwater(np.maximum(q_pipe, 1e-3), *args, tailwater(q_pipe), PIPE_ROUGHNESS,
                                   PIPE_ENTRANCE_LOSS)
    over = level - fill
    cls = np.select([level <= d, over <= 0, over <= OVERTOP_DEPTHS_FT[0], over <= OVERTOP_DEPTHS_FT[1]],
                    [0, 1, 2, 3], 4)
    s = f"{y_}{tag}"
    C[f"peak_cfs_{s}"] = q.round(0)
    C[f"headwater_ft_{s}"] = level.round(1)
    C[f"control_{s}"] = control
    C[f"pipe_cfs_{s}"] = q_pipe.round(0)
    C[f"over_road_cfs_{s}"] = q_road.round(0)
    C[f"over_road_depth_ft_{s}"] = np.maximum(over, 0).round(2)
    C[f"road_under_water_ft_{s}"] = wet.round(0)
    C[f"water_past_profile_{s}"] = beyond | (wet >= DX_FT * (len(OFFSETS) - 2))
    C[f"crossing_class_{s}"] = np.array(CROSSING_CLASSES)[cls]
    res[s] = cls

# What the pipe carries with the water just reaching the road, and how often that is exceeded
tw100 = np.where(matched, reach["depth_ft_100"].to_numpy(dtype=float), 0.0)
q_r100 = np.maximum(reach["peak_cfs_100"].to_numpy(dtype=float), 1.0)
cap = culvert_flow(fill, *args, lambda qq: np.where(matched, tw100 * (np.maximum(qq, 0) / q_r100) ** 0.4, 0),
                   PIPE_ROUGHNESS, PIPE_ENTRANCE_LOSS)
C["capacity_cfs"] = cap.round(1)
C["pipe_material_assumed"] = PIPE_MATERIAL_ASSUMED
C["capacity_share_of_100yr"] = (cap / C.routed_peak_cfs_100).round(3)
rp = return_period_of(cap, C.routed_peak_cfs_10.to_numpy(float), C.routed_peak_cfs_100.to_numpy(float),
                      C.routed_peak_cfs_500.to_numpy(float))
C["capacity_return_period_yr"] = np.where(cap >= C.routed_peak_cfs_500, np.inf, rp).round(0)
# Small pipe on a big catchment: is it really the stream crossing? (Stage 2 known limit)
C["check_match"] = (C.height_in < 24) & (C.area_acres > 50) | (C.road_stream_angle < 30)
C["size_assumed"] = SIZE_ASSUMED

keep = ["pipe_id", "route", "lon", "lat", "area_acres", "height_in", "width_in", "length_ft", "slope_pct",
        *(["road_class", "design_years", "design_cfs", "size_assumed"] if SIZE_ASSUMED else []),
        "pipe_material_assumed", "fill_height_ft", "fill_height_from", "terrain_fill_height_ft", "road_dir_from", "road_stream_angle",
        "road_slopes_away",
        "check_match", "reach_rank", "capacity_cfs", "capacity_share_of_100yr", "capacity_return_period_yr",
        "drains_to_main_lake", "below_main_lake"]
cols = keep + [c for c in C.columns if any(c.endswith(f"_{y}{t}") for y, t in SCENARIOS)
               and c.split("_")[0] in ("peak", "headwater", "control", "pipe", "over", "road", "water", "crossing")]
C = C[cols].sort_values("capacity_share_of_100yr")
C.to_csv(OUT / "culvert_capacity.csv", index=False)

# ================================================================== BRIDGES
# The 10 m terrain cannot see how high a small bridge deck sits above its stream (the
# terrain has the deck removed and smooths the approach fills into the valley), so bridges
# are judged on what the model can say: how wide the flood is against the bridge opening,
# and how much power the flood carries there; alongside PennDOT's own inspection ratings.
print(f"Bridges: flood width and power against the opening, and {STRUCTURE_SOURCE}'s ratings...")
B = load_bridges(OUT, STATE_DATA)
B = B[(B.service_under == "5") | (B.wateradeq.fillna("N") != "N")].drop_duplicates("brkey").reset_index(drop=True)
bx, by = to_utm(B.lon, B.lat)
brank, bdist, _ = nearest_reach(bx, by)
breach = E.set_index("rank").loc[brank]
ok = (bdist <= 75) & ~breach.in_lake.to_numpy() & ~breach.below_main_lake.to_numpy()
opening = B.length_ft.fillna(B.maxspan_ft).to_numpy(float)
out = pd.DataFrame({
    "brkey": B.brkey, "road": B.road, "crosses": B.crosses, "owner": B.owner,
    "lon": B.lon.round(5), "lat": B.lat.round(5), "year_built": B.year_built, "length_ft": opening.round(0),
    "is_culvert": B.culvrating.fillna("N") != "N",
    "waterway_adequacy": B.wateradeq.fillna("N"),
    "waterway_adequacy_means": B.wateradeq.map(WATERWAY_ADEQUACY).fillna("not rated"),
    "scour_critical": B.scourcrit.fillna("N"),
    "scour_critical_means": B.scourcrit.map(SCOUR_CRITICAL).fillna("not rated"),
    "channel_rating": B.chanrating.fillna("N"),
    "channel_rating_means": B.chanrating.map(CHANNEL_RATING).fillna("not rated"),
    "reach_rank": np.where(ok, brank, -1), "area_sq_mi": np.where(ok, breach.area_sq_mi, np.nan),
    "slope_pct": np.where(ok, breach.slope_pct, np.nan)})
for y_ in YEARS:
    width = breach[f"flood_width_ft_{y_}"].to_numpy(float)
    out[f"peak_cfs_{y_}"] = np.where(ok, breach[f"peak_cfs_{y_}"], np.nan)
    out[f"flood_depth_ft_{y_}"] = np.where(ok, breach[f"depth_ft_{y_}"], np.nan)
    out[f"flood_width_ft_{y_}"] = np.where(ok, width, np.nan)
    # How many times wider the flood is than the bridge. Above 1 the water must squeeze
    # through (backing up, speeding up and scouring under the bridge) or go round over the road.
    out[f"squeeze_{y_}"] = np.where(ok, width / np.maximum(opening, 1), np.nan).round(1)
    out[f"stream_power_wm2_{y_}"] = np.where(ok, breach[f"stream_power_wm2_{y_}"], np.nan)
p = out.stream_power_wm2_100
penndot = (out.scour_critical.isin(["0", "1", "2", "3"]) | out.waterway_adequacy.isin(["0", "2", "3", "4", "5"])
           | out.channel_rating.isin(["0", "1", "2", "3", "4"]))          # the inspectors' own ratings
model = (out.reach_rank >= 0) & (p >= STREAM_POWER_CLASSES[2][0]) & (out.squeeze_100 >= BRIDGE_SQUEEZE)
out[FLAGS_COL] = penndot
out["model_flags"] = model
out["concern"] = np.select([penndot & model, penndot | model], ["High: both", "Medium: one"], "Low")
out = out.sort_values(["concern", "stream_power_wm2_100"], ascending=[True, False])
out.to_csv(OUT / "bridge_check.csv", index=False)

# ================================================================== summary and checks
ch = C.drop_duplicates("pipe_id")
summary = {"notes": NOTES, "assumptions": {
               "pipe_material": PIPE_MATERIAL_ASSUMED,
               "crossing_classes": "Depth bands for comparing crossings; screening choices made for this "
                                   "project, not engineering standards, and not a prediction of damage."},
           "culverts": int(len(ch)), "culverts_size_unknown": n_unknown_size, "bridges_over_water": int(len(out)),
           "bridges_assessed": int((out.reach_rank >= 0).sum()),
           "culvert_classes": {}, "culvert_classes_well_matched": {}}
well = ~ch.check_match
for y_, tag in SCENARIOS:
    s = f"{y_}{tag}"
    summary["culvert_classes"][s] = ch[f"crossing_class_{s}"].value_counts().reindex(CROSSING_CLASSES, fill_value=0).to_dict()
    summary["culvert_classes_well_matched"][s] = (ch[well][f"crossing_class_{s}"].value_counts()
                                                  .reindex(CROSSING_CLASSES, fill_value=0).to_dict())
summary["bridge_classes"] = out.concern.value_counts().to_dict()
a = out[out.reach_rank >= 0]
summary["bridges_wider_flood_100yr"] = int((a.squeeze_100 > 1).sum())
summary["bridges_squeeze_2x_100yr"] = int((a.squeeze_100 >= BRIDGE_SQUEEZE).sum())
summary["bridges_power_over_480_100yr"] = int((a.stream_power_wm2_100 >= 480).sum())
summary[f"bridges_{FLAGS_COL}"] = int(out[FLAGS_COL].sum())
summary["bridges_model_flags"] = int(out.model_flags.sum())
summary["culvert_checks"] = {
    "pipes_flagged_check_match": int(ch.check_match.sum()),
    "road_direction_from_route": int((ch.road_dir_from != "square to stream").sum()),
    f"fill_height_from_{STRUCTURE_SOURCE.lower() if STATE_DATA else 'records'}": int((ch.fill_height_from == STRUCTURE_SOURCE).sum()),
    "road_slopes_away": int(ch.road_slopes_away.sum()),
    "capacity_under_10yr_peak": int((ch.capacity_cfs < ch.peak_cfs_10).sum()),
    "capacity_under_half_10yr_peak": int((ch.capacity_cfs < 0.5 * ch.peak_cfs_10).sum()),
    "capacity_under_half_10yr_peak_well_matched": int((ch.capacity_cfs < 0.5 * ch.peak_cfs_10)[well].sum()),
    "capacity_under_half_100yr_peak": int((ch.capacity_cfs < 0.5 * ch.peak_cfs_100).sum()),
    f"median_fill_height_{STRUCTURE_SOURCE.lower() if STATE_DATA else 'records'}_ft": float(ch.fill_height_ft[ch.fill_height_from == STRUCTURE_SOURCE].median()),
    "median_fill_height_terrain_ft": float(ch.terrain_fill_height_ft.median()),
    "median_capacity_share_of_100yr": float(ch.capacity_share_of_100yr.median()),
    "median_capacity_share_of_100yr_well_matched": float(ch.capacity_share_of_100yr[well].median()),
}
# Check against the inspectors' waterway adequacy rating (NBI item 71): do the bridges they expect
# to flood more often also squeeze the model's flood harder?
g = a[a.waterway_adequacy != "N"].assign(r=lambda t: t.waterway_adequacy.map(
    lambda v: "9-8 remote" if v in "98" else ("7 slight" if v == "7" else "6 or below")))
summary[f"squeeze_by_{'penndot' if STATE_DATA else 'nbi'}_adequacy"] = {k: dict(bridges=int(len(v)), median_squeeze_100=float(v.squeeze_100.median()),
                                                  median_power_100=float(v.stream_power_wm2_100.median()))
                                          for k, v in g.groupby("r")}
json.dump(summary, open(OUT / "structures_summary.json", "w"), indent=2, default=str)
print(json.dumps(summary, indent=2, default=str))
print("\nNOTE: " + "\nNOTE: ".join(NOTES))
print("Done.")
