"""USGS stream gauges: lists, details, yearly floods and daily flows.

Read from USGS's Water Data API (api.waterdata.usgs.gov, OGC API version 1). It replaced
waterservices.usgs.gov and the NWIS peak-flow page, which USGS switches off in February 2027.

Every answer is handed back as the tab-separated "rdb" text the old services gave, with the
columns the steps and the data library (floodrisk/library.py) use. Three things differ underneath:

  - Times. The new service gives a flood's date and hour in UTC. The old one gave them in the gauge's
    standard time, all year. They are turned back, or a flood late in the evening would move to the next day.
  - Codes. Notes on a flood are words now (REGULATED); they are turned back into the NWIS codes (6)
    with USGS's own table.
  - Flow and water level are separate records of a flood; they are joined again into one row.
  - Some floods, and some notes on floods, did not make it across. They were saved from the old service in
    December 2026 in data/usgs_peaks_saved.csv, and only fill what the new service leaves empty.

USGS limits how many requests one address may make in an hour. The functions ask for many gauges at once,
and wait when told to. A free key from USGS raises the limit: put it in the USGS_API_KEY environment variable.
"""
import csv
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

API = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
SAVED = Path(__file__).resolve().parents[1] / "data" / "usgs_peaks_saved.csv"
PAGE = 50_000                                            # the most rows USGS gives in one answer
BATCH = 50                                               # gauges asked for at once
# Hours from UTC of each standard time
STANDARD = {"EST": -5, "CST": -6, "MST": -7, "PST": -8, "AKST": -9, "HST": -10, "AST": -4}
# https://api.waterdata.usgs.gov/docs/ogcapi/migration, "Qualifier code mapping"
CODES = {"MAXDAILYMEAN": "1", "ESTIMATED": "2", "DAMFAILURE": "3", "LESSTHAN": "4", "UNKNOWNREGULATION": "5",
         "REGULATED": "6", "HISTORIC": "7", "GREATERTHAN": "8", "EVENT": "9", "YEARUNKNOWN": "A", "DAYUNKNOWN": "Bd",
         "MONTHUNKNOWN": "Bm", "URBAN": "C", "OTHERAGENCY": "F", "OPPORTUNISTIC": "O", "REVISED": "R"}
FLOW, STAGE, DAILY_MEAN = "00060", "00065", "00003"


def _ask(url, params):
    """One answer as JSON, waiting out dropped connections, busy servers and the hourly limit."""
    key = os.environ.get("USGS_API_KEY")
    faults = limited = 0
    while True:
        try:
            r = requests.get(url, params=params, headers={"X-Api-Key": key} if key else {}, timeout=300)
            if r.status_code == 429 and limited < 12:    # over the hourly limit
                limited += 1
                after = r.headers.get("Retry-After", "")
                wait = min(int(after), 3600) + 1 if after.isdigit() else 300
                print(f"  USGS's limit on requests is reached; carrying on in {wait / 60:.0f} min", flush=True)
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.ConnectionError, requests.Timeout, ValueError, requests.HTTPError) as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            faults += 1
            if faults == 5 or (status is not None and 400 <= status < 500):
                raise
            time.sleep(5 * 2 ** (faults - 1))


def rows(collection, **params):
    """Every record of a collection that matches, with its position as "lonlat" where asked for."""
    url, params, out = f"{API}/{collection}/items", {"f": "json", "limit": PAGE, **params}, []
    while url:
        page = _ask(url, params)
        for f in page["features"]:
            p = f["properties"]
            p["lonlat"] = (f.get("geometry") or {}).get("coordinates")
            out.append(p)
        url = next((l["href"] for l in page.get("links", []) if l["rel"] == "next"), None) if page["features"] else None
        params = None                                    # the next page's address carries them
    return out


def _site(row):
    return row["monitoring_location_id"].split("-", 1)[1]


def _ids(sites):
    return ",".join(f"USGS-{s}" for s in sites)


def _batches(sites):
    sites = list(dict.fromkeys(sites))
    return [sites[i:i + BATCH] for i in range(0, len(sites), BATCH)]


