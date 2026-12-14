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
                          every NOAA rain gauge within HISTORY_RAIN_RADIUS_KM of Tafton that
                          reported during one of the historic floods, and its daily rain over
                          those weeks

Run:  python scripts/26_fetch_flood_history.py     (about a minute)
"""
import io
import math
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import HISTORY_BBOX, HISTORY_EVENTS, HISTORY_RAIN_RADIUS_KM, MM_PER_INCH, TAFTON

OUT = Path("data/processed")
SITE_URL = "https://waterservices.usgs.gov/nwis/site/"
PEAK_URL = "https://nwis.waterdata.usgs.gov/nwis/peak"
DV_URL = "https://waterservices.usgs.gov/nwis/dv/"
GHCN = "https://noaa-ghcn-pds.s3.amazonaws.com"


def get(url, **params):
    r = requests.get(url, params=params, timeout=180)
    r.raise_for_status()
    return r.text


def rdb(text):
    """USGS tab-separated 'rdb' text to a table (comment lines start with #; row 2 is column widths)."""
    body = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
    return pd.read_csv(io.StringIO(body), sep="\t", dtype=str).iloc[1:]


print("1/4  USGS gauges with a flood-peak record...")
w, s, e, n = HISTORY_BBOX
cat = rdb(get(SITE_URL, format="rdb", bBox=f"{w},{s},{e},{n}", siteType="ST", siteStatus="all",
              seriesCatalogOutput="true", outputDataTypeCd="pk"))
cat = cat[cat.data_type_cd == "pk"].drop_duplicates("site_no")
info = rdb(get(SITE_URL, format="rdb", sites=",".join(cat.site_no), siteOutput="expanded", siteStatus="all"))
g = info[["site_no", "station_nm", "dec_lat_va", "dec_long_va", "drain_area_va"]].merge(
    cat[["site_no", "begin_date", "end_date", "count_nu"]], on="site_no")
g.columns = ["site_no", "name", "lat", "lon", "usgs_sq_mi", "first_peak", "last_peak", "n_peaks"]
g.to_csv(OUT / "history_gauges.csv", index=False)
print(f"     {len(g)} gauges")

print("2/4  Their yearly flood peaks...")
pk = rdb(get(PEAK_URL, site_no=list(g.site_no), agency_cd="USGS", format="rdb"))
pk = pk[["site_no", "peak_dt", "peak_va", "peak_cd", "gage_ht"]].rename(
    columns={"peak_dt": "date", "peak_va": "peak_cfs", "peak_cd": "codes", "gage_ht": "stage_ft"})
pk["peak_cfs"] = pd.to_numeric(pk.peak_cfs, errors="coerce")
pk.to_csv(OUT / "history_peaks.csv", index=False)
print(f"     {len(pk)} peaks")

print("3/4  Daily flows around the historic floods...")
frames = []
for site in g.site_no:
    for ev, (start, end, _) in HISTORY_EVENTS.items():
        try:
            dv = rdb(get(DV_URL, format="rdb", sites=site, parameterCd="00060", statCd="00003",
                         startDT=start, endDT=end))
        except requests.HTTPError:
            continue                                     # no daily flows at this gauge then
        cols = [c for c in dv.columns if c.endswith("_00060_00003")]
        if dv.empty or not cols:
            continue
        frames.append(pd.DataFrame({"site_no": site, "event": ev, "date": dv.datetime,
                                    "flow_cfs": pd.to_numeric(dv[cols[0]], errors="coerce")}).dropna())
dv = pd.concat(frames)
dv.to_csv(OUT / "history_daily_flow.csv", index=False)
print(f"     {dv.groupby(['site_no', 'event']).ngroups} gauge-floods with daily flows")

print("4/4  Rain gauges (NOAA GHCN-Daily)...")
names = {l[:11]: l[41:71].strip() for l in get(f"{GHCN}/ghcnd-stations.txt").splitlines()}
lon0, lat0 = TAFTON
years = {int(start[:4]) for start, _, _ in HISTORY_EVENTS.values()}
cand = []
for line in get(f"{GHCN}/ghcnd-inventory.txt").splitlines():
    sid, lat, lon, element, y0, y1 = line.split()
    if element != "PRCP" or not any(int(y0) <= y <= int(y1) for y in years):
        continue
    lat, lon = float(lat), float(lon)
    km = 6371 * math.hypot(math.radians(lat - lat0), math.radians(lon - lon0) * math.cos(math.radians(lat0)))
    if km <= HISTORY_RAIN_RADIUS_KM:
        cand.append(dict(station=sid, name=names.get(sid, sid), lat=lat, lon=lon, km_from_tafton=round(km, 1)))
rows, keep = [], []
cols = ["id", "date", "element", "value", "mflag", "qflag", "sflag", "obstime"]
for st in cand:
    text = get(f"{GHCN}/csv/by_station/{st['station']}.csv")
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
pd.DataFrame(keep).sort_values("km_from_tafton").to_csv(OUT / "history_rain_stations.csv", index=False)
pd.concat(rows).to_csv(OUT / "history_rain.csv", index=False)
print(f"     {len(keep)} rain gauges reported through at least one of the floods")
print("Done.")
