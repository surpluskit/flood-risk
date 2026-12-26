"""Step 27 (Stage 8): check the model against the floods that actually happened.

Four checks, from the most direct to the broadest:

  A. THE CHECK GAUGE, FLOOD BY FLOOD.  One gauge whose whole catchment is in the model, with a
     flood record and a rain gauge beside it (CHECK_GAUGE; for the pilot, Mill Brook near Paupack,
     4.84 sq mi, 21 years 1960-1980, with Paupack 1 WSW 1 km away). Each year's flood is rerun
     through the model with the rain that gauge measured, and the model's peak is set against the
     measured one. Skipped if the area has no such gauge.
  B. FLOOD FREQUENCY.  The 10-, 100- and 500-year floods at every gauge with 15+ years of
     natural record (Bulletin 17B log-Pearson III; floods changed by dams are left out), then a
     regional line through them (flood size against catchment size). The model's design floods
     are set against that line for every stream reach.
  C. THE HISTORIC FLOODS (HISTORY_EVENTS; for the pilot 1955, 2004, 2006).  How rare the rain was (NOAA Atlas 14), how
     rare the flood was at each gauge, and the model rerun with the rain that fell.
  D. HOW MUCH RAN OFF.  The volume of each historic flood at the gauges with daily flows, as
     inches of water over the catchment, against the model's Curve Number runoff for the same rain.
     This separates "too much water" from "the water arrives too fast".

Writes to data/processed/: flood_frequency.csv, regional_flood_curve.csv, model_vs_regional.csv,
{check}_floods.csv, {check}_sensitivity.csv, historic_floods.csv, historic_rain.csv,
history_summary.json. And to data/raw/ (not on GitHub): stage8_event_peaks.npz for the figures.

Needs data/raw/network.npz (scripts 02, 05, 07 and 10).
Run:  python scripts/27_check_history.py     (about 5 minutes)
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import history, runoff, storms
from floodrisk.config import (ATLAS14, CHECK_KEY, CHECK_NAME, CHECK_RAIN, CHECK_SITE, CHECK_SLUG, FREQ_MIN_YEARS,
                              HISTORY_AREA_RAIN_KM, HISTORY_BELOW_DAM, HISTORY_EVENTS, HISTORY_STORMS,
                              KM_FROM_REF, PROCESSED, RAW, REF_POINT, ROUTE_STEP_MIN, WEIR_COEF)
from floodrisk.network import Network

RAW, OUT = RAW, PROCESSED
CFS = 35.3147
YEARS = [2, 10, 100, 500]
MILL_BROOK, PAUPACK_RAIN = CHECK_SITE, CHECK_RAIN       # the check gauge and its rain gauge
# A gauge read once a day misses part of the heaviest 24 hours; NOAA Atlas 14 corrects daily
# figures to "any 24 hours" with these factors (Weiss 1964), by number of observation days.
WEISS = {1: 1.13, 2: 1.04, 3: 1.03, 4: 1.02, 5: 1.02, 6: 1.01, 7: 1.01}
ATLAS_DURATION = {1: "24-hr", 2: "2-day", 3: "3-day", 4: "4-day", 5: "4-day", 6: "7-day", 7: "7-day"}

G = pd.read_csv(OUT / "history_gauges.csv", dtype={"site_no": str})
P = pd.read_csv(OUT / "history_peaks.csv", dtype={"site_no": str, "codes": str})
RS = pd.read_csv(OUT / "history_rain_stations.csv")
RAIN = pd.read_csv(OUT / "history_rain.csv", dtype={"event": str}, parse_dates=["date"])
DV = pd.read_csv(OUT / "history_daily_flow.csv", dtype={"site_no": str, "event": str}, parse_dates=["date"])
ATLAS = pd.read_csv(OUT / f"{ATLAS14}.csv")
ROUTED = pd.read_csv(OUT / "gauge_routed.csv", dtype={"site_no": str}).set_index("site_no")
REACH = pd.read_csv(OUT / "reach_routed.csv")
GU = pd.read_csv(RAW / "gauge_units.csv", dtype={"site_no": str}).set_index("site_no")
net = Network(RAW / "network.npz", WEIR_COEF, ROUTE_STEP_MIN)
steps_per_day = 24 * 60 // ROUTE_STEP_MIN
day_shape = storms.nested_storm(ATLAS, "10yr", 24, ROUTE_STEP_MIN)
day_shape /= day_shape.sum()
summary = {}


def km(lat1, lon1, lat2, lon2):
    return 6371 * math.hypot(math.radians(lat2 - lat1), math.radians(lon2 - lon1) * math.cos(math.radians(lat1)))


def atlas_return_period(depth_in, duration):
    """Return period (years) of a rain depth at the reference point, read between NOAA's columns."""
    row = ATLAS.set_index("duration").loc[duration]
    T = np.array([1, 2, 5, 10, 25, 50, 100, 200, 500, 1000], float)
    d = row[[f"{int(t)}yr" for t in T]].to_numpy(float)
    if depth_in <= d[0]:
        return 1.0
    if depth_in >= d[-1]:
        return 1000.0                      # 1000 years or more
    return float(np.exp(np.interp(np.log(depth_in), np.log(d), np.log(T))))


