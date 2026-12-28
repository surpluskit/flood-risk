"""Bridges over water, from state or national records, in one common table.

NATIONAL (every area but the pilot): the National Bridge Inventory (NBI), FHWA's yearly record of
every public road bridge of more than 20 ft, which every state reports to the same coding guide
(FHWA Recording and Coding Guide, 1995). Read for the area's box from the US DOT's National
Transportation Atlas Database (NTAD, NBI as of June 2025); if that can't be reached, from NTAD's
older copy on geo.dot.gov (June 2023), then from FHWA's own state files (fhwa.dot.gov), newest year
first. Large culverts (over 20 ft) are in it too, coded as culverts (item 62).

STATE (the pilot): PennDOT's open data, which carries the same NBI items under its own field names.

Either way the table has: brkey (the bridge's id), road (item 7, the road on it), crosses (6A),
owner, lon, lat (16, 17), year_built (27), length_ft (49), maxspan_ft (48), service_under (42B),
wateradeq (71), scourcrit (113), chanrating (61), culvrating (62).
"""
import io
import json

import pandas as pd
import requests

from . import library, schema

NTAD_URL = ("https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/"
            "NTAD_National_Bridge_Inventory/FeatureServer/0/query")
NTAD_OLD_URL = "https://geo.dot.gov/server/rest/services/Hosted/National_Bridge_Inventory/FeatureServer/0/query"
# Each copy's field names -> the NBI item names of FHWA's delimited files. The older copy shortens them.
NTAD_FIELDS = {k: k for k in ("STRUCTURE_NUMBER_008", "FACILITY_CARRIED_007", "FEATURES_DESC_006A", "OWNER_022",
                              "YEAR_BUILT_027", "STRUCTURE_LEN_MT_049", "MAX_SPAN_LEN_MT_048", "SERVICE_UND_042B",
                              "WATERWAY_EVAL_071", "SCOUR_CRITICAL_113", "CHANNEL_COND_061",
                              "CULVERT_COND_062")} | {"LATDD": "lat", "LONGDD": "lon"}
NTAD_OLD_FIELDS = {"structure_": "STRUCTURE_NUMBER_008", "facility_c": "FACILITY_CARRIED_007",
               "features_d": "FEATURES_DESC_006A", "owner_022": "OWNER_022", "year_built": "YEAR_BUILT_027",
               "structur_3": "STRUCTURE_LEN_MT_049", "max_span_l": "MAX_SPAN_LEN_MT_048",
               "service_un": "SERVICE_UND_042B", "waterway_e": "WATERWAY_EVAL_071", "scour_crit": "SCOUR_CRITICAL_113",
               "channel_co": "CHANNEL_COND_061", "culvert_co": "CULVERT_COND_062", "latdd": "lat", "longdd": "lon"}
NTAD = [(2025, NTAD_URL, NTAD_FIELDS, "OBJECTID"),           # NBI year, address, fields, order: newest first
        (2023, NTAD_OLD_URL, NTAD_OLD_FIELDS, "structure_")]
NBI_URL = "https://www.fhwa.dot.gov/bridge/nbi/{year}/delimited/{state}{yy}.txt"
FT_PER_M = 3.28084
# NBI item 22 (owner) and 21 (maintenance), the commonest codes
OWNER = {"01": "State Highway Agency", "02": "County Highway Agency", "03": "Town or Township Highway Agency",
         "04": "City or Municipal Highway Agency", "11": "State Park, Forest, or Reservation Agency",
         "12": "Local Park, Forest, or Reservation Agency", "21": "Other State Agencies", "25": "Other Local Agencies",
         "26": "Private (other than railroad)", "27": "Railroad", "31": "State Toll Authority",
         "32": "Local Toll Authority", "60": "Other Federal Agencies", "62": "Bureau of Indian Affairs",
         "64": "U.S. Forest Service", "66": "National Park Service", "68": "Bureau of Land Management",
         "69": "Bureau of Reclamation", "70": "Corps of Engineers (Civil)", "80": "Unknown"}
STATE_FIPS = {"AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10",
              "DC": "11", "FL": "12", "GA": "13", "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19",
              "KS": "20", "KY": "21", "LA": "22", "ME": "23", "MD": "24", "MA": "25", "MI": "26", "MN": "27",
              "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33", "NJ": "34", "NM": "35",
              "NY": "36", "NC": "37", "ND": "38", "OH": "39", "OK": "40", "OR": "41", "PA": "42", "RI": "44",
              "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53",
              "WV": "54", "WI": "55", "WY": "56", "PR": "72"}


def _dms(value, deg_digits):
    """NBI position: DDMMSSss (latitude) or DDDMMSSss (longitude) -> decimal degrees."""
    v = str(value).strip().strip("'").zfill(deg_digits + 6)
    try:
        d, m, s = int(v[:deg_digits]), int(v[deg_digits:deg_digits + 2]), int(v[deg_digits + 2:]) / 100
    except ValueError:
        return float("nan")
    return d + m / 60 + s / 3600 if d else float("nan")


def fetch_nbi_ntad(bbox):
    """Every NBI record in the box from the first NTAD copy that answers, in the common form, and its NBI year."""
    for i, (year, url, fields, order) in enumerate(NTAD):
        try:
            return _read_ntad(url, fields, order, bbox), year
        except (requests.RequestException, ValueError, KeyError) as e:
            if i == len(NTAD) - 1:
                raise
            print(f"  NBI {year} (NTAD): {e}; trying the older copy")


