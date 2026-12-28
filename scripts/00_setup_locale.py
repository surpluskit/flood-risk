"""Step 0 (Stage 10): work out a new area's settings from national datasets.

A locale file (locales/<name>.toml) needs only a name, a place name, a bounding box and a
reference point. This step fills in the rest and saves it as locale_settings.json beside the
area's results. Anything the locale file gives under [derived] is kept as given.

  states            the states the area touches (USGS Watershed Boundary Dataset, HUC-12 units)
  terrain_bbox      a box around every HUC-12 unit that drains into the study area (plus a margin), so the
                    terrain covers the whole watershed (capped at MAX_TERRAIN_DEG on a side;
                    beyond that, catchment sizes are flagged as minimums, as in the pilot)
  utm               the NAD83 UTM zone of the area's centre
  main_lake         the largest named lake or reservoir in the area (USGS NHD), unless given
  rain_stations     the NOAA GHCN-Daily rain gauges nearest the reference point with long records
  history_bbox      the watershed box, widened by HISTORY_PAD_DEG, for the gauges of Stage 8
  history_below_dam stream gauges whose floods are mostly flagged by USGS as changed by dams
  enso_flow_gauges  the longest natural stream-gauge records there, with daily flows
  history_events    the biggest rain floods most of those gauges felt (May to November, 1950 on),
                    and the days of the storm that made each, from the rain gauges

Run:  python scripts/00_setup_locale.py      (a few minutes; FLOODRISK_LOCALE picks the area)
"""
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library, schema
from floodrisk.arcgis import query_layer
from floodrisk.config import (BBOX, CELL_M, HISTORY_AREA_RAIN_KM, LAKE_MIN_HA, LOCALE, LOCALE_SETTINGS, MM_PER_INCH, NAME,
                              PROCESSED, REF_POINT, _utm_for)
from floodrisk.names import gauge_name

WBD = "https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer/6"      # HUC-12 units
NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer"
GHCN = "https://noaa-ghcn-pds.s3.amazonaws.com"
MAX_TERRAIN_DEG = 1.5          # the terrain box is at most this many degrees on a side
# ...and at most this many 10 m cells, so a run fits an ordinary PC: memory grows with the cells and the
# storm placement search (step 12) with their square. An area on a big river would otherwise pull in
# far more. A locale file can set its own (max_terrain_cells), or fix the box ([derived] terrain_bbox).
MAX_TERRAIN_CELLS = LOCALE.get("max_terrain_cells", 50_000_000)
SEARCH_DEG = 1.0               # look this far round the area for HUC-12 units upstream of it
# Room round the watershed: step 5 trims the terrain's edges after turning it onto the UTM grid (up to
# about 2 km far from a zone's centre), and a catchment that touches the edge is marked "minimum"
TERRAIN_PAD_DEG = 0.04
HISTORY_PAD_DEG = 0.2          # gauges this far round the watershed are used in Stage 8
RAIN_KM, RAIN_MIN_YEARS, N_RAIN = 30, 30, 3
EVENT_MONTHS = range(5, 12)    # May to November: rain floods (snowmelt floods are typed in step 29)
EVENT_FIRST_YEAR = 1950
N_EVENTS = 3

given = LOCALE.get("derived", {})
out = json.loads(LOCALE_SETTINGS.read_text()) if LOCALE_SETTINGS.exists() else {}
PROCESSED.mkdir(parents=True, exist_ok=True)


def save():
    LOCALE_SETTINGS.write_text(json.dumps(out, indent=2) + "\n")


def rdb(text):
    body = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
    return pd.read_csv(io.StringIO(body), sep="\t", dtype=str).iloc[1:] if body.strip() else pd.DataFrame()


def km(lat1, lon1, lat2, lon2):
    return 6371 * np.hypot(np.radians(np.asarray(lat2) - lat1),
                           np.radians(np.asarray(lon2) - lon1) * np.cos(np.radians(lat1)))


def bounds_of(features):
    xy = []
    for f in features:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in polys:
            xy += poly[0]
    a = np.array(xy)
    return [float(a[:, 0].min()), float(a[:, 1].min()), float(a[:, 0].max()), float(a[:, 1].max())]


print(f"Locale '{NAME}': {BBOX}")

# ------------------------------------------------------------------ 1. watershed, states, terrain box
print("1/6  The watershed: HUC-12 units in and upstream of the area (USGS WBD)...")
w, s, e, n = BBOX
search = (w - SEARCH_DEG, s - SEARCH_DEG, e + SEARCH_DEG, n + SEARCH_DEG)



