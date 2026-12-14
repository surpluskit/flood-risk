"""El Niño and La Niña: how the state of the tropical Pacific shifts flood rain here.

The steps (used by scripts/18_enso_analysis.py):

  1. ONE INDEX, 1870-TODAY.  NOAA's Oceanic Niño Index (ONI) starts in 1950. Before
     that, the HadISST Niño 3.4 record is turned into the same kind of number: its
     anomaly is measured against a 30-year climate centred on each year (as NOAA does,
     so the slow warming of the ocean is not read as a run of El Niños) and averaged
     over 3 months.
  2. A PHASE FOR EVERY YEAR.  An "ENSO year" runs June to May. An event is a run of
     at least 5 overlapping seasons past +/-0.5 C (NOAA's rule). A year takes the
     phase of the event that is under way between August and February, graded by
     that event's peak in those months (thresholds in config.py).
  3. THE YEAR'S WORST RAIN AND FLOW.  For each gauge and year: the largest 1-day and
     2-day rain, and the highest daily flow.
  4. HOW MUCH WORSE OR MILDER.  Each gauge's yearly maxima are divided by that
     gauge's typical (median) yearly maximum, so all gauges can be pooled. The phase
     multiplier is the average in that phase over the average in all years. Its
     uncertainty comes from re-drawing the years at random (bootstrap), and a
     permutation test asks how often a random set of years of the same size
     differs as much.
  5. FROM RAIN TO EROSION.  Assuming the phase scales every storm size alike (the
     "index flood" idea flood hydrologists use to pool gauges), the design rain is
     multiplied, the runoff is recomputed with each catchment's Curve Number (so a
     10% wetter storm gives more than 10% more runoff), and the peak flows scale
     with runoff. Depth, force and stream power at the new peak are read off the
     curve that Stage 5's three storms trace for every reach.
"""
import numpy as np
import pandas as pd

from .config import ENSO_MIN_SEASONS, ENSO_PHASES, ENSO_YEAR_START_MONTH
from .runoff import areal_reduction, runoff_depth

PHASE_NAMES = [p for p, _, _ in ENSO_PHASES]


