"""Check that every online data source is up, gives real data for PA, NY, NJ and CT, and how current it is.

    python scripts/check_feeds.py

It asks each source for a small piece of real data (not just its front page) and downloads nothing
to keep. OK: it answered as expected. OLD: it answered, but its newest data is older than it should
be. FAILED: no usable answer; the last column says what the model does without it. For the map layers
it also checks that the columns the model needs are still there (floodrisk/schema.py).
Exit code 1 if any source failed or is old, back-ups aside.
"""
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import runlog

if __name__ == "__main__":
    runlog.start()  # before the other imports, so that a failure in them is logged too

import requests

from floodrisk import library as lib
from floodrisk import schema
from floodrisk import usgs
from floodrisk.bridges import NBI_URL, NTAD_FIELDS, NTAD_OLD_FIELDS, NTAD_OLD_URL, NTAD_URL
from floodrisk.config import OVERTURE_PINNED

TNM = "https://prd-tnm.s3.amazonaws.com/StagedProducts"
HYDRO = "https://hydro.nationalmap.gov/arcgis/rest/services"
PENNDOT = "https://gis.penndot.pa.gov/arcgis/rest/services/opendata"
# One town in each state: (longitude, latitude)
TOWNS = {"PA": (-75.177, 41.415), "NY": (-74.648, 42.149), "NJ": (-74.69, 40.79), "CT": (-73.13, 41.56)}
LONG_GAUGE = "01431500"                                  # Lackawaxen River at Hawley, PA
TODAY = date.today()


class Old(Exception):
    """The source answered, but its newest data is older than it should be."""


