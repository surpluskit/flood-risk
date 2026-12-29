"""Routes between places: the best direct way and a "bug-out" way, both directions, with a flood screen.

Reads routes/my_routes.toml (copy routes/example.toml) and writes to routes/results:

  index.html        one map page with every route: distance, drive time, turn list, places to look at for floods
  gpx/*.gpx         each route for a GPS or phone app
  summary.csv       one line per route
  routes.json       everything on the page, as data

  direct    the quickest legal way for a car
  bug-out   the quickest that keeps off interstates and out of cities and large towns as far as it can
  ferry     for places on an island: the bug-out way with a car ferry instead of the land exits

Private by design: places, routes and results stay on this PC. What is fetched (roads, state maps, FEMA zones,
bridges) is asked for by whole state or whole one-degree cell. The page's background map is off until you turn it on.

It is a screen, not live road conditions, and not advice for an emergency. See floodrisk/routing.py for how drive
times and turns are worked out, and floodrisk/corridor.py for what the flood screen can't see.

Run:  python scripts/routes.py [--settings FILE] [--out FOLDER] [--no-flood]
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import time
import tomllib
import zipfile
from datetime import date
from multiprocessing import Pool
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import requests
import shapely

from floodrisk import corridor, library, roadnet, routing, runlog, towns
from floodrisk.roadnet import MILE

CACHE = Path(os.environ.get("FLOODRISK_ROUTES_CACHE") or ROOT / "data" / "routes_cache")
MODELS = Path(os.environ.get("FLOODRISK_MODELS") or ROOT)            # where the finished town models are
SETTINGS = ROOT / "routes" / "my_routes.toml"
TEMPLATE = ROOT / "floodrisk" / "routes_template.html"
LEAFLET_URL = "https://registry.npmjs.org/leaflet/-/leaflet-1.9.4.tgz"
LEAFLET_SHA256 = "84c65a256e50657896f54c33bd857b6849ebe94c817803be818bf32a3dde0b77"
RULES = {"city_people": 50000, "town_people": 10000, "interstate_factor": 20.0, "city_factor": 6.0, "town_factor": 3.0,
         "unpaved_factor": 2.0, "turn_seconds": 45.0}
KINDS = {"direct": "Best direct route", "bugout": "Bug-out route"}


def read_settings(path):
    if not path.exists():
        sys.exit(f"There is no {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}. Copy routes/example.toml "
                 "to routes/my_routes.toml, put your places in it, and run this again.")
    s = tomllib.loads(path.read_text(encoding="utf-8"))
    places = s.get("places", {})
    for p in s.get("pairs", []):
        for e in p["ends"]:
            if e not in places:
                sys.exit(f'The settings name a place "{e}" that has no [places.{e}] block.')
    if not s.get("pairs"):
        sys.exit("The settings have no [[pairs]] to work out.")
    s["bug_out"] = RULES | s.get("bug_out", {})
    s["flood"] = {"waterways_within_miles": 1.0} | s.get("flood", {})
    s["data"] = {"states": ["PA", "NY", "NJ", "CT", "MA", "VT"]} | s.get("data", {})
    return s


def town_point(text):
    """A town's position from the library's USGS names file: "Tafton, PA" -> (lon, lat)."""
    town, _, state = (t.strip() for t in text.rpartition(",")) if "," in text else (text, "", "")
    path = library.DIR / "names" / f"{state}.zip"
    if not path.exists():
        sys.exit(f'"{text}" needs the USGS names for {state or "its state"} in the data library. Give lon and lat instead.')
    with zipfile.ZipFile(path) as z:
        rows = csv.DictReader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.endswith(".txt"))), "utf-8-sig"), delimiter="|")
        for r in rows:
            if r["feature_class"] == "Populated Place" and r["feature_name"].lower() == town.lower():
                return float(r["prim_long_dec"]), float(r["prim_lat_dec"])
    sys.exit(f'No place called "{town}" in the USGS names for {state}. Give lon and lat instead.')


def locate(places):
    """A rough point for each place, enough to choose the cells to load."""
    return {k: (p["lon"], p["lat"]) if "lon" in p else town_point(p["near"]) for k, p in places.items()}


def stops(router, places, rough):
    out = {}
    for k, p in places.items():
        if p.get("street"):
            town, _, state = (t.strip() for t in p.get("near", "").rpartition(","))
            edge = towns.place(CACHE, town, state) if town else None
            miles = p.get("within_miles", 5)
            stop, count, length, inside = router.street_middle(p["street"], *rough[k], miles * MILE, edge)
            note = f"the middle of {p['street']}, which is {length / MILE:.1f} miles long (no house numbers in the data)"
            if count > 1:
                note += f"; {count} streets of that name are within {miles} miles, and the one {'inside' if inside else 'nearest to'} {town or 'the point'} is used"
        else:
            stop, note = router.snap(*rough[k]), "the nearest road to the point given"
        out[k] = stop, note
        print(f"  {p['name']}: {note}")
    return out


def leaflet():
    path = CACHE / "leaflet-1.9.4.tgz"
    if not path.exists():
        r = requests.get(LEAFLET_URL, timeout=60)
        r.raise_for_status()
        library.write(path, r.content)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != LEAFLET_SHA256:
        path.unlink()
        sys.exit("The map library that was downloaded is not the expected one. Run this again.")
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        read = lambda n: t.extractfile(f"package/{n}").read().decode()
        return read("dist/leaflet.js"), read("dist/leaflet.css"), read("LICENSE")


# ------------------------------------------------------------------ one route as data
def describe(route, places_near, ends, screen, coverage):
    """A finished route as plain data for the page, the GPX file and the table."""
    P = route.net.piece
    inside = {i for s in ends for i in places_near.at(s.lon, s.lat)}
    touched = places_near.touched(route, inside)
    simple = shapely.get_coordinates(shapely.simplify(shapely.LineString(route.xy), 0.00004))
    broken = route.breaks_rules()
    if broken:                                           # the search makes this impossible; never publish it if not
        raise RuntimeError(f"a route breaks the road rules: {broken[:3]}")
    x = P["interstate"][route.p]
    ramps = route.link
    names, seen = [], set()
    for i in np.flatnonzero(x):
        for s in route.net.refs[P["ref"][route.p[i]]].split("; "):
            if s.startswith("I-") and s not in seen:
                seen.add(s)
                names.append(s)
    out = {"miles": round(route.miles, 1), "minutes": round(route.minutes), "interstate_miles": round(route.miles_where(P["interstate"]), 1),
           "interstates": names, "freeway_miles": round(route.miles_where(P["cls"] == 0), 1),
           "works": sorted({round(float(route.begin[i]) / MILE) for i in np.flatnonzero(P["works"][route.p])}),
           "unpaved_miles": round(route.miles_where(P["unpaved"]), 1),
           "limit_known": round(100 * float(route.metres[(np.where(np.array(route.path) & 1, P["mph_b"][route.p], P["mph_f"][route.p]) > 0)].sum() / route.metres.sum())),
           "towns": [list(t[:4]) + [bool(t[4]), "city" if t[2] >= places_near.city_people else "large town"] for t in touched],
           "line": [[round(b, 5), round(a, 5)] for a, b in simple.tolist()], "turns": route.turns(),
           "ramps": int((np.diff(ramps.astype(int)) == 1).sum())}
    out["edge_miles"] = coverage(route)
    if screen is not None:
        out["flood"] = screen(route)
    return out


def near_edge(cells):
    """How close a route comes to roads that were not loaded, as miles of route within 5 km of the edge."""
    loaded = shapely.union_all([shapely.box(*library.cell_box(c)) for c in cells]).buffer(1e-9)

    def miles(route):
        mid = (route.xy[1:] + route.xy[:-1]) / 2
        d = shapely.distance(loaded.boundary, shapely.points(mid))
        return round(float(np.diff(route.at)[d < 0.05].sum()) / MILE, 1)
    return miles


def gpx(name, legs):
    """A GPX 1.1 file: the track, with the turns and flagged places as waypoints."""
    e = lambda s: escape(str(s))
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="flood-risk routes" xmlns="http://www.topografix.com/GPX/1/1">',
           f"<metadata><name>{e(name)}</name><desc>Screening tool: not live road conditions. Roads (c) OpenStreetMap contributors, "
           "Overture Maps Foundation (ODbL).</desc></metadata>"]
    for leg in legs:
        for f in leg.get("flood", {}).get("flags", []):
            label = ("High" if f["level"] == 2 else "Look") + f": mile {f['mile'] + leg['offset']:.1f} {f['water'] or f['road']}"
            out.append(f'<wpt lat="{f["lat"]}" lon="{f["lon"]}"><name>{e(label)}</name><desc>{e("; ".join(f["why"]))}</desc>'
                       "<sym>Flag, Red</sym><type>Flood check</type></wpt>")
    out.append(f"<trk><name>{e(name)}</name>")
    for leg in legs:
        out.append("<trkseg>" + "".join(f'<trkpt lat="{a}" lon="{b}"/>' for a, b in leg["line"]) + "</trkseg>")
    out.append("</trk>")
    out.append(f"<rte><name>{e(name)}: turns</name>")
    for leg in legs:
        out += [f'<rtept lat="{t["lat"]:.5f}" lon="{t["lon"]:.5f}"><name>{e("mile %.1f" % (t["mile"] + leg["offset"]))}</name><desc>{e(t["text"])}</desc></rtept>'
                for t in leg["turns"]]
    out.append("</rte></gpx>\n")
    return "\n".join(out)


def background(states_outline, places_near, box):
    """What the page draws when the online background is off: state lines, and cities and large towns."""
    w, s, e, n = box
    area = shapely.box(w - 2, s - 1, e + 2, n + 1)
    rings = []
    for g in states_outline:
        g = shapely.simplify(shapely.intersection(g, area), 0.002)
        for part in shapely.get_parts(g):
            if part.geom_type == "Polygon" and part.area > 2e-5:
                rings.append([[round(b, 4), round(a, 4)] for a, b in part.exterior.coords])
    marks = []
    for i, g in enumerate(places_near.outline):
        if g.intersects(area):
            c = g.representative_point()
            shape = shapely.simplify(g, 0.001)
            marks.append({"name": places_near.name[i], "people": int(places_near.people[i]), "at": [round(c.y, 4), round(c.x, 4)],
                          "rings": [[[round(b, 4), round(a, 4)] for a, b in q.exterior.coords] for q in shapely.get_parts(shape)
                                    if q.geom_type == "Polygon" and q.area > 1e-6]})
    return {"states": rings, "towns": marks}


def main():
    runlog.start(skip=("-h", "--help"))                  # keeps a copy of everything shown, in logs/ (never on GitHub)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--settings", type=Path, default=SETTINGS)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--no-flood", action="store_true", help="routes only, without the flood screen")
    a = ap.parse_args()
    S = read_settings(a.settings.resolve())
    mine = a.settings.resolve() == SETTINGS
    out = (a.out or ROOT / "routes" / "results" / ("" if mine else a.settings.stem)).resolve()
    t0 = time.time()
    places, rules = S["places"], S["bug_out"]
    rough = locate(places)
    ferries = S.get("ferries", [])
    pairs = [tuple(p["ends"]) for p in S["pairs"]]
    legs = [(rough[x], rough[y]) for x, y in pairs]
    for f in ferries:                                    # the roads to each side of a ferry
        near, far = ((f[k]["lon"], f[k]["lat"]) for k in ("near_side", "far_side"))
        for x, y in pairs:
            for i, j in ((x, y), (y, x)):
                if i in f["from_places"] and j not in f["from_places"]:
                    legs += [(rough[i], near), (far, rough[j])]
    cells = routing.cells_for(legs)
    try:
        files, release = roadnet.fetch_cells(CACHE, cells)
    except (RuntimeError, OSError) as e:                 # no roads, no route: say so rather than guess
        sys.exit(f"The road data could not be fetched: {e}\nWhat did arrive is kept. Run this again later.")
    with Pool(min(3, len(files))) as pool:
        parsed = pool.map(roadnet.parse_cell, files.values(), chunksize=1)
    net = roadnet.join(parsed)
    print(f"Road network: {len(net.sid):,} roads, {len(net.piece):,} pieces, {len(net.ban_from):,} banned turns "
          f"({time.time() - t0:.0f} s)", flush=True)
    router = routing.Router(net)
    near, unread = towns.load(CACHE, S["data"]["states"], rules["town_people"], rules["city_people"])
    factor = routing.reluctance(net, rules, near.crowd(net.piece["lon"], net.piece["lat"]))
    ends = stops(router, places, rough)
    coverage = near_edge(cells)

    screen = None
    if not a.no_flood:
        water = corridor.Waterways(CACHE, S["data"]["states"])
        fema, nbi = corridor.Fema(CACHE), corridor.Bridges(CACHE)
        areas = corridor.modelled_areas(MODELS)
        limit = S["flood"]["waterways_within_miles"]
        screen = lambda r: corridor.screen(r, water, fema, nbi, areas, limit)

    def leg(x, y, f, trip):
        r = router.route(x, y, f, 5 if f is None else rules["turn_seconds"])
        return None if r is None else describe(r, near, [ends[k][0] for k in trip], screen, coverage)

    routes = []

    def add(x, y, kind, title, parts, extra=None):
        offset = 0.0
        for p in parts:
            p["offset"] = round(offset, 1)
            offset += p["miles"] + p.get("sea_after", 0)
        routes.append({"from": x, "to": y, "kind": kind, "title": title, "legs": parts} | (extra or {}))
        print(f"  {places[x]['name']} to {places[y]['name']}, {title.lower()}: {sum(p['miles'] for p in parts):.0f} miles, "
              f"{(sum(p['minutes'] for p in parts) + (extra or {}).get('sea_minutes', 0)) / 60:.1f} hours ({time.time() - t0:.0f} s)", flush=True)

    ports = {}
    for i, f in enumerate(ferries):
        for side in ("near_side", "far_side"):
            ports[i, side] = router.snap(f[side]["lon"], f[side]["lat"])
    for x, y in [q for p in pairs for q in (p, p[::-1])]:
        for kind, title in KINDS.items():
            part = leg(ends[x][0], ends[y][0], factor if kind == "bugout" else None, (x, y))
            if part is None:
                print(f"  NOTE: no legal way found from {places[x]['name']} to {places[y]['name']} ({title.lower()})")
                continue
            add(x, y, kind, title, [part])
        for i, f in enumerate(ferries):
            home = x in f["from_places"]
            if home == (y in f["from_places"]):
                continue
            sides = ("near_side", "far_side") if home else ("far_side", "near_side")
            parts = [leg(ends[x][0], ports[i, sides[0]], factor, (x, y)), leg(ports[i, sides[1]], ends[y][0], factor, (x, y))]
            if None in parts:
                print(f"  NOTE: no legal way found by the {f['name']} ferry")
                continue
            for p, s in zip(parts, sides):
                if s == sides[0]:
                    p["turns"][-1]["text"] = f"Arrive at the ferry terminal, {f[s]['name']}"
                else:
                    p["turns"][0]["text"] = f"Off the ferry at {f[s]['name']}. " + p["turns"][0]["text"]
            add(x, y, "ferry", f"Bug-out by ferry: {f[sides[0]]['name']} to {f[sides[1]]['name']}", parts,
                {"sea_minutes": f["crossing_minutes"] + f["boarding_minutes"], "crossing": f["crossing_minutes"],
                 "boarding": f["boarding_minutes"], "sea": [[f[s]["lat"], f[s]["lon"]] for s in sides]})

    out.mkdir(parents=True, exist_ok=True)
    (out / "gpx").mkdir(exist_ok=True)
    for old in (out / "gpx").glob("*.gpx"):
        old.unlink()
    slug = lambda t: re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")
    table = []
    for r in routes:
        x, y = places[r["from"]]["name"], places[r["to"]]["name"]
        r["gpx"] = f"gpx/{slug(x)}_to_{slug(y)}_{slug(r['title'].replace('Best direct route', 'direct').replace('Bug-out route', 'bug-out'))}.gpx"
        (out / r["gpx"]).write_text(gpx(f"{x} to {y}: {r['title']}", r["legs"]), encoding="utf-8")
        flags = [f for p in r["legs"] for f in p.get("flood", {}).get("flags", [])]
        miles, inter = sum(p["miles"] for p in r["legs"]), sum(p["interstate_miles"] for p in r["legs"])
        towns_met = [t for p in r["legs"] for t in p["towns"] if not t[4]]
        table.append({"from": x, "to": y, "route": r["title"], "miles": round(miles, 1),
                      "hours": round((sum(p["minutes"] for p in r["legs"]) + r.get("sea_minutes", 0)) / 60, 2),
                      "interstate_miles": round(inter, 1), "interstate_percent": round(100 * inter / miles),
                      "cities": "; ".join(f"{t[0]} {t[3]} mi" for t in towns_met if t[5] == "city"),
                      "large_towns": "; ".join(f"{t[0]} {t[3]} mi" for t in towns_met if t[5] != "city"),
                      "flagged": len(flags), "flagged_high": sum(f["level"] == 2 for f in flags),
                      "stream_crossings": sum(p.get("flood", {}).get("crossings", {}).get("all", 0) for p in r["legs"]),
                      "unpaved_miles": round(sum(p["unpaved_miles"] for p in r["legs"]), 1),
                      "miles_near_edge_of_road_data": round(sum(p["edge_miles"] for p in r["legs"]), 1)})
    with open(out / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, table[0])
        w.writeheader()
        w.writerows(table)
    box = shapely.total_bounds(shapely.multipoints([(b, a) for r in routes for p in r["legs"] for a, b in p["line"]]))
    outlines = [o for o in (towns.outline(CACHE, st) for st in S["data"]["states"]) if o is not None]
    D = {"made": f"{date.today():%d %B %Y}", "release": release, "rules": rules, "flood": screen is not None,
         "limit": S["flood"]["waterways_within_miles"], "towns_missing": unread,
         "nbi": sorted(nbi.years) if screen else [], "states": S["data"]["states"],
         "places": {k: {"name": p["name"], "lat": ends[k][0].lat, "lon": ends[k][0].lon, "note": ends[k][1]} for k, p in places.items()
                    if any(k in q for q in pairs)},
         "routes": routes, "base": background(outlines, near, box)}
    (out / "routes.json").write_text(json.dumps(D), encoding="utf-8")
    write_page(D, out / "index.html")
    print(f"Done in {time.time() - t0:.0f} s. Open {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}/index.html")


def write_page(D, path):
    js, css, licence = leaflet()
    page = TEMPLATE.read_text(encoding="utf-8")
    data = json.dumps(D, separators=(",", ":")).replace("<", "\\u003c")
    for mark, text in (("/*LEAFLET_CSS*/", css), ("/*LEAFLET_LICENSE*/", licence.replace("*/", "")), ("/*LEAFLET_JS*/", js), ("/*DATA*/null", data)):
        assert mark in page, mark
        page = page.replace(mark, text, 1)
    path.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