# ---------------------------------------------------------------- 1. the index
def long_index(oni, long_anom, window_years=30):
    """Monthly ONI-like index 1870-today: official ONI from 1950, HadISST before.

    oni: DataFrame year, month (middle month of the 3-month season), oni
    long_anom: DataFrame year, month, anom_c (monthly Niño 3.4 anomaly, any fixed base)
    """
    a = long_anom.sort_values(["year", "month"]).copy()
    # Climate for each month = 30-year centred running mean of that calendar month
    a["clim"] = a.groupby("month").anom_c.transform(
        lambda s: s.rolling(window_years, center=True, min_periods=window_years // 2).mean())
    a["rel"] = a.anom_c - a.clim
    a["had_oni"] = a.rel.rolling(3, center=True).mean()
    m = a.merge(oni[["year", "month", "oni"]], on=["year", "month"], how="outer").sort_values(["year", "month"])
    m["index"] = m.oni.where(m.oni.notna(), m.had_oni)
    m["source"] = np.where(m.oni.notna(), "NOAA ONI", "HadISST (relative to 30-yr climate)")
    return m[["year", "month", "index", "had_oni", "oni", "source"]].dropna(subset=["index"]).reset_index(drop=True)


def _runs(flag):
    """Mark the months that belong to a run of at least ENSO_MIN_SEASONS True values."""
    flag = np.asarray(flag)
    out = np.zeros_like(flag)
    i = 0
    while i < flag.size:
        if flag[i]:
            j = i
            while j < flag.size and flag[j]:
                j += 1
            if j - i >= ENSO_MIN_SEASONS:
                out[i:j] = True
            i = j
        else:
            i += 1
    return out


def phase_of(peak):
    for name, lo, hi in ENSO_PHASES:
        if lo <= peak < hi:
            return name
    return "Neutral"


def enso_years(idx):
    """One row per ENSO year (June-May): its phase and peak index in August-February."""
    idx = idx.sort_values(["year", "month"]).reset_index(drop=True).copy()
    idx["warm_event"] = _runs(idx["index"] >= 0.5)
    idx["cold_event"] = _runs(idx["index"] <= -0.5)
    idx["enso_year"] = np.where(idx.month >= ENSO_YEAR_START_MONTH, idx.year, idx.year - 1)
    in_window = idx.month.isin([8, 9, 10, 11, 12, 1, 2])
    rows = []
    for y, g in idx[in_window].groupby("enso_year"):
        if len(g) < 7:                      # the window is not complete yet
            continue
        warm = g[g.warm_event]
        cold = g[g.cold_event]
        hi = warm["index"].max() if len(warm) else np.nan
        lo = cold["index"].min() if len(cold) else np.nan
        if np.isnan(hi) and np.isnan(lo):
            peak = g["index"].iloc[np.argmax(np.abs(g["index"].to_numpy()))]
            phase = "Neutral"
        else:
            peak = hi if (np.isnan(lo) or (not np.isnan(hi) and hi >= -lo)) else lo
            phase = phase_of(peak)
        rows.append(dict(enso_year=int(y), label=f"{y}-{str(y + 1)[-2:]}", phase=phase,
                         peak_index=round(float(peak), 2), source=g.source.iloc[-1]))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 3. yearly extremes
def yearly_maxima(daily, value_col, min_cover=0.85, seasons=True):
    """Largest 1-day and 2-day totals (or values) in every ENSO year, with season splits.

    daily: DataFrame with a 'date' column and value_col. Missing days are absent rows.
    Returns one row per ENSO year with enough days on record.
    """
    d = daily[["date", value_col]].dropna().copy()
    d["date"] = pd.to_datetime(d.date)
    full = pd.DataFrame({"date": pd.date_range(d.date.min(), d.date.max(), freq="D")})
    d = full.merge(d, on="date", how="left")
    v = d[value_col]
    d["two_day"] = v.rolling(2).sum()
    d["enso_year"] = np.where(d.date.dt.month >= ENSO_YEAR_START_MONTH, d.date.dt.year, d.date.dt.year - 1)
    d["warm_season"] = d.date.dt.month.isin([6, 7, 8, 9, 10, 11])
    rows = []
    for y, g in d.groupby("enso_year"):
        days = 366 if (y + 1) % 4 == 0 else 365
        if g[value_col].notna().sum() < min_cover * days:
            continue
        i = g[value_col].idxmax()
        r = dict(enso_year=int(y), max_1day=float(g.loc[i, value_col]), date_1day=g.loc[i, "date"].date().isoformat(),
                 max_2day=float(g.two_day.max()))
        if seasons:
            for name, m in (("warm", g.warm_season), ("cool", ~g.warm_season)):
                s = g.loc[m, value_col]
                r[f"max_1day_{name}"] = float(s.max()) if s.notna().sum() >= min_cover * m.sum() else np.nan
        r["season_of_max"] = "Jun-Nov" if g.loc[i, "warm_season"] else "Dec-May"
        rows.append(r)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 4. phase multipliers
def phase_multipliers(df, col, n_boot=5000, seed=1):
    """Average yearly maximum in each phase over the all-years average, pooled over gauges.

    df: rows (gauge, enso_year, phase, col) where col is already divided by each gauge's
    median. Years are the unit of resampling, so gauges in the same year move together.
    """
    rng = np.random.default_rng(seed)
    d = df.dropna(subset=[col])
    by_year = d.groupby(["enso_year", "phase"])[col].agg(["sum", "count"]).reset_index()
    overall = by_year["sum"].sum() / by_year["count"].sum()
    out = []
    for phase in PHASE_NAMES:
        p = by_year[by_year.phase == phase]
        n = len(p)
        if n == 0:
            continue
        ratio = p["sum"].sum() / p["count"].sum() / overall
        s, c = p["sum"].to_numpy(), p["count"].to_numpy()
        pick = rng.integers(0, n, size=(n_boot, n))
        boot = s[pick].sum(1) / c[pick].sum(1) / overall
        # permutation: random sets of n years from the whole record
        S, C = by_year["sum"].to_numpy(), by_year["count"].to_numpy()
        perm = np.array([rng.permutation(S.size)[:n] for _ in range(2000)])
        null = S[perm].sum(1) / C[perm].sum(1) / overall
        p_val = float((np.abs(null - 1) >= abs(ratio - 1)).mean())
        top = d[col].quantile(0.9)
        out.append(dict(phase=phase, years=n, gauge_years=int(c.sum()), multiplier=round(float(ratio), 3),
                        low=round(float(np.percentile(boot, 10)), 3), high=round(float(np.percentile(boot, 90)), 3),
                        p_value=round(p_val, 3),
                        share_top10pct=round(float((d[d.phase == phase][col] > top).mean()), 3)))
    return pd.DataFrame(out)


# ---------------------------------------------------------------- 5. rain to flow to erosion
def runoff_depth_ratio(rain_in, area_sq_mi, cn, cn_new, multiplier):
    """How much each reach's peak flow grows when the design rain is multiplied.

    Peak flow scales with runoff depth (TR-55), and runoff grows faster than rain.
    cn_new lets the ground be wetter than in Stage 3 (e.g. frozen or saturated in
    winter); pass cn again to keep it as it was.
    """
    p = rain_in * areal_reduction(area_sq_mi)
    base = runoff_depth(p, cn)
    new = runoff_depth(p * multiplier, cn_new)
    return np.where(base > 0, new / np.maximum(base, 1e-9), multiplier)


def interp_loglog(q_new, q_pts, v_pts):
    """Read a value at flow q_new off the curve through Stage 5's three storms (log-log, per reach).

    q_pts, v_pts: arrays [3, reaches] for the 10-, 100- and 500-year storms. Outside that
    range the end segment is extended. Values must be positive.
    """
    lq, lv, x = np.log(np.maximum(q_pts, 1e-6)), np.log(np.maximum(v_pts, 1e-6)), np.log(np.maximum(q_new, 1e-6))
    seg = np.where(x <= lq[1], 0, 1)
    rows = np.arange(x.size)
    q0, q1 = lq[seg, rows], lq[seg + 1, rows]
    v0, v1 = lv[seg, rows], lv[seg + 1, rows]
    slope = np.where(np.abs(q1 - q0) > 1e-9, (v1 - v0) / np.where(np.abs(q1 - q0) > 1e-9, q1 - q0, 1), 0.0)
    return np.exp(v0 + slope * (x - q0))