def _rdb(columns, table):
    """rdb text: names, a line of widths, the rows. "" for no rows."""
    if not table:
        return ""
    text = lambda v: "" if v is None else str(v).replace("\t", " ")
    return "\n".join(["\t".join(columns), "\t".join(["15s"] * len(columns)),
                      *("\t".join(text(v) for v in r) for r in table)]) + "\n"


# ------------------------------------------------------------------ lists and details
def _place(m):
    lon, lat = m["lonlat"]
    return ["USGS", m["monitoring_location_number"], m["monitoring_location_name"], m["site_type_code"],
            round(lat, 8), round(lon, 8)]


PLACE = ["agency_cd", "site_no", "station_nm", "site_tp_cd", "dec_lat_va", "dec_long_va"]


def gauge_list(which, bbox):
    """The gauges in a box (west, south, east, north), as rdb text.

    "peaks_daily": stream gauges with yearly floods (data_type_cd "pk") or daily flows ("dv"), with the first
                   and last date of each. count_nu is the days from first to last: gaps are not known here.
    "active":      stream and lake gauges with floods, daily or continuous records of anything."""
    box = ",".join(f"{v:.6f}" for v in bbox)
    # Old "ST" meant every kind of stream site: rivers, canals, ditches, tidal streams
    kinds = ("ST",) if which == "peaks_daily" else ("ST", "LK")
    sites = {m["monitoring_location_number"]: m for m in rows("monitoring-locations", bbox=box, agency_code="USGS")
             if m["site_type_code"].split("-")[0] in kinds and m["lonlat"]}
    keep = "monitoring_location_id,parameter_code,statistic_id,computation_identifier,begin,end"
    if which == "active":
        have = {_site(t) for t in rows("time-series-metadata", bbox=box, properties=keep, skipGeometry="true")}
        return _rdb(PLACE, [_place(sites[s]) for s in sorted(have & set(sites))])
    spans = {}
    for t in (rows("time-series-metadata", bbox=box, computation_identifier="Max At Event Time",
                   properties=keep, skipGeometry="true") +
              rows("time-series-metadata", bbox=box, parameter_code=FLOW, statistic_id=DAILY_MEAN,
                   properties=keep, skipGeometry="true")):
        daily = t["statistic_id"] == DAILY_MEAN
        if _site(t) not in sites or not t["begin"] or not (daily or t["parameter_code"] in (FLOW, STAGE)):
            continue
        k, a, b = (_site(t), "dv" if daily else "pk"), t["begin"][:10], t["end"][:10]
        old = spans.get(k, (a, b))
        spans[k] = (min(a, old[0]), max(b, old[1]))
    table = [[*_place(sites[s]), kind, FLOW if kind == "dv" else "", DAILY_MEAN if kind == "dv" else "", a, b,
              (datetime.fromisoformat(b) - datetime.fromisoformat(a)).days + 1]
             for (s, kind), (a, b) in sorted(spans.items())]
    return _rdb(PLACE + ["data_type_cd", "parm_cd", "stat_cd", "begin_date", "end_date", "count_nu"], table)


def details(sites):
    """Name, position and drainage area (sq mi) of these gauges, as rdb text."""
    got = [m for b in _batches(sites) for m in rows("monitoring-locations", id=_ids(b)) if m["lonlat"]]
    return _rdb(PLACE + ["drain_area_va"], sorted([*_place(m), m["drainage_area"]] for m in got))


# ------------------------------------------------------------------ yearly floods
def _when(p, zone):
    """A flood's date (YYYY-MM-DD, 00 for an unknown day or month) and hour, in the gauge's standard time."""
    if p["time_of_day"] and p["day"]:
        t = datetime.fromisoformat(f"{p['time']}T{p['time_of_day']}")
        t = t.astimezone(timezone(timedelta(hours=zone)))
        return f"{t:%Y-%m-%d}", f"{t:%H:%M}"
    notes = p["qualifier"] or []
    month = 0 if "MONTHUNKNOWN" in notes else p["month"] or 0
    day = 0 if "DAYUNKNOWN" in notes or not month else p["day"] or 0
    return f"{p['year']:04d}-{month:02d}-{day:02d}", ""


