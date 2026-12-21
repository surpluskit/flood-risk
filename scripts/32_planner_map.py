"""Step 32 (Stage 9): the planner's interactive map.

Builds docs/map/index.html: one self-contained web page that opens in any browser,
with no server and no install. It shows, for the 100- and 500-year region-wide storms:

  - every stream reach, coloured by how hard the flood works its banks (Stage 5),
    with the super La Nina 100-year class alongside
  - every building the flood reaches or comes close to (Stage 7), coloured by washout class
  - every road/stream crossing (Stages 6 and 7): closed or open, measured or estimated
  - road stretches that close, and those that on their own would cut people off
  - bridges (state or national inventory) by how much concern they warrant (Stage 6)
  - the hot spots, and buildings within 15 ft of the main lake's surface (Stage 4)

Clicking anything shows the numbers behind it and the reason it is flagged.
A "Places to look at first" list zooms to each hot spot and single point of failure.

The map library (Leaflet 1.9.4, BSD 2-Clause) is downloaded once from the npm registry
and written into the page, so the page needs the internet only for the background map
tiles (USGS The National Map, or OpenStreetMap). Without them the data still shows.

Run:  python scripts/32_planner_map.py
"""
import hashlib
import io
import json
import math
import sys
import tarfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import shapely
import shapely.geometry

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import (ATLAS14, BBOX, CALIBRATED, ID_COL, INSPECTORS, MAIN_LAKE, MAIN_LAKE_HOLDS, MAP_DIR,
                              PILOT, PLACE, PROCESSED, RAW, REPORT, SIZE_ASSUMED)
from floodrisk.history import gauged_bands
from floodrisk.credits import SOURCES, STRUCTURES

RAW, DATA, OUT = RAW, PROCESSED, MAP_DIR
TEMPLATE = Path("floodrisk/map_template.html")

LEAFLET_URL = "https://registry.npmjs.org/leaflet/-/leaflet-1.9.4.tgz"
LEAFLET_SHA256 = "84c65a256e50657896f54c33bd857b6849ebe94c817803be818bf32a3dde0b77"

STORMS = ("100", "500")
LAKE_BAND_FT = 15            # lakeside buildings shown: ground within this height of the lake surface


def leaflet():
    """Leaflet's JavaScript, CSS and licence, from the pinned npm package (cached in data/raw)."""
    path = RAW / "leaflet" / "leaflet-1.9.4.tgz"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(LEAFLET_URL, timeout=60)
        r.raise_for_status()
        path.write_bytes(r.content)
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != LEAFLET_SHA256:
        raise SystemExit(f"{path} does not match the pinned Leaflet 1.9.4; delete it and rerun")
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        read = lambda name: tar.extractfile(f"package/{name}").read().decode("utf-8")
        return read("dist/leaflet.js"), read("dist/leaflet.css"), read("LICENSE")


def clean(v):
    """A value JSON can carry: NaN becomes null, numpy types become Python ones."""
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        if not math.isfinite(v):
            return None
        return int(v) if float(v).is_integer() else round(float(v), 2)
    return str(v)


def table(df, cols):
    """A compact table: one list of column names and one list of rows. Positions keep 5 decimals (about 1 m)."""
    df = df.copy()
    for c in ("lat", "lon"):
        df[c] = df[c].round(5).astype(object)
    pos = {i for i, c in enumerate(cols) if c in ("lat", "lon")}
    return {"cols": list(cols),
            "rows": [[float(v) if i in pos else clean(v) for i, v in enumerate(row)]
                     for row in df[list(cols)].itertuples(index=False)]}


def short_class(c):
    """'High: structural damage possible' -> 'High'."""
    return None if pd.isna(c) else str(c).split(":")[0]


