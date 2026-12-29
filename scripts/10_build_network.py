"""Step 10 (Stage 4): cut the land into small units and link them into a network.

A "unit" is the patch of ground that drains to one ~300 m stream reach.
Stage 4 runs storms through this network (scripts 11 and 12). For every unit
this step records its size, how readily it sheds rain, how fast it responds,
which unit it drains to, and how long and steep the channel between them is.
Lakes and ponds of 10 acres or more are found and placed on the network too.

Run:  python scripts/10_build_network.py     (about a minute)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import transform, transform_geom
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import runoff, sea
from floodrisk.config import (BANKFULL_DEPTH, BANKFULL_WIDTH, CELL_M, CHANNEL_ROUGHNESS, FT_PER_M, LAKE_MIN_HA,
                              MAIN_LAKE, MAIN_LAKE_HOLDS, PROCESSED, RAW, RESPONSE_TIME_FACTOR, RUNOFF_STORAGE_FACTOR, UTM,
                              VALLEY_ROUGHNESS)
from floodrisk.curve_numbers import CURVE_NUMBERS
from floodrisk.hydro import cells_upstream, route, trace_branches
from floodrisk.network import height_above_stream, label_units, local_longest_path, trace_links

RAW, OUT = RAW, PROCESSED
STREAM_MIN_KM2, REACH_CELLS = 0.10, 30        # the same channel definition as Stage 2
CELL_KM2 = (CELL_M / 1000) ** 2
RAIN_TABLE_STEP, RAIN_TABLE_MAX = 0.05, 16.0  # inches

# ------------------------------------------------------------------ terrain
print("1/5  Loading terrain and routing water...")
with rasterio.open(RAW / "dem_utm.tif") as src:
    dem, tf = src.read(1), src.transform
soil = rasterio.open(RAW / "soil_group.tif").read(1)
cover = rasterio.open(RAW / "land_cover.tif").read(1)
at_sea = sea.load(RAW)
z, down, step, order = route(dem, CELL_M, at_sea)
nrow, ncol = dem.shape
zf = z.ravel()
acc = cells_upstream(down, order, at_sea)

# ------------------------------------------------------------------ lakes
print("2/5  Finding lakes and ponds...")
# Open water in the satellite land-cover map, grouped into separate water bodies.
# A lake is level; a wide river climbs upstream. Keep only the level part of each
# water body (within half a metre of its typical surface height), 10 acres or more.
groups, n_groups = ndimage.label((cover == 80) if at_sea is None else (cover == 80) & ~at_sea, structure=np.ones((3, 3)))
min_cells = LAKE_MIN_HA * 1e4 / CELL_M ** 2
lake_id = np.zeros(z.size, dtype=np.int64)
lakes = []
slices = ndimage.find_objects(groups)
for gid in np.flatnonzero(ndimage.sum(np.ones_like(groups), groups, np.arange(1, n_groups + 1)) >= min_cells) + 1:
    box = slices[gid - 1]
    water = groups[box] == gid
    level = np.median(dem[box][water])
    parts, n_parts = ndimage.label(water & (np.abs(dem[box] - level) <= 0.5), structure=np.ones((3, 3)))
    if n_parts == 0:
        continue
    sizes = ndimage.sum(np.ones_like(parts), parts, np.arange(1, n_parts + 1))
    if sizes.max() < min_cells:
        continue                                           # a river, not a lake
    rows, cols = np.nonzero(parts == np.argmax(sizes) + 1)
    cells = (rows + box[0].start) * ncol + cols + box[1].start
    lake_id[cells] = len(lakes) + 1
    lakes.append(dict(lake=len(lakes) + 1, outlet=int(cells[np.argmax(acc[cells])]),
                      surface_m2=float(cells.size * CELL_M ** 2)))
L = pd.DataFrame(lakes, columns=["lake", "outlet", "surface_m2"])
# Names from the USGS map, and which one is the main lake
named = [f for f in json.load(open(OUT / "waterbodies.geojson"))["features"] if f["properties"].get("GNIS_NAME")]
L["name"] = ""
for f in named:
    mask = rasterize([(transform_geom("EPSG:4326", UTM, f["geometry"]), 1)], out_shape=dem.shape,
                     transform=tf, dtype="uint8").ravel().astype(bool)
    hit = np.bincount(lake_id[mask], minlength=len(L) + 1)[1:]
    if hit.max(initial=0) > 0.3 * mask.sum():
        L.loc[int(np.argmax(hit)), "name"] = f["properties"]["GNIS_NAME"]
if not (L.name == MAIN_LAKE).any():
    # A small pond can be mostly tree cover or marsh in the satellite map (Potsdam's Close Pond).
    # The main lake must exist, so take its outline from the USGS map instead.
    shapes = [(transform_geom("EPSG:4326", UTM, f["geometry"]), 1) for f in named
              if f["properties"]["GNIS_NAME"] == MAIN_LAKE]
    if shapes:
        cells = np.flatnonzero(rasterize(shapes, out_shape=dem.shape, transform=tf, dtype="uint8").ravel())
        cells = cells[lake_id[cells] == 0]
        if cells.size:
            number = len(L) + 1
            lake_id[cells] = number
            L.loc[len(L)] = [number, int(cells[np.argmax(acc[cells])]), float(cells.size * CELL_M ** 2), MAIN_LAKE]
            L = L.astype({"lake": "int64", "outlet": "int64", "surface_m2": "float64"})
            print(f"     {MAIN_LAKE} is not open water in the land-cover map; its USGS outline is used")
assert (L.name == MAIN_LAKE).sum() == 1, f"could not find {MAIN_LAKE} in the land-cover map or the USGS map"
in_lake = lake_id > 0
print(f"     {len(L)} lakes and ponds of {LAKE_MIN_HA} ha or more; "
      f"{MAIN_LAKE}: {L[L.name == MAIN_LAKE].surface_m2.iloc[0] / 4046.86:,.0f} acres")

# ------------------------------------------------------------------ pour points
print("3/5  Cutting the stream network into units...")
is_stream = acc * CELL_KM2 >= STREAM_MIN_KM2
is_pour = np.zeros(z.size, dtype=np.bool_)
for cells in trace_branches(down, is_stream, ncol):
    for part in np.array_split(np.arange(len(cells)), max(1, round(len(cells) / REACH_CELLS))):
        is_pour[cells[part[-1]]] = True                    # the downstream end of each reach
is_pour[L.outlet.to_numpy()] = True                        # every lake outlet
R = pd.read_csv(OUT / "reach_ranking.csv")
C = pd.read_csv(OUT / "culvert_catchments.csv")
is_pour[R.cell.to_numpy()] = True
is_pour[C.cell[C.area_km2 >= STREAM_MIN_KM2].to_numpy()] = True     # culverts on real channels
# Stream gauges (for the check against measured floods in Stage 8): snap to the channel within 150 m
G = pd.read_csv(OUT / "stream_gauges.csv", dtype={"site_no": str})
gx, gy = transform("EPSG:4326", UTM, list(G.lon), list(G.lat))
gc, gr = ~tf * (np.array(gx), np.array(gy))
on_grid = (gr >= 0) & (gr < z.shape[0]) & (gc >= 0) & (gc < ncol)       # a gauge in a corner can be off the grid
G, gr, gc = G[on_grid].reset_index(drop=True), gr[on_grid], gc[on_grid]
acc2 = acc.reshape(z.shape)
gauge_cell = []
for r, c in zip(np.floor(gr).astype(int), np.floor(gc).astype(int)):
    r0, c0 = max(r - 15, 0), max(c - 15, 0)
    win = acc2[r0:r + 16, c0:c + 16]
    k = np.argmax(win)
    gauge_cell.append((r0 + k // win.shape[1]) * ncol + c0 + k % win.shape[1])
G["cell"] = gauge_cell
is_pour[G.cell.to_numpy()] = True

pours = np.flatnonzero(is_pour)
pours = pours[np.argsort(-zf[pours], kind="stable")]       # highest first = upstream first
index_of = np.full(z.size, -1, dtype=np.int64)
index_of[pours] = np.arange(pours.size)
label = label_units(down, order, is_pour)
unit = np.where(label >= 0, index_of[np.maximum(label, 0)], -1)     # unit number of every cell
n = pours.size
nxt, length, drop, into_lake = trace_links(pours, down, step, zf, is_pour, lake_id)
dn = np.where(nxt >= 0, index_of[np.maximum(nxt, 0)], -1)
assert (dn[dn >= 0] > np.flatnonzero(dn >= 0)).all(), "units are not in upstream-first order"
print(f"     {n:,} units; typical size {np.median(np.bincount(unit[unit >= 0])) * CELL_KM2 * 247.1:.0f} acres")

# ------------------------------------------------------------------ unit properties
print("4/5  Measuring each unit...")
inside = unit >= 0
u = unit[inside]
cells_in = np.bincount(u, minlength=n).astype("float64")
cn = np.full(dem.shape, 79.0)
for code, (_, a, b, c, d) in CURVE_NUMBERS.items():
    for soil_code, value in zip((1, 2, 3, 4), (a, b, c, d)):
        cn[(cover == code) & (soil == soil_code)] = value
cn = cn.ravel()
gy_, gx_ = np.gradient(dem.astype("float64"), CELL_M)
land_slope = (np.hypot(gx_, gy_) * 100).ravel()
cn_avg = np.bincount(u, cn[inside], n) / cells_in
slope_avg = np.bincount(u, land_slope[inside], n) / cells_in
pond_pct = np.bincount(u, np.isin(cover.ravel()[inside], (80, 90)), n) / cells_in * 100
path_m = local_longest_path(down, step, order, is_pour, in_lake)[pours] + CELL_M
tc_hr = np.maximum(runoff.time_of_concentration(path_m * FT_PER_M, cn_avg, slope_avg), 0.1)
# Ponds and swamps inside a unit slow its response (same factor TR-55 uses to cut peaks)
tp_s = 0.6 * tc_hr * 3600 / runoff.pond_factor(pond_pct)

# Runoff table: for each unit, inches of runoff after 0, 0.05, 0.10 ... inches of rain.
# Built from the mix of Curve Numbers in the unit, so wet patches count properly.
mix = np.bincount(u * 101 + cn[inside].astype(np.int64), minlength=n * 101).reshape(n, 101) / cells_in[:, None]
rain_axis = np.arange(0, RAIN_TABLE_MAX + 1e-9, RAIN_TABLE_STEP)
cn_axis = np.arange(101, dtype="float64"); cn_axis[0] = 1
per_cn = np.array([runoff.runoff_depth(np.maximum(p, 1e-9), cn_axis) for p in rain_axis])   # rain x CN
qtab = (mix @ per_cn.T).astype("float32")

up_area_km2 = acc[pours] * CELL_KM2
width = BANKFULL_WIDTH[0] * up_area_km2 ** BANKFULL_WIDTH[1]
bank_height = BANKFULL_DEPTH[0] * up_area_km2 ** BANKFULL_DEPTH[1]
slope = np.maximum(drop / np.maximum(length, 1.0), 0.0005)
# The shape of each unit's valley, measured from the terrain. For every cell we
# know its height above the stream it drains to. Sorting a unit's cells by that
# height tells us how wide the water is, and how much cross-section it fills,
# when the stream stands 0.25 m, 0.5 m, ... above its banks. (This is the
# "height above nearest drainage" method used for US flood-inundation mapping.)
LEVEL_STEP, N_LEVELS = 0.25, 49                           # water levels 0 to 12 m above the banks
height = height_above_stream(down, order, zf, is_stream)
land = inside & ~in_lake & ~is_stream & (height < LEVEL_STEP * (N_LEVELS - 1))
bins = np.minimum((height[land] / LEVEL_STEP).astype(np.int64), N_LEVELS - 2)
count = np.bincount(unit[land] * (N_LEVELS - 1) + bins, minlength=n * (N_LEVELS - 1)).reshape(n, N_LEVELS - 1)
on_stream = is_stream & ~in_lake & inside
stream_len = np.maximum(np.bincount(unit[on_stream], step[on_stream], n), CELL_M)
strip = count * CELL_M ** 2 / stream_len[:, None]          # width of ground in each height band (m)
levels = np.arange(N_LEVELS) * LEVEL_STEP
band_mid = levels[:-1] + LEVEL_STEP / 2
top_width = np.concatenate([np.zeros((n, 1)), np.cumsum(strip, axis=1)], axis=1)       # valley water width
valley_area = np.maximum(levels[None, :, None] - band_mid[None, None, :], 0) * strip[:, None, :]
valley_area = valley_area.sum(axis=2)                                                  # valley cross-section
radius = valley_area / np.maximum(top_width, 1e-6)
channel_area = width[:, None] * (bank_height[:, None] + levels[None, :])
conveyance = (channel_area * (bank_height[:, None] + levels[None, :]) ** (2 / 3) / CHANNEL_ROUGHNESS
              + valley_area * radius ** (2 / 3) / VALLEY_ROUGHNESS)
section = channel_area + valley_area

# Lakes sit at their outlet unit. The spillway is taken to be as wide as the stream below it.
lake_area = np.zeros(n); lake_no = np.zeros(n, dtype=np.int64)
L["unit"] = index_of[L.outlet.to_numpy()]
lake_area[L.unit] = L.surface_m2
lake_no[L.unit] = L.lake
hold = np.zeros(n, dtype=np.bool_)
main = int(L.unit[L.name == MAIN_LAKE].iloc[0])
hold[main] = MAIN_LAKE_HOLDS               # the pilot's reservoir; other main lakes spill
L["catchment_sq_mi"] = (up_area_km2[L.unit] / 2.58999).round(2)
L["surface_acres"] = (L.surface_m2 / 4046.86).round(1)
lon, lat = transform(UTM, "EPSG:4326", *[list(v) for v in (tf * (L.outlet % ncol + 0.5, L.outlet // ncol + 0.5))])
L["outlet_lon"], L["outlet_lat"] = np.round(lon, 5), np.round(lat, 5)

# Does every drop of this unit's water end up in the main lake?
to_main = np.zeros(n, dtype=np.bool_)
to_main[main] = True
for k in range(n - 1, -1, -1):
    if dn[k] >= 0 and to_main[dn[k]]:
        to_main[k] = True

# Where streams enter a lake: the last unit on each stream before the water is in the lake
lake_entry = np.zeros(n, dtype=np.int64)
for k in np.flatnonzero(into_lake > 0):
    d = dn[k]
    while d >= 0 and into_lake[d] != into_lake[k] and lake_no[d] != into_lake[k]:
        d = dn[d]
    if d >= 0 and lake_no[d] == into_lake[k]:
        lake_entry[k] = into_lake[k]

# Stream names (from Stage 2); unnamed units take the name of the stream just upstream
name = np.full(n, "", dtype=object)
name[index_of[R.cell.to_numpy()]] = R.name.fillna("").to_numpy()
biggest_feeder = np.full(n, -1, dtype=np.int64)
for k in range(n):
    if dn[k] >= 0 and (biggest_feeder[dn[k]] < 0 or up_area_km2[k] > up_area_km2[biggest_feeder[dn[k]]]):
        biggest_feeder[dn[k]] = k
for k in np.flatnonzero(name == ""):
    j, hops = biggest_feeder[k], 0
    while j >= 0 and hops < 12 and name[j] == "" and up_area_km2[j] > 0.6 * up_area_km2[k]:
        j, hops = biggest_feeder[j], hops + 1
    if j >= 0 and name[j] != "" and up_area_km2[j] > 0.6 * up_area_km2[k]:
        name[k] = name[j]

# Points 100 m apart, used to work out how much of a storm's footprint lands on each unit
rr, cc = np.mgrid[5:nrow:10, 5:ncol:10]
su = unit[rr.ravel() * ncol + cc.ravel()]
sx, sy = tf * (cc.ravel() + 0.5, rr.ravel() + 0.5)
keep = su >= 0
px, py = tf * (pours % ncol + 0.5, pours // ncol + 0.5)

print("5/5  Saving...")
np.savez_compressed(
    RAW / "network.npz", cell=pours, dn=dn, area_m2=cells_in * CELL_M ** 2, up_area_km2=up_area_km2,
    tp_s=tp_s, qtab=qtab, qtab_step=RAIN_TABLE_STEP, length_m=length, slope=slope,
    channel_width_m=width, bank_height_m=bank_height, n_channel=CHANNEL_ROUGHNESS, level_step_m=LEVEL_STEP,
    conveyance=conveyance.astype('float32'), section_m2=section.astype('float32'),
    top_width_m=top_width.astype('float32'),
    lake_area_m2=lake_area, weir_width_m=width, hold=hold,
    main=main, lake_no=lake_no, lake_entry=lake_entry, to_main=to_main, name=name.astype(str), x=np.asarray(px), y=np.asarray(py),
    sample_unit=su[keep], sample_x=np.asarray(sx)[keep], sample_y=np.asarray(sy)[keep],
    curve_number=cn_avg, tc_hr=tc_hr, pond_pct=pond_pct,
    # kept so step 30 can try other calibration settings without rebuilding the network
    cn_mix=mix.astype("float32"), rain_axis=rain_axis,
    storage_factor=RUNOFF_STORAGE_FACTOR, response_factor=RESPONSE_TIME_FACTOR)
with rasterio.open(RAW / "unit_id.tif", "w", driver="GTiff", height=nrow, width=ncol, count=1, crs=UTM,
                   transform=tf, dtype="int32", nodata=-1, compress="deflate", tiled=True) as dst:
    dst.write(unit.reshape(z.shape).astype("int32"), 1)
L.drop(columns=["surface_m2"]).to_csv(OUT / "lakes.csv", index=False)
G.assign(unit=index_of[G.cell.to_numpy()]).to_csv(RAW / "gauge_units.csv", index=False)
total = cells_in[to_main].sum() * CELL_KM2 / 2.58999
print(f"     {int(to_main.sum()):,} units ({total:.1f} sq mi) drain to {MAIN_LAKE}")
print("Done.")
