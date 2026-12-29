"""The data library: source data for whole states, kept on this computer.

`python scripts/download_library.py` fills it (PA, NY, NJ and CT by default). The fetch steps look
here first and go to the internet only for what is missing, so an area inside those states runs from
the local copy. Without a library (the folder does not exist) nothing changes: every step downloads
just what its own area needs, as before.

Where: data/library, or the folder named by FLOODRISK_LIBRARY. It is never stored on GitHub.

Most of it is filed by "cell": one square degree, named by its north-west corner as USGS names its
elevation tiles (n42w076 = 41 to 42 N, 76 to 75 W). An area is served from the library only when
every cell it touches is there; otherwise the step asks the live service for the whole area, so a
half-filled library can never give a half-empty map.
"""
import gzip
import json
import math
import os
import re
import sqlite3
from datetime import date
from pathlib import Path

import requests
import shapely

from . import schema, usgs

ROOT = Path(__file__).resolve().parents[1]
DIR = Path(os.environ.get("FLOODRISK_LIBRARY") or ROOT / "data" / "library")

GHCN = "https://noaa-ghcn-pds.s3.amazonaws.com"
DEM_URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/{c}/USGS_13_{c}.tif"
COVER_URL = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
             "ESA_WorldCover_10m_2021_v200_{t}_Map.tif")


def active():
    return DIR.is_dir()


