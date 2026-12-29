"""A road network to drive on: roads, one-way streets and banned turns, for whole one-degree cells.

The data library's road files lack the columns that say which way a road runs and which turns are banned
(library.OVERTURE_COLUMNS), so routing keeps its own copy of the roads, with those columns, in
data/routes_cache/roads/<release>. It is fetched from Overture's public files by whole one-degree cell, so
the request gives away no address. One release is used for all cells: road and junction ids match only within one.

Each road is cut at its junctions ("connectors") into pieces, and a piece has two directions, either of which may
be closed to cars. The rules read from the data:

  - closed to cars, one-way, or private, for a car of ordinary size (weight and height limits for lorries pass)
  - a rule that holds only at some hours or seasons counts as always closed or always banned, never as open, so
    a route does not depend on the clock
  - a road marked as under construction is closed, unless it has a number or a speed limit: see parse_rows
  - banned turns, including those that span several roads (kept as sequences; see routing.py)

Left out: service roads, driveways, tracks, paths and roads of unknown class.
"""
import json
import math
import re
import shutil
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np
import requests
import shapely

from . import library

CLASSES = ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street"]
COLUMNS = ["id", "class", "subclass", "names", "connectors", "road_flags", "road_surface", "routes",
           "access_restrictions", "speed_limits", "prohibited_transitions", "destinations", "geometry", "bbox"]
FORMAT = 3                                               # raise when the parsed form (parse_cell) changes
CLOSED, OPEN, PRIVATE = 0, 1, 2
MPH = 0.44704                                            # metres a second
MILE = 1609.344
CAR_MODES = {"vehicle", "motor_vehicle", "car"}
CAR = {"height": 2.0, "width": 2.0, "length": 5.0, "weight": 2.5, "axle_count": 2}      # metres, tonnes
UNITS = {"m": 1, "ft": 0.3048, "in": 0.0254, "cm": 0.01, "t": 1, "st": 0.90718, "lt": 1.01605, "lb": 0.000453592,
         "kg": 0.001, "oz": 0.0000283495, "g": 1e-6}
UNPAVED = {"unpaved", "gravel", "dirt"}
TNM = "https://prd-tnm.s3.amazonaws.com/StagedProducts"
STATE_NAMES = {"CT": "Connecticut", "MA": "Massachusetts", "NH": "New_Hampshire", "NJ": "New_Jersey", "NY": "New_York",
               "PA": "Pennsylvania", "RI": "Rhode_Island", "VT": "Vermont", "ME": "Maine", "DE": "Delaware",
               "MD": "Maryland", "OH": "Ohio", "WV": "West_Virginia", "VA": "Virginia"}


# ------------------------------------------------------------------ reading Overture's rules
def _fits_car(conditions):
    """Whether a rule for vehicles of some size takes in an ordinary car."""
    for c in conditions or []:
        size = CAR.get(c.get("dimension"))
        if size is None or c.get("value") is None:
            continue                                     # not known: read the rule as applying
        limit = c["value"] * UNITS.get(c.get("unit"), 1)
        ok = {"greater_than": size > limit, "greater_than_equal": size >= limit, "less_than": size < limit,
              "less_than_equal": size <= limit, "equal": size == limit}.get(c.get("comparison"), True)
        if not ok:
            return False
    return True


def _applies(when, heading):
    when = when or {}
    if when.get("heading") and when["heading"] != heading:
        return False
    if when.get("mode") and not CAR_MODES & set(when["mode"]):
        return False
    return _fits_car(when.get("vehicle"))


def _covers(between, at):
    return not between or between[0] <= at <= between[1]