def natural(codes):
    """True if USGS did NOT flag the peak as changed by a dam or diversion (5, 6), a daily mean (1)
    or a dam failure (3)."""
    if pd.isna(codes):
        return True
    return not ({"1", "3", "5", "6"} & set(str(codes).replace(" ", "").split(",")))


# ================================================================== B. flood frequency at the gauges
print("B. Flood frequency at the gauges...")
P["date"] = pd.to_datetime(P.date.str.replace("-00", "-01"), errors="coerce")
P["water_year"] = P.date.dt.year + (P.date.dt.month >= 10)
P["natural"] = P.codes.map(natural) & ~P.site_no.isin(HISTORY_BELOW_DAM)
nat = (P[P.natural & P.peak_cfs.notna() & (P.peak_cfs > 0)]
       .sort_values("peak_cfs").groupby(["site_no", "water_year"]).tail(1))
records = {s: g.peak_cfs.to_numpy() for s, g in nat.groupby("site_no") if len(g) >= FREQ_MIN_YEARS}
# Regional skew: the record-length-weighted mean of the station skews of the long records here.
long_ = {s: x for s, x in records.items() if len(x) >= 25}
sk = {s: history.lp3_moments(x, 0.0)[2] for s, x in long_.items()}
regional_skew = float(np.average(list(sk.values()), weights=[len(long_[s]) for s in sk]))
print(f"   regional skew {regional_skew:+.2f} from {len(sk)} gauges with 25+ natural years")

rows = []
for s, x in records.items():
    m, sd, g, w, n = history.lp3_moments(x, regional_skew)
    q = history.lp3_quantile(m, sd, w, YEARS)
    lo, hi = history.lp3_interval(x, regional_skew, YEARS)
    info = G.set_index("site_no").loc[s]
    yrs = nat[nat.site_no == s].water_year
    top = nat[nat.site_no == s].sort_values("peak_cfs").iloc[-1]
    row = dict(site_no=s, name=info["name"], lat=info.lat, lon=info.lon, usgs_sq_mi=info.usgs_sq_mi,
               natural_years=len(x), years_used=n, first_year=int(yrs.min()), last_year=int(yrs.max()),
               regulated_years_left_out=int((~P.natural & (P.site_no == s)).sum()),
               log_mean=round(m, 4), log_sd=round(sd, 4), station_skew=round(g, 2), skew_used=round(w, 2),
               largest_cfs=float(top.peak_cfs), largest_date=top.date.date())
    for T, v, a, b in zip(YEARS, q, lo, hi):
        row[f"q{T}_cfs"], row[f"q{T}_low"], row[f"q{T}_high"] = round(v, -1), round(a, -1), round(b, -1)
    rows.append(row)
FF = pd.DataFrame(rows).sort_values("usgs_sq_mi")
FF.to_csv(OUT / "flood_frequency.csv", index=False)
print(FF[["name", "usgs_sq_mi", "natural_years", "q10_cfs", "q100_cfs", "q500_cfs", "largest_cfs"]].to_string(index=False))

