"""Fill the data library: download the source data for whole states and keep it on this computer.

    python scripts/download_library.py                      # PA, NY, NJ and CT, everything
    python scripts/download_library.py --states CT          # one state
    python scripts/download_library.py --only gauges soils  # some parts
    python scripts/download_library.py --plan               # say what would be downloaded, then stop
    python scripts/download_library.py --refresh rain_snow  # download a part again, for newer data

Safe to stop at any time and start again: it carries on where it left off, and every file is written
whole or not at all. One failed file does not stop the rest; failures are listed at the end, and
running it again retries them.

Parts, in the order they are fetched:
  names            place names (USGS GNIS), for "add an area" by town
  boundaries       state, county and township outlines (USGS)
  streams          streams and lakes (USGS NHD), one file per state
  gauges           stream gauges, yearly floods, daily flows (USGS). FIRST AMONG THE LIVE SERVICES,
                   because USGS switches them off on 22 February 2027
  bridges          National Bridge Inventory, with year built and inspection ratings
  penndot          Pennsylvania's culverts (sizes, condition, install dates where known) and bridges
  land_cover       ESA WorldCover
  rain_snow        daily rain and snow at every NOAA gauge with 10 or more years
  elevation        USGS 3DEP terrain: by far the biggest part
  buildings_roads  Overture Maps
  soils            the USDA soil map

Not kept, because each is one small question asked per area: NOAA Atlas 14 design storms, the
properties of each soil, watershed units, and the El Nino indices.
"""
import argparse
import json
import math
import shutil
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library as lib

STATES = {"PA": "Pennsylvania", "NY": "New_York", "NJ": "New_Jersey", "CT": "Connecticut"}
TNM = "https://prd-tnm.s3.amazonaws.com/StagedProducts"
PENNDOT = "https://gis.penndot.pa.gov/arcgis/rest/services/opendata"
PARTS = ["names", "boundaries", "streams", "gauges", "bridges", "penndot", "land_cover", "rain_snow", "elevation",
         "buildings_roads", "soils"]
# Room round the states. Water flows in from next door, so terrain, gauges and rain reach further out.
WIDE_DEG, SOIL_DEG = 0.3, 0.1
RAIN_MIN_YEARS = 10
FREE_GB = 45                         # stop unless this much disk is free for a full download

failures = []


def say(text):
    print(text, flush=True)


def attempt(label, job, tries=4):
    """Run one download, with retries. A failure is noted, not fatal."""
    for i in range(tries):
        try:
            return job()
        except Exception as err:                         # any network or server fault
            if i == tries - 1:
                failures.append(label)
                say(f"  FAILED {label}: {type(err).__name__}: {str(err)[:160]}")
                return None
            time.sleep(5 * 2 ** i)


def each(part, items, job, workers):
    """Run job(item) for every item, a few at a time, reporting progress. True if none failed."""
    before, done, t, last = len(failures), 0, time.time(), time.time()
    with ThreadPoolExecutor(workers) as pool:
        running = [pool.submit(attempt, f"{part}: {i}", lambda i=i: job(i)) for i in items]
        for f in as_completed(running):
            f.result()
            done += 1
            if time.time() - last > 30 or done == len(items):
                last = time.time()
                left = (last - t) / done * (len(items) - done) / 60
                say(f"  {part}: {done:,} of {len(items):,}" + (f", about {left:.0f} min left" if done < len(items) else ""))
    return len(failures) == before


