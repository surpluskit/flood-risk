"""How complete is everything? The data library for each state, and the data and model run for each area.

    python scripts/completeness.py

Reads only what is on this computer: nothing is downloaded or changed. What counts as complete comes from
the download's own rules (scripts/download_library.py), so the two cannot disagree.

A part's figure is the share of its files that are here. A state's or area's overall figure is the plain
average of its parts. Figures are rounded down, so 100% always means nothing is missing.
"""
import json
import math
import sys
import tomllib
from functools import cache
from pathlib import Path

import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library as lib
from scripts import download_library as dl
from scripts import run_locale

ROOT = Path(__file__).resolve().parents[1]
RAIN_KM = 50                                             # HISTORY_RAIN_RADIUS_KM in floodrisk/config.py
LABELS = {"names": "Place names", "boundaries": "Boundaries", "streams": "Streams and lakes",
          "gauges": "Stream gauges", "bridges": "Bridges", "penndot": "PennDOT culverts", "land_cover": "Land cover",
          "rain_snow": "Rain and snow", "elevation": "Elevation", "buildings_roads": "Buildings and roads",
          "soils": "Soils"}


@cache
def here(folder):
    """The names of the files in one library folder (listed once: asking file by file is slow in Docker)."""
    path = lib.DIR / folder
    return {p.name for p in path.iterdir()} if path.is_dir() else set()


def count(wanted):
    """(files here, files wanted) for a list of (folder, file name)."""
    wanted = set(wanted)
    return sum(name in here(folder) for folder, name in wanted), len(wanted)


@cache
def gauges_in(cell):
    """The gauges with a flood record in a cell's saved list: (site, lat, lon)."""
    if f"{cell}.rdb.gz" not in here("gauges/peaks_daily"):
        return ()
    head, _, lines = lib.rdb_rows(lib.read_gz(lib.DIR / "gauges" / "peaks_daily" / f"{cell}.rdb.gz"))
    if not head:
        return ()
    k = {n: i for i, n in enumerate(head.split("\t"))}
    rows = (l.split("\t") for l in lines)
    return tuple({(v[k["site_no"]], float(v[k["dec_lat_va"]]), float(v[k["dec_long_va"]]))
                  for v in rows if v[k["data_type_cd"]] == "pk"})


def gauge_files(cells, box=None):
    files = [(f"gauges/{which}", f"{c}.rdb.gz") for c in cells for which in ("peaks_daily", "active")]
    for site, lat, lon in (g for c in cells for g in gauges_in(c)):
        if box is None or (box[1] <= lat <= box[3] and box[0] <= lon <= box[2]):
            files += [(f"gauges/{which}", f"{site}.rdb.gz") for which in ("details", "peaks", "daily")]
    return files


@cache
def rain_gauges():
    """The rain and snow gauges the library keeps, (id, lat, lon); None if NOAA's list is not here yet."""
    if "ghcnd-inventory.txt.gz" not in here("rain_snow"):
        return None
    return tuple(dl.rain_candidates(lib.read_gz(lib.DIR / "rain_snow" / "ghcnd-inventory.txt.gz")))


def rain(inside):
    gauges = rain_gauges()
    return (0, 1) if gauges is None else count(("rain_snow", f"{s}.csv.gz") for s, la, lo in gauges if inside(la, lo))


@cache
def no_tile():
    """Terrain squares USGS has nothing for (open sea, Canada): absent although that part finished."""
    states = [s for s in lib.manifest().get("elevation", {}).get("states", []) if lib.state_outline(s) is not None]
    cells = dl.Region(states).cells(dl.WIDE_DEG) if states else []
    return {c for c in cells if f"USGS_13_{c}.tif" not in here("elevation")}


def elevation(cells):
    return count(("elevation", f"USGS_13_{c}.tif") for c in cells if c not in no_tile())


def land_cover(tiles):
    return count(("land_cover", lib.COVER_URL.format(t=t).rsplit("/", 1)[-1]) for t in tiles)


def buildings_roads(cells):
    """The fullest release, as an area is served from one release only."""
    base = lib.DIR / "buildings_roads"
    releases = [p.name for p in base.iterdir() if p.is_dir()] if base.is_dir() else []
    return max((count((f"buildings_roads/{r}/{kind}", f"{c}.parquet") for kind in ("buildings", "roads") for c in cells)
                for r in releases), default=(0, 2 * len(cells)))


def penndot(cells):
    return count((folder, f"{c}.geojson.gz") for folder in dl.FOLDERS["penndot"] for c in cells)


def soils(squares):
    return count(("soils", f"{x:.1f}_{y:.1f}.json.gz") for x, y in squares)