def checked(source, collection):
    """A layer's features, checked against floodrisk/schema.py and in the project's own format."""
    collection, notes = schema.conform_features(source, collection)
    for note in notes:
        print(f"     NOTE ({source}): {note}")
    return collection["features"]


huc = checked("watersheds", query_layer(WBD, search, page_size=1000, tiles=3))
props = {f["properties"]["huc12"]: f for f in huc}
inside = checked("watersheds", query_layer(WBD, BBOX, page_size=1000))
inside_ids = {f["properties"]["huc12"] for f in inside}
# Walk upstream: a unit is upstream if its "tohuc" leads to one already in the set
feeds = {}
for h, f in props.items():
    feeds.setdefault(f["properties"].get("tohuc"), []).append(h)
up, todo = set(inside_ids), list(inside_ids)
while todo:
    for h in feeds.get(todo.pop(), []):
        if h not in up:
            up.add(h)
            todo.append(h)
shed = bounds_of([props[h] for h in up if h in props] + inside)
states = sorted({st.strip() for f in inside for st in (f["properties"].get("states") or "").split(",") if st.strip()})
cx, cy = (w + e) / 2, (s + n) / 2
half = MAX_TERRAIN_DEG / 2
P = TERRAIN_PAD_DEG
terrain = [round(max(min(shed[0], w), cx - half) - P, 2), round(max(min(shed[1], s), cy - half) - P, 2),
           round(min(max(shed[2], e), cx + half) + P, 2), round(min(max(shed[3], n), cy + half) + P, 2)]
capped = terrain != [round(min(shed[0], w) - P, 2), round(min(shed[1], s) - P, 2),
                     round(max(shed[2], e) + P, 2), round(max(shed[3], n) + P, 2)]



def n_cells(b):
    return (b[3] - b[1]) * 111.2e3 / CELL_M * (b[2] - b[0]) * 111.2e3 * np.cos(np.radians(cy)) / CELL_M


if n_cells(terrain) > MAX_TERRAIN_CELLS and "terrain_bbox" not in given:
    # Draw all four sides in towards the study area, in proportion, until it fits
    least = [w - P, s - P, e + P, n + P]
    share = next((f for f in np.arange(0.99, 0, -0.01)
                  if n_cells([a + f * (b - a) for a, b in zip(least, terrain)]) <= MAX_TERRAIN_CELLS), 0.0)
    terrain = [round(float(a + share * (b - a)), 2) for a, b in zip(least, terrain)]
    capped = True
out.update(states=states, terrain_bbox=terrain, utm=_utm_for(cx, cy), watershed_huc12_units=len(up),
           terrain_bbox_capped=bool(capped))
print(f"     {len(inside_ids)} units in the area, {len(up)} including those upstream; states {states}")
print(f"     terrain box {terrain}{' (capped: part of the watershed is outside, so big rivers here are understated)' if capped else ''}; {out['utm']}")
save()

# ------------------------------------------------------------------ 2. the main lake
print("2/6  The main lake (USGS NHD)...")
if LOCALE.get("main_lake"):
    out["main_lake"] = LOCALE["main_lake"]
else:
    wb = checked("lakes", library.nhd("NHDWaterbody", BBOX) or query_layer(f"{NHD}/12", BBOX, tiles=2))
    lakes = [(f["properties"].get("AREASQKM") or 0, f["properties"]["GNIS_NAME"]) for f in wb
             if f["properties"].get("GNIS_NAME") and f["properties"].get("FTYPE") in (390, 436)]
    lakes = sorted(lakes, reverse=True)
    if not lakes or lakes[0][0] * 100 < LAKE_MIN_HA:
        raise SystemExit("No named lake or reservoir of 10 acres or more in the area. The model needs one: "
                         "widen the bbox, or set main_lake in the locale file.")
    out["main_lake"] = lakes[0][1]
print(f"     {out['main_lake']}")
save()

# ------------------------------------------------------------------ 3. rain gauges
print("3/6  Rain gauges near the reference point (NOAA GHCN-Daily)...")
names = {l[:11]: l[41:71].strip() for l in library.ghcn("ghcnd-stations.txt").splitlines()}
inv = pd.read_csv(io.StringIO(library.ghcn("ghcnd-inventory.txt")), sep=r"\s+", header=None,
                  names=["id", "lat", "lon", "element", "y0", "y1"])