def _saved():
    """{gauge: rows} of data/usgs_peaks_saved.csv: floods, and notes on floods, that the old service had and
    the new one lacks (Pennsylvania, New York, New Jersey, Connecticut and their neighbours)."""
    out = defaultdict(list)
    if SAVED.exists():
        with open(SAVED, newline="") as f:
            for r in csv.DictReader(f):
                out[r["site_no"]].append(r)
    return out


def peak_rows(sites, records, zones, saved):
    """The "peaks" records of these gauges as rows of [agency, gauge, date, hour, flow, codes, water level]."""
    flow, stage = {}, defaultdict(list)
    for p in records:
        site = _site(p)
        day, hour = _when(p, zones.get(site, -5))
        notes = p["qualifier"] or []
        if p["parameter_code"] == STAGE:
            stage[site, p["water_year"]].append((day, hour, p["value"], notes))
        elif p["parameter_code"] == FLOW:
            # USGS lists some gauges' floods twice, word for word
            r = flow.setdefault((site, day, p["value"]), [site, p["water_year"], day, hour, p["value"], set()])
            r[5].update(CODES[q] for q in notes if q in CODES)
    table, years = [], set()
    for site, year, day, hour, value, codes in flow.values():
        years.add((site, year))
        # GHNOTASSCPKQ: the year's highest water, but not from its highest flow (an ice jam, say)
        level = next((v for d, _, v, notes in stage[site, year] if d == day and "GHNOTASSCPKQ" not in notes), "")
        for s in saved.get(site, []):
            if s["peak_dt"] == day and float(s["peak_va"] or -1) == float(value):
                codes = codes | set(s["peak_cd"].split(",")) - {""}
        table.append(["USGS", site, day, hour, value, ",".join(sorted(codes)), level])
    for site in sites:
        for s in saved.get(site, []):
            y, m = int(s["peak_dt"][:4]), int(s["peak_dt"][5:7])
            y += m >= 10                                 # the water year starts in October
            if s["peak_va"] and (site, y) not in years:
                years.add((site, y))
                table.append(["USGS", site, s["peak_dt"], s["peak_tm"], s["peak_va"], s["peak_cd"], s["gage_ht"]])
    for (site, year), levels in stage.items():           # years with a water level but no flow
        if levels and (site, year) not in years:
            day, hour, value, _ = max(levels, key=lambda s: float(s[2]))
            table.append(["USGS", site, day, hour, "", "", value])
    return sorted(table, key=lambda r: (r[1], r[2]))


def peaks(sites):
    """Every yearly flood of these gauges, as rdb text: date, hour, flow (cfs), codes, water level (ft)."""
    table, saved = [], _saved()
    for batch in _batches(sites):
        zones = {m["monitoring_location_number"]: STANDARD.get(m["time_zone_abbreviation"], -5)
                 for m in rows("monitoring-locations", id=_ids(batch), skipGeometry="true")}
        table += peak_rows(batch, rows("peaks", monitoring_location_id=_ids(batch), skipGeometry="true"), zones, saved)
    return _rdb(["agency_cd", "site_no", "peak_dt", "peak_tm", "peak_va", "peak_cd", "gage_ht"],
                sorted(table, key=lambda r: (r[1], r[2])))


# ------------------------------------------------------------------ daily flows
def daily(sites, start="1900-01-01", end=None):
    """Daily mean flows (cfs) between two dates, as {gauge: rdb text}, "" for a gauge with none.

    A gauge with more than one flow record (a second channel, say) gives its longest."""
    out = {}
    for batch in _batches(sites):
        series = defaultdict(lambda: defaultdict(dict))
        for d in rows("daily", monitoring_location_id=_ids(batch), parameter_code=FLOW, statistic_id=DAILY_MEAN,
                      time=f"{start}/{end or '..'}", skipGeometry="true",
                      properties="monitoring_location_id,time_series_id,time,value"):
            series[_site(d)][d["time_series_id"]][d["time"][:10]] = d["value"]
        for s in batch:
            best = max(series[s].values(), key=len) if series[s] else {}
            out[s] = _rdb(["agency_cd", "site_no", "datetime", f"flow_{FLOW}_{DAILY_MEAN}"],
                          [["USGS", s, day, best[day]] for day in sorted(best)])
    return out
