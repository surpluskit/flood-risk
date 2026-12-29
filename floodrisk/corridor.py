"""A flood screen of a route: which stretches and crossings deserve a look before relying on them.

It uses what exists for a whole corridor, without running the town model along it:

  streams   where the route crosses a mapped stream, and the named waterways within a set distance (USGS NHD)
  bridges   inspectors' ratings of the bridges the route uses: would floods go over the road, and is the bridge
            at risk of being undermined (National Bridge Inventory, items 71 and 113)
  FEMA      stretches of road, bridges left out, inside the mapped 1% (100-year) flood zone
  model     roads this project's own town model closes in a 100- or 500-year storm, where a finished area lies
            on the route

What it can't say: whether a road is open today, how deep the water would be outside the modelled areas, or
anything about small culverts, snow, landslides or washouts there. Each source that is missing is reported in miles.

Online requests (FEMA, bridges) are for whole one-degree cells, never for the route's shape or its ends.
"""
import gzip
import json
import re
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import shapely
from rasterio.warp import transform

from . import bridges, library, schema, towns
from .roadnet import MILE, state_file
from .structures import SCOUR_CRITICAL, WATERWAY_ADEQUACY

NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
ALBERS = "EPSG:5070"                                     # metres, for the lower 48 states
STREAMS = {460, 336, 558}                                # river or stream, canal or ditch, the middle of a wide river
FT = 0.3048
TILE = 0.1
BESIDE_M = 100                                           # "runs beside": this close to a river or stream


def to_m(xy):
    x, y = transform("EPSG:4326", ALBERS, xy[:, 0], xy[:, 1])
    return np.column_stack([x, y])


def shape_m(geoms):
    """Lon/lat shapes in metres."""
    return shapely.transform(np.asarray(geoms, dtype=object), to_m)


class Line:
    """A route as the screen sees it: a line in metres with distances along it."""

    def __init__(self, route):
        self.route = route
        self.xy = to_m(route.xy)
        self.at = route.at
        self.line = shapely.LineString(self.xy)
        self.seg = shapely.linestrings(np.stack([self.xy[:-1], self.xy[1:]], axis=1))
        self.bridge, self.tunnel = route.bridge, route.tunnel
        self.tree = shapely.STRtree(self.seg)

    def where(self, x, y):
        """Distance along the route (metres) of the route point nearest to (x, y), and how far off it is."""
        p = shapely.points(x, y)
        i = int(self.tree.nearest(p))
        a, b = self.xy[i], self.xy[i + 1]
        t = shapely.line_locate_point(self.seg[i], p, normalized=True)
        return self.at[i] + t * (self.at[i + 1] - self.at[i]), float(shapely.distance(self.seg[i], p))

    def lonlat(self, at):
        xy = self.route.xy
        return [round(float(np.interp(at, self.at, xy[:, c])), 6) for c in (0, 1)]

    def piece_at(self, at):
        return int(np.clip(np.searchsorted(self.route.end, at), 0, len(self.route.p) - 1))

    def road(self, at):
        return self.route.place(self.piece_at(at))

    def on_bridge(self, at, slack=30):
        """Whether the route is on a mapped bridge within `slack` metres of here."""
        a, b = np.searchsorted(self.at, [at - slack, at + slack])
        return bool(self.bridge[max(0, a - 1):b].any())

    def cells(self):
        w, h = np.floor(self.route.xy[:, 0]).astype(int), np.floor(self.route.xy[:, 1]).astype(int)
        return sorted({library.cell_name(int(b) + 1, int(a)) for a, b in zip(w, h)})