def big_file(url, path):
    """Download a large file in pieces, carrying on from where an earlier try stopped."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    head = requests.head(url, timeout=60, allow_redirects=True)
    head.raise_for_status()
    size, tag = int(head.headers["Content-Length"]), head.headers.get("ETag", "")
    part, mark = path.with_name(path.name + ".part"), path.with_name(path.name + ".tag")
    if part.exists() and (not mark.exists() or mark.read_text() != tag or part.stat().st_size > size):
        part.unlink()                                    # the file changed online since: start again
    mark.write_text(tag)
    have = part.stat().st_size if part.exists() else 0
    if have < size:
        with requests.get(url, headers={"Range": f"bytes={have}-"} if have else {}, stream=True, timeout=120) as r:
            r.raise_for_status()
            if have and r.status_code != 206:
                have = 0
            with open(part, "ab" if have else "wb") as f:
                for block in r.iter_content(1 << 20):
                    f.write(block)
    if part.stat().st_size != size:
        raise OSError(f"got {part.stat().st_size:,} of {size:,} bytes")
    part.replace(path)
    mark.unlink(missing_ok=True)


# ------------------------------------------------------------------ the parts
def names(states):
    def job(st):
        big_file(f"{TNM}/GeographicNames/DomesticNames/DomesticNames_{st}_Text.zip", lib.DIR / "names" / f"{st}.zip")
    return each("names", states, job, 2)


def state_files(part, states, url):
    """One zipped USGS GeoPackage per state, kept unzipped as <part>/<state>.gpkg."""
    def job(st):
        out = lib.DIR / part / f"{st}.gpkg"
        if out.exists():
            return
        z = lib.DIR / part / f"{st}.zip"
        big_file(url.format(state=STATES[st]), z)
        tmp = out.with_name(out.name + ".part")
        with zipfile.ZipFile(z) as f:
            name = next(n for n in f.namelist() if n.endswith(".gpkg"))
            with f.open(name) as a, open(tmp, "wb") as b:
                shutil.copyfileobj(a, b, 1 << 20)
        tmp.replace(out)
        z.unlink()
    return each(part, states, job, 2)


def boundaries(states):
    return state_files("boundaries", states, TNM + "/GovtUnit/GPKG/GOVTUNIT_{state}_State_GPKG.zip")


def streams(states):
    return state_files("streams", states, TNM + "/Hydrography/NHD/State/GPKG/NHD_H_{state}_State_GPKG.zip")


class Region:
    """The states' outline, and the cells and soil squares it needs."""

    def __init__(self, states):
        self.outline = {s: lib.state_outline(s) for s in states}
        self.all = shapely.union_all(list(self.outline.values()))

    def cells(self, pad=0.0, shape=None):
        area = (shape if shape is not None else self.all).buffer(pad)
        shapely.prepare(area)
        return [c for c in lib.cells_of(area.bounds) if area.intersects(shapely.box(*lib.cell_box(c)))]

    def soil_squares(self):
        area = self.all.buffer(SOIL_DEG)
        shapely.prepare(area)
        w, s, e, n = area.bounds
        return [(i / 10, j / 10) for i in range(math.floor(w * 10), math.ceil(e * 10))
                for j in range(math.floor(s * 10), math.ceil(n * 10))
                if area.intersects(shapely.box(i / 10, j / 10, (i + 1) / 10, (j + 1) / 10))]


def usgs(url, **params):
    """A USGS rdb answer; "" where USGS says there is nothing (404)."""
    r = requests.get(url, params=params, timeout=300)
    if r.status_code == 404:
        return ""
    r.raise_for_status()
    if r.text.lstrip().startswith("<"):                  # a web page, not data: the service is down or gone
        raise OSError("USGS answered with a web page instead of data")
    return r.text


def split_rows(text, sites):
    """One rdb answer for many gauges -> {site: its own rdb text}, empty for a gauge with no rows."""
    head, widths, lines = lib.rdb_rows(text)
    if not head:
        return {s: "" for s in sites}
    k = head.split("\t").index("site_no")
    rows = {s: [] for s in sites}
    for l in lines:
        rows.setdefault(l.split("\t")[k], []).append(l)
    return {s: "\n".join([head, widths, *rows[s]]) + "\n" if rows[s] else "" for s in sites}