def access(rules, heading, at=0.5):
    """CLOSED, OPEN or PRIVATE for a car going "forward" or "backward" at this point (0 to 1) of a road."""
    state = OPEN
    for r in rules or []:
        when = r.get("when") or {}
        if not _covers(r.get("between"), at) or not _applies(when, heading):
            continue
        if r["access_type"] == "denied":
            if not (when.get("using") or when.get("recognized")):     # "no through traffic" still lets you reach it
                state = CLOSED
            elif state == OPEN:
                state = PRIVATE
        elif r["access_type"] == "allowed":
            state = CLOSED if when.get("during") else PRIVATE if when.get("using") or when.get("recognized") else OPEN
    return state


def speed_limit(rules, heading, at=0.5):
    """The signed limit in mph, or 0 if the data has none."""
    best = 0
    for r in rules or []:
        when, top = r.get("when") or {}, r.get("max_speed")
        if not top or when.get("during") or not _covers(r.get("between"), at) or not _applies(when, heading):
            continue
        mph = top["value"] * (0.621371 if top.get("unit") == "km/h" else 1)
        best = min(best, mph) if best else mph
    return best


def _parts(a, b, *rules):
    """The stretches of a piece (from a to b, as shares of its road) between which no rule starts or stops."""
    cuts = {x for rs in rules for r in rs or [] if r.get("between") for x in r["between"] if a + 1e-6 < x < b - 1e-6}
    ends = [a, *sorted(cuts), b]
    return [((p + q) / 2, q - p) for p, q in zip(ends, ends[1:])]


def strictest(rules, heading, a, b):
    """access() for a whole piece: closed if any part of it is, private if any part is."""
    found = {access(rules, heading, m) for m, _ in _parts(a, b, rules)}
    return CLOSED if CLOSED in found else PRIVATE if PRIVATE in found else OPEN


def mean_limit(rules, heading, a, b):
    """The limit that gives the right time over a piece whose limit changes along it; 0 if part of it has none."""
    parts = [(speed_limit(rules, heading, m), w) for m, w in _parts(a, b, rules)]
    return (b - a) / sum(w / v for v, w in parts) if all(v for v, _ in parts) else 0


def turn_bans(rules):
    """Banned turns that apply to a car: [(heading on this road, [(junction id, road id), ...], heading on the last)]."""
    out = []
    for r in rules or []:
        when = r.get("when") or {}
        if (when.get("using") or when.get("recognized") or not r.get("sequence")
                or (when.get("mode") and not CAR_MODES & set(when["mode"])) or not _fits_car(when.get("vehicle"))):
            continue
        out.append((when.get("heading"), [(s["connector_id"], s["segment_id"]) for s in r["sequence"]],
                    r.get("final_heading")))
    return out


SHIELD = {"US:I": "I-", "US:I:Express": "I-", "US:I:Truck": "I-", "US:US": "US ", "CA:ON": "ON ", "CA:QC": "QC "}


def shields(routes, at=0.5):
    """The road's numbers at this point, as signed: ["I-81", "US 11"]. Old and planned numbers are left out."""
    out = []
    for r in routes or []:
        net, ref = r.get("network") or "", (r.get("ref") or "").strip()
        if not ref or not _covers(r.get("between"), at):
            continue
        parts = net.split(":")
        if net in SHIELD:
            out.append(SHIELD[net] + ref)
        elif len(parts) == 2 and parts[0] == "US" and len(parts[1]) == 2:
            out.append(f"{parts[1]} {ref}")
    order = lambda s: (not s.startswith("I-"), not s.startswith("US "), s)
    return sorted(dict.fromkeys(out), key=order)


def is_interstate(numbers, name):
    return any(s.startswith("I-") for s in numbers) or bool(re.match(r"(Interstate|I-)\s?\d", name or ""))


def key64(uuid):
    """An Overture id as a 64-bit number."""
    h = uuid.replace("-", "")
    try:
        return int(h[:16], 16) ^ int(h[16:32] or "0", 16)
    except ValueError:                                   # not a UUID (tests use short names)
        import hashlib
        return int.from_bytes(hashlib.sha256(uuid.encode()).digest()[:8], "big")