# ------------------------------------------------------------------ streams
class Waterways:
    """Mapped streams, read from whole-state files a tile at a time and kept for the next route."""

    def __init__(self, cache, states):
        self.files, self.outline = {}, {}
        self.cache, self.states, self.tiles = cache, states, {}

    def prepare(self, line):
        """Have the stream file of every state the route goes through."""
        for st in self.states:
            if st not in self.outline:
                self.outline[st] = towns.outline(self.cache, st)
            if st not in self.files and self.outline[st] is not None and shapely.LineString(line.route.xy).intersects(self.outline[st]):
                self.files[st] = state_file(self.cache, "streams", st)

    def covered(self, line):
        """For each short line of the route, whether a stream map covers it."""
        mid = (line.route.xy[1:] + line.route.xy[:-1]) / 2
        ok = np.zeros(len(mid), bool)
        for st, path in self.files.items():
            if path is not None:
                shapely.prepare(self.outline[st])
                ok |= shapely.contains_xy(self.outline[st], mid[:, 0], mid[:, 1])
        return ok

    def tile(self, i, j):
        if (i, j) not in self.tiles:
            pad = 0.03                                   # so a tile also holds what is within a mile or so of it
            box = shapely.box(i * TILE - pad, j * TILE - pad, (i + 1) * TILE + pad, (j + 1) * TILE + pad)
            found = {}
            for st, path in self.files.items():
                if path is None or not self.outline[st].intersects(box):
                    continue
                db = library._open(path)
                try:
                    cols = schema.sql_columns("streams", [r[1] for r in db.execute("PRAGMA table_info(NHDFlowline)")])
                    c = dict(cols)
                    want = [c["permanent_identifier"], c["gnis_name"], c["ftype"]]
                    w, s, e, n = box.bounds
                    rows = db.execute(f'''SELECT t.SHAPE, {", ".join(f't."{x}"' for x in want)} FROM NHDFlowline t
                        JOIN rtree_NHDFlowline_SHAPE r ON t.rowid = r.id
                        WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ?''', (w, e, s, n)).fetchall()
                finally:
                    db.close()
                for blob, key, name, kind in rows:
                    if int(kind or 0) in STREAMS and key not in found:
                        found[key] = (library._gpkg_shape(blob), (name or "").strip())
            shapes = shape_m([g for g, _ in found.values()]) if found else np.array([], dtype=object)
            self.tiles[i, j] = (list(found), shapes, [n for _, n in found.values()])
        return self.tiles[i, j]

    def near(self, line):
        """{id: (shape in metres, name)} for the tiles the route goes through."""
        xy = line.route.xy
        out = {}
        for i, j in sorted(set(zip(np.floor(xy[:, 0] / TILE).astype(int).tolist(), np.floor(xy[:, 1] / TILE).astype(int).tolist()))):
            keys, shapes, names = self.tile(i, j)
            out.update({k: (g, n) for k, g, n in zip(keys, shapes, names)})
        return out


def crossings(line, water, merge_m=80):
    """[(distance along, stream name or "", on a bridge?)]: where the route crosses streams. A stream met again
    within merge_m (a divided or winding channel) counts once."""
    if not water:
        return []
    shapes, names = np.array([g for g, _ in water.values()], dtype=object), [n for _, n in water.values()]
    i, s = shapely.STRtree(shapes).query(line.seg, predicate="intersects")
    hits = []
    for a, b in zip(i.tolist(), s.tolist()):
        if line.tunnel[a]:
            continue
        x = shapely.get_coordinates(shapely.intersection(line.seg[a], shapes[b]))
        if len(x):
            t = np.hypot(*(x[0] - line.xy[a])) / max(shapely.length(line.seg[a]), 1e-6)
            hits.append((line.at[a] + t * (line.at[a + 1] - line.at[a]), names[b], line.on_bridge(line.at[a] + t * (line.at[a + 1] - line.at[a]))))
    out = []
    for at, name, bridge in sorted(hits):
        if out and at - out[-1][0] < merge_m and (name == out[-1][1] or not name or not out[-1][1]):
            out[-1] = (out[-1][0], out[-1][1] or name, out[-1][2] or bridge)
        else:
            out.append((at, name, bridge))
    return out