prcp = inv[(inv.element == "PRCP") & inv.id.str.startswith("US")].copy()
prcp["km"] = km(REF_POINT[1], REF_POINT[0], prcp.lat, prcp.lon)
prcp["years"] = prcp.y1 - prcp.y0
if "rain_stations" not in given:
    near = prcp[(prcp.km <= RAIN_KM) & (prcp.years >= RAIN_MIN_YEARS)].sort_values("years", ascending=False)
    if near.empty:
        near = prcp[prcp.years >= RAIN_MIN_YEARS].sort_values("km").head(N_RAIN)
    out["rain_stations"] = [dict(id=r.id, name=names.get(r.id, r.id).title(), lon=float(r.lon), lat=float(r.lat))
                            for r in near.head(N_RAIN).itertuples()]
    for r in near.head(N_RAIN).itertuples():
        print(f"     {r.id} {names.get(r.id, r.id).title()}: {r.y0}-{r.y1}, {r.km:.0f} km away")
save()

# ------------------------------------------------------------------ 4. stream gauges and their floods
print("4/6  Stream gauges with a flood record (USGS)...")
hb = [round(terrain[0] - HISTORY_PAD_DEG, 2), round(terrain[1] - HISTORY_PAD_DEG, 2),
      round(terrain[2] + HISTORY_PAD_DEG, 2), round(terrain[3] + HISTORY_PAD_DEG, 2)]
out["history_bbox"] = given.get("history_bbox", hb)
hb = out["history_bbox"]
cat = rdb(library.gauge_list("peaks_daily", hb))
if cat.empty:
    print("     NOTE: no stream gauges with a flood record here: Stage 8 and the calibration cannot run")
    out.update(history_below_dam=[], enso_flow_gauges=[], history_events=[])
    save()
    raise SystemExit(0)
pk_sites = cat[cat.data_type_cd == "pk"].drop_duplicates("site_no")
dv = cat[(cat.data_type_cd == "dv") & (cat.parm_cd == "00060")].copy()
dv["count_nu"] = pd.to_numeric(dv.count_nu, errors="coerce")
dv = dv.sort_values("count_nu").drop_duplicates("site_no", keep="last").set_index("site_no")
info = rdb(library.gauge_rows("details", pk_sites.site_no))
info = info.set_index("site_no")
pk = rdb(library.gauge_rows("peaks", pk_sites.site_no))
pk["peak_cfs"] = pd.to_numeric(pk.peak_va, errors="coerce")
pk["date"] = pd.to_datetime(pk.peak_dt.str.replace("-00", "-01"), errors="coerce")
codes = pk.peak_cd.fillna("").str.replace(" ", "")
pk["dam"] = codes.str.contains("5|6")
pk["natural"] = ~codes.str.contains("1|3|5|6") & pk.peak_cfs.notna() & pk.date.notna()
share_dam = pk.groupby("site_no").dam.mean()
below = sorted(share_dam[share_dam >= 0.5].index)
out["history_below_dam"] = given.get("history_below_dam", below)
nat = pk[pk.natural & ~pk.site_no.isin(out["history_below_dam"])]
years = nat.groupby("site_no").size()
print(f"     {len(pk_sites)} gauges, {len(below)} mostly dam-controlled, "
      f"{int((years >= 15).sum())} with 15+ natural years")

if "enso_flow_gauges" not in given:
    c = years[years >= 30].index.intersection(dv.index)
    # The list gives the days from a record's first to its last. Records have gaps, so count the real days,
    # longest span first, until no gauge left could beat the third best
    counted = {}
    for st in sorted(c, key=lambda st: -dv.loc[st, "count_nu"]):
        if len(counted) >= 3 and dv.loc[st, "count_nu"] <= sorted(counted.values())[-3]:
            break
        counted[st] = len(library.rdb_rows(library.gauge_daily(st, "1900-01-01"))[2])
    c = sorted(counted, key=lambda st: -counted[st])[:3]
    out["enso_flow_gauges"] = []
    for st in c:
        nm, area = gauge_name(info.loc[st, "station_nm"]), pd.to_numeric(info.loc[st, "drain_area_va"], errors="coerce")
        out["enso_flow_gauges"].append(dict(site=st, name=f"{nm} ({area:,.0f} sq mi)", short=nm))
        print(f"     long record: {nm}, {int(years[st])} natural years")
save()

# ------------------------------------------------------------------ 5. the biggest rain floods
print("5/6  The biggest rain floods most gauges felt...")
if "history_events" in given:
    out.pop("history_events", None)