# ------------------------------------------------------------------ downloads
def release(cache):
    """The Overture release to use: one already begun here, else the library's while online, else the newest."""
    base = cache / "roads"
    begun = sorted((p.name for p in base.iterdir() if p.is_dir()), reverse=True) if base.is_dir() else []
    try:
        online = library.overture_online()
    except requests.RequestException:
        online = []
    here = library.DIR / "buildings_roads"
    kept = sorted((p.name for p in here.iterdir() if p.is_dir()), reverse=True) if here.is_dir() else []
    choice = next((r for r in begun if r in online), None) or next((r for r in kept if r in online), None)
    return choice or (online[-1] if online else begun[0] if begun else None), online, begun


def fetch_cells(cache, cells, workers=3):
    """The road files for these cells, downloading what is missing. Returns ({cell: path}, release)."""
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq
    pick, online, begun = release(cache)
    for r in begun:                                      # everything already here in one release: no download
        if all((cache / "roads" / r / f"{c}.parquet").exists() for c in cells):
            pick = r
            break
    if pick is None:
        raise RuntimeError("The roads with their one-way and turn rules are not on this PC yet, and Overture can't be "
                           "reached to fetch them. The library's own roads lack those rules, so no route is given.")
    folder = cache / "roads" / pick
    missing = [c for c in cells if not (folder / f"{c}.parquet").exists()]
    if missing:
        if pick not in online:
            raise RuntimeError(f"Roads for {', '.join(missing)} are missing and Overture release {pick} can't be reached.")
        print(f"Fetching roads with one-way and turn rules: {len(missing)} cells (Overture {pick})...", flush=True)
        folder.mkdir(parents=True, exist_ok=True)
        data = library.overture_dataset("roads", pick, library.overture_fs())

        def job(cell):
            keep = library.overture_filter("roads", library.cell_box(cell)) & ds.field("class").isin(CLASSES)
            t = data.to_table(filter=keep, columns=COLUMNS)
            tmp = folder / f"{cell}.parquet.part"
            pq.write_table(t, tmp, compression="zstd")
            tmp.replace(folder / f"{cell}.parquet")
            print(f"  {cell}: {t.num_rows:,} roads", flush=True)
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(job, missing))
    return {c: folder / f"{c}.parquet" for c in cells}, pick


def state_file(cache, part, state):
    """A state's USGS file ("boundaries" or "streams"): the library's, else a copy fetched whole into the cache.
    None if it can't be had."""
    path = library.DIR / part / f"{state}.gpkg"
    if path.exists():
        return path
    path = cache / part / f"{state}.gpkg"
    if path.exists():
        return path
    if state not in STATE_NAMES:
        return None
    url = TNM + {"boundaries": "/GovtUnit/GPKG/GOVTUNIT_{}_State_GPKG.zip",
                 "streams": "/Hydrography/NHD/State/GPKG/NHD_H_{}_State_GPKG.zip"}[part].format(STATE_NAMES[state])
    print(f"Fetching {part} for {state} (whole state, USGS)...", flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    z, tmp = path.with_suffix(".zip.part"), path.with_suffix(".part")
    try:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(z, "wb") as f:
                shutil.copyfileobj(r.raw, f, 1 << 20)
        with zipfile.ZipFile(z) as f:
            with f.open(next(n for n in f.namelist() if n.endswith(".gpkg"))) as a, open(tmp, "wb") as b:
                shutil.copyfileobj(a, b, 1 << 20)
        tmp.replace(path)
    except (requests.RequestException, OSError, zipfile.BadZipFile, StopIteration) as e:
        print(f"  NOTE: {part} for {state} could not be fetched ({type(e).__name__}); it is reported as not covered.")
        return None
    finally:
        z.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)
    return path


# ------------------------------------------------------------------ roads -> pieces
def metres(xy):
    """Distance along a line of lon/lat points, in metres, from its start (good to about 0.3%)."""
    lat = np.radians((xy[1:, 1] + xy[:-1, 1]) / 2)
    dx = np.diff(xy[:, 0]) * 111320 * np.cos(lat)
    dy = np.diff(xy[:, 1]) * 111132
    return np.concatenate([[0.0], np.cumsum(np.hypot(dx, dy))])