# ---------------------------------------------------------------- streams
def streams():
    geo = json.load(open(DATA / "stream_reaches.geojson"))["features"]
    ero = pd.read_csv(DATA / "reach_erosion.csv").set_index("rank")
    enso = pd.read_csv(DATA / "reach_erosion_enso.csv").set_index("rank")
    flows = pd.read_csv(DATA / "reach_routed.csv").set_index("rank")
    rows = []
    for f in geo:
        rank = f["properties"]["rank"]
        if rank not in ero.index:
            continue
        e = ero.loc[rank]
        line = shapely.simplify(shapely.LineString(f["geometry"]["coordinates"]), 0.00006)
        coords = [[round(y, 5), round(x, 5)] for x, y in line.coords]
        row = {
            "rank": rank, "name": e["name"] if isinstance(e["name"], str) else None,
            "sqmi": e["area_sq_mi"], "slope": e["slope_pct"], "bank": e["bank_material"],
            "lanina100": short_class(enso.loc[rank, "erosion_class_100_super_la_nina"]) if rank in enso.index else None,
            "geom": coords,
        }
        for s in STORMS:
            row[f"cls{s}"] = short_class(e[f"erosion_class_{s}"])
            row[f"cfs{s}"] = e[f"peak_cfs_{s}"]
            row[f"depth{s}"] = e[f"depth_ft_{s}"]
            row[f"speed{s}"] = e[f"channel_speed_fps_{s}"]
            row[f"power{s}"] = e[f"stream_power_wm2_{s}"]
            row[f"hrs{s}"] = flows.loc[rank, f"hours_to_peak_{s}"] if rank in flows.index else None
        rows.append({k: (v if k == "geom" else clean(v)) for k, v in row.items()})
    # Big streams drawn last so they sit on top
    rows.sort(key=lambda r: r["sqmi"] or 0)
    return rows


# ---------------------------------------------------------------- lakes (drawn under everything, so the map reads offline)
def lakes():
    out = []
    for f in json.load(open(DATA / "waterbodies.geojson"))["features"]:
        pr = f["properties"]
        if pr.get("FTYPE") not in (390, 436) or (pr.get("AREASQKM") or 0) < 0.04:   # lakes and reservoirs, 10 acres and up
            continue
        g = shapely.simplify(shapely.geometry.shape(f["geometry"]), 0.00008)
        for poly in getattr(g, "geoms", [g]):
            if not poly.is_empty:
                out.append([[round(y, 5), round(x, 5)] for x, y in poly.exterior.coords])
    return out


# ---------------------------------------------------------------- buildings
def buildings():
    b = pd.read_csv(DATA / "building_risk.csv", low_memory=False)
    reached = lambda s: b[f"washout_class_{s}"].fillna("Not reached") != "Not reached"
    lakeside = b["by_main_lake"] & (b["height_above_stream_or_lake_ft"] <= LAKE_BAND_FT)
    keep = b[reached("100") | reached("500") | lakeside].copy()
    for s in STORMS:
        keep[f"cls{s}"] = keep[f"washout_class_{s}"].map(short_class).replace("Not reached", None)
    keep["lake"] = keep["by_main_lake"].astype(bool)
    keep["height"] = keep["height_above_stream_or_lake_ft"]
    cols = ["lat", "lon", "area_sqft", "lake", "height", "stream", "distance_to_stream_ft", "check_location"]
    for s in STORMS:
        keep[f"depth{s}"] = keep[f"depth_ft_{s}"]
        keep[f"speed{s}"] = keep[f"speed_fps_{s}"]
        keep[f"hazard{s}"] = keep[f"hazard_{s}"]
        keep[f"index{s}"] = keep[f"washout_index_{s}"]
        keep[f"why{s}"] = keep[f"why_{s}"]
        keep[f"roadclosed{s}"] = keep[f"road_closed_firm_{s}"].astype(str) + "/" + keep[f"road_closed_{s}"].astype(str)
        keep[f"cutoff{s}"] = keep[f"cut_off_firm_{s}"].astype(str) + "/" + keep[f"cut_off_{s}"].astype(str)
        cols += [f"cls{s}", f"depth{s}", f"speed{s}", f"hazard{s}", f"index{s}", f"why{s}",
                 f"roadclosed{s}", f"cutoff{s}"]
    return table(keep, cols)


# ---------------------------------------------------------------- roads
def crossings():
    x = pd.read_csv(DATA / "road_crossings.csv")
    cap = pd.read_csv(DATA / "culvert_capacity.csv")[
        ["pipe_id", "height_in", "width_in", "capacity_cfs", "capacity_return_period_yr", "check_match"]]
    x = x.merge(cap, how="left", left_on=ID_COL, right_on="pipe_id")
    # inf = the pipe carries even the 500-year flood
    rp = x["capacity_return_period_yr"]
    x["capacity_return_period_yr"] = np.where(np.isinf(rp), "more than a 500", rp.map(lambda v: f"{v:,.0f}"))
    x.loc[rp.isna(), "capacity_return_period_yr"] = None
    cols = ["lat", "lon", "road", "structure", ID_COL, "stream", "catchment_acres",
            "height_in", "width_in", "capacity_cfs", "capacity_return_period_yr", "check_match"]
    for s in STORMS:
        x[f"cfs{s}"] = x[f"peak_cfs_{s}"]
        x[f"over{s}"] = x[f"over_road_depth_ft_{s}"]
        x[f"est{s}"] = x[f"over_road_estimated_{s}"]
        x[f"squeeze{s}"] = x[f"bridge_squeeze_{s}"]
        x[f"index{s}"] = x[f"washout_index_{s}"]
        x[f"closed{s}"] = x[f"closed_{s}"]
        cols += [f"cfs{s}", f"over{s}", f"est{s}", f"squeeze{s}", f"index{s}", f"closed{s}"]
    return table(x, cols)


