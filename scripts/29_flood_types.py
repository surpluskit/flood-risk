"""Step 29 (calibration): which floods came from rain, and which from snowmelt?

A gauge's record of yearly floods mixes two kinds of flood:
  - RAIN floods: a summer thunderstorm, a tropical remnant, an autumn front
  - SNOW floods: snowmelt, usually with rain falling on the snow (rain-on-snow)
The model knows only rain. Calibrating it against the whole record would tune it to floods
it cannot make, so each yearly flood is typed first, and the model is calibrated against the
RAIN floods only.

How a flood is typed. NOAA weather stations measure the depth of snow on the ground each
morning (GHCN-Daily element SNWD). For every yearly flood peak at a USGS gauge, the snow on
the ground at the stations nearest the gauge (up to 3, within SNOW_STATION_KM) on the peak day
and the SNOW_LOOKBACK_DAYS days before it is read:
  - snow on the ground (SNOW_MIN_IN or more, at the median station) -> "snow"
  - none                                                          -> "rain"
  - no snow measurement that week                                   -> typed by month
    (December to April "snow", otherwise "rain"), and marked as such.

Then each kind gets its own flood-frequency curve (log-Pearson III, as in step 27), and the two
are joined into one curve for all floods. In any year the biggest flood is a rain flood with
chance w (the share of years it was) and a snow flood otherwise, so (a "weighted mixture",
the form used for mixed populations in Bulletin 17C studies, Barth et al. 2019):

     chance the year's biggest flood is below q  =  w * F_rain(q)  +  (1 - w) * F_snow(q)

Writes to data/processed/: flood_types.csv (every yearly peak with its type and the snow
seen), flood_type_frequency.csv (rain, snow and combined curves at every gauge),
regional_flood_curve_by_type.csv (a line through the gauges for each kind),
snow_stations.csv, flood_types_summary.json.
Downloads to data/raw/ghcn_snow/ (not stored on GitHub).

Run:  python scripts/29_flood_types.py     (a few minutes, mostly downloads)
"""
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from scipy import optimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import history
from floodrisk.config import (FREQ_MIN_YEARS, HISTORY_BELOW_DAM, SNOW_LOOKBACK_DAYS, SNOW_MIN_IN,
                              SNOW_STATION_KM, MM_PER_INCH)

OUT, SNOW_DIR = Path("data/processed"), Path("data/raw/ghcn_snow")
SNOW_DIR.mkdir(parents=True, exist_ok=True)
GHCN = "https://noaa-ghcn-pds.s3.amazonaws.com"
YEARS = [2, 10, 100, 500]
SNOW_MONTHS = (12, 1, 2, 3, 4)


def km(lat1, lon1, lat2, lon2):
    return 6371 * math.hypot(math.radians(lat2 - lat1), math.radians(lon2 - lon1) * math.cos(math.radians(lat1)))


def get(url):
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=300)
            r.raise_for_status()
            return r.text
        except requests.RequestException:
            if attempt == 3:
                raise


def natural(codes):
    """Same rule as step 27: leave out peaks USGS flags as changed by a dam (5, 6), daily means (1)
    or a dam failure (3)."""
    if pd.isna(codes):
        return True
    return not ({"1", "3", "5", "6"} & set(str(codes).replace(" ", "").split(",")))


G = pd.read_csv(OUT / "history_gauges.csv", dtype={"site_no": str})
P = pd.read_csv(OUT / "history_peaks.csv", dtype={"site_no": str, "codes": str})
P["date"] = pd.to_datetime(P.date.str.replace("-00", "-01"), errors="coerce")
P["day_known"] = ~pd.read_csv(OUT / "history_peaks.csv", dtype=str).date.str.endswith("-00")
P["water_year"] = P.date.dt.year + (P.date.dt.month >= 10)
P["natural"] = P.codes.map(natural) & ~P.site_no.isin(HISTORY_BELOW_DAM)
nat = (P[P.natural & P.peak_cfs.notna() & (P.peak_cfs > 0) & P.date.notna()]
       .sort_values("peak_cfs").groupby(["site_no", "water_year"]).tail(1).copy())

# ------------------------------------------------------------------ 1. snow stations
print("1/4  NOAA stations that measured snow depth near the gauges...")
inv = get(f"{GHCN}/ghcnd-inventory.txt")
names = {l[:11]: l[41:71].strip() for l in get(f"{GHCN}/ghcnd-stations.txt").splitlines()}
cand = {}
for line in inv.splitlines():
    sid, lat, lon, element, y0, y1 = line.split()
    if element != "SNWD" or not sid.startswith("US"):
        continue
    lat, lon = float(lat), float(lon)
    d = min(km(g.lat, g.lon, lat, lon) for g in G.itertuples())
    if d <= SNOW_STATION_KM:
        cand[sid] = dict(station=sid, name=names.get(sid, sid), lat=lat, lon=lon, first_year=int(y0), last_year=int(y1))
print(f"     {len(cand)} stations within {SNOW_STATION_KM} km of a gauge")