def get(url, **kw):
    for i in range(3):
        try:
            r = requests.get(url, timeout=60, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == 2:
                raise
            time.sleep(4)


def fresh(newest, days, what="newest"):
    text = f"{what} {newest}"
    if (TODAY - newest).days > days:
        raise Old(f"{text}, expected within {days} days")
    return text


def arcgis(url, town, size=0.1, **extra):
    """How many features an ArcGIS layer has in a box round a town."""
    x, y = town
    j = get(url + "/query", params=dict(
        where="1=1", geometry=f"{x - size},{y - size},{x + size},{y + size}", geometryType="esriGeometryEnvelope",
        inSR=4326, spatialRel="esriSpatialRelIntersects", returnCountOnly="true", f="json", **extra)).json()
    if "error" in j:
        raise OSError(j["error"].get("message") or str(j["error"]))
    if not j["count"]:
        raise OSError("answered, but with nothing in the test box")
    return j["count"]


def columns(url, source, names=None):
    """Check a layer's column names. names: {the layer's name: ours}, for a layer that has its own."""
    j = get(url, params={"f": "json"}).json()
    if "error" in j:
        raise OSError(j["error"].get("message") or str(j["error"]))
    given = [f["name"] for f in j.get("fields") or []]
    if not given:
        raise OSError("the layer lists no columns")
    needed, optional = schema.missing(source, [names.get(c, c) for c in given] if names else given)
    if needed:
        raise schema.SchemaError(f"no longer gives {', '.join(needed)}")
    return f", but no longer {', '.join(optional)}" if optional else ""


def every_state(url, states=TOWNS, source=None, names=None, **kw):
    note = columns(url, source, names) if source else ""
    return ", ".join(f"{s} {arcgis(url, TOWNS[s], **kw):,}" for s in states) + " features" + note


def head_all(urls):
    stamps = []
    for u in urls:
        r = requests.head(u, timeout=60, allow_redirects=True)
        r.raise_for_status()
        stamps.append(datetime.strptime(r.headers["Last-Modified"], "%a, %d %b %Y %H:%M:%S %Z").date())
    return f"{len(urls)} files, updated {min(stamps)} to {max(stamps)}"


def cells():
    return sorted({lib.cells_of((x, y, x + 1e-6, y + 1e-6))[0] for x, y in TOWNS.values()})


def rdb(text):
    head, _, rows = lib.rdb_rows(text)
    if not head or not rows:
        raise OSError("no data rows in the answer")
    return head.split("\t"), [r.split("\t") for r in rows]


def gauge_list():
    out = []
    for s, (x, y) in TOWNS.items():
        _, rows = rdb(usgs.gauge_list("active", (x - .3, y - .3, x + .3, y + .3)))
        out.append(f"{s} {len(rows)}")
    return ", ".join(out) + " gauges"


def daily_flow():
    head, rows = rdb(usgs.daily([LONG_GAUGE], TODAY - timedelta(days=60))[LONG_GAUGE])
    return fresh(date.fromisoformat(rows[-1][head.index("datetime")][:10]), 10)


def peaks():
    # One gauge in each state, and the newest of them: a gauge or two can lag years behind the rest
    head, rows = rdb(usgs.peaks(["01431500", "01413500", "01403060", "01208500"]))
    newest = max(r[head.index("peak_dt")] for r in rows).replace("-00", "-01")
    return f"{len(rows)} floods, " + fresh(date.fromisoformat(newest), 900)


def rain():
    text = get(f"{lib.GHCN}/ghcnd-inventory.txt").text
    n = sum(1 for l in text.splitlines() if l.startswith("US") and " PRCP " in l and l.rstrip().endswith(str(TODAY.year)))
    csv = get(f"{lib.GHCN}/csv/by_station/USW00014777.csv").text           # Wilkes-Barre / Scranton airport
    days = [r.split(",")[1] for r in csv.splitlines()[1:] if ",PRCP," in r]
    return f"{n:,} US gauges reporting this year, " + fresh(datetime.strptime(max(days), "%Y%m%d").date(), 21)


def atlas14():
    for s, (x, y) in TOWNS.items():
        t = get("https://hdsc.nws.noaa.gov/cgi-bin/new/cgi_readH5.py", params=dict(
            lat=y, lon=x, type="pf", data="depth", units="english", series="pds")).text
        if "quantiles = [[" not in t:
            raise OSError(f"no design storms for {s}")
    return "design storms for all four states"


def soils():
    out = []
    for s, (x, y) in TOWNS.items():
        d = .01
        box = f"polygon(({x} {y},{x + d} {y},{x + d} {y + d},{x} {y + d},{x} {y}))"
        r = requests.post("https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest", timeout=120, json={
            "format": "JSON", "query": f"SELECT mukey FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('{box}')"})
        r.raise_for_status()
        out.append(f"{s} {len(r.json()['Table'])}")
    return ", ".join(out) + " soil types"


def overture():
    online = lib.overture_online()
    if not online:
        raise OSError("no releases listed")
    text = f"newest {online[-1]}; the pinned {OVERTURE_PINNED} is " + ("online" if OVERTURE_PINNED in online else "gone (newest is used)")
    fresh(date.fromisoformat(online[-1][:10]), 75)
    return text


def oni():
    rows = [l.split() for l in get("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt").text.splitlines()[1:] if l.strip()]
    mid = dict(zip("DJF JFM FMA MAM AMJ MJJ JJA JAS ASO SON OND NDJ".split(), range(1, 13)))
    return f"{rows[-1][0]} at {rows[-1][3]}, " + fresh(date(int(rows[-1][1]), mid[rows[-1][0]], 15), 110)


def nino34():
    newest = None
    for l in get("https://psl.noaa.gov/data/timeseries/month/data/nino34.long.anom.data").text.splitlines()[1:]:
        p = l.split()
        if len(p) == 13 and p[0].isdigit():
            for m, v in enumerate(p[1:], 1):
                if float(v) > -90:
                    newest = date(int(p[0]), m, 15)
    return fresh(newest, 200)


def fhwa():
    for year in range(TODAY.year, TODAY.year - 4, -1):
        r = requests.get(NBI_URL.format(year=year, state="CT", yy=str(year)[2:]), timeout=60, stream=True)
        if r.ok and b"LAT_016" in next(r.iter_content(4000), b""):
            return f"{year} file"
    raise OSError(f"no yearly file could be read (last answer: HTTP {r.status_code})")


def fema():
    return every_state("https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28", source="flood_zones", size=0.15)


IN_LIBRARY = "the data library's copy is used if you have downloaded it; otherwise the run stops and can be resumed"
BACK_UP = "nothing is lost while the main source works"
FEEDS = [  # stage, name, check, what happens without it
    ("1", "Rain and snow gauges (NOAA GHCN-Daily)", rain, IN_LIBRARY),
    ("1", "Design storms (NOAA Atlas 14)", atlas14, "the run stops and can be resumed"),
    ("1", "Elevation (USGS 3DEP)", lambda: head_all([lib.DEM_URL.format(c=c) for c in cells()]), IN_LIBRARY),
    ("1", "Streams and lakes (USGS NHD, live)", lambda: every_state(f"{HYDRO}/nhd/MapServer/6", source="streams") + columns(f"{HYDRO}/nhd/MapServer/12", "lakes"), IN_LIBRARY),
    ("1", "Streams and lakes (USGS NHD, state files)", lambda: head_all(
        [f"{TNM}/Hydrography/NHD/State/GPKG/NHD_H_{s}_State_GPKG.zip" for s in
         ("Pennsylvania", "New_York", "New_Jersey", "Connecticut")]), "the live service is used"),
    ("1", "Watersheds (USGS WBD)", lambda: every_state(f"{HYDRO}/wbd/MapServer/6", source="watersheds"), "the run stops and can be resumed"),
    ("1", "Place names (USGS GNIS)", lambda: head_all(
        [f"{TNM}/GeographicNames/DomesticNames/DomesticNames_{s}_Text.zip" for s in TOWNS]), "give the area with --at"),
    ("1", "Stream gauge list (USGS)", gauge_list, IN_LIBRARY),
    ("1", "Culverts (PennDOT)", lambda: every_state(f"{PENNDOT}/rmspipe/MapServer/0", ["PA"], source="penndot_pipes"), IN_LIBRARY),
    ("1", "State bridges (PennDOT)", lambda: every_state(f"{PENNDOT}/pennsylvaniastatebridges/MapServer/0", ["PA"], source="penndot_state_bridges"), IN_LIBRARY),
    ("1", "Local bridges (PennDOT)", lambda: every_state(f"{PENNDOT}/pennsylvanialocalbridges/MapServer/0", ["PA"], source="penndot_local_bridges", size=0.3), IN_LIBRARY),
    ("1", "Bridges (US DOT, June 2025)", lambda: every_state(NTAD_URL.removesuffix("/query"), source="nbi", names=NTAD_FIELDS), "the back-ups below are tried"),
    ("1", "Bridges, back-up 1 (US DOT, June 2023)", lambda: every_state(NTAD_OLD_URL.removesuffix("/query"), source="nbi", names=NTAD_OLD_FIELDS), BACK_UP),
    ("1", "Bridges, back-up 2 (FHWA state files)", fhwa, BACK_UP),
    ("3", "Soils (USDA SSURGO)", soils, IN_LIBRARY),
    ("3", "Land cover (ESA WorldCover 2021)", lambda: head_all([lib.COVER_URL.format(t=t) for t in ("N39W078", "N42W075", "N39W075")]), IN_LIBRARY),
    ("5", "El Nino index since 1950 (NOAA CPC)", oni, "the run stops and can be resumed"),
    ("5", "El Nino index since 1870 (NOAA PSL)", nino34, "the run stops and can be resumed"),
    ("5, 8", "Daily river flows (USGS)", daily_flow, IN_LIBRARY),
    ("7", "Buildings and roads (Overture)", overture, IN_LIBRARY),
    ("7", "Flood maps (FEMA NFHL)", fema, "the FEMA comparison is left out; everything else runs"),
    ("8", "Yearly flood peaks (USGS)", peaks, IN_LIBRARY),
    ("9", "Map software (Leaflet)", lambda: f"{len(get('https://registry.npmjs.org/leaflet/-/leaflet-1.9.4.tgz').content) / 1e6:.1f} MB", "the run stops and can be resumed"),
    ("9", "Map background (USGS)", lambda: f"{len(get('https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/10/380/298').content) / 1e3:.0f} kB tile",
     "the maps open on a plain background"),
]


def run(feed):
    stage, name, check, without = feed
    t = time.time()
    try:
        state, note = "OK", check()
    except Old as e:
        state, note = "OLD", str(e)
    except Exception as e:                               # any network or server fault, or an answer that makes no sense
        state, note = "FAILED", f"{type(e).__name__}: {re.sub(r'https?://[^ ]*[?][^ ]*', '(address)', str(e))[:150]}"
    return stage, name, state, note, without, time.time() - t


def main():
    print(f"Checking {len(FEEDS)} data sources...", flush=True)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(run, FEEDS))
    for stage, name, state, note, without, sec in results:
        print(f"{state:<7} stage {stage:<5} {name:<44} {note}  ({sec:.0f} s)")
        if state == "FAILED":
            print(f"{'':<21} without it: {without}")
    bad = [r for r in results if r[2] != "OK" and r[4] != BACK_UP]
    spare = [r[1] for r in results if r[2] != "OK" and r[4] == BACK_UP]
    print(f"\n{len(results) - len(bad) - len(spare)} of {len(results)} are fine." + (f" Not fine: {'; '.join(r[1] for r in bad)}." if bad else ""))
    if spare:
        print(f"Down, but not needed today: {'; '.join(spare)}.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