# ------------------------------------------------------------------ files and cells
def write(path, data):
    """Write a file whole or not at all: an interrupted download never leaves a damaged file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def write_gz(path, text):
    write(path, gzip.compress(text.encode("utf-8"), 6))


def read_gz(path):
    return gzip.decompress(path.read_bytes()).decode("utf-8")


def cell_name(lat_top, lon_left):
    return f"n{lat_top:02d}w{-lon_left:03d}"


def cell_box(cell):
    top, left = int(cell[1:3]), -int(cell[4:])
    return left, top - 1, left + 1, top                  # west, south, east, north


def cells_of(bbox):
    """The cells a box touches."""
    w, s, e, n = bbox
    return [cell_name(lat, lon) for lat in range(math.floor(s) + 1, math.ceil(n) + 1)
            for lon in range(math.floor(w), math.ceil(e))]


def cell_files(folder, bbox, suffix):
    """One file per cell the box touches, or None if any is missing."""
    paths = [DIR / folder / f"{c}{suffix}" for c in cells_of(bbox)]
    return paths if all(p.exists() for p in paths) else None


def raster(url, folder):
    """The local copy of an online map tile if the library has it, else its web address."""
    path = DIR / folder / url.rsplit("/", 1)[-1]
    return str(path) if path.exists() else url


def dem_tile(cell):
    return raster(DEM_URL.format(c=cell), "elevation")


def cover_tile(tile):
    return raster(COVER_URL.format(t=tile), "land_cover")


def cover_grid(shape, transform, crs):
    """The satellite land cover (ESA WorldCover codes) painted onto a grid; 0 = no data."""
    import numpy as np
    import rasterio
    from rasterio.transform import array_bounds
    from rasterio.warp import Resampling, reproject, transform_bounds
    west, south, east, north = transform_bounds(crs, "EPSG:4326", *array_bounds(*shape, transform))
    # Tiles are 3x3 degrees, named by their south-west corner. Each tile the area touches is painted
    # onto the grid in turn (0 = no data, so one tile never blanks another's cells).
    cover = np.zeros(shape, dtype="uint8")
    for lat0 in range(math.floor(south / 3) * 3, math.ceil(north / 3) * 3, 3):
        for lon0 in range(math.floor(west / 3) * 3, math.ceil(east / 3) * 3, 3):
            tile = f"{'N' if lat0 >= 0 else 'S'}{abs(lat0):02d}{'E' if lon0 >= 0 else 'W'}{abs(lon0):03d}"
            with rasterio.open(cover_tile(tile)) as src:
                reproject(rasterio.band(src, 1), cover, dst_transform=transform, dst_crs=crs,
                          resampling=Resampling.nearest, src_nodata=0, dst_nodata=0, init_dest_nodata=False)
            print(f"  tile {tile}")
    return cover


# ------------------------------------------------------------------ NOAA rain and snow records
def _get(url, **params):
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, timeout=300)
            r.raise_for_status()
            return r.text
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
            status = getattr(e.response, "status_code", None)
            if attempt == 3 or (status is not None and status < 500 and status != 429):
                raise
            import time
            time.sleep(5 * 2 ** attempt)


def ghcn(name):
    """A NOAA GHCN-Daily file as text ("ghcnd-stations.txt", "csv/by_station/USC00366762.csv").

    With a library, a station not yet in it is added, so the next area nearby need not ask again."""
    path = DIR / "rain_snow" / (name.rsplit("/", 1)[-1] + ".gz")
    if path.exists():
        return read_gz(path)
    text = _get(f"{GHCN}/{name}")
    if active():
        write_gz(path, text)
    return text


# ------------------------------------------------------------------ USDA soils
SOIL_SQL = ("SELECT P.mupolygonkey, P.mukey, P.mupolygongeo.STAsText() FROM mupolygon P "
            "WHERE P.mupolygongeo.STIntersects(geometry::STGeomFromText('{box}',4326))=1")


def soil_polygons(x, y, ask):
    """The soil map of one 0.1 degree square; ask() fetches it. Kept in the library once fetched."""
    path = DIR / "soils" / f"{x:.1f}_{y:.1f}.json.gz"
    if path.exists():
        return json.loads(read_gz(path))
    rows = ask()
    if active():
        write_gz(path, json.dumps(rows))
    return rows


# ------------------------------------------------------------------ map layers saved cell by cell
def layer(name, bbox):
    """Every feature of a saved layer (e.g. "penndot_pipes") that touches the box, or None."""
    files = cell_files(name, bbox, ".geojson.gz")
    if files is None:
        return None
    area, seen, out = shapely.box(*bbox), set(), []
    for path in files:
        for f in json.loads(read_gz(path))["features"]:
            key = f.get("id", f["properties"].get("OBJECTID"))
            if key in seen or not f.get("geometry"):
                continue
            seen.add(key)
            if shapely.geometry.shape(f["geometry"]).intersects(area):
                out.append(f)
    return {"type": "FeatureCollection", "features": out}


# ------------------------------------------------------------------ USGS streams and lakes (state files)
def _gpkg_shape(blob):
    """A GeoPackage geometry: an 8-byte header, a bounding box of known size, then standard WKB."""
    size = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
    return shapely.force_2d(shapely.from_wkb(blob[8 + size:]))


def nhd_files():
    return sorted((DIR / "streams").glob("*.gpkg"))


def _open(path):
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)


_outlines = {}


def state_outline(state):
    """A state's outline (USGS National Boundary Dataset); None if it is not in the library."""
    path = DIR / "boundaries" / f"{state}.gpkg"
    if state not in _outlines and path.exists():
        db = _open(path)
        try:
            _outlines[state] = shapely.union_all([shapely.make_valid(_gpkg_shape(r[0]))
                                                  for r in db.execute("SELECT SHAPE FROM GU_StateOrTerritory")])
        finally:
            db.close()
    return _outlines.get(state)


