"""Step 17 (Stage 5, El Niño / La Niña): download the ocean index and the flood records.

Saves to data/processed/:
  enso_oni.csv            NOAA's official Oceanic Niño Index (ONI), 1950-today: the
                          3-month average sea-surface temperature anomaly in the
                          Niño 3.4 box of the tropical Pacific (NOAA CPC)
  enso_nino34_long.csv    the same box back to 1870, monthly anomaly (HadISST,
                          via NOAA PSL), so the century-long rain gauges can be used
  usgs_annual_peaks.csv   largest instantaneous flow of every year at the local
                          USGS gauges (USGS peak-flow file)
  usgs_daily_flow_*.csv   daily mean flow at the long, mostly natural gauges
  enso_rain_stations.csv  every NOAA rain gauge within ENSO_RAIN_RADIUS_KM with a long record
And to data/raw/enso_rain/ (not stored on GitHub): the daily rain of each of those gauges.

Run:  python scripts/17_fetch_enso.py     (under a minute)
"""
import io
import math
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library
from floodrisk.config import (ENSO_FLOW_GAUGES, ENSO_RAIN_MIN_YEARS, ENSO_RAIN_RADIUS_KM, KM_FROM_REF,
                              MM_PER_INCH, PILOT, PROCESSED, RAW, REF_POINT, ROOT)

OUT = PROCESSED
OUT.mkdir(parents=True, exist_ok=True)
RAIN_DIR = RAW / "enso_rain"
RAIN_DIR.mkdir(parents=True, exist_ok=True)
ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
LONG_URL = "https://psl.noaa.gov/data/timeseries/month/data/nino34.long.anom.data"
PEAK_URL = "https://nwis.waterdata.usgs.gov/nwis/peak"
DV_URL = "https://waterservices.usgs.gov/nwis/dv/"
SEASON_MID = {"DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6,
              "JJA": 7, "JAS": 8, "ASO": 9, "SON": 10, "OND": 11, "NDJ": 12}


def get(url, **params):
    r = requests.get(url, params=params, timeout=120)
    r.raise_for_status()
    return r.text


def get_index(url, name):
    """The ocean indices are the same for every locale: if NOAA can't be reached, reuse the pilot's copy."""
    try:
        return get(url)
    except requests.RequestException as err:
        pilot = ROOT / "data" / "processed" / name
        if PILOT or not pilot.exists():
            raise
        print(f"     could not reach NOAA ({type(err).__name__}): using the pilot's {name}")
        return None


print("1/5  NOAA Oceanic Niño Index...")
text = get_index(ONI_URL, "enso_oni.csv")
if text is None:
    text = "header\n" + "\n".join(f"{r.season} {r.year} 0 {r.oni}" for r in pd.read_csv(OUT / "enso_oni.csv").itertuples())
rows = [line.split() for line in text.splitlines()[1:] if line.strip()]
oni = pd.DataFrame(rows, columns=["season", "year", "total_c", "oni"])
oni["year"] = oni.year.astype(int)
oni["month"] = oni.season.map(SEASON_MID)          # the middle month of the 3-month season
oni["oni"] = oni.oni.astype(float)
oni[["year", "month", "season", "oni"]].to_csv(OUT / "enso_oni.csv", index=False)
print(f"     {len(oni)} seasons, {oni.year.min()}-{oni.year.max()}; latest {oni.season.iloc[-1]} "
      f"{oni.year.iloc[-1]}: {oni.oni.iloc[-1]:+.2f} C")

print("2/5  Niño 3.4 back to 1870 (HadISST)...")
text = get_index(LONG_URL, "enso_nino34_long.csv")
if text is None:
    long_ = pd.read_csv(ROOT / "data" / "processed" / "enso_nino34_long.csv")
    text = "0 0\n" + "\n".join(f"{y} " + " ".join(str(v) for v in g.set_index("month").anom_c.reindex(range(1, 13)).fillna(-99.99))
                                for y, g in long_.groupby("year"))