def within(line, water, limit_m, step_m=160):
    """The named waterways within limit_m of the route: [(name, nearest feet, miles of route that near)], and the
    miles of route that run beside any stream."""
    named = [(g, n) for g, n in water.values()]
    if not named:
        return [], 0.0
    at = np.arange(step_m / 2, line.at[-1], step_m)
    pts = shapely.points(np.interp(at, line.at, line.xy[:, 0]), np.interp(at, line.at, line.xy[:, 1]))
    shapes = np.array([g for g, _ in named], dtype=object)
    p, s = shapely.STRtree(shapes).query(pts, predicate="dwithin", distance=limit_m)
    d = shapely.distance(pts[p], shapes[s])
    T = pd.DataFrame({"p": p, "name": [named[k][1] for k in s], "d": d})
    beside = T[T.d <= BESIDE_M].p.nunique() * step_m / MILE
    T = T[T.name != ""].groupby(["name", "p"]).d.min().reset_index()
    rows = [(n, int(round(g.d.min() / FT, -1)), round(len(g) * step_m / MILE, 1)) for n, g in T.groupby("name")]
    return sorted(rows, key=lambda r: -r[2]), round(beside, 1)


# ------------------------------------------------------------------ FEMA
def _ask(layer, box, where, fields):
    out, offset = [], 0
    while True:
        params = dict(where=where, geometry=",".join(map(str, box)), geometryType="esriGeometryEnvelope", inSR=4326,
                      outSR=4326, spatialRel="esriSpatialRelIntersects", outFields=fields, orderByFields="OBJECTID",
                      maxAllowableOffset=0.00005, geometryPrecision=5, f="geojson", resultOffset=offset,
                      resultRecordCount=1000)
        for attempt in range(4):
            try:
                r = requests.get(f"{NFHL}/{layer}/query", params=params, timeout=180)
                r.raise_for_status()
                page = r.json()
                if "error" in page:
                    raise requests.HTTPError(str(page["error"]))
                break
            except (requests.RequestException, ValueError):
                if attempt == 3:
                    raise
                time.sleep(3 * 2 ** attempt)
        got = page.get("features", [])
        out += got
        if len(got) < 1000:
            return out
        offset += 1000