def nhd(kind, bbox):
    """Streams ("NHDFlowline") or lakes ("NHDWaterbody") touching the box, in the form the USGS map
    service returns them; None unless the box lies wholly inside the states in the library."""
    files = {p: state_outline(p.stem) for p in nhd_files()}
    files = {p: o for p, o in files.items() if o is not None}
    area = shapely.box(*bbox)
    # 0.0005 degrees (50 m) closes the hairline gaps between neighbouring states' outlines
    if not files or not shapely.union_all([o.buffer(0.0005) for o in files.values()]).covers(area):
        return None
    upper = kind == "NHDWaterbody"                       # the map service's own spelling, layer by layer
    w, s, e, n = bbox
    best = {}
    for path, outline in files.items():
        if not outline.intersects(area):
            continue
        db = _open(path)
        try:
            columns = schema.sql_columns("lakes" if upper else "streams", [r[1] for r in db.execute(f"PRAGMA table_info({kind})")])
            fields = [ours for ours, _ in columns]
            # rowid is the key column whatever its name: "fid" in some states' files, "OBJECTID" in others
            rows = db.execute(
                f"SELECT t.SHAPE, {', '.join(f't."{c}"' if c else 'NULL' for _, c in columns)} FROM {kind} t "
                f"JOIN rtree_{kind}_SHAPE r ON t.rowid = r.id "
                "WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ?", (w, e, s, n)).fetchall()
        finally:
            db.close()
        for blob, *values in rows:
            shape = _gpkg_shape(blob)
            if not shape.intersects(area):
                continue
            # A feature on a state line is in both states' files: keep the fuller copy
            size = shape.area if upper else shape.length
            values = dict(zip(fields, values))
            key = values["PERMANENT_IDENTIFIER" if upper else "permanent_identifier"]
            if key in best and best[key][0] >= size:
                continue
            best[key] = (size, shape, values)
    features = []
    for key, (_, shape, values) in best.items():
        if shape.geom_type.startswith("Multi") and len(shape.geoms) == 1:
            shape = shape.geoms[0]
        features.append({"type": "Feature", "id": key, "geometry": shapely.geometry.mapping(shape),
                         "properties": values})
    return {"type": "FeatureCollection", "features": features}


# ------------------------------------------------------------------ USGS stream gauges
# Kept as the "rdb" text floodrisk/usgs.py gives. Each function answers from the library where it can, else
# from USGS. (USGS switches the services this first read, waterservices.usgs.gov, off in February 2027.)
def rdb_rows(text):
    """rdb text -> (header line, width line, data lines)."""
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    return (lines[0], lines[1], lines[2:]) if len(lines) >= 2 else ("", "", [])


def _in_box(header, lines, bbox):
    cols = header.split("\t")
    a, o = cols.index("dec_lat_va"), cols.index("dec_long_va")
    w, s, e, n = bbox
    out = []
    for l in lines:
        v = l.split("\t")
        try:
            if s <= float(v[a]) <= n and w <= float(v[o]) <= e:
                out.append(l)
        except ValueError:
            continue
    return out


def gauge_list(which, bbox):
    """The gauges in the box as rdb text ("" if there are none); which: see usgs.gauge_list."""
    files = cell_files(f"gauges/{which}", bbox, ".rdb.gz")
    if files is None:
        return usgs.gauge_list(which, bbox)
    head, body = None, []
    for p in files:
        h, widths, lines = rdb_rows(read_gz(p))
        if h:
            head = head or (h, widths)
            body += _in_box(h, lines, bbox)
    return "\n".join([*head, *dict.fromkeys(body)]) + "\n" if head else ""


def gauge_rows(which, sites):
    """The details ("details") or yearly floods ("peaks") of these gauges as rdb text. In the library, a
    gauge known to have no record has an empty file."""
    files = [DIR / "gauges" / which / f"{s}.rdb.gz" for s in sorted(sites)]
    if not files or not all(p.exists() for p in files):
        return {"details": usgs.details, "peaks": usgs.peaks}[which](sites)
    head, body = None, []
    for p in files:
        h, widths, lines = rdb_rows(read_gz(p))
        if h:
            head = head or (h, widths)
            body += lines
    return "\n".join([*head, *body]) + "\n" if head else ""


def gauges_daily(sites, start, end=None):
    """These gauges' daily flows between two dates, as {gauge: rdb text}, "" for a gauge with none.
    Those the library lacks are asked for together: USGS limits the number of requests in an hour."""
    paths = {s: DIR / "gauges" / "daily" / f"{s}.rdb.gz" for s in sites}
    out = usgs.daily([s for s in sites if not paths[s].exists()], start, end)
    for s in sites:
        if s in out:
            continue
        head, widths, lines = rdb_rows(read_gz(paths[s]))
        d = head.split("\t").index("datetime") if head else 0
        keep = [l for l in lines if start <= l.split("\t")[d][:10] <= (end or "9999")]
        out[s] = "\n".join([head, widths, *keep]) + "\n" if keep else ""
    return out


