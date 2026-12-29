"""Step 5 (Stage 2): work out where water flows and how much land drains to each spot.

The idea, in plain words:
  1. Every terrain cell sends its water to its lowest neighbour ("flow direction").
  2. Count how many cells drain through each cell ("flow accumulation").
     Cells that collect a lot of land are stream channels.
  3. For each stream reach and each culvert we then know:
       - the CATCHMENT AREA draining to it (how much rain it must carry)
       - the SLOPE of the channel there (how fast and forceful the water is)
  4. A first erosion-energy ranking:  index = slope x sqrt(catchment area).
     Steep channels fed by big catchments score highest. (Stage 3 replaces
     this stand-in with real flow physics.)

Run:  python scripts/05_catchments.py      (takes a minute or two)
"""
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

from rasterio.features import rasterize
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform, transform_geom
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library, sea
from floodrisk.config import BBOX, CELL_M, CROSSING_SNAP_M, NOT_DRIVABLE, PROCESSED, RAW, STATE_DATA, UTM, record_setting
from floodrisk.hydro import accumulate, cells_upstream, route, trace_branches

RAW, OUT = RAW, PROCESSED
STREAM_MIN_KM2 = 0.10        # a channel "starts" once 0.10 km2 (25 acres) drains to it
REACH_CELLS = 30             # cut streams into reaches of about 300 m
SLOPE_CELLS = 10             # measure local slope over about 100 m of channel
MINOR_MAX_KM2 = 26           # 10 square miles: the upper limit for a "minor" stream
PIPE_MAX_KM2 = 10           # pipes are not matched to channels draining more than this
CELL_KM2 = (CELL_M / 1000) ** 2

# ------------------------------------------------------------------ 1. terrain in metres
print("1/6  Converting terrain to a metre grid...")
with rasterio.open(RAW / "dem.tif") as src:
    tf, w, h = calculate_default_transform(src.crs, UTM, src.width, src.height,
                                           *src.bounds, resolution=CELL_M)
    dem = np.full((h, w), np.nan, dtype="float32")
    reproject(rasterio.band(src, 1), dem, dst_transform=tf, dst_crs=UTM,
              dst_nodata=np.nan, resampling=Resampling.bilinear)
# Converting leaves thin empty wedges at the edges; trim them off (at least 60 cells; more far from
# the centre of the UTM zone, where the grid is turned further)
TRIM = 60
while np.isnan(dem[TRIM:-TRIM, TRIM:-TRIM]).any():
    TRIM += 10
dem = dem[TRIM:-TRIM, TRIM:-TRIM]
tf = tf * rasterio.Affine.translation(TRIM, TRIM)
assert not np.isnan(dem).any(), "terrain grid has holes"
profile = dict(driver="GTiff", height=dem.shape[0], width=dem.shape[1], count=1, crs=UTM,
               transform=tf, compress="deflate", tiled=True)
with rasterio.open(RAW / "dem_utm.tif", "w", dtype="float32", nodata=-9999, **profile) as dst:
    dst.write(dem, 1)
print(f"     grid {dem.shape[1]} x {dem.shape[0]} cells of {CELL_M} m")

# The sea, on a coast: where every stream ends
at_sea = sea.make(RAW, dem, tf, UTM)
if at_sea.any():
    print(f"     sea: {at_sea.mean():.0%} of the grid. Streams end there, and it sheds no runoff")
    record_setting("sea_share_of_grid", round(float(at_sea.mean()), 3))

# ------------------------------------------------------------------ 2. flow direction
print("2/6  Filling false dips, then finding flow directions...")
# Real terrain data has small false dips (and flat lakes) that would trap
# water. Fill them so every cell has a downhill path to the map edge.
z, down, step_len, order = route(dem, CELL_M, at_sea)      # order: highest cells first
nrow, ncol = z.shape
# down, the "downstream pointer": for every cell, the index of the cell it drains into.