class Fema:
    """FEMA's 1% flood zone and the extent of its digital maps, by whole one-degree cell, kept once fetched."""

    def __init__(self, cache):
        self.dir, self.zones, self.maps, self.down = cache / "fema", {}, {}, 0

    def _fetch(self, cell):
        path = self.dir / f"{cell}.json.gz"
        if not path.exists():
            if self.down >= 2:                           # it keeps failing: don't wait for it again and again
                raise requests.ConnectionError("FEMA is not answering")
            w, s, e, n = library.cell_box(cell)
            boxes = [(w + i / 4, s + j / 4, w + (i + 1) / 4, s + (j + 1) / 4) for i in range(4) for j in range(4)]
            maps = _ask(0, (w, s, e, n), "1=1", "OBJECTID,STUDY_ID")
            with ThreadPoolExecutor(4) as pool:
                parts = list(pool.map(lambda b: _ask(28, b, "SFHA_TF='T'", "OBJECTID,FLD_ZONE,ZONE_SUBTY,SFHA_TF"), boxes))
            zones = list({f["properties"]["OBJECTID"]: f for part in parts for f in part}.values())
            zones, _ = schema.conform_features("flood_zones", {"type": "FeatureCollection", "features": zones})
            library.write_gz(path, json.dumps({"maps": maps, "zones": zones["features"]}))
            print(f"  FEMA {cell}: {len(zones['features']):,} flood zones", flush=True)
        return json.loads(library.read_gz(path))

    def load(self, cell):
        """Whether FEMA's data for this cell is to hand; downloads it if need be."""
        if cell not in self.zones:
            try:
                d = self._fetch(cell)
            except (requests.RequestException, ValueError, schema.SchemaError) as e:
                print(f"  NOTE: FEMA's maps for {cell} can't be read ({type(e).__name__}); reported as not checked.")
                self.down += 1
                self.zones[cell] = None
                return False
            made = lambda fs: shapely.make_valid(np.array([shapely.geometry.shape(f["geometry"]) for f in fs if f.get("geometry")],
                                                          dtype=object)) if fs else np.array([], dtype=object)
            self.maps[cell] = made(d["maps"])
            fs = [f for f in d["zones"] if f.get("geometry")]
            self.zones[cell] = (shapely.STRtree(made(fs)), ["FLOODWAY" in (f["properties"].get("ZONE_SUBTY") or "").upper() for f in fs])
        return self.zones[cell] is not None

    def along(self, line, join_m=150, least_m=30):
        """Stretches of road in the 1% zone, bridges and tunnels left out: [(from, to, metres in it, floodway?)], the
        metres of route that no FEMA map covers, and where those are [(from mile, to mile)]."""
        xy = line.route.xy
        # Long straight lines are cut to 25 m so a stretch's ends are right
        n = np.maximum(1, np.ceil(np.diff(line.at) / 25)).astype(int)
        owner = np.repeat(np.arange(len(n)), n)
        k = np.arange(len(owner)) - np.repeat(np.cumsum(n) - n, n)
        t = (k + 0.5) / n[owner]
        mid = xy[owner] + (xy[owner + 1] - xy[owner]) * t[:, None]
        long = (np.diff(line.at) / n)[owner]
        at = line.at[owner] + t * np.diff(line.at)[owner]
        wet, way, mapped = (np.zeros(len(owner), bool) for _ in range(3))
        cell = [library.cell_name(int(b) + 1, int(a)) for a, b in np.floor(mid).astype(int)]
        cell = np.array(cell)
        for c in np.unique(cell):
            if not self.load(str(c)):
                continue
            m = np.flatnonzero(cell == c)
            pts = shapely.points(mid[m])
            if len(self.maps[c]):
                i, _ = shapely.STRtree(self.maps[c]).query(pts, predicate="intersects")
                mapped[m[i]] = True
            tree, floodway = self.zones[c]
            i, z = tree.query(pts, predicate="intersects")
            wet[m[i]] = True
            mapped[m[i]] = True
            way[m[i[np.array(floodway, bool)[z]]]] = True
        ground = wet & ~line.bridge[owner] & ~line.tunnel[owner]
        out = []
        for i in np.flatnonzero(ground):
            a, b = at[i] - long[i] / 2, at[i] + long[i] / 2
            if out and a - out[-1][1] <= join_m:
                out[-1] = [out[-1][0], b, out[-1][2] + long[i], out[-1][3] or bool(way[i])]
            else:
                out.append([a, b, long[i], bool(way[i])])
        gaps = []                                        # where the route runs off FEMA's maps, in miles
        for i in np.flatnonzero(~mapped):
            a, b = (at[i] - long[i] / 2) / MILE, (at[i] + long[i] / 2) / MILE
            if gaps and a - gaps[-1][1] < 0.5:
                gaps[-1][1] = b
            else:
                gaps.append([a, b])
        return ([tuple(s) for s in out if s[2] >= least_m], float(long[~mapped].sum()),
                [[round(a, 1), round(b, 1)] for a, b in gaps if b - a >= 0.5])


# ------------------------------------------------------------------ bridges
def same_road(text, ours):
    """Whether a road as an agency writes it ("SR 0081", "INTERSTATE 81") is one we know by number or name."""
    tokens = lambda s: {t.lstrip("0") for t in re.findall(r"\d+", s)} - {""}
    words = lambda s: {w for w in re.findall(r"[A-Z]{4,}", s.upper())} - {
        "ROAD", "STREET", "AVENUE", "DRIVE", "LANE", "ROUTE", "HIGHWAY", "INTERSTATE", "STATE", "COUNTY", "MOTORWAY", "UNNAMED",
        "OVER", "NORTH", "SOUTH", "EAST", "WEST", "BRIDGE", "NORTHBOUND", "SOUTHBOUND", "EASTBOUND", "WESTBOUND", "LOCAL"}
    return bool(tokens(text) & tokens(ours) or words(text) & words(ours))