snwd = {}
cols = ["id", "date", "element", "value", "mflag", "qflag", "sflag", "obstime"]
for sid in cand:
    f = SNOW_DIR / f"{sid}.csv"
    if not f.exists():
        text = get(f"{GHCN}/csv/by_station/{sid}.csv")
        df = pd.read_csv(io.StringIO(text), dtype=str, **({} if text.startswith("ID") else {"names": cols}))
        df.columns = cols
        df = df[(df.element == "SNWD") & df.qflag.isna()][["date", "value"]]
        df.to_csv(f, index=False)
    df = pd.read_csv(f, dtype=str)
    s = pd.Series(df.value.astype(float).to_numpy() / MM_PER_INCH,
                  index=pd.to_datetime(df.date, format="%Y%m%d"))
    snwd[sid] = s[~s.index.duplicated()]
S = pd.DataFrame(cand.values())
S["days_measured"] = [len(snwd[s]) for s in S.station]
S = S[S.days_measured > 0]
S.to_csv(OUT / "snow_stations.csv", index=False)

# ------------------------------------------------------------------ 2. type every yearly flood
print("2/4  Typing every yearly flood...")
ginfo = G.set_index("site_no")
types, snow_in, by, used = [], [], [], []
for r in nat.itertuples():
    g = ginfo.loc[r.site_no]
    window = pd.date_range(r.date - pd.Timedelta(days=SNOW_LOOKBACK_DAYS), r.date)
    near = sorted((km(g.lat, g.lon, s.lat, s.lon), s.station) for s in S.itertuples())
    seen = []
    for dist, sid in near:
        if dist > SNOW_STATION_KM or len(seen) == 3:
            break
        v = snwd[sid].reindex(window)
        if r.day_known and v.notna().sum() >= 2:
            seen.append((sid, float(v.max())))
    if seen:
        depth = float(np.median([d for _, d in seen]))
        kind, how = ("snow" if depth >= SNOW_MIN_IN else "rain"), "snow depth"
    else:
        depth = np.nan
        kind, how = ("snow" if r.date.month in SNOW_MONTHS else "rain"), "month"
    types.append(kind); snow_in.append(depth); by.append(how); used.append(" ".join(s for s, _ in seen))
nat["flood_type"], nat["snow_on_ground_in"], nat["typed_by"], nat["snow_stations"] = types, snow_in, by, used
nat["month"] = nat.date.dt.month
T = nat.merge(G[["site_no", "name", "usgs_sq_mi"]], on="site_no")
T[["site_no", "name", "usgs_sq_mi", "water_year", "date", "peak_cfs", "flood_type", "snow_on_ground_in",
   "typed_by", "snow_stations"]].sort_values(["site_no", "water_year"]).to_csv(OUT / "flood_types.csv", index=False)
share = T.groupby("typed_by").size().to_dict()
print(f"     {len(T)} yearly floods: {(T.flood_type == 'rain').sum()} rain, {(T.flood_type == 'snow').sum()} snow"
      f" (typed by snow depth {share.get('snow depth', 0)}, by month {share.get('month', 0)})")

# ------------------------------------------------------------------ 3. a curve for each kind, and joined
print("3/4  Flood-frequency curves for rain floods, snow floods and both...")
FF = pd.read_csv(OUT / "flood_frequency.csv", dtype={"site_no": str}).set_index("site_no")
summary_prev = json.load(open(OUT / "history_summary.json"))
regional_skew = summary_prev["regional_skew"]


def mixture_quantile(parts, years):
    """Flood with a 1-in-T chance each year when the year's biggest flood is one of several kinds.
    parts: list of (share of years, log mean, log spread, skew)."""
    def cdf(logq):
        return sum(w * history.stats.pearson3.cdf((logq - m) / s, g) for w, m, s, g in parts)
    out = []
    for T_ in years:
        target = 1 - 1 / T_
        lo = min(m - 6 * s for _, m, s, _ in parts)
        hi = max(m + 8 * s for _, m, s, _ in parts)
        out.append(10 ** optimize.brentq(lambda x: cdf(x) - target, lo, hi))
    return np.array(out)