print("3/6  Counting how much land drains through each cell...")
acc = cells_upstream(down, order, at_sea).reshape(z.shape)   # cells upstream
area_km2 = acc * CELL_KM2
# Does a catchment reach the edge of our terrain? Then part of it may be
# missing and its area is only a minimum. Track that honestly.
edge = np.zeros(z.shape)
edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = 1
touches_edge = accumulate(down, order, edge.ravel()).reshape(z.shape) > 0
zf = z.ravel()


def local_slope(cell_idx, n=SLOPE_CELLS):
    """Channel slope (metres of drop per metre of travel) following the water
    n cells downstream from each starting cell."""
    cur = np.asarray(cell_idx).copy()
    dist = np.zeros(cur.size)
    for _ in range(n):
        dist += step_len[cur]
        cur = down[cur]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(dist > 0, (zf[cell_idx] - zf[cur]) / dist, 0.0)


def to_cell(xs, ys):
    c, r = ~tf * (np.asarray(xs), np.asarray(ys))
    return np.floor(r).astype(int), np.floor(c).astype(int)


def lonlat_to_utm(lon, lat):
    x, y = transform("EPSG:4326", UTM, list(lon), list(lat))
    return np.array(x), np.array(y)


def snap(r, c, radius, max_km2=None):
    """Move a point to the cell with the most upstream land within `radius` cells.
    Mapped points rarely sit exactly on the terrain's channel line.
    `max_km2` ignores channels bigger than that (see the culvert step)."""
    r0, r1 = max(r - radius, 0), min(r + radius + 1, nrow)
    c0, c1 = max(c - radius, 0), min(c + radius + 1, ncol)
    window = acc[r0:r1, c0:c1]
    if max_km2 is not None:
        window = np.where(window * CELL_KM2 <= max_km2, window, -1)
    k = np.argmax(window)
    return r0 + k // (c1 - c0), c0 + k % (c1 - c0)


# ------------------------------------------------------------------ 4. stream reaches
print("4/6  Tracing stream channels and cutting them into reaches...")
is_stream = area_km2 >= STREAM_MIN_KM2
branches = trace_branches(down, is_stream.ravel(), ncol)

# Open water (lakes, ponds): water there is flat and slow, so leave it out of the ranking
lakes = [f for f in json.load(open(OUT / "waterbodies.geojson"))["features"]
         if f["properties"].get("FTYPE") in (390, 436)]
lake_mask = rasterize([(transform_geom("EPSG:4326", UTM, f["geometry"]), 1) for f in lakes],
                      out_shape=z.shape, transform=tf, dtype="uint8").astype(bool)

# Stream names come from the USGS stream map: nearest named stream within 75 m
named = [(f["properties"]["gnis_name"], xy) for f in json.load(open(OUT / "streams.geojson"))["features"]
         if f["properties"].get("gnis_name") and f.get("geometry")
         for line in ([f["geometry"]["coordinates"]] if f["geometry"]["type"] == "LineString"
                      else f["geometry"]["coordinates"]) for xy in line]
nx, ny = lonlat_to_utm([p[1][0] for p in named], [p[1][1] for p in named])
name_tree, name_list = cKDTree(np.c_[nx, ny]), [p[0] for p in named]

reaches = []
for cells in branches:
    r, c = cells // ncol, cells % ncol
    xs, ys = tf * (c + 0.5, r + 0.5)                      # cell centres in metres
    xy = np.c_[xs, ys]
    n_pieces = max(1, round(len(r) / REACH_CELLS))
    for part in np.array_split(np.arange(len(r)), n_pieces):
        if len(part) < 4:
            continue
        pr, pc, pxy = r[part], c[part], xy[part]
        length = float(np.hypot(np.diff(pxy[:, 0]), np.diff(pxy[:, 1])).sum())
        drop = float(z[pr[0], pc[0]] - z[pr[-1], pc[-1]])
        mid = len(part) // 2
        d, k = name_tree.query(pxy[mid])
        reaches.append(dict(
            xy=pxy, length_m=round(length), drop_m=round(drop, 2),
            slope=max(drop, 0) / length if length else 0,
            area_km2=float(area_km2[pr[-1], pc[-1]]),
            cell=int(pr[-1] * ncol + pc[-1]),              # grid cell at the downstream end
            in_lake=bool(lake_mask[pr, pc].mean() > 0.5),
            area_is_minimum=bool(touches_edge[pr[-1], pc[-1]]),
            name=name_list[k] if d <= 75 else "",
            mid_x=pxy[mid, 0], mid_y=pxy[mid, 1]))