class Bridges:
    """The National Bridge Inventory by whole one-degree cell: the library's, else fetched once into the cache."""

    def __init__(self, cache):
        self.dir, self.cells, self.years, self.down = cache / "bridges", {}, set(), 0

    def load(self, cell):
        if cell not in self.cells:
            ours, kept = library.DIR / "bridges" / f"{cell}.csv", self.dir / f"{cell}.csv"
            path = ours if ours.exists() else kept
            if not path.exists():
                try:
                    if self.down >= 2:
                        raise requests.ConnectionError("not answering")
                    table, year = bridges.fetch_nbi_ntad(library.cell_box(cell))
                except (requests.RequestException, ValueError, KeyError, schema.SchemaError) as e:
                    print(f"  NOTE: bridge records for {cell} can't be read ({type(e).__name__}); reported as not checked.")
                    self.down, self.cells[cell] = self.down + 1, None
                    return None
                library.write(kept, table.assign(nbi_year=year).to_csv(index=False).encode())
                print(f"  bridges {cell}: {len(table):,} (NBI {year})", flush=True)
            B = bridges.read_bridges(path)
            B = B[B.service_under.isin(["5", "6", "7", "8", "9"])].reset_index(drop=True)      # over water
            self.years |= set(B.nbi_year.dropna().astype(int))
            B[["x", "y"]] = to_m(B[["lon", "lat"]].to_numpy(float)) if len(B) else np.zeros((0, 2))
            self.cells[cell] = B
        return self.cells[cell]

    def along(self, line):
        """The recorded bridges over water that the route uses: [(distance along, record)]; and miles not checked."""
        out, missing = [], 0.0
        for cell in line.cells():
            B = self.load(cell)
            if B is None:
                w, s, e, n = library.cell_box(cell)
                mid = (line.route.xy[1:] + line.route.xy[:-1]) / 2
                here = (mid[:, 0] >= w) & (mid[:, 0] < e) & (mid[:, 1] >= s) & (mid[:, 1] < n)
                missing += float(np.diff(line.at)[here].sum())
                continue
            if not len(B):
                continue
            pts = shapely.points(B.x, B.y)
            shapely.prepare(line.line)
            for k in np.flatnonzero(shapely.dwithin(line.line, pts, 100)):
                r = B.iloc[k]
                at, off = line.where(r.x, r.y)
                deck = line.on_bridge(at, 80)
                known = same_road(str(r.road), self._names(line, at))
                if known or (deck and off <= 30):        # a bridge that carries another road over ours is neither
                    out.append((at, r))
        return sorted(out, key=lambda x: x[0]), missing

    @staticmethod
    def _names(line, at):
        i, R = line.piece_at(at), line.route
        seg = R.net.piece["seg"][R.p[i]]
        return f"{R.net.refs[R.net.piece['ref'][R.p[i]]]} {R.net.name[seg]}"


# ------------------------------------------------------------------ this project's own town models
def modelled_areas(root):
    """The finished areas: [(place, box, results folder)]."""
    out = []
    for settings in sorted((root / "locales").glob("*.toml")):
        s = tomllib.loads(settings.read_text(encoding="utf-8"))
        for folder in (root / "data" / "locales" / s["name"] / "processed", root / "data" / "processed" if s["name"] == "wallenpaupack" else None):
            if folder is None or not (folder / "road_risk.csv").exists() or not (folder / "road_crossings.csv").exists():
                continue
            running = folder.parent / "raw" / "progress.json"      # a run in progress has a mix of old and new files
            if folder.parent.name == s["name"] and running.exists():
                got = json.loads(running.read_text())
                if got["done"] < got["of"]:
                    print(f"  NOTE: the {s['place']} model run is not finished, so its results are left out. Run this again after it is.")
                    continue
            out.append((s["place"], s["bbox"], folder))
    return out