# Regional line: log Q_T = a + b log A, each gauge weighted by its years of record
reg = []
la, lw = np.log10(FF.usgs_sq_mi), FF.natural_years
for T in (10, 100, 500):
    y = np.log10(FF[f"q{T}_cfs"])
    b, a = np.polyfit(la, y, 1, w=np.sqrt(lw))
    resid = y - (a + b * la)
    se = float(np.sqrt(np.average(resid ** 2, weights=lw) * len(y) / (len(y) - 2)))
    reg.append(dict(years=T, a=round(a, 4), b=round(b, 4), std_error_log10=round(se, 3),
                    factor_of_scatter=round(10 ** se, 2), smallest_sq_mi=FF.usgs_sq_mi.min(),
                    largest_sq_mi=FF.usgs_sq_mi.max(), gauges=len(y)))
REG = pd.DataFrame(reg).set_index("years")
REG.to_csv(OUT / "regional_flood_curve.csv")
print(REG.to_string())


def regional(T, area):
    return 10 ** (REG.loc[T, "a"] + REG.loc[T, "b"] * np.log10(area))


# The model's design floods against the regional line, reach by reach
R = REACH[~REACH.area_is_minimum & ~REACH.below_main_lake & (REACH.area_sq_mi >= 0.1)].copy()
bands, fit_bands = history.size_bands(FF.usgs_sq_mi)
mrows = []
for lo_, hi_ in bands:
    sel = R[(R.area_sq_mi >= lo_) & (R.area_sq_mi < hi_)]
    row = dict(area_band_sq_mi=f"{lo_:g}-{hi_:g}", reaches=len(sel),
               within_gauged_range=lo_ >= FF.usgs_sq_mi.min())
    for T in (10, 100, 500):
        ratio = sel[f"routed_peak_cfs_{T}"] / regional(T, sel.area_sq_mi)
        row[f"median_ratio_{T}"] = round(float(ratio.median()), 2)
        row[f"ratio_{T}_p25"], row[f"ratio_{T}_p75"] = (round(float(ratio.quantile(q)), 2) for q in (0.25, 0.75))
    mrows.append(row)
MR = pd.DataFrame(mrows)
MR.to_csv(OUT / "model_vs_regional.csv", index=False)
print(MR.to_string(index=False))

# ================================================================== A. the check gauge, flood by flood
HAVE_CHECK = bool(CHECK_SITE) and CHECK_SITE in GU.index and CHECK_SITE in set(FF.site_no)
if not HAVE_CHECK:
    print("A. No check gauge (a gauge whose whole catchment is in the model, with a rain gauge beside it): skipped")
