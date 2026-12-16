"""Checking the model against history (Stage 8).

Three tools:

1. FLOOD FREQUENCY AT A GAUGE.   How big is the 10-, 100- or 500-year flood at a gauge,
   judged from its own record? US federal agencies use the log-Pearson type III curve
   (Bulletin 17B/17C, Interagency Advisory Committee on Water Data 1982; England et al. 2019):
     - take the log of each year's peak flow
     - mean, spread and skew of those logs
     - the skew from a short record is unreliable, so it is blended with a regional skew,
       each weighted by how uncertain it is (Bulletin 17B, eq. 5)
     - Q_T = 10 ^ (mean + K(T, skew) * spread), K from the Pearson type III curve
   Unusually small years ("low outliers") are dropped first (Grubbs-Beck test, Bulletin 17B).
   This is the 17B method of moments; 17C's "expected moments" refinement matters mainly for
   records with gaps or historic floods, and is not used here.

2. A PIECE OF THE NETWORK.   To run many storms over one small catchment quickly, the
   units upstream of a point are cut out of the full network (subnetwork).

3. REAL STORMS.   Rain gauges give one total per day. Inside each day the rain is spread
   with the same nested shape the design storms use (heaviest burst mid-day), so a historic
   storm and a design storm of the same depth reach the model the same way.
"""
import copy

import numpy as np
from scipy import stats

REGIONAL_SKEW_MSE = 0.302      # Bulletin 17B: uncertainty of a skew read from its national map


def station_skew_mse(g, n):
    """Bulletin 17B: mean square error of a skew computed from n years."""
    g = abs(g)
    a = -0.33 + 0.08 * g if g <= 0.90 else -0.52 + 0.30 * g
    b = 0.94 - 0.26 * g if g <= 1.50 else 0.55
    return 10 ** (a - b * np.log10(n / 10.0))


def low_outlier_threshold(logs):
    """Grubbs-Beck test (Bulletin 17B, 10% level): log flows below this are low outliers."""
    n = len(logs)
    kn = -0.9043 + 3.345 * np.sqrt(np.log10(n)) - 0.4046 * np.log10(n)
    return logs.mean() - kn * logs.std(ddof=1)


def lp3_moments(peaks_cfs, regional_skew):
    """Mean, spread and weighted skew of the log peaks, after dropping low outliers."""
    logs = np.log10(np.asarray(peaks_cfs, dtype=float))
    logs = logs[logs >= low_outlier_threshold(logs)]
    n = len(logs)
    m, s = logs.mean(), logs.std(ddof=1)
    g = stats.skew(logs, bias=False)
    mse_g = station_skew_mse(g, n)
    w = (REGIONAL_SKEW_MSE * g + mse_g * regional_skew) / (REGIONAL_SKEW_MSE + mse_g)
    return m, s, g, w, n


def lp3_quantile(m, s, skew, years):
    """Flood with a 1-in-`years` chance each year (cfs)."""
    k = stats.pearson3.ppf(1.0 - 1.0 / np.asarray(years, dtype=float), skew)
    return 10 ** (m + k * s)


def lp3_return_period(m, s, skew, q):
    """Return period (years) of flow q on a fitted curve."""
    p = stats.pearson3.cdf((np.log10(q) - m) / s, skew)
    return 1.0 / max(1.0 - p, 1e-6)


def lp3_interval(peaks_cfs, regional_skew, years, n_boot=2000, seed=8):
    """90% range of Q_T from resampling the record (bootstrap), for showing how sure the curve is."""
    rng = np.random.default_rng(seed)
    x = np.asarray(peaks_cfs, dtype=float)
    out = np.empty((n_boot, len(years)))
    for b in range(n_boot):
        m, s, _, w, _ = lp3_moments(rng.choice(x, x.size), regional_skew)
        out[b] = lp3_quantile(m, s, w, years)
    return np.percentile(out, 5, axis=0), np.percentile(out, 95, axis=0)


def plotting_position(peaks_cfs):
    """Return period given to each recorded flood for plotting (Weibull: rank / (n + 1))."""
    x = np.sort(np.asarray(peaks_cfs, dtype=float))[::-1]
    return x, (len(x) + 1) / np.arange(1, len(x) + 1)


def upstream_units(dn, outlet):
    """Every unit draining to `outlet` (units are numbered upstream-first)."""
    keep = np.zeros(dn.size, dtype=bool)
    keep[outlet] = True
    for u in range(outlet - 1, -1, -1):
        if dn[u] >= 0 and keep[dn[u]]:
            keep[u] = True
    return np.flatnonzero(keep)


def subnetwork(net, outlet):
    """A copy of the network holding only the units upstream of `outlet` (which becomes the last)."""
    idx = upstream_units(net.dn, outlet)
    new_of = np.full(net.n, -1)
    new_of[idx] = np.arange(idx.size)
    sub = copy.copy(net)
    for k, v in vars(net).items():
        if isinstance(v, np.ndarray) and v.shape[:1] == (net.n,):
            setattr(sub, k, v[idx])
    sub.dn = np.where(net.dn[idx] >= 0, new_of[np.maximum(net.dn[idx], 0)], -1)
    sub.dn[-1] = -1
    sub.main = new_of[int(net.main)] if new_of[int(net.main)] >= 0 else -1
    s = new_of[net.sample_unit] >= 0
    sub.sample_unit, sub.sample_x, sub.sample_y = new_of[net.sample_unit[s]], net.sample_x[s], net.sample_y[s]
    sub.n = idx.size
    sub.qref0 = net.qref0[idx]
    return sub, idx


def daily_to_steps(daily_in, day_shape):
    """Daily rain totals (inches) to rain per time step, each day spread with `day_shape` (sums to 1)."""
    return np.concatenate([d * day_shape for d in daily_in])


def size_bands(gauged_sq_mi):
    """Catchment-size bands (sq mi) for comparing the model with the gauges' regional line.

    Breaks at 1 and 30 sq mi, at the smallest gauged catchment (below it the line is extended,
    not measured) and at the top of the gauged range (300 sq mi, or the next round number above
    the largest gauge). Returns (bands, fit_bands): fit_bands are the ones inside the gauged range.
    For the pilot: [(0.1, 1), (1, 4.84), (4.84, 30), (30, 300)], fitted on the last two.
    """
    a = np.asarray(gauged_sq_mi, float)
    small = max(round(float(a.min()), 2), 0.1)
    big = float(a.max())
    top = 300.0 if big <= 300 else float(np.ceil(big / 10 ** np.floor(np.log10(big))) * 10 ** np.floor(np.log10(big)))
    edges = sorted({0.1, 1.0, small, 30.0, top})
    edges = [e for e in edges if e <= top]
    bands = [(lo, hi) for lo, hi in zip(edges[:-1], edges[1:])]
    return bands, [b for b in bands if b[0] >= small]


def band_label(band):
    return f"{band[0]:g}-{band[1]:g}"


def gauged_bands(processed):
    """size_bands() for the gauges with a flood-frequency curve (step 27's flood_frequency.csv)."""
    import pandas as pd
    return size_bands(pd.read_csv(processed / "flood_frequency.csv").usgs_sq_mi)