def model_closures(line, areas):
    """Where the town models close this route: [(distance along, storm years, why, area)], and [(area, miles)]."""
    R = line.route
    ids = {int(R.net.sid[R.net.piece["seg"][p]]) for p in R.p}
    from .roadnet import key64
    mid, long = (R.xy[1:] + R.xy[:-1]) / 2, np.diff(line.at)
    out, miles = [], []
    for place, (w, s, e, n), folder in areas:
        inside = (mid[:, 0] >= w) & (mid[:, 0] <= e) & (mid[:, 1] >= s) & (mid[:, 1] <= n)
        if not inside.any():
            continue
        miles.append((place, round(float(long[inside].sum()) / MILE, 1)))
        for file, kind in (("road_risk.csv", "stretch"), ("road_crossings.csv", "crossing")):
            T = pd.read_csv(folder / file)
            storms = [y for y in (100, 500) if f"closed_{y}" in T]
            shut = np.any([T[f"closed_{y}"].astype(str) == "True" for y in storms], axis=0)
            T = T[shut & T.lon.between(w, e) & T.lat.between(s, n)]
            if not len(T):
                continue
            xy = to_m(T[["lon", "lat"]].to_numpy(float))
            for k in np.flatnonzero(shapely.dwithin(line.line, shapely.points(xy), 40)):
                r = T.iloc[k]
                at, off = line.where(*xy[k])
                road = str(r["name"] if kind == "stretch" else r.road)
                known = key64(r.segment_id) in ids if kind == "stretch" else same_road(road, Bridges._names(line, at))
                if not known and off > 12 or kind == "stretch" and line.on_bridge(at, 10):
                    continue                             # another road, or our road's deck above the water
                year = next(y for y in storms if str(r[f"closed_{y}"]) == "True")
                if kind == "stretch":
                    depth = r.get(f"max_depth_ft_{year}")
                    why = f"up to {depth:.1f} ft of water on the road" if depth and depth > 0 else "at a crossing or a bank that gives way"
                    firm = str(r.get(f"closed_firm_{year}", "True")) == "True"
                else:
                    depth = r.get(f"over_road_depth_ft_{year}")
                    why = f"{depth:.1f} ft of water over the road at a crossing" if pd.notna(depth) else "water over the road at a crossing"
                    firm = str(r.get(f"over_road_estimated_{year}", "False")) != "True"
                out.append((at, year, why + ("" if firm else " (culvert size assumed)"), place))
    return sorted(out), miles