else:
    long_ = nat[nat.site_no.isin(years[years >= 15].index)].copy()
    # How rare each yearly flood was at its own gauge (plotting position), counted from 5 years up
    long_["rank"] = long_.groupby("site_no").peak_cfs.rank(ascending=False)
    long_["T"] = (long_.site_no.map(years) + 1) / long_["rank"]
    big = long_[(long_["T"] >= 5) & long_.date.dt.month.isin(EVENT_MONTHS) & (long_.date.dt.year >= EVENT_FIRST_YEAR)]
    big = big.sort_values("date")
    # Peaks within 5 days of each other at different gauges are one flood
    clusters, cur = [], []
    for r in big.itertuples():
        if cur and (r.date - cur[-1].date).days > 5:
            clusters.append(cur)
            cur = []
        cur.append(r)
    clusters += [cur] if cur else []
    scored = sorted(((sum(np.log(x.T) for x in c), c) for c in clusters), key=lambda t: -t[0])
    # Rain over the area from the gauges within HISTORY_AREA_RAIN_KM of the reference point
    near = prcp[(prcp.km <= HISTORY_AREA_RAIN_KM)]
    rain_cache = {}

    def rain_of(sid):
        if sid not in rain_cache:
            text = library.ghcn(f"csv/by_station/{sid}.csv")
            cols = ["id", "date", "element", "value", "mflag", "qflag", "sflag", "obstime"]
            df = pd.read_csv(io.StringIO(text), dtype=str, **({} if text.startswith("ID") else {"names": cols}))
            df.columns = cols
            df = df[(df.element == "PRCP") & df.qflag.isna()]
            rain_cache[sid] = pd.Series(df.value.astype(float).to_numpy() / 10 / MM_PER_INCH,
                                        index=pd.to_datetime(df.date, format="%Y%m%d"))
        return rain_cache[sid]

    events, used = [], []
    for score, c in scored:
        first = min(x.date for x in c)
        if any(abs((first - u).days) < 30 or u.year == first.year for u in used):
            continue                                     # one flood a year (Stage 8 keys floods by year)
        days = pd.date_range(first - pd.Timedelta(days=6), first + pd.Timedelta(days=1))
        st = near[(near.y0 <= first.year) & (near.y1 >= first.year)]
        series = [rain_of(sid).reindex(days) for sid in st.id]
        series = [x for x in series if x.notna().sum() >= len(days) - 1]
        if not series:
            continue                                     # no rain gauge reported then
        area = pd.concat(series, axis=1).mean(axis=1)
        # Up to the day after the first peak: most co-op gauges are read in the morning, so the rain that
        # made a flood is logged on the next day's date (August 1955: peaks on the 18th and 19th, Diane's
        # rain on the 19th; stopping at the 18th picked Connie, a week earlier)
        wettest = area.loc[first - pd.Timedelta(days=4):first + pd.Timedelta(days=1)].idxmax()
        a, b = wettest, wettest
        while a - pd.Timedelta(days=1) in area.index and area[a - pd.Timedelta(days=1)] >= 0.25:
            a -= pd.Timedelta(days=1)
        # The storm's end, too, may be logged the day after the peak
        while b + pd.Timedelta(days=1) in area.index and b <= first and area[b + pd.Timedelta(days=1)] >= 0.25:
            b += pd.Timedelta(days=1)
        total = float(area[a:b].sum())
        if total < 1.0:
            continue                                     # the gauges near the area saw little rain
        gauges = len({x.site_no for x in c})
        events.append(dict(
            id=str(first.year),
            window=[f"{a - pd.Timedelta(days=6):%Y-%m-%d}", f"{b + pd.Timedelta(days=12):%Y-%m-%d}"],
            story=f"The flood of {first:%B} {first.day}, {first.year} (a 5-year flood or bigger at {gauges} gauge"
                  f"{'s' if gauges > 1 else ''})",
            storm=[f"{a:%Y-%m-%d}", f"{b:%Y-%m-%d}"],
            storm_story=f"{first:%B %Y}, {total:.1f} in of rain over {(b - a).days + 1} day"
                        f"{'s' if (b - a).days else ''} near {LOCALE['reference_point']['name']}"))
        used.append(first)
        print(f"     {events[-1]['story']}: {events[-1]['storm_story']}")
        if len(events) == N_EVENTS:
            break
    out["history_events"] = sorted(events, key=lambda ev: ev["storm"][0])
save()

print(f"6/6  Saved -> {LOCALE_SETTINGS}")
print(json.dumps({k: v for k, v in out.items() if k != "history_events"}, indent=2))