R = pd.DataFrame(reaches)
lon, lat = transform(UTM, "EPSG:4326", list(R.mid_x), list(R.mid_y))
R["lon"], R["lat"] = np.round(lon, 5), np.round(lat, 5)
# Keep reaches inside the study area and outside open water
R = R[(R.lon > BBOX[0]) & (R.lon < BBOX[2]) & (R.lat > BBOX[1]) & (R.lat < BBOX[3]) & ~R.in_lake]
# The first-pass erosion-energy index (see the top of this file)
R["energy_index"] = R.slope * np.sqrt(R.area_km2)
R = R.sort_values("energy_index", ascending=False).reset_index(drop=True)
R.insert(0, "rank", R.index + 1)
# "Minor" streams and brooks: catchments under 10 square miles (26 km2).
# These get their own ranking so big rivers don't crowd them out.
R["minor"] = R.area_km2 < MINOR_MAX_KM2
R["rank_minor"] = R.minor.cumsum().where(R.minor)
R["slope_pct"] = (R.slope * 100).round(2)
R["area_km2"] = R.area_km2.round(3)
R["area_acres"] = (R.area_km2 * 247.105).round(0)
R["energy_index"] = R.energy_index.round(4)

feats = []
for row in R.itertuples():
    lo, la = transform(UTM, "EPSG:4326", list(row.xy[:, 0]), list(row.xy[:, 1]))
    feats.append({"type": "Feature",
                  "geometry": {"type": "LineString",
                               "coordinates": [[round(a, 6), round(b_, 6)] for a, b_ in zip(lo, la)]},
                  "properties": {k: getattr(row, k) for k in
                                 ("rank", "rank_minor", "minor", "name", "length_m", "drop_m", "slope_pct", "area_km2",
                                  "area_acres", "energy_index", "area_is_minimum")}})
json.dump({"type": "FeatureCollection", "features": feats}, open(OUT / "stream_reaches.geojson", "w"))
R.drop(columns=["xy", "mid_x", "mid_y", "in_lake", "slope"]).to_csv(OUT / "reach_ranking.csv", index=False)
print(f"     {len(R):,} reaches, {R.length_m.sum()/1000:.0f} km of channel in the study area")