else:
    print(f"A. {CHECK_NAME}, flood by flood...")
    mb_unit = int(GU.loc[MILL_BROOK, "unit"])
    sub, idx = history.subnetwork(net, mb_unit)
    mb_area = float(net.up_area_km2[mb_unit] / 2.58999)
    arf = float(runoff.areal_reduction(mb_area))
    ones = np.ones(sub.n)


    def mill_brook_peak(rain_steps, run_hours, network=sub):
        flow = network.run(rain_steps, ones, run_hours)[0]
        return float(flow[-1].max() * CFS)


    # 1. The rebuilt network and the cut-out piece must give Stage 4's design floods
    check = {}
    for T in (10, 100, 500):
        rain = storms.nested_storm(ATLAS, f"{T}yr", 24, ROUTE_STEP_MIN)
        full_share = float(runoff.areal_reduction(net.up_area_km2[int(net.main)] / 2.58999))
        q = float(sub.run(rain, np.full(sub.n, full_share), 96)[0][-1].max() * CFS)
        check[T] = (round(q), ROUTED.loc[MILL_BROOK, f"routed_peak_cfs_{T}"])
    print(f"   design floods, this run vs Stage 4: {check}")
    assert all(abs(a - b) <= 0.01 * b + 2 for a, b in check.values()), "rebuilt network does not match Stage 4"

    pr = pd.read_csv(OUT / f"daily_rain_{PAUPACK_RAIN}.csv", parse_dates=["date"]).set_index("date").rain_in
    mb = P[(P.site_no == MILL_BROOK) & P.peak_cfs.notna()].copy()
    rows = []
    for _, r in mb.iterrows():
        days = pd.date_range(r.date - pd.Timedelta(days=2), r.date + pd.Timedelta(days=1))
        rain = pr.reindex(days)
        if rain.isna().any():
            continue
        model = mill_brook_peak(history.daily_to_steps(rain.to_numpy() * arf, day_shape), 4 * 24 + 48)
        biggest = int(rain.to_numpy().argmax())
        nd = 2 if biggest + 1 < len(rain) and rain.iloc[biggest + 1] > 0.1 else 1
        two = rain.iloc[biggest:biggest + nd].sum()
        rows.append(dict(date=r.date.date(), measured_cfs=r.peak_cfs, rain_4day_in=round(rain.sum(), 2),
                         rain_wettest_day_in=float(rain.max()),
                         rain_return_period_yr=round(atlas_return_period(two * WEISS[nd], ATLAS_DURATION[nd]), 1),
                         season="winter/spring: snowmelt possible" if r.date.month in (12, 1, 2, 3, 4) else "summer/autumn",
                         model_cfs=round(model), model_over_measured=round(model / r.peak_cfs, 2)))
    MB = pd.DataFrame(rows)
    MB.to_csv(OUT / f"{CHECK_SLUG}_floods.csv", index=False)
    print(MB.to_string(index=False))
    rain_floods = MB[(MB.season == "summer/autumn") & (MB.rain_4day_in >= 1.0)]

    # 2. Which model setting would close the gap? (the check gauge only; a guide, not a calibration)
    mbf = FF.set_index("site_no").loc[MILL_BROOK]
    sens = []
    for label, lag_x, vol_x in [("as built", 1, 1), ("response 2x slower", 2, 1), ("response 4x slower", 4, 1),
                                ("half the runoff", 1, 0.5), ("half the runoff, response 2x slower", 2, 0.5)]:
        s2 = history.subnetwork(net, mb_unit)[0]
        s2.tp_s = sub.tp_s * lag_x
        s2.qtab = sub.qtab * vol_x
        row = dict(setting=label)
        for T in (10, 100):
            rain = storms.nested_storm(ATLAS, f"{T}yr", 24, ROUTE_STEP_MIN) * arf
            row[f"model_{T}yr_cfs"] = round(mill_brook_peak(rain, 96, s2))
            row[f"gauge_{T}yr_cfs"] = float(mbf[f"q{T}_cfs"])
            row[f"ratio_{T}yr"] = round(row[f"model_{T}yr_cfs"] / row[f"gauge_{T}yr_cfs"], 2)
        ev = [mill_brook_peak(history.daily_to_steps(
            pr.reindex(pd.date_range(pd.Timestamp(d) - pd.Timedelta(days=2), pd.Timestamp(d) + pd.Timedelta(days=1)))
            .to_numpy() * arf, day_shape), 4 * 24 + 48, s2) for d in rain_floods.date]
        row["median_ratio_rain_floods"] = round(float(np.median(np.array(ev) / rain_floods.measured_cfs.to_numpy())), 2)
        sens.append(row)
    SENS = pd.DataFrame(sens)
    SENS.to_csv(OUT / f"{CHECK_SLUG}_sensitivity.csv", index=False)
    print(SENS.to_string(index=False))

# ================================================================== C and D. the three historic floods
print("C. The three historic floods...")
unit_of = np.full(net.cell.max() + 1, -1)
unit_of[net.cell] = np.arange(net.n)
land = net.lake_area_m2 == 0
rain_axis = np.arange(net.qtab.shape[1]) * float(net.qtab_step)
model_runoff_curve = np.average(net.qtab[land], axis=0, weights=net.area_m2[land])   # inches out per inch in
lat0, lon0 = REF_POINT[1], REF_POINT[0]
RS["km"] = [km(lat0, lon0, a, b) for a, b in zip(RS.lat, RS.lon)]