lines = text.splitlines()
first, last = map(int, lines[0].split())
recs = []
for line in lines[1:]:
    parts = line.split()
    if len(parts) != 13 or not parts[0].isdigit():
        continue
    y = int(parts[0])
    for m, v in enumerate(parts[1:], start=1):
        v = float(v)
        if v > -90:                                   # -99.99 marks months not yet in
            recs.append((y, m, v))
pd.DataFrame(recs, columns=["year", "month", "anom_c"]).to_csv(OUT / "enso_nino34_long.csv", index=False)
print(f"     {len(recs)} months, {first}-{last}")

print("3/5  USGS annual flood peaks...")
text = library.gauge_rows("peaks", ENSO_FLOW_GAUGES) or get(PEAK_URL, site_no=list(ENSO_FLOW_GAUGES), agency_cd="USGS", format="rdb")
body = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
pk = pd.read_csv(io.StringIO(body), sep="\t", dtype=str).iloc[1:]       # row 2 is column widths
pk = pk[["site_no", "peak_dt", "peak_va", "peak_cd"]].rename(columns={"peak_dt": "date", "peak_va": "peak_cfs",
                                                                     "peak_cd": "codes"})
pk["peak_cfs"] = pd.to_numeric(pk.peak_cfs, errors="coerce")
pk.to_csv(OUT / "usgs_annual_peaks.csv", index=False)
print(f"     {len(pk)} annual peaks: " + ", ".join(f"{s} {n}" for s, n in pk.site_no.value_counts().items()))

print("4/5  USGS daily flows...")
for site in ENSO_FLOW_GAUGES:
    text = (library.gauge_daily(site, "1900-01-01") or
            get(DV_URL, format="rdb", sites=site, parameterCd="00060", statCd="00003", startDT="1900-01-01"))
    body = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
    dv = pd.read_csv(io.StringIO(body), sep="\t", dtype=str).iloc[1:]
    col = [c for c in dv.columns if c.endswith("_00060_00003")][0]
    dv = pd.DataFrame({"date": dv.datetime, "flow_cfs": pd.to_numeric(dv[col], errors="coerce")}).dropna()
    dv.to_csv(OUT / f"usgs_daily_flow_{site}.csv", index=False)
    print(f"     {site}: {len(dv)} days, {dv.date.iloc[0]} to {dv.date.iloc[-1]}")
print("5/5  Regional rain gauges (NOAA GHCN-Daily)...")
names = {l[:11]: l[41:71].strip() for l in library.ghcn("ghcnd-stations.txt").splitlines()}
lon0, lat0 = REF_POINT
stations = []
for line in library.ghcn("ghcnd-inventory.txt").splitlines():
    sid, lat, lon, element, y0, y1 = line.split()
    if element != "PRCP" or int(y1) - int(y0) < ENSO_RAIN_MIN_YEARS:
        continue
    lat, lon = float(lat), float(lon)
    km = 6371 * math.hypot(math.radians(lat - lat0), math.radians(lon - lon0) * math.cos(math.radians(lat0)))
    if km <= ENSO_RAIN_RADIUS_KM:
        stations.append(dict(station=sid, name=names.get(sid, sid), lat=lat, lon=lon, **{KM_FROM_REF: round(km, 1)},
                             first_year=int(y0), last_year=int(y1)))
st = pd.DataFrame(stations).sort_values(KM_FROM_REF)
for sid in st.station:
    text = library.ghcn(f"csv/by_station/{sid}.csv")
    cols = ["id", "date", "element", "value", "mflag", "qflag", "sflag", "obstime"]
    df = pd.read_csv(io.StringIO(text), dtype=str, **({} if text.startswith("ID") else {"names": cols}))
    df.columns = cols
    df = df[(df.element == "PRCP") & df.qflag.isna()]         # drop readings NOAA flagged as bad
    pd.DataFrame({"date": pd.to_datetime(df.date, format="%Y%m%d").dt.date,
                  "rain_in": (df.value.astype(float) / 10 / MM_PER_INCH).round(2)}).to_csv(
        RAIN_DIR / f"{sid}.csv", index=False)
st.to_csv(OUT / "enso_rain_stations.csv", index=False)
print(f"     {len(st)} gauges within {ENSO_RAIN_RADIUS_KM} km with {ENSO_RAIN_MIN_YEARS}+ years")
print("Done.")