# ------------------------------------------------------------------ 5. culverts
if STATE_DATA is None:
    # No pipe records: the culverts are the places a mapped road crosses a stream, less the bridges
    print("5/6  Finding road / stream crossings (no pipe records: national data only)...")
    import pyarrow.parquet as pq
    import shapely
    from shapely.strtree import STRtree
    roads = pq.read_table(RAW / "overture_roads.parquet").to_pandas()
    roads = roads[~roads["class"].isin(NOT_DRIVABLE)].reset_index(drop=True)
    rg = shapely.from_wkb(roads.geometry)
    xy_ = shapely.get_coordinates(rg)
    ux, uy = lonlat_to_utm(xy_[:, 0], xy_[:, 1])
    rg = shapely.set_coordinates(np.array(rg, dtype=object), np.column_stack([ux, uy]))
    reach_lines = np.array([shapely.LineString(np.asarray(r_xy)) for r_xy in R.xy], dtype=object)
    ri, si = STRtree(reach_lines).query(rg, predicate="intersects")
    bridges = pd.read_csv(OUT / "bridges_nbi.csv")
    bx, by = lonlat_to_utm(bridges.lon, bridges.lat) if len(bridges) else (np.array([]), np.array([]))
    btree = cKDTree(np.c_[bx, by]) if len(bridges) else None

    def angle(line, p):
        s = shapely.line_locate_point(line, p)
        a = shapely.line_interpolate_point(line, max(s - 20, 0))
        b = shapely.line_interpolate_point(line, min(s + 20, shapely.length(line)))
        return np.degrees(np.arctan2(b.y - a.y, b.x - a.x)) % 180

    found = []
    for k, j in zip(ri, si):
        road, reach = rg[k], reach_lines[j]
        pts = shapely.get_coordinates(shapely.intersection(road, reach))
        if not len(pts):
            continue
        p = shapely.Point(pts[0])
        along = float(shapely.line_locate_point(road, p, normalized=True))
        flags = roads.road_flags[k] if roads.road_flags[k] is not None else []
        on_bridge = any("is_bridge" in list(f["values"]) and
                        (f["between"] is None or f["between"][0] - 0.02 <= along <= f["between"][1] + 0.02)
                        for f in flags)
        a_road, a_reach = angle(road, p), angle(reach, p)
        d_ang = abs(a_road - a_reach)
        if on_bridge or min(d_ang, 180 - d_ang) < 30:          # a bridge, or a road running beside the stream
            continue
        if btree is not None and btree.query([p.x, p.y])[0] <= CROSSING_SNAP_M:
            continue                                         # an NBI bridge or large culvert: Stage 6 rates it
        n_ = roads.names[k]
        found.append(dict(x=p.x, y=p.y, area=float(R.area_km2.iloc[j]), road_class=roads["class"][k],
                          road=(n_.get("primary") if isinstance(n_, dict) else None) or "",
                          bearing=round(float(a_road), 1)))
    X = pd.DataFrame(found)
    X = X[X.area <= PIPE_MAX_KM2].sort_values("area", ascending=False)       # bigger streams: bridges
    X["key"] = list(zip((X.x // 30).astype(int), (X.y // 30).astype(int)))
    X = X.drop_duplicates("key").reset_index(drop=True)
    xl, yl = transform(UTM, "EPSG:4326", list(X.x), list(X.y))
    feats_c = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(a, 6), round(b, 6)]},
                "properties": {"PIPE_ID": f"X{i + 1:05d}", "ROAD": r.road, "ROAD_CLASS": r.road_class,
                               "ROAD_BEARING": r.bearing}}
               for i, (a, b, r) in enumerate(zip(xl, yl, X.itertuples()))]
    json.dump({"type": "FeatureCollection", "features": feats_c}, open(OUT / "culverts.geojson", "w"))
    print(f"     {len(feats_c):,} crossings without a bridge record: treated as culverts of assumed size")

print("5/6  Measuring the catchment of every culvert...")
cul = json.load(open(OUT / "culverts.geojson"))["features"]
cul = [f for f in cul if f.get("geometry")]
cx, cy = lonlat_to_utm([f["geometry"]["coordinates"][0] for f in cul],
                       [f["geometry"]["coordinates"][1] for f in cul])