rows = []
for s in FF.index:
    t = T[T.site_no == s]
    row = dict(site_no=s, name=FF.loc[s, "name"], usgs_sq_mi=FF.loc[s, "usgs_sq_mi"], years=len(t),
               rain_years=int((t.flood_type == "rain").sum()), snow_years=int((t.flood_type == "snow").sum()),
               typed_by_month=int((t.typed_by == "month").sum()))
    parts = {}
    for kind in ("rain", "snow"):
        x = t[t.flood_type == kind].peak_cfs.to_numpy()
        if len(x) >= 5:
            m, sd, g, w, n = history.lp3_moments(x, regional_skew)
            parts[kind] = (len(x) / len(t), m, sd, w)
            # the curve of this kind alone, as if every year had one ("conditional" curve)
            for T_, v in zip(YEARS, history.lp3_quantile(m, sd, w, YEARS)):
                row[f"{kind}_only_q{T_}_cfs"] = round(float(v), -1)
    if "rain" in parts:
        # Too few snow floods for a curve of their own (under 5): the joined curve is the gauge's
        # single curve from step 27, and snow floods are left out of the rain curve.
        joined = (mixture_quantile(list(parts.values()), YEARS) if "snow" in parts
                  else FF.loc[s, [f"q{T_}_cfs" for T_ in YEARS]].to_numpy(float))
        never = (1 - parts["rain"][0], -50.0, 1.0, 0.0)          # a "kind" that never floods
        for T_, v in zip(YEARS, joined):
            row[f"all_q{T_}_cfs"] = round(float(v), -1)
            row[f"single_curve_q{T_}_cfs"] = float(FF.loc[s, f"q{T_}_cfs"])
            # Rain floods alone: the T-year flood if snow floods never happened. Where most years'
            # biggest flood is a snow flood, the rain-alone 2-year flood is zero (not given).
            if parts["rain"][0] > 1 / T_:
                row[f"rain_q{T_}_cfs"] = round(float(mixture_quantile([parts["rain"], never], [T_])[0]), -1)
        # which kind makes the 100-year flood more often?
        lq = np.log10(joined[YEARS.index(100)])
        p = {k: w * (1 - history.stats.pearson3.cdf((lq - m) / sd, g)) for k, (w, m, sd, g) in parts.items()}
        row["rain_share_of_100yr_chance"] = round(p["rain"] / sum(p.values()), 2)
        row["snow_curve"] = "snow" in parts
    rows.append(row)
FT = pd.DataFrame(rows).sort_values("usgs_sq_mi")
FT.to_csv(OUT / "flood_type_frequency.csv", index=False)
show = ["name", "usgs_sq_mi", "rain_years", "snow_years", "rain_q100_cfs", "all_q100_cfs", "single_curve_q100_cfs",
        "rain_share_of_100yr_chance"]
print(FT[show].to_string(index=False))

# ------------------------------------------------------------------ 4. regional lines for each kind
print("4/4  A line through the gauges for rain floods, and for all floods joined...")
ok = FT.dropna(subset=["rain_q100_cfs", "all_q100_cfs"])
reg = []
for kind in ("rain", "all"):
    for T_ in (2, 10, 100, 500):
        sel = ok.dropna(subset=[f"{kind}_q{T_}_cfs"])
        if len(sel) < len(ok) - 2:
            continue                              # the rain-alone 2-year flood is zero at too many gauges
        la, lw = np.log10(sel.usgs_sq_mi), sel.years
        y = np.log10(sel[f"{kind}_q{T_}_cfs"])
        b, a = np.polyfit(la, y, 1, w=np.sqrt(lw))
        resid = y - (a + b * la)
        se = float(np.sqrt(np.average(resid ** 2, weights=lw) * len(y) / (len(y) - 2)))
        reg.append(dict(kind=kind, years=T_, a=round(a, 4), b=round(b, 4), std_error_log10=round(se, 3),
                        factor_of_scatter=round(10 ** se, 2), gauges=len(y),
                        smallest_sq_mi=sel.usgs_sq_mi.min(), largest_sq_mi=sel.usgs_sq_mi.max()))
REG = pd.DataFrame(reg)
REG.to_csv(OUT / "regional_flood_curve_by_type.csv", index=False)
print(REG.to_string(index=False))

month_share = T.groupby("month").flood_type.apply(lambda x: (x == "snow").mean()).round(2).to_dict()
summary = dict(
    method="Each yearly flood typed by snow on the ground (NOAA GHCN-Daily SNWD) at the nearest stations; "
           "log-Pearson III per type; joined as a weighted mixture",
    snow_min_in=SNOW_MIN_IN, lookback_days=SNOW_LOOKBACK_DAYS, station_km=SNOW_STATION_KM,
    snow_stations=len(S), yearly_floods=len(T), rain_floods=int((T.flood_type == "rain").sum()),
    snow_floods=int((T.flood_type == "snow").sum()), typed_by_month=int((T.typed_by == "month").sum()),
    snow_share_by_month=month_share,
    median_rain_q100_over_all_q100=round(float((ok.rain_q100_cfs / ok.all_q100_cfs).median()), 2),
    median_rain_q10_over_all_q10=round(float((ok.rain_q10_cfs / ok.all_q10_cfs).median()), 2),
    median_rain_q2_over_all_q2=round(float((ok.rain_q2_cfs / ok.all_q2_cfs).fillna(0).median()), 2),
    median_rain_share_of_100yr_chance=round(float(ok.rain_share_of_100yr_chance.median()), 2),
    largest_flood_by_type=T.sort_values("peak_cfs").groupby("site_no").tail(1).flood_type.value_counts().to_dict(),
)
json.dump(summary, open(OUT / "flood_types_summary.json", "w"), indent=2, default=str)
print(json.dumps(summary, indent=2, default=str))
print("Done.")