def state_parts(st):
    """{part: (files here, files wanted)} for one state."""
    got = {"names": count([("names", f"{st}.zip")]), "boundaries": count([("boundaries", f"{st}.gpkg")]),
           "streams": count([("streams", f"{st}.gpkg")])}
    if lib.state_outline(st) is None:                    # without its outline nothing else can be worked out
        return got | {p: (0, 1) for p in dl.PARTS if p not in got and (p != "penndot" or st == "PA")}
    region = dl.Region([st])
    wide, cells = region.cells(dl.WIDE_DEG), region.cells()
    area = region.all.buffer(dl.WIDE_DEG)
    shapely.prepare(area)
    got |= {"gauges": count(gauge_files(wide)), "bridges": count(("bridges", f"{c}.csv") for c in cells),
            "land_cover": land_cover(region.cover_tiles()),
            "rain_snow": rain(lambda la, lo: shapely.contains_xy(area, lo, la)),
            "elevation": elevation(wide), "buildings_roads": buildings_roads(cells), "soils": soils(region.soil_squares())}
    if st == "PA":
        got["penndot"] = penndot(cells)
    return got


def area_parts(d, derived):
    """{part: (files here, files wanted)} for one area: what its steps look for in the library."""
    box = d["bbox"]
    terrain = derived.get("terrain_bbox", box)
    history = derived.get("history_bbox", terrain)
    ref = d["reference_point"]
    cells = lib.cells_of(box)
    outlines = [o.buffer(0.0005) for o in map(lib.state_outline, (p.stem for p in lib.nhd_files())) if o is not None]
    streams = bool(outlines) and shapely.union_all(outlines).covers(shapely.box(*box))      # as lib.nhd() asks

    def near(lat, lon):
        dx = math.radians(lon - ref["lon"]) * math.cos(math.radians(ref["lat"]))
        return 6371 * math.hypot(math.radians(lat - ref["lat"]), dx) <= RAIN_KM
    got = {"streams": (int(streams), 1), "gauges": count(gauge_files(lib.cells_of(history), history)),
           "land_cover": land_cover(dl.cover_tiles_of(terrain)), "rain_snow": rain(near),
           "elevation": elevation(lib.cells_of(terrain)), "buildings_roads": buildings_roads(cells),
           "soils": soils(dl.soil_squares_of(terrain))}
    if d.get("state_data", {}).get("source") == "penndot":
        got["penndot"] = penndot(cells)
    else:
        got["bridges"] = count(("bridges", f"{c}.csv") for c in cells)
    return got


def percent(have, want):
    return 100 * have // want if want else 100


def overall(parts):
    shares = [100 * h / w if w else 100 for h, w in parts.values()]
    return math.floor(sum(shares) / len(shares) + 1e-9)


def show_states():
    states = list(dl.STATES)
    got = {s: state_parts(s) for s in states}
    print("DATA DOWNLOAD, BY STATE\n")
    print(f"  {'':<20}" + "".join(f"{s:>7}" for s in states))
    for p in dl.PARTS:
        print(f"  {LABELS[p]:<20}" + "".join(f"{f'{percent(*got[s][p])}%' if p in got[s] else '-':>7}" for s in states))
    print(f"  {'OVERALL':<20}" + "".join(f"{f'{overall(got[s])}%':>7}" for s in states))
    short = [LABELS[p] for p in dl.PARTS if any(p in got[s] and got[s][p][0] < got[s][p][1] for s in states)]
    print(f"\n  Not complete: {', '.join(short)}. 'Download the source data' in the menu fetches what is missing." if short else
          "\n  Everything is downloaded.")


def show_areas():
    print("\n\nTOWNS AND AREAS\n")
    print(f"  {'':<32}{'Data on PC':>11}{'Model run':>11}   Status")
    notes = []
    for path in sorted((ROOT / "locales").glob("*.toml")):
        d = tomllib.loads(path.read_text(encoding="utf-8"))
        settings = ROOT / d.get("outputs", {}).get("processed", f"data/locales/{d['name']}/processed") / "locale_settings.json"
        derived = (json.loads(settings.read_text()) if settings.exists() else {}) | d.get("derived", {})
        parts = area_parts(d, derived)
        done, of, state = run_locale.progress(d)
        print(f"  {d['place'][:31]:<32}{f'{overall(parts)}%':>11}{f'{percent(done, of)}%':>11}   {state}")
        short = [f"{LABELS[p]} {percent(*n)}%" for p, n in parts.items() if n[0] < n[1]]
        if short:
            notes.append(f"  {d['place']}: {', '.join(short)}")
    if notes:
        print("\n  Data not (all) on this PC:")
        print("\n".join(notes))
        print("  An area can still be run, and finished, without it: a run fetches what it needs from the internet.")


if __name__ == "__main__":
    if lib.active():
        show_states()
    else:
        print("The data library has not been started: 'Download the source data' in the menu starts it.")
    show_areas()