hist_rows, rain_rows, event_peaks = [], [], {}
for ev, (start, end, story) in HISTORY_EVENTS.items():
    s0, s1, storm_story = HISTORY_STORMS[ev]
    days = pd.date_range(s0, s1)
    nd = len(days)
    wide = RAIN[RAIN.event == ev].pivot_table(index="date", columns="station", values="rain_in")
    storm_rain = wide.reindex(days)
    complete = storm_rain.columns[storm_rain.notna().all()]
    near = [s for s in complete if RS.set_index("station").loc[s, "km"] <= HISTORY_AREA_RAIN_KM]
    area_daily = storm_rain[near].mean(axis=1)
    total = float(area_daily.sum())
    wettest = float(area_daily.max())
    k = min(nd, 7)
    rp_total = atlas_return_period(total * WEISS[k], ATLAS_DURATION[k])
    rp_day = atlas_return_period(wettest * WEISS[1], "24-hr")
    for s in complete:
        rain_rows.append(dict(event=ev, station=s, name=RS.set_index("station").loc[s, "name"],
                              **{KM_FROM_REF: round(RS.set_index("station").loc[s, "km"], 1)},
                              storm_total_in=round(float(storm_rain[s].sum()), 2),
                              wettest_day_in=float(storm_rain[s].max()), used_for_model_area=s in near))
    print(f"   {ev}: {storm_story}; {total:.2f} in over {nd} days on the modelled area "
          f"({len(near)} gauges), wettest day {wettest:.2f} in")
    # The model, with that rain on every unit
    steps = history.daily_to_steps(area_daily.to_numpy(), day_shape)
    flow = net.run(steps, np.ones(net.n), nd * 24 + 72)[0]
    peak = flow.max(axis=1) * CFS
    event_peaks[ev] = peak
    summary[f"rain_{ev}"] = dict(storm=storm_story, days=f"{s0} to {s1}", gauges_used=near,
                                 area_rain_in=round(total, 2), wettest_day_in=round(wettest, 2),
                                 return_period_storm_total_yr=round(rp_total, 0),
                                 return_period_wettest_day_yr=round(rp_day, 0))
    # Every gauge with a measured peak in this flood
    obs = P[(P.date >= pd.Timestamp(s0)) & (P.date <= pd.Timestamp(s1) + pd.Timedelta(days=4))]
    for site in sorted(set(obs.site_no) | set(DV[DV.event == ev].site_no)):
        info = G.set_index("site_no").loc[site]
        o = obs[obs.site_no == site]
        row = dict(event=ev, site_no=site, name=info["name"], usgs_sq_mi=info.usgs_sq_mi)
        if len(o) and pd.notna(o.peak_cfs.iloc[0]):
            q = float(o.peak_cfs.iloc[0])
            row.update(measured_peak_cfs=q, peak_date=o.date.iloc[0].date(), peak_changed_by_dam=not o.natural.iloc[0],
                       measured_cfs_per_sq_mi=round(q / info.usgs_sq_mi))
            if site in set(FF.site_no):
                f = FF.set_index("site_no").loc[site]
                row["return_period_yr"] = round(history.lp3_return_period(f.log_mean, f.log_sd, f.skew_used, q), 0)
        # rain on the gauge's catchment: the nearest gauges (up to 3) within 30 km
        d = sorted((km(info.lat, info.lon, *RS.set_index("station").loc[s, ["lat", "lon"]]), s) for s in complete)
        use = [s for dist, s in d[:3] if dist <= 30]
        if use:
            p_basin = float(storm_rain[use].sum().mean())
            row.update(basin_rain_in=round(p_basin, 2), basin_rain_gauges=" ".join(use),
                       model_runoff_in=round(float(np.interp(p_basin, rain_axis, model_runoff_curve)), 2))
        # measured runoff: daily flow above the flow on the day before the storm, from the storm to the
        # end of the window, as inches over the catchment
        q_d = DV[(DV.site_no == site) & (DV.event == ev)].set_index("date").flow_cfs
        before = q_d.get(pd.Timestamp(s0) - pd.Timedelta(days=1))
        if before is not None and q_d.index.max() >= pd.Timestamp(end) - pd.Timedelta(days=1):
            excess = (q_d[q_d.index >= pd.Timestamp(s0)] - before).clip(lower=0).sum()
            row["measured_runoff_in"] = round(float(excess * 86400 / (info.usgs_sq_mi * 2.58999e6) / 0.0254 * 0.0283168), 2)
            rained = row.get("basin_rain_in", 0) > 0
            row["measured_runoff_share_of_rain"] = (round(row["measured_runoff_in"] / row["basin_rain_in"], 2)
                                                    if rained else None)
            row["model_runoff_share_of_rain"] = (round(row["model_runoff_in"] / row["basin_rain_in"], 2)
                                                 if rained else None)
            # more water past the gauge than the rain gauges caught: the heaviest rain missed them
            row["rain_gauges_missed_storm"] = bool("basin_rain_in" in row and row["measured_runoff_in"] > 0
                                                   and (not rained or row["measured_runoff_share_of_rain"] > 0.95))
            row["flow_changed_by_dam"] = bool(P[(P.site_no == site) & (P.water_year == int(ev))].codes
                                              .fillna("").str.contains("6|5").any()) or site in HISTORY_BELOW_DAM
        if site in GU.index:
            u = int(GU.loc[site, "unit"])
            row.update(model_sq_mi=round(net.up_area_km2[u] / 2.58999, 2), model_peak_cfs=round(float(peak[u])))
        hist_rows.append(row)