def _read_ntad(url, fields, order, bbox):
    rows, offset = [], 0
    while True:
        r = requests.get(url, params=dict(
            where="1=1", geometry=",".join(map(str, bbox)), geometryType="esriGeometryEnvelope", inSR=4326,
            spatialRel="esriSpatialRelIntersects", outFields=",".join(fields), returnGeometry="false",
            orderByFields=order, resultOffset=offset, resultRecordCount=1000, f="json"), timeout=300)
        r.raise_for_status()
        page = r.json()
        if "error" in page:
            raise requests.HTTPError(str(page["error"]))
        rows += [f["attributes"] for f in page["features"]]
        offset += len(page["features"])
        if not page.get("exceededTransferLimit") or not page["features"]:
            break
    raw = (pd.DataFrame(rows) if rows else pd.DataFrame(columns=list(fields))).rename(columns=fields)
    return normalise_nbi(raw)


def fetch_nbi(states, bbox, years):
    """Every NBI record in the box: NTAD's copy, else the first year in `years` that FHWA has published.

    Returns (table in the common form, the NBI year used)."""
    files = library.cell_files("bridges", bbox, ".csv")
    if files:                                            # the data library's copy
        B = pd.concat([read_bridges(p) for p in files], ignore_index=True)
        w, s, e, n = bbox
        year = int(B.pop("nbi_year").min())
        return B[B.lon.between(w, e) & B.lat.between(s, n)].drop_duplicates().reset_index(drop=True), year
    try:
        return fetch_nbi_ntad(bbox)
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"  NBI (NTAD): {e}; trying FHWA's files")
    west, south, east, north = bbox
    for year in years:
        frames = []
        try:
            for st in states:
                url = NBI_URL.format(year=year, state=st, yy=str(year)[2:])
                r = requests.get(url, timeout=300)
                r.raise_for_status()
                raw = pd.read_csv(io.StringIO(r.content.decode("latin-1")), dtype=str, quotechar="'",
                                  skipinitialspace=True, on_bad_lines="skip")
                raw.columns = [c.strip().strip("'") for c in raw.columns]
                if "LAT_016" not in raw.columns:
                    raise ValueError(f"{url}: not the NBI's legacy delimited format")
                frames.append(raw)
        except (requests.RequestException, ValueError) as e:
            print(f"  NBI {year}: {e}; trying an earlier year")
            continue
        raw = pd.concat(frames, ignore_index=True)
        lat = raw.LAT_016.map(lambda v: _dms(v, 2))
        lon = -raw.LONG_017.map(lambda v: _dms(v, 3))
        raw = raw[(lon > west) & (lon < east) & (lat > south) & (lat < north)].copy()
        raw["lat"], raw["lon"] = lat[raw.index], lon[raw.index]
        return normalise_nbi(raw), year
    raise RuntimeError(f"no NBI file found for {states} in {list(years)}")


def normalise_nbi(raw):
    raw, notes = schema.conform_table("nbi", raw)            # stops if a column the model needs is gone
    for n in notes:
        print(f"  NOTE (nbi): {n}")
    s = lambda col: raw[col].astype(object).where(raw[col].notna(), "").astype(str).str.strip().str.strip("'")
    num = lambda col: pd.to_numeric(s(col), errors="coerce")
    owner = s("OWNER_022").str.zfill(2)
    out = pd.DataFrame({
        "brkey": s("STRUCTURE_NUMBER_008"), "road": s("FACILITY_CARRIED_007"), "crosses": s("FEATURES_DESC_006A"),
        "owner": owner.map(OWNER).fillna("Other (NBI owner code " + owner + ")"),
        "lon": raw.lon.round(6), "lat": raw.lat.round(6),
        "year_built": num("YEAR_BUILT_027"),
        "length_ft": (num("STRUCTURE_LEN_MT_049") * FT_PER_M).round(0),
        "maxspan_ft": (num("MAX_SPAN_LEN_MT_048") * FT_PER_M).round(0),
        "service_under": s("SERVICE_UND_042B"),
        "wateradeq": s("WATERWAY_EVAL_071").replace("", None),
        "scourcrit": s("SCOUR_CRITICAL_113").replace("", None),
        "chanrating": s("CHANNEL_COND_061").replace("", None),
        "culvrating": s("CULVERT_COND_062").replace("", None),
    }).reset_index(drop=True)
    out.attrs["notes"] = notes                               # step 3 saves them with the area
    return out


def normalise_penndot(features):
    """PennDOT's state and local bridge layers (GeoJSON features) in the common form."""
    B = pd.DataFrame([f["properties"] | {"lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1]}
                      for f in features if f.get("geometry")])
    return pd.DataFrame({
        "brkey": B.BRKEY, "road": B.FACILITY, "crosses": B.FEATINT, "owner": B.MAINT_RESP_DESC,
        "lon": B.lon, "lat": B.lat, "year_built": B.YEARBUILT, "length_ft": B.LENGTH, "maxspan_ft": B.MAXSPAN,
        "service_under": B.SERVTYPUND, "wateradeq": B.WATERADEQ, "scourcrit": B.SCOURCRIT,
        "chanrating": B.CHANRATING, "culvrating": B.CULVRATING})


def read_bridges(path):
    return pd.read_csv(path, dtype={"brkey": str, "service_under": str, "wateradeq": str,
                                    "scourcrit": str, "chanrating": str, "culvrating": str})


def load_bridges(processed, state_data):
    """The bridges saved by step 3, in the common form."""
    if state_data == "penndot":
        feats = [f for name in ("bridges_state.geojson", "bridges_local.geojson")
                 for f in json.load(open(processed / name))["features"]]
        return normalise_penndot(feats)
    return read_bridges(processed / "bridges_nbi.csv")