def bearing(a, b):
    dx = (b[0] - a[0]) * math.cos(math.radians(a[1]))
    return math.degrees(math.atan2(dx, b[1] - a[1])) % 360


def parse_rows(rows):
    """Overture road records (dicts, geometry as WKB or shapely) -> the arrays Net is made of."""
    seg, piece, bans = [], [], []
    ends = []                                            # bearings: leaving a, arriving b (forward direction)
    points = []
    for r in rows:
        g = r["geometry"]
        xy = shapely.get_coordinates(shapely.from_wkb(g) if isinstance(g, bytes) else g)
        cum = metres(xy)
        total = cum[-1]
        cons = {}
        for c in r["connectors"] or []:
            cons.setdefault(round(c["at"], 9), c["connector_id"])
        if total <= 0 or len(cons) < 2:
            continue
        s = len(seg)
        name = (r.get("names") or {}).get("primary") or ""
        cls = CLASSES.index(r["class"])
        dest = [(d["from_connector_id"], (d.get("when") or {}).get("heading"), d["to_segment_id"], d.get("final_heading"),
                 [x["value"] for x in d["labels"] or []]) for d in r.get("destinations") or []]
        deck = [(lo * total, hi * total, "is_tunnel" in f["values"]) for f in r.get("road_flags") or []
                if {"is_bridge", "is_tunnel"} & set(f["values"] or []) for lo, hi in [f.get("between") or (0, 1)]]
        seg.append({"id": r["id"], "name": name, "link": r.get("subclass") == "link", "dest": dest, "deck": deck})
        points.append(xy)
        for heading, sequence, final in turn_bans(r.get("prohibited_transitions")):
            bans.append((key64(r["id"]), heading, [(key64(c), key64(t)) for c, t in sequence], final))
        ats = sorted(cons)
        for a, b in zip(ats, ats[1:]):
            mid = (a + b) / 2
            numbers = shields(r.get("routes"), mid)
            flags = {v for f in r.get("road_flags") or [] if _covers(f.get("between"), mid) for v in f["values"] or []}
            surface = next((x["value"] for x in r.get("road_surface") or [] if _covers(x.get("between"), mid)), None)
            # "Under construction" marks both roads not yet built and open roads with works on them. A road with a
            # speed limit or a number is in use, so it stays open and the route says there are works.
            fwd, back = (mean_limit(r.get("speed_limits"), h, a, b) for h in ("forward", "backward"))
            works = "is_under_construction" in flags
            closed = "is_abandoned" in flags or (works and not (fwd or back or numbers))
            piece.append((s, key64(cons[a]), key64(cons[b]), a * total, b * total, cls,
                          fwd, back,
                          CLOSED if closed else strictest(r.get("access_restrictions"), "forward", a, b),
                          CLOSED if closed else strictest(r.get("access_restrictions"), "backward", a, b),
                          surface in UNPAVED, works,
                          is_interstate(numbers, name), "; ".join(numbers)))
            # directions over the first and last 20 m, so a kink at a junction does not mislead
            pa, pa2 = _at(xy, cum, a * total), _at(xy, cum, min(a * total + 20, b * total))
            pb2, pb = _at(xy, cum, max(b * total - 20, a * total)), _at(xy, cum, b * total)
            m = _at(xy, cum, mid * total)
            ends.append((bearing(pa, pa2), bearing(pb2, pb), *m))
    return {"seg": seg, "piece": piece, "ends": ends, "points": points, "bans": bans}


def _at(xy, cum, d):
    return float(np.interp(d, cum, xy[:, 0])), float(np.interp(d, cum, xy[:, 1]))