def gauge_daily(site, start, end=None):
    """One gauge's daily flows between two dates as rdb text; "" if it has none."""
    return gauges_daily([site], start, end)[site]


# ------------------------------------------------------------------ Overture buildings and roads
OVERTURE_BUCKET = "overturemaps-us-west-2/release"
OVERTURE_COLUMNS = {
    "buildings": ["id", "subtype", "class", "height", "num_floors", "geometry", "bbox"],
    "roads": ["id", "subtype", "class", "names", "connectors", "road_flags", "road_surface", "routes",
              "geometry", "bbox"]}


def overture_online():
    """The releases Overture still has online, oldest first. It keeps only the last two or so."""
    r = requests.get("https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/",
                     params={"list-type": 2, "prefix": "release/", "delimiter": "/"}, timeout=60)
    r.raise_for_status()
    return sorted(set(re.findall(r"<Prefix>release/([0-9][^/<]*)/</Prefix>", r.text)))


def overture_pick(pinned):
    """The pinned release while it is online, else the newest one."""
    online = overture_online()
    if pinned in online or not online:
        return pinned
    print(f"  Overture has taken release {pinned} offline; using {online[-1]}")
    return online[-1]


def overture_local(bbox, pinned):
    """(release, building files, road files) from the library for this box, or None."""
    base = DIR / "buildings_roads"
    have = sorted((p.name for p in base.iterdir() if p.is_dir()), reverse=True) if base.is_dir() else []
    for release in sorted(have, key=lambda r: r != pinned):          # the pinned release first
        b = cell_files(f"buildings_roads/{release}/buildings", bbox, ".parquet")
        r = cell_files(f"buildings_roads/{release}/roads", bbox, ".parquet")
        if b and r:
            return release, b, r
    return None


def overture_fs():
    """Anonymous access to Overture's S3 bucket, through this computer's proxy if it has one."""
    import pyarrow.fs as pfs
    opts = dict(anonymous=True, region="us-west-2")
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        opts["proxy_options"] = proxy
    for ca in (os.environ.get("SSL_CERT_FILE"), os.environ.get("REQUESTS_CA_BUNDLE")):
        if ca and Path(ca).exists():
            opts["tls_ca_file_path"] = ca
            break
    return pfs.S3FileSystem(**opts)


def overture_dataset(kind, release, fs):
    import pyarrow.dataset as ds
    theme = {"buildings": "theme=buildings/type=building", "roads": "theme=transportation/type=segment"}[kind]
    return ds.dataset(f"{OVERTURE_BUCKET}/{release}/{theme}/", filesystem=fs, format="parquet")


def overture_filter(kind, bbox):
    import pyarrow.dataset as ds
    w, s, e, n = bbox
    f = ((ds.field("bbox", "xmin") < e) & (ds.field("bbox", "xmax") > w) &
         (ds.field("bbox", "ymin") < n) & (ds.field("bbox", "ymax") > s))
    return f & (ds.field("subtype") == "road") if kind == "roads" else f


# ------------------------------------------------------------------ what is in it
def manifest():
    p = DIR / "manifest.json"
    return json.loads(p.read_text()) if p.exists() else {}


def check_versions():
    """Stop if any part of the library was saved in a layout this code does not read."""
    for part, info in manifest().items():
        schema.check_version(info.get("format"), f"The data library's '{part}'")


def note(part, **info):
    """Record in manifest.json when a part was downloaded and what it covers."""
    m = manifest()
    m[part] = {"downloaded": f"{date.today()}", "format": schema.FORMAT, **info}
    write(DIR / "manifest.json", (json.dumps(m, indent=2) + "\n").encode())