def road_stretches():
    r = pd.read_csv(DATA / "road_risk.csv")
    r = r[(r["closes_in"].notna()) | (r["cut_off_if_only_this_closes"] > 0) | (r["undercut_ft_100"] > 0)
          | (r["undercut_ft_500"] > 0)].copy()
    r["name"] = r["name"].fillna("(" + r["road_class"].astype(str) + " road, unnamed)")
    r["cutoff"] = r["cut_off_if_only_this_closes"]
    cols = ["lat", "lon", "name", "road_class", "length_ft", "closes_in", "cutoff", "closed_firm_100", "closed_firm_500"]
    for s in STORMS:
        r[f"flooded{s}"] = r[f"flooded_ft_{s}"]
        r[f"depth{s}"] = r[f"max_depth_ft_{s}"]
        r[f"undercut{s}"] = r[f"undercut_ft_{s}"]
        r[f"power{s}"] = r[f"bank_power_wm2_{s}"]
        r[f"over{s}"] = r[f"crossing_index_{s}"]
        r[f"index{s}"] = r[f"washout_index_{s}"]
        r[f"closed{s}"] = r[f"closed_{s}"]
        cols += [f"flooded{s}", f"depth{s}", f"undercut{s}", f"power{s}", f"over{s}", f"index{s}", f"closed{s}"]
    return table(r, cols)


def bridges():
    b = pd.read_csv(DATA / "bridge_check.csv")
    b["concern"] = b["concern"].map(short_class)
    cols = ["lat", "lon", "brkey", "road", "crosses", "owner", "year_built", "length_ft", "concern",
            "waterway_adequacy_means", "scour_critical_means", "channel_rating_means"]
    for s in STORMS:
        b[f"width{s}"] = b[f"flood_width_ft_{s}"]
        b[f"squeeze{s}"] = b[f"squeeze_{s}"]
        b[f"power{s}"] = b[f"stream_power_wm2_{s}"]
        b[f"cfs{s}"] = b[f"peak_cfs_{s}"]
        cols += [f"cfs{s}", f"width{s}", f"squeeze{s}", f"power{s}"]
    return table(b, cols)


# ---------------------------------------------------------------- places to look at first
def places(stretch_table):
    h = pd.read_csv(DATA / "hot_spots.csv")
    spots = [{"kind": "hot spot", "lat": r.lat, "lon": r.lon,
              "title": f"{r.buildings} buildings at High or Severe risk"
                       + ("" if r.stream == "(unnamed)" else f", {r.stream}"),
              "detail": f"{r.reasons}; median depth at the buildings {r.median_depth_ft:.1f} ft"}
             for r in h.itertuples()]
    r = pd.read_csv(DATA / "road_risk.csv")
    r = r[r["cut_off_if_only_this_closes"] > 0].sort_values("cut_off_if_only_this_closes", ascending=False)
    r["name"] = r["name"].fillna("(" + r["road_class"].astype(str) + " road, unnamed)")
    spof = [{"kind": "single point of failure", "lat": s.lat, "lon": s.lon,
             "title": f"{s.name}: {s.cut_off_if_only_this_closes:,.0f} buildings with no road out",
             "detail": f"closes in the {s.closes_in.replace('-yr', '-year')} storm"}
            for s in r.head(10).itertuples()]
    return [{k: (round(float(v), 5) if k in ("lat", "lon") else clean(v)) for k, v in p.items()} for p in spots + spof]


def summary():
    ex = json.load(open(DATA / "exposure_summary.json"))
    lake = json.load(open(DATA / "lake_routing_summary.json"))
    rain = pd.read_csv(DATA / f"{ATLAS14}.csv")
    out = {"buildings_checked": ex["buildings"], "lake": MAIN_LAKE}
    for s in STORMS:
        st = ex["storms"][f"{s}yr"]
        cls = st["buildings_by_class_streams"]
        out[s] = {
            "reached": sum(v for k, v in st["buildings_by_hazard_streams"].items()),
            "high": cls["High: structural damage possible"],
            "severe": cls["Severe: could be destroyed or undermined"],
            "lake_rise_ft": lake["storms"][f"{s}yr"]["lake_rise_ft_best"],
            "own_road_closes": [st["buildings_whose_own_road_closes_firm"], st["buildings_whose_own_road_closes"]],
            "rain_24h_in": float(rain.loc[rain["duration"] == "24-hr", f"{s}yr"].iloc[0]),
        }
    return out


