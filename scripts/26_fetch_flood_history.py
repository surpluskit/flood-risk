"""Step 26 (Stage 8): download the record of past floods, for checking the model against history.

Saves to data/processed/:
  history_gauges.csv      every USGS stream gauge with a flood-peak record in and around the
                          study area: location, catchment area, years of record
  history_peaks.csv       the largest flow of every year at those gauges (USGS peak-flow file),
                          with USGS's own codes (e.g. 5/6 = affected by dams or diversions)
  history_daily_flow.csv  daily mean flow at those gauges for the weeks around the three
                          historic floods (1955, 2004, 2006), for measuring how much of the rain
                          ran off
  history_rain_stations.csv / history_rain.csv
                          every NOAA rain gauge within HISTORY_RAIN_RADIUS_KM of the reference point that
                          reported during one of the historic floods, and its daily rain over
                          those weeks

Run:  python scripts/26_fetch_flood_history.py     (about a minute)
"""
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library
from floodrisk.config import (CHECK_NAME, CHECK_SITE, FREQ_MIN_YEARS, HISTORY_BBOX, HISTORY_BELOW_DAM,
                              HISTORY_EVENTS, HISTORY_RAIN_RADIUS_KM, KM_FROM_REF, MM_PER_INCH, PROCESSED, RAW,
                              REF_POINT)
from floodrisk.names import gauge_name, stream_part

OUT = PROCESSED
CACHE = RAW / "history_dv"
CACHE.mkdir(parents=True, exist_ok=True)
CHECK_RAIN_KM = 15             # the check gauge's rain gauge: at most this far away


def daily_flows(sites, start, end):
    """These gauges' flows between two dates, as {gauge: text}, kept in RAW/history_dv so a rerun does not
    download again. "" (no flows then) is kept too."""
    paths = {s: CACHE / f"dv_{s}_{start}_{end}.rdb" for s in sites}
    for s, text in library.gauges_daily([s for s in sites if not paths[s].exists()], start, end).items():
        paths[s].write_text(text)
    texts = {s: p.read_text() for s, p in paths.items()}
    return {s: "" if t == "NO DATA" else t for s, t in texts.items()}


def rdb(text):
    """USGS tab-separated 'rdb' text to a table (comment lines start with #; row 2 is column widths)."""
    body = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
    return pd.read_csv(io.StringIO(body), sep="\t", dtype=str).iloc[1:]


print("1/4  USGS gauges with a flood-peak record...")
cat = rdb(library.gauge_list("peaks_daily", HISTORY_BBOX))
cat = cat[cat.data_type_cd == "pk"].drop_duplicates("site_no")
info = rdb(library.gauge_rows("details", cat.site_no))
pk = rdb(library.gauge_rows("peaks", cat.site_no))
by_site = pk.assign(day=pk.peak_dt.str.replace("-00", "-01")).groupby("site_no").day
cat["begin_date"], cat["end_date"] = cat.site_no.map(by_site.min()), cat.site_no.map(by_site.max())
cat["count_nu"] = cat.site_no.map(by_site.size()).fillna(0).astype(int)
g = info[["site_no", "station_nm", "dec_lat_va", "dec_long_va", "drain_area_va"]].merge(
    cat[["site_no", "begin_date", "end_date", "count_nu"]], on="site_no")
g.columns = ["site_no", "name", "lat", "lon", "usgs_sq_mi", "first_peak", "last_peak", "n_peaks"]
g.to_csv(OUT / "history_gauges.csv", index=False)
print(f"     {len(g)} gauges")

print("2/4  Their yearly flood peaks...")
pk = pk[["site_no", "peak_dt", "peak_va", "peak_cd", "gage_ht"]].rename(
    columns={"peak_dt": "date", "peak_va": "peak_cfs", "peak_cd": "codes", "gage_ht": "stage_ft"})
pk["peak_cfs"] = pd.to_numeric(pk.peak_cfs, errors="coerce")
pk.to_csv(OUT / "history_peaks.csv", index=False)
print(f"     {len(pk)} peaks")

print("3/4  Daily flows around the historic floods...")
frames = []
flows = {ev: daily_flows(list(g.site_no), start, end) for ev, (start, end, _) in HISTORY_EVENTS.items()}
for site in g.site_no:
    for ev in HISTORY_EVENTS:
        text = flows[ev][site]
        if not text:
            continue                                     # no daily flows at this gauge then
        dv = rdb(text)
        cols = [c for c in dv.columns if c.endswith("_00060_00003")]
        if dv.empty or not cols:
            continue
        frames.append(pd.DataFrame({"site_no": site, "event": ev, "date": dv.datetime,
                                    "flow_cfs": pd.to_numeric(dv[cols[0]], errors="coerce")}).dropna())
dv = pd.concat(frames)
dv.to_csv(OUT / "history_daily_flow.csv", index=False)
print(f"     {dv.groupby(['site_no', 'event']).ngroups} gauge-floods with daily flows")

