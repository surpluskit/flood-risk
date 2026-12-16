"""Step 1: download rainfall data.

Two kinds of rain data:
  A) HISTORY  - what actually fell each day at nearby NOAA rain gauges.
  B) DESIGN STORMS (NOAA Atlas 14) - official statistics such as
     "the 100-year, 24-hour storm at <reference point> is X inches". Engineers size
     culverts and bridges using these numbers.

Run:  python scripts/01_fetch_rain.py
"""
import ast
import io
import re
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import ATLAS14, MM_PER_INCH, PROCESSED, RAIN_STATIONS, REF_NAME, REF_POINT

OUT = PROCESSED
OUT.mkdir(parents=True, exist_ok=True)

# ---------- A) Daily rain history ----------
print("Downloading daily rain history...")
for station_id, (name, _, _) in RAIN_STATIONS.items():
    url = f"https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/{station_id}.csv"
    text = requests.get(url, timeout=120).text
    first = text.split("\n", 1)[0]
    cols = ["id", "date", "element", "value", "mflag", "qflag", "sflag", "obstime"]
    df = pd.read_csv(io.StringIO(text), dtype=str,
                     **({} if first.startswith("ID") else {"names": cols}))
    df.columns = cols
    df = df[df["element"] == "PRCP"]           # PRCP = precipitation
    df = df[df["qflag"].isna()]                # drop readings NOAA flagged as bad
    rain = pd.DataFrame({
        "date": pd.to_datetime(df["date"], format="%Y%m%d"),
        # NOAA stores rain in tenths of a millimetre; convert to inches
        "rain_in": (df["value"].astype(float) / 10 / MM_PER_INCH).round(2),
    }).sort_values("date")
    path = OUT / f"daily_rain_{station_id}.csv"
    rain.to_csv(path, index=False)
    print(f"  {name}: {len(rain):,} days, {rain.date.min():%Y} to {rain.date.max():%Y}, "
          f"wettest day {rain.rain_in.max():.2f} in on "
          f"{rain.loc[rain.rain_in.idxmax(), 'date']:%Y-%m-%d} -> {path}")

# ---------- B) NOAA Atlas 14 design storms ----------
print(f"Downloading NOAA Atlas 14 design storms for {REF_NAME}...")
lon, lat = REF_POINT
url = "https://hdsc.nws.noaa.gov/cgi-bin/new/cgi_readH5.py"
text = requests.get(url, params={"lat": lat, "lon": lon, "type": "pf", "data": "depth",
                                 "units": "english", "series": "pds"}, timeout=120).text
# The server replies with text like:  quantiles = [['0.300', ...], ...];
# plus "upper" and "lower": NOAA's 90% confidence range around each estimate.
durations = ["5-min", "10-min", "15-min", "30-min", "60-min", "2-hr", "3-hr", "6-hr",
             "12-hr", "24-hr", "2-day", "3-day", "4-day", "7-day", "10-day", "20-day",
             "30-day", "45-day", "60-day"]
hours = [5/60, 10/60, 15/60, 0.5, 1, 2, 3, 6, 12, 24, 48, 72, 96, 168, 240, 480, 720, 1080, 1440]
return_periods = [1, 2, 5, 10, 25, 50, 100, 200, 500, 1000]   # years
for key, filename in (("quantiles", f"{ATLAS14}.csv"), ("upper", f"{ATLAS14}_upper.csv"),
                      ("lower", f"{ATLAS14}_lower.csv")):
    table = ast.literal_eval(re.search(key + r" = (\[\[.*?\]\]);", text, re.S).group(1))
    atlas = pd.DataFrame(table, columns=[f"{y}yr" for y in return_periods]).astype(float)
    atlas.insert(0, "hours", hours)
    atlas.insert(0, "duration", durations)
    atlas.to_csv(OUT / filename, index=False)
atlas = pd.read_csv(OUT / f"{ATLAS14}.csv")
row = atlas[atlas.duration == "24-hr"].iloc[0]
print(f"  24-hour storm depths (inches): 2-yr {row['2yr']}, 10-yr {row['10yr']}, "
      f"100-yr {row['100yr']}, 500-yr {row['500yr']}")