def local_wording():
    """The page is written for the pilot. Elsewhere: the area's own names, and no state pipe records."""
    words = {"Washout risk: Lake Wallenpaupack planner's map": f"Washout risk: {PLACE} planner's map",
             "<h1>Washout risk: Lake Wallenpaupack</h1>": f"<h1>Washout risk: {PLACE}</h1>",
             "Lakeside buildings (Lake Wallenpaupack)": f"Lakeside buildings ({MAIN_LAKE})",
             'b.lake ? "Lake Wallenpaupack"': f'b.lake ? "{MAIN_LAKE}"',
             '"Lake Wallenpaupack rise if the dam releases nothing"':
                 f'"{MAIN_LAKE} rise ' + ('if the dam releases nothing"' if MAIN_LAKE_HOLDS else 'spilling over its outlet"'),
             "High: PennDOT's ratings": f"High: {INSPECTORS} ratings"}
    if not PILOT:
        words |= {
             "The written summary is in <b>docs/REPORT.md</b>.":
                 f"The written summary is in <b>{Path(REPORT).as_posix()}</b>.",
             "Flows are calibrated to the region's stream gauges but stretched\n    below 5 sq mi,":
                 (f"Flows are calibrated to the region's stream gauges but stretched\n    below "
                  f"{gauged_bands(PROCESSED)[1][0][0]:g} sq mi," if CALIBRATED else
                  "Flows use textbook runoff settings, not yet checked\n    against stream gauges,"),
             "Not assessed (lake or below the dam)": ("Not assessed (lake or below the dam)" if MAIN_LAKE_HOLDS
                                                      else "Not assessed (in a lake)")}
    if SIZE_ASSUMED:
        words |= {
            '["PennDOT: waterway"': '["NBI: waterway"', '["PennDOT: scour"': '["NBI: scour"',
            '["PennDOT: channel"': '["NBI: channel"',
            "closes: over about 1 ft of water on the road (PennDOT pipe, measured size)":
                "closes: over about 1 ft of water on the road (flooded road)",
            "closes if the pipe is like state pipes its size (no data: estimated)":
                "closes if the pipe is the size a design rule gives (no pipe records: estimated)",
            "(x.penndot_id ? ` (PennDOT pipe ${x.penndot_id})` : \"\")": f"(x.{ID_COL} ? ` (assumed pipe ${{x.{ID_COL}}})` : \"\")",
            " <i>(estimated from state pipes of this size)</i>": " <i>(estimated: pipe size assumed)</i>",
            '"firm (flooding or a PennDOT pipe)"': '"firm (road under water)"',
            '"rests on an estimated township/private crossing"': '"rests on a crossing with an assumed pipe"',
        }
    return words


def main():
    js, css, licence = leaflet()
    stretch = road_stretches()
    data = {
        "bbox": BBOX,
        "lakes": lakes(),
        "streams": streams(),
        "buildings": buildings(),
        "crossings": crossings(),
        "stretches": stretch,
        "bridges": bridges(),
        "places": places(stretch),
        "summary": summary(),
        "lake_band_ft": LAKE_BAND_FT,
        "credits": [SOURCES[k] for k in ("3dep", "nhd", "atlas14", "ssurgo", "esa", "nwis", STRUCTURES, "overture", "oni")],
    }
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    page = (TEMPLATE.read_text()
            .replace("/*LEAFLET_CSS*/", css)
            .replace("/*LEAFLET_JS*/", js.replace("</script", "<\\/script"))
            .replace("/*LEAFLET_LICENSE*/", licence.replace("*/", "* /"))
            .replace("/*DATA*/null", payload))
    for a, b in local_wording().items():
        assert a in page, a
        page = page.replace(a, b)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(page)
    n = {k: len(v["rows"]) if isinstance(v, dict) and "rows" in v else len(v)
         for k, v in data.items() if k in ("streams", "buildings", "crossings", "stretches", "bridges", "places")}
    print(f"wrote {OUT / 'index.html'} ({len(page) / 1e6:.1f} MB): {n}")


if __name__ == "__main__":
    main()