def gauges(region):
    base = lib.DIR / "gauges"
    cells = region.cells(WIDE_DEG)

    def lists(item):
        which, cell = item
        path = base / which / f"{cell}.rdb.gz"
        if not path.exists():
            w, s, e, n = lib.cell_box(cell)
            lib.write_gz(path, usgs(lib.SITE_URL, format="rdb", bBox=f"{w},{s},{e},{n}", **lib.CATALOGUES[which]))
    ok = each("gauge lists", [(w, c) for w in lib.CATALOGUES for c in cells], lists, 2)

    peaks, daily = set(), set()
    for c in cells:
        path = base / "peaks_daily" / f"{c}.rdb.gz"
        head, _, lines = lib.rdb_rows(lib.read_gz(path)) if path.exists() else ("", "", [])
        if head:
            k = {n: i for i, n in enumerate(head.split("\t"))}
            for v in (l.split("\t") for l in lines):
                if v[k["data_type_cd"]] == "pk":
                    peaks.add(v[k["site_no"]])
                elif v[k["parm_cd"]] == "00060":
                    daily.add(v[k["site_no"]])

    def group(item):
        which, sites = item
        text = (usgs(lib.SITE_URL, format="rdb", sites=",".join(sites), siteOutput="expanded", siteStatus="all")
                if which == "details" else usgs(lib.PEAK_URL, site_no=sites, agency_cd="USGS", format="rdb"))
        for s, t in split_rows(text, sites).items():
            if s in peaks:
                lib.write_gz(base / which / f"{s}.rdb.gz", t)
    todo = []
    for which in ("details", "peaks"):
        need = sorted(s for s in peaks if not (base / which / f"{s}.rdb.gz").exists())
        todo += [(which, need[i:i + 50]) for i in range(0, len(need), 50)]
    ok &= each("gauge floods", todo, group, 2)

    def flows(site):
        lib.write_gz(base / "daily" / f"{site}.rdb.gz", "" if site not in daily else
                     usgs(lib.DV_URL, format="rdb", sites=site, parameterCd="00060", statCd="00003",
                          startDT="1900-01-01"))
    return ok & each("gauge daily flows", sorted(s for s in peaks if not (base / "daily" / f"{s}.rdb.gz").exists()),
                     flows, 3)


def bridges(region):
    from floodrisk.bridges import fetch_nbi_ntad

    def job(cell):
        path = lib.DIR / "bridges" / f"{cell}.csv"
        if not path.exists():
            table, year = fetch_nbi_ntad(lib.cell_box(cell))
            lib.write(path, table.assign(nbi_year=year).to_csv(index=False).encode("utf-8"))
    return each("bridges", region.cells(), job, 2)


def penndot(region):
    if "PA" not in region.outline:
        return True
    from floodrisk.arcgis import query_layer

    def job(item):
        name, service, cell = item
        path = lib.DIR / name / f"{cell}.geojson.gz"
        if not path.exists():
            got = query_layer(f"{PENNDOT}/{service}/MapServer/0", lib.cell_box(cell), page_size=2000)
            lib.write_gz(path, json.dumps(got))
    layers = [("penndot_pipes", "rmspipe"), ("penndot_state_bridges", "pennsylvaniastatebridges"),
              ("penndot_local_bridges", "pennsylvanialocalbridges")]
    return each("PennDOT", [(n, s, c) for n, s in layers for c in region.cells(shape=region.outline["PA"])], job, 2)


def land_cover(region):
    w, s, e, n = region.all.buffer(WIDE_DEG).bounds
    tiles = [f"N{lat:02d}W{-lon:03d}" for lat in range(math.floor(s / 3) * 3, math.ceil(n / 3) * 3, 3)
             for lon in range(math.floor(w / 3) * 3, math.ceil(e / 3) * 3, 3)]

    def job(t):
        url = lib.COVER_URL.format(t=t)
        big_file(url, lib.DIR / "land_cover" / url.rsplit("/", 1)[-1])
    return each("land cover", tiles, job, 3)


def rain_snow(region):
    area = region.all.buffer(WIDE_DEG)
    shapely.prepare(area)
    lib.ghcn("ghcnd-stations.txt")
    want = {}
    for line in lib.ghcn("ghcnd-inventory.txt").splitlines():
        sid, lat, lon, element, y0, y1 = line.split()
        if (sid.startswith("US") and element in ("PRCP", "SNWD") and int(y1) - int(y0) >= RAIN_MIN_YEARS
                and shapely.contains_xy(area, float(lon), float(lat))):
            want[sid] = True
    todo = [s for s in want if not (lib.DIR / "rain_snow" / f"{s}.csv.gz").exists()]
    return each("rain and snow gauges", todo, lambda s: lib.ghcn(f"csv/by_station/{s}.csv"), 4)


def elevation(region):
    def job(cell):
        url = lib.DEM_URL.format(c=cell)
        path = lib.DIR / "elevation" / url.rsplit("/", 1)[-1]
        if not path.exists() and requests.head(url, timeout=60).status_code == 404:
            return                                       # open sea or Canada: USGS has no tile
        big_file(url, path)
    return each("elevation", region.cells(WIDE_DEG), job, 3)