cr, cc = to_cell(cx, cy)
rows_out = []
for f, r, c in zip(cul, cr, cc):
    p = f["properties"]
    # Look within 20 m, but never attach a pipe to a river. Roads often run
    # beside a river, and rivers are crossed by bridges (a separate dataset),
    # so a pipe "on" a channel draining more than 10 km2 is a mismatch.
    sr, sc = snap(r, c, radius=2, max_km2=PIPE_MAX_KM2)
    idx = sr * ncol + sc
    dia = p.get("HEIGHT_INCHES")
    dia = dia if dia and 4 <= dia <= 240 else None        # 999 etc. means "unknown"
    wid = p.get("WIDTH_INCHES") or dia
    # Opening size in square feet: round pipe if only a diameter, else height x width
    opening = None
    if dia:
        opening = (np.pi * (dia / 24) ** 2) if wid == dia else dia * wid / 144
    a = float(area_km2[sr, sc])
    rows_out.append(dict(
        cell=int(idx), pipe_id=p.get("PIPE_ID"), route=p.get("ST_RT_NO", p.get("ROAD")), lon=round(f["geometry"]["coordinates"][0], 6),
        lat=round(f["geometry"]["coordinates"][1], 6), height_in=dia, width_in=wid,
        length_ft=p.get("LENGTH_FEET"), opening_sqft=round(opening, 2) if opening else None,
        area_km2=round(a, 4), area_acres=round(a * 247.105, 1),
        slope_pct=round(float(local_slope(np.array([idx]))[0]) * 100, 2),
        area_is_minimum=bool(touches_edge[sr, sc]),
        **(dict(penndot_erosion=p.get("EROSION_SEVERITY"), penndot_flow_cond=p.get("DRAIN_FLOW_COND"))
           if STATE_DATA == "penndot" else {})))
C = pd.DataFrame(rows_out)
# "Acres per square foot of opening": how much land each bit of pipe must serve.
# A first screening number for undersized pipes; Stage 5 does the real capacity maths.
C["acres_per_sqft"] = (C.area_acres / C.opening_sqft).round(1)
C = C.sort_values("acres_per_sqft", ascending=False)
C.to_csv(OUT / "culvert_catchments.csv", index=False)
print(f"     {len(C):,} culverts; {int((C.area_acres >= 25).sum())} sit on a real channel (25+ acres)")

# ------------------------------------------------------------------ 6. check against USGS
print("6/6  Checking our catchment sizes against USGS's published ones...")
g = pd.read_csv(OUT / "stream_gauges.csv", dtype={"site_no": str})
g = g[~g.name.str.contains(" Div ")]        # a power-plant pipe, not a natural stream
txt = library.gauge_rows("details", g.site_no) if len(g) else ""
if not txt:                                   # no gauges in the area: an empty table
    txt = "site_no\tdrain_area_va\n5s\t8s"
lines = [l for l in txt.splitlines() if not l.startswith("#")]
usgs = pd.read_csv(io.StringIO("\n".join(lines[:1] + lines[2:])), sep="\t", dtype=str)
g = g.merge(usgs[["site_no", "drain_area_va"]], on="site_no")
gx, gy = lonlat_to_utm(g.lon, g.lat)
gr, gc = to_cell(gx, gy)
# The list comes from a longitude-latitude box; the grid is slightly tilted against it, so a gauge in a corner can be off it
on_grid = (gr >= 0) & (gr < nrow) & (gc >= 0) & (gc < ncol)
g, gr, gc = g[on_grid].reset_index(drop=True), gr[on_grid], gc[on_grid]
ours, minimum = [], []
for r, c in zip(gr, gc):
    sr, sc = snap(r, c, radius=15)                        # gauge positions are rough: look within 150 m
    ours.append(area_km2[sr, sc] / 2.58999)               # km2 -> square miles
    minimum.append(bool(touches_edge[sr, sc]))
g["usgs_sq_mi"] = pd.to_numeric(g.drain_area_va, errors="coerce")
g["model_sq_mi"] = np.round(ours, 2)
g["difference_pct"] = ((g.model_sq_mi / g.usgs_sq_mi - 1) * 100).round(1)
g["area_is_minimum"] = minimum
g.drop(columns=["drain_area_va"]).to_csv(OUT / "gauge_check.csv", index=False)
print(g[["name", "usgs_sq_mi", "model_sq_mi", "difference_pct", "area_is_minimum"]].to_string(index=False))

# Save the grids for later stages (kept off GitHub: they are large)
for name, arr, dt in (("flow_accumulation", acc.astype("float32"), "float32"),
                      ("dem_filled", z.astype("float32"), "float32")):
    with rasterio.open(RAW / f"{name}.tif", "w", dtype=dt, **profile) as dst:
        dst.write(arr, 1)
print("Done.")