H = pd.DataFrame(hist_rows)
H.to_csv(OUT / "historic_floods.csv", index=False)
pd.DataFrame(rain_rows).to_csv(OUT / "historic_rain.csv", index=False)
print(H.drop(columns=["basin_rain_gauges"]).to_string(index=False))
np.savez_compressed(RAW / "stage8_event_peaks.npz", reach_unit=unit_of[REACH.cell.to_numpy()],
                    **{f"peak_{ev}": v for ev, v in event_peaks.items()})

# Model event peaks against the regional "same flood per square mile" of each event (gauges with natural flow)
for ev in HISTORY_EVENTS:
    h = H[(H.event == ev) & H.measured_peak_cfs.notna() & ~H.peak_changed_by_dam.fillna(True).astype(bool)]
    summary[f"rain_{ev}"]["gauges_natural_peak"] = h[["name", "usgs_sq_mi", "measured_peak_cfs", "return_period_yr"]] \
        .to_dict("records")

# ================================================================== summary
rf = rain_floods if HAVE_CHECK else None
d = H.dropna(subset=["measured_runoff_in", "model_runoff_in"])
d = d[~d.flow_changed_by_dam.astype(bool) & ~d.rain_gauges_missed_storm.astype(bool)]
check_part = {}
if HAVE_CHECK:
    check_part[CHECK_KEY] = dict(
        catchment_sq_mi=round(mb_area, 2), years=int(mbf.natural_years),
        largest_measured_cfs=float(mbf.largest_cfs), largest_date=str(mbf.largest_date),
        gauge_q10=float(mbf.q10_cfs), gauge_q100=float(mbf.q100_cfs), gauge_q100_range=[float(mbf.q100_low), float(mbf.q100_high)],
        gauge_q500=float(mbf.q500_cfs),
        model_q10=float(ROUTED.loc[MILL_BROOK, "routed_peak_cfs_10"]), model_q100=float(ROUTED.loc[MILL_BROOK, "routed_peak_cfs_100"]),
        model_q500=float(ROUTED.loc[MILL_BROOK, "routed_peak_cfs_500"]),
        rain_floods_rerun=len(rf), median_model_over_measured_rain_floods=round(float(rf.model_over_measured.median()), 2),
        all_floods_rerun=len(MB), median_model_over_measured_all=round(float(MB.model_over_measured.median()), 2))
summary.update({
    "regional_skew": round(regional_skew, 2),
    "gauges_with_frequency_curve": len(FF),
    **check_part,
    "regional_comparison": MR.to_dict("records"),
    "runoff_volume": dict(gauge_floods=len(d),
                          median_measured_share=round(float(d.measured_runoff_share_of_rain.median()), 2),
                          median_model_share=round(float(d.model_runoff_share_of_rain.median()), 2),
                          median_model_over_measured=round(float((d.model_runoff_in / d.measured_runoff_in).median()), 2)),
    **({f"sensitivity_{CHECK_KEY}": SENS.to_dict("records")} if HAVE_CHECK else {}),
})
json.dump(summary, open(OUT / "history_summary.json", "w"), indent=2, default=str)
print(json.dumps({k: summary[k] for k in (CHECK_KEY, "runoff_volume") if k in summary}, indent=2))
print("Done.")