def buildings_roads(region):
    import pyarrow.parquet as pq
    from floodrisk.config import OVERTURE_PINNED
    base = lib.DIR / "buildings_roads"
    started = sorted(p.name for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
    online = lib.overture_online()
    # Finish a release already begun if it is still online, so one library holds one release
    release = next((r for r in reversed(started) if r in online), None) or lib.overture_pick(OVERTURE_PINNED)
    fs = lib.overture_fs()
    ok = True
    for kind in ("buildings", "roads"):
        data = lib.overture_dataset(kind, release, fs)

        def job(cell):
            path = base / release / kind / f"{cell}.parquet"
            if path.exists():
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            t = data.to_table(filter=lib.overture_filter(kind, lib.cell_box(cell)), columns=lib.OVERTURE_COLUMNS[kind])
            tmp = path.with_name(path.name + ".part")
            pq.write_table(t, tmp, compression="zstd")
            tmp.replace(path)
        ok &= each(f"{kind} ({release})", region.cells(), job, 1)
    return ok


def soils(region):
    url = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"

    def ask(x, y):
        a, b = round(x + 0.1, 1), round(y + 0.1, 1)
        box = f"POLYGON(({x:.3f} {y:.3f},{a:.3f} {y:.3f},{a:.3f} {b:.3f},{x:.3f} {b:.3f},{x:.3f} {y:.3f}))"
        r = requests.post(url, json={"format": "JSON", "query": lib.SOIL_SQL.format(box=box)}, timeout=300)
        r.raise_for_status()
        return r.json().get("Table", [])
    todo = [(x, y) for x, y in region.soil_squares() if not (lib.DIR / "soils" / f"{x:.1f}_{y:.1f}.json.gz").exists()]
    return each("soil squares", todo, lambda q: lib.soil_polygons(*q, lambda: ask(*q)), 3)


def size_gb(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e9 if path.exists() else 0


FOLDERS = {"penndot": ["penndot_pipes", "penndot_state_bridges", "penndot_local_bridges"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", nargs="+", default=list(STATES), choices=list(STATES))
    ap.add_argument("--only", nargs="+", choices=PARTS, help="just these parts")
    ap.add_argument("--refresh", nargs="+", default=[], choices=PARTS, help="download these parts again")
    ap.add_argument("--plan", action="store_true", help="say what would be downloaded, then stop")
    args = ap.parse_args()
    parts = [p for p in PARTS if p in (args.only or args.refresh or PARTS)]

    lib.DIR.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(lib.DIR).free / 1e9
    say(f"Library folder: {lib.DIR}  ({size_gb(lib.DIR):.1f} GB so far; {free:.0f} GB free on this disk)")
    if args.plan:
        say(f"States: {', '.join(args.states)}. Parts: {', '.join(parts)}.")
        return
    if "elevation" in parts and size_gb(lib.DIR) + free < FREE_GB and set(args.states) == set(STATES):
        sys.exit(f"The four states need about {FREE_GB} GB. Free some space, then start again.")

    for part in args.refresh:                            # set aside, not deleted, until the new copy is in
        for folder in FOLDERS.get(part, [part]):
            old, aside = lib.DIR / folder, lib.DIR / f"{folder}.old"
            if old.exists():
                if aside.exists():
                    shutil.rmtree(aside)
                old.rename(aside)

    region = None
    if "boundaries" not in parts:
        boundaries(args.states)                          # everything after them needs the outlines
    for part in parts:
        say(f"\n=== {part} ===")
        t = time.time()
        if part in ("names", "boundaries", "streams"):
            ok = globals()[part](args.states)
        else:
            if region is None:
                missing = [s for s in args.states if lib.state_outline(s) is None]
                if missing:
                    sys.exit(f"The boundary file for {', '.join(missing)} did not arrive, and the rest needs it. "
                             "Check the internet connection and start again.")
                region = Region(args.states)
            ok = bool(attempt(part, lambda: globals()[part](region), tries=1))
        if ok:
            lib.note(part, states=args.states)
            if part in args.refresh:
                for folder in FOLDERS.get(part, [part]):
                    shutil.rmtree(lib.DIR / f"{folder}.old", ignore_errors=True)
        size = sum(size_gb(lib.DIR / f) for f in FOLDERS.get(part, [part]))
        say(f"  {part}: {'complete' if ok else 'NOT complete'}, {size:.2f} GB, {(time.time() - t) / 60:.0f} min")

    say(f"\nLibrary: {size_gb(lib.DIR):.1f} GB in {lib.DIR}")
    if failures:
        sys.exit(f"{len(failures)} downloads failed. Everything else is saved. Run this again to retry just those.")
    say("Everything asked for is in the library.")


if __name__ == "__main__":
    main()