PIECE = np.dtype([("seg", "i4"), ("a", "u8"), ("b", "u8"), ("from_m", "f8"), ("to_m", "f8"), ("cls", "i1"),
                  ("mph_f", "f4"), ("mph_b", "f4"), ("acc_f", "i1"), ("acc_b", "i1"),
                  ("unpaved", "?"), ("works", "?"), ("interstate", "?"), ("ref", "i4"), ("out", "f4"), ("in", "f4"), ("lon", "f8"),
                  ("lat", "f8")])


def parse_cell(path):
    """One cell's roads as arrays, kept beside the download so the slow reading is done once."""
    import pyarrow.parquet as pq
    out = path.with_name(f"{path.stem}.v{FORMAT}.npz")
    if not out.exists():
        parts = [parse_rows(b.to_pylist()) for b in pq.ParquetFile(path).iter_batches(20000)]
        pack(parts, out)
    return out


def pack(parts, out):
    refs, seg, bans, points, rows = {"": 0}, [], [], [], []
    for p in parts:
        base = len(seg)
        rows += [(base + r[0], *r[1:-1], refs.setdefault(r[-1], len(refs)), *e) for r, e in zip(p["piece"], p["ends"])]
        seg += p["seg"]
        points += p["points"]
        bans += p["bans"]
    P = np.array(rows, dtype=PIECE)
    count = np.array([len(x) for x in points] or [0])
    text = json.dumps({"refs": list(refs), "name": [s["name"] for s in seg], "dest": {i: s["dest"] for i, s in enumerate(seg) if s["dest"]},
                       "deck": {i: s["deck"] for i, s in enumerate(seg) if s["deck"]},
                       "bans": bans})
    tmp = out.with_name(out.name + ".part")
    with open(tmp, "wb") as f:
        np.savez_compressed(f, piece=P, sid=np.array([key64(s["id"]) for s in seg], dtype="u8"),
                            link=np.array([s["link"] for s in seg], dtype=bool), count=count,
                            xy=np.concatenate(points) if points else np.zeros((0, 2)),
                            text=np.frombuffer(text.encode(), dtype="u1"))
    tmp.replace(out)


# ------------------------------------------------------------------ cells -> one network
@dataclass
class Net:
    """Pieces of road and their junctions. Direction d of piece p is the number 2p (as drawn) or 2p+1 (backward)."""
    piece: np.ndarray
    a: np.ndarray                                        # junction numbers at each end
    b: np.ndarray
    sid: np.ndarray                                      # each road's id
    link: np.ndarray                                     # each road: is it a ramp
    name: list
    refs: list
    dest: dict                                           # road -> what its signs say
    deck: dict                                           # road -> its bridges and tunnels [(from metres, to, tunnel?)]
    start: np.ndarray                                    # where each road's points begin in xy
    xy: np.ndarray
    ban_from: np.ndarray                                 # banned turns, as pairs of directions, sorted
    ban_to: np.ndarray
    long_bans: list = field(default_factory=list)        # bans over three or more roads, as lists of directions
    unread_bans: int = 0

    @property
    def length(self):
        return self.piece["to_m"] - self.piece["from_m"]

    def line(self, d):
        """The points of one direction of one piece."""
        p = self.piece[d >> 1]
        xy = self.xy[self.start[p["seg"]]:self.start[p["seg"] + 1]]
        cum = metres(xy)
        a, b = p["from_m"], p["to_m"]
        extra = [x for lo, hi, _ in self.deck.get(int(p["seg"]), ()) for x in (lo, hi) if a < x < b]      # a point at each bridge end
        at = np.unique(np.concatenate([[a, b], cum[(cum > a + 0.01) & (cum < b - 0.01)], extra]))
        out = np.column_stack([np.interp(at, cum, xy[:, 0]), np.interp(at, cum, xy[:, 1])])
        return out[::-1] if d & 1 else out