# ------------------------------------------------------------------ everything together
def screen(route, waterways, fema, nbi, areas, limit_miles=1.0, merge_m=160):
    """The flood screen of one route: flagged places in driving order, totals, and what was not checked."""
    line = Line(route)
    waterways.prepare(line)
    water = waterways.near(line)
    crossed = crossings(line, water)
    covered = waterways.covered(line)
    names, beside = within(line, water, limit_miles * MILE)
    wet, unmapped, gaps = fema.along(line)
    spans, unchecked = nbi.along(line)
    closed, modelled = model_closures(line, areas)

    # A bridge the map does not show but the bridge records do is not road at ground level either
    dry = []
    for a, b, inside, floodway in wet:
        deck = max([r.length_ft * FT for at, r in spans if a - 40 <= at <= b + 40 and pd.notna(r.length_ft)], default=0)
        deck = 0 if any(line.on_bridge(x, 40) for x in (a, b)) else deck      # already left out
        if inside - deck >= 30:
            dry.append((a, b, inside - deck, floodway and inside - deck >= 60))
    wet = dry
    raw = []                                             # (from, to, level 2 high / 1 look, source, text, water)
    for a, b, inside, floodway in wet:
        long = inside / FT
        size = f"{long / 5280:.1f} mi" if long >= 1000 else f"{round(long, -1):.0f} ft"
        raw.append((a, b, 2 if floodway or inside >= 400 else 1, "FEMA",
                    f"{size} of road in the 100-year flood zone" + (", part of it in the floodway, where water runs deepest" if floodway else ""), ""))
    for at, r in spans:
        sc, ad = str(r.scourcrit or "").strip(), str(r.wateradeq or "").strip()
        what = []
        level = 0
        if sc in ("0", "1", "2", "3"):
            what.append(f"scour rating {sc}: {SCOUR_CRITICAL.get(sc, 'scour critical')}")
            level = 2
        elif sc == "U":
            what.append("foundations unknown, so scour is not rated")
            level = 1
        if ad in ("0", "1", "2", "3"):
            what.append(f"waterway rating {ad}: {WATERWAY_ADEQUACY.get(ad, 'water often over the road')}")
            level = 2
        elif ad == "4":
            what.append(f"waterway rating 4: {WATERWAY_ADEQUACY.get('4', 'bare minimum')}")
            level = max(level, 1)
        if level:
            built = f", built {int(r.year_built)}" if pd.notna(r.year_built) else ""
            raw.append((at, at, level, "Bridge record", f"Bridge {r.brkey}{built}: " + "; ".join(what), str(r.crosses or "").strip().title()))
    seen = set()
    for at, year, why, place in closed:
        if (round(at / 50), year) in seen:
            continue
        seen.add((round(at / 50), year))
        raw.append((at, at, 2 if year == 100 else 1, "Town model", f"{place} model: closes in a {year}-year storm, {why}", ""))

    flags = []
    for a, b, level, source, text, crosses in sorted(raw, key=lambda r: r[0]):
        if flags and a - flags[-1]["b"] <= merge_m:      # one place, however many sources point at it
            f = flags[-1]
            f["b"], f["level"] = max(f["b"], b), max(f["level"], level)
            old = next((t for t in f["why"] if source == "Town model" and " model: closes in a " in t), None)
            if old:                                      # the smaller storm that closes it says it all
                f["why"][f["why"].index(old)] = min(old, text, key=lambda t: "100-year storm" not in t)
            elif text not in f["why"]:
                f["why"].append(text)
            f["sources"] = sorted({*f["sources"], source})
            f["water"] = f["water"] or crosses
        else:
            flags.append({"a": a, "b": b, "level": level, "why": [text], "sources": [source], "water": crosses})
    for f in flags:
        by = [c for c in crossed if f["a"] - 100 <= c[0] <= f["b"] + 100]
        name = next((n for _, n, _ in by if n), "") or f["water"]
        a, b = f.pop("a"), f.pop("b")
        lon, lat = line.lonlat((a + b) / 2)
        f |= {"mile": round(a / MILE, 1), "to": round(b / MILE, 1), "road": line.road((a + b) / 2), "lon": lon, "lat": lat,
              "water": name, "crosses": bool(by) or "Bridge record" in f["sources"]}
    long = np.diff(line.at)
    return {"flags": flags,
            "crossings": {"all": len(crossed), "on_bridges": sum(c[2] for c in crossed), "named": sum(bool(c[1]) for c in crossed)},
            "list": [[round(at / MILE, 1), n, b, *line.lonlat(at)] for at, n, b in crossed if n],
            "waterways": names, "beside_miles": beside, "bridges_over_water": len(spans),
            "zone_miles": round(sum(w[2] for w in wet) / MILE, 1), "modelled": modelled,
            "not_checked": {"streams": round(float(long[~covered].sum()) / MILE, 1), "fema": round(unmapped / MILE, 1),
                            "bridges": round(unchecked / MILE, 1)},
            "fema_gaps": gaps}