print("4/4  Rain gauges (NOAA GHCN-Daily)...")
names = {l[:11]: l[41:71].strip() for l in library.ghcn("ghcnd-stations.txt").splitlines()}
lon0, lat0 = REF_POINT
years = {int(start[:4]) for start, _, _ in HISTORY_EVENTS.values()}
cand = []
for line in library.ghcn("ghcnd-inventory.txt").splitlines():
    sid, lat, lon, element, y0, y1 = line.split()
    if element != "PRCP" or not any(int(y0) <= y <= int(y1) for y in years):
        continue
    lat, lon = float(lat), float(lon)
    km = 6371 * math.hypot(math.radians(lat - lat0), math.radians(lon - lon0) * math.cos(math.radians(lat0)))
    if km <= HISTORY_RAIN_RADIUS_KM:
        cand.append(dict(station=sid, name=names.get(sid, sid), lat=lat, lon=lon, **{KM_FROM_REF: round(km, 1)}))
rows, keep = [], []
cols = ["id", "date", "element", "value", "mflag", "qflag", "sflag", "obstime"]
for st in cand:
    text = library.ghcn(f"csv/by_station/{st['station']}.csv")
    df = pd.read_csv(io.StringIO(text), dtype=str, **({} if text.startswith("ID") else {"names": cols}))
    df.columns = cols
    df = df[(df.element == "PRCP") & df.qflag.isna()]
    d = pd.to_datetime(df.date, format="%Y%m%d")
    got = False
    for ev, (start, end, _) in HISTORY_EVENTS.items():
        m = (d >= start) & (d <= end)
        if m.sum() >= 0.9 * ((pd.Timestamp(end) - pd.Timestamp(start)).days + 1):   # nearly complete
            rows.append(pd.DataFrame({"station": st["station"], "event": ev, "date": d[m].dt.date,
                                      "rain_in": (df.value[m].astype(float) / 10 / MM_PER_INCH).round(2),
                                      "obs_hour": df.obstime[m]}))
            got = True
    if got:
        keep.append(st)
pd.DataFrame(keep).sort_values(KM_FROM_REF).to_csv(OUT / "history_rain_stations.csv", index=False)
pd.concat(rows).to_csv(OUT / "history_rain.csv", index=False)
print(f"     {len(keep)} rain gauges reported through at least one of the floods")

# ------------------------------------------------------------------ the check gauge (step 27, check A)
if CHECK_SITE:
    print(f"Check gauge: {CHECK_NAME} ({CHECK_SITE}), set in the locale file")
else:
    print("5/5  Choosing the check gauge: whole catchment in the model, a flood record, a rain gauge beside it...")
    gc = pd.read_csv(OUT / "gauge_check.csv", dtype={"site_no": str})
    gc = gc[~gc.area_is_minimum.astype(bool) & (gc.difference_pct.abs() <= 25)]     # model's catchment = USGS's
    pk["year"] = pd.to_datetime(pk.date.str.replace("-00", "-01"), errors="coerce").dt.year
    codes = pk.codes.fillna("").str.replace(" ", "")
    natural = pk[pk.peak_cfs.notna() & ~codes.str.contains("1|3|5|6") & ~pk.site_no.isin(HISTORY_BELOW_DAM)]
    inv = pd.read_csv(io.StringIO(library.ghcn("ghcnd-inventory.txt")), sep=r"\s+", header=None,
                      names=["id", "lat", "lon", "element", "y0", "y1"])
    inv = inv[(inv.element == "PRCP") & inv.id.str.startswith("US")]
    best = None
    for r in gc.itertuples():
        yrs = natural[natural.site_no == r.site_no].year.dropna().astype(int)
        if len(yrs) < FREQ_MIN_YEARS:
            continue
        d = 6371 * np.hypot(np.radians(inv.lat - r.lat), np.radians(inv.lon - r.lon) * np.cos(np.radians(r.lat)))
        for st in inv[d <= CHECK_RAIN_KM].itertuples():
            overlap = int(((yrs >= st.y0) & (yrs <= st.y1)).sum())
            if overlap >= 10 and (best is None or overlap > best[0]):
                best = (overlap, r, st)
    if best is None:
        print("     none: check A of step 27 is skipped")
    else:
        overlap, r, st = best
        chosen = dict(site=r.site_no, name=stream_part(gauge_name(r.name)).replace(" R", " River"),
                      rain_station=st.id, rain_name=names.get(st.id, st.id).title())
        json.dump(chosen, open(OUT / "check_gauge.json", "w"), indent=2)
        print(f"     {r.name}: {overlap} flood years with rain measured at {chosen['rain_name']}")
        text = library.ghcn(f"csv/by_station/{st.id}.csv")
        df = pd.read_csv(io.StringIO(text), dtype=str, **({} if text.startswith("ID") else {"names": cols}))
        df.columns = cols
        df = df[(df.element == "PRCP") & df.qflag.isna()]
        pd.DataFrame({"date": pd.to_datetime(df.date, format="%Y%m%d"),
                      "rain_in": (df.value.astype(float) / 10 / MM_PER_INCH).round(2)}).sort_values("date").to_csv(
            OUT / f"daily_rain_{st.id}.csv", index=False)
print("Done.")