def join(files):
    """The cells' networks as one. A road that lies in two cells is in both files: one copy is kept."""
    P, sid, link, name, dest, deck, refs, counts, xys, bans = [], [], [], [], {}, {}, {"": 0}, [], [], []
    seen, base = np.array([], dtype="u8"), 0
    for path in files:
        z = np.load(path)
        text = json.loads(bytes(z["text"]).decode())
        s = z["sid"]
        fresh = ~np.isin(s, seen)
        first = np.zeros(len(s), bool)
        first[np.unique(s, return_index=True)[1]] = True
        fresh &= first
        new = np.full(len(s), -1)
        new[fresh] = base + np.arange(fresh.sum())
        p = z["piece"]
        p = p[fresh[p["seg"]]] if len(p) else p
        p["ref"] = np.array([refs.setdefault(r, len(refs)) for r in text["refs"]])[p["ref"]]
        p["seg"] = new[p["seg"]]
        P.append(p)
        sid.append(s[fresh])
        link.append(z["link"][fresh])
        name += [n for n, k in zip(text["name"], fresh) if k]
        dest |= {int(new[int(i)]): v for i, v in text["dest"].items() if new[int(i)] >= 0}
        deck |= {int(new[int(i)]): v for i, v in text["deck"].items() if new[int(i)] >= 0}
        count = z["count"][:len(s)]
        xys.append(z["xy"][np.repeat(fresh, count)])
        counts.append(count[fresh])
        bans += text["bans"]
        seen = np.concatenate([seen, s[fresh]])
        base += int(fresh.sum())
    P, sid = np.concatenate(P), np.concatenate(sid)
    nodes, ab = np.unique(np.concatenate([P["a"], P["b"]]), return_inverse=True)
    a, b = ab[:len(P)].astype("i4"), ab[len(P):].astype("i4")
    net = Net(P, a, b, sid, np.concatenate(link), name, list(refs), dest, deck,
              np.concatenate([[0], np.cumsum(np.concatenate(counts))]), np.concatenate(xys),
              np.array([], "i8"), np.array([], "i8"))
    _bans(net, bans, nodes)
    return net


def _bans(net, bans, nodes):
    """Turn "from this road, at this junction, into that road" into pairs of directions."""
    road = {int(s): i for i, s in enumerate(net.sid)}
    first = np.searchsorted(net.piece["seg"], np.arange(len(net.sid) + 1)) if (np.diff(net.piece["seg"]) >= 0).all() else None
    assert first is not None, "pieces must be in road order"

    def meet(s, node, arriving, heading):
        """The directions along road s that arrive at (or leave from) a junction."""
        out = []
        for p in range(first[s], first[s + 1]):
            if heading != "backward" and (net.b if arriving else net.a)[p] == node:
                out.append(2 * p)
            if heading != "forward" and (net.a if arriving else net.b)[p] == node:
                out.append(2 * p + 1)
        return out
    pairs, seen = set(), set()
    for start, heading, sequence, final in bans:
        tag = (start, heading, tuple(map(tuple, sequence)), final)
        if tag in seen:
            continue
        seen.add(tag)
        s = road.get(start)
        way = [(int(np.searchsorted(nodes, np.uint64(c))), road.get(t)) for c, t in sequence]
        # a road outside the cells, or of a class left out, cannot be driven on here anyway
        if s is None or any(t is None or n >= len(nodes) or nodes[n] != np.uint64(c) for (n, t), (c, _) in zip(way, sequence)):
            continue
        frm = meet(s, way[0][0], True, heading)
        if len(way) == 1:
            pairs |= {(f, t) for f in frm for t in meet(way[0][1], way[0][0], False, final) if f >> 1 != t >> 1 or f != t}
        else:
            last = [(f, t) for f in meet(way[-2][1], way[-1][0], True, None) for t in meet(way[-1][1], way[-1][0], False, final)]
            if frm and last:
                net.long_bans.append((frm, [t for _, t in way[:-1]], last))
            else:
                net.unread_bans += 1
    pairs = np.array(sorted(pairs), dtype="i8").reshape(-1, 2)
    net.ban_from, net.ban_to = pairs[:, 0], pairs[:, 1]
