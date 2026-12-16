"""Step 18 (Stage 5, El Niño / La Niña): how each phase shifts flood rain, flow and erosion.

  1. Gives every year since 1870 its phase: Super La Niña, La Niña, Neutral,
     El Niño or Super El Niño (method in floodrisk/enso.py, thresholds in config.py).
  2. Finds the heaviest 1-day and 2-day rain of every year at 31 regional rain
     gauges, and the highest daily flow at the first of ENSO_FLOW_GAUGES (the main river gauge).
  3. Works out how much heavier or lighter each phase's yearly worst storm is
     than the all-years average (which is what NOAA Atlas 14 design storms describe).
  4. Re-runs Stage 5 with the design storms scaled by each phase:
     rain -> runoff (Curve Numbers) -> peak flow -> stream power and erosion class.
     One extra scenario is the coming winter and spring of a super El Niño:
     its heavier winter storms falling on wet or frozen ground.

Needs steps 15 and 17 first.  Run:  python scripts/18_enso_analysis.py   (about a minute)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import enso
from floodrisk.config import (ATLAS14, ENSO_FLOW_GAUGES, ENSO_MAIN_SITE, ENSO_MAIN_SLUG, PROCESSED, RAW,
                              STREAM_POWER_CLASSES)

RAW, OUT = RAW, PROCESSED
YEARS = (10, 100, 500)
MILES_PER_M = 1 / 1609.34
rng = np.random.default_rng(7)

# ------------------------------------------------------------------ 1. phase of every year
oni = pd.read_csv(OUT / "enso_oni.csv")
idx = enso.long_index(oni, pd.read_csv(OUT / "enso_nino34_long.csv"))
years = enso.enso_years(idx)
years.to_csv(OUT / "enso_years.csv", index=False)
overlap = idx.dropna(subset=["oni", "had_oni"])
latest = oni.iloc[-1]
print("Years per phase:", years.phase.value_counts().to_dict())

# ------------------------------------------------------------------ 2. yearly maxima
stations = pd.read_csv(OUT / "enso_rain_stations.csv")
rows = []
for sid in stations.station:
    m = enso.yearly_maxima(pd.read_csv(RAW / "enso_rain" / f"{sid}.csv"), "rain_in")
    m.insert(0, "gauge", sid)
    rows.append(m)
rain = pd.concat(rows).merge(years[["enso_year", "phase"]], on="enso_year")
for c in ("max_1day", "max_2day", "max_1day_warm", "max_1day_cool"):
    rain[c + "_rel"] = rain[c] / rain.groupby("gauge")[c].transform("median")
# Season maxima against the gauge's average YEARLY maximum: how a season's worst storm
# compares with the year-round design storm.
for c in ("max_1day_warm", "max_1day_cool"):
    rain[c + "_vs_year"] = rain[c] / rain.groupby("gauge")["max_1day"].transform("mean")
rain.round(3).to_csv(OUT / "enso_yearly_rain_maxima.csv", index=False)
used = rain.groupby("gauge").enso_year.agg(["min", "max", "count"])
print(f"Rain: {len(rain)} gauge-years at {rain.gauge.nunique()} gauges")

flows = []
for site, label in ENSO_FLOW_GAUGES.items():
    f = enso.yearly_maxima(pd.read_csv(OUT / f"usgs_daily_flow_{site}.csv"), "flow_cfs", seasons=False)
    f.insert(0, "gauge", site)
    flows.append(f)
flow = pd.concat(flows).merge(years[["enso_year", "phase"]], on="enso_year")
flow["max_1day_rel"] = flow.max_1day / flow.groupby("gauge").max_1day.transform("median")

# ------------------------------------------------------------------ 3. multipliers
tables = {
    "rain_1day": enso.phase_multipliers(rain, "max_1day_rel"),
    "rain_2day": enso.phase_multipliers(rain, "max_2day_rel"),
    "rain_1day_jun_nov": enso.phase_multipliers(rain, "max_1day_warm_rel"),
    "rain_1day_dec_may": enso.phase_multipliers(rain, "max_1day_cool_rel"),
    "flow_daily_peak_all_gauges": enso.phase_multipliers(flow, "max_1day_rel"),
    f"flow_daily_peak_{ENSO_MAIN_SLUG}": enso.phase_multipliers(flow[flow.gauge == ENSO_MAIN_SITE], "max_1day_rel"),
}
mult = pd.concat([t.assign(measure=k) for k, t in tables.items()])
mult.to_csv(OUT / "enso_multipliers.csv", index=False)
for k, t in tables.items():
    print(f"\n{k}\n{t.to_string(index=False)}")

# Season storms against the year-round average (for the winter-spring scenario)
def season_vs_year(col, phase=None):
    d = rain.dropna(subset=[col])
    if phase:
        d = d[d.phase == phase]
    g = d.groupby("enso_year")[col].agg(["sum", "count"])
    s, c = g["sum"].to_numpy(), g["count"].to_numpy()
    pick = rng.integers(0, len(g), size=(5000, len(g)))
    boot = s[pick].sum(1) / c[pick].sum(1)
    return dict(mean=round(float(s.sum() / c.sum()), 3), low=round(float(np.percentile(boot, 10)), 3),
                high=round(float(np.percentile(boot, 90)), 3), years=int(len(g)))


seasons = {p: {"jun_nov": season_vs_year("max_1day_warm_vs_year", p),
               "dec_may": season_vs_year("max_1day_cool_vs_year", p)} for p in enso.PHASE_NAMES}
seasons["All years"] = {"jun_nov": season_vs_year("max_1day_warm_vs_year"),
                        "dec_may": season_vs_year("max_1day_cool_vs_year")}

# Leave-one-year-out check: does one storm make the phase result?
loo = {}
for phase in ("Super La Niña", "Super El Niño"):
    vals = {}
    for y in sorted(rain[rain.phase == phase].enso_year.unique()):
        t = enso.phase_multipliers(rain[rain.enso_year != y], "max_1day_rel", n_boot=10)
        vals[int(y)] = float(t.loc[t.phase == phase, "multiplier"].iloc[0]) if phase in t.phase.values else None
    loo[phase] = vals

# The biggest measured floods at the main river gauge, and the phase they came in
pk = pd.read_csv(OUT / "usgs_annual_peaks.csv", dtype={"site_no": str})
pk = pk[pk.site_no == ENSO_MAIN_SITE].dropna(subset=["peak_cfs"]).copy()
d = pd.to_datetime(pk.date.str.replace("-00", "-01"), errors="coerce")
pk["enso_year"] = np.where(d.dt.month >= 6, d.dt.year, d.dt.year - 1)
big = pk.merge(years[["enso_year", "label", "phase", "peak_index"]], on="enso_year", how="left")
big = big.sort_values("peak_cfs", ascending=False).head(15)[["date", "peak_cfs", "label", "phase", "peak_index"]]
big.to_csv(OUT / "enso_big_floods.csv", index=False)

# ------------------------------------------------------------------ 4. scenarios through Stage 5
R = pd.read_csv(OUT / "reach_flows.csv")
E = pd.read_csv(OUT / "reach_erosion.csv")
assert (R["rank"] == E["rank"]).all()
atlas = pd.read_csv(OUT / f"{ATLAS14}.csv").set_index("duration")
rain24 = {y: float(atlas.loc["24-hr", f"{y}yr"]) for y in YEARS}
cn = R.curve_number.to_numpy()
cn_wet = 23 * cn / (10 + 0.13 * cn)      # NRCS: wet or frozen ground ("antecedent condition III")
area = R.area_sq_mi.to_numpy()
valid = ~(E.in_lake | E.below_main_lake).to_numpy()
steep = E.steep_channel.to_numpy()
miles = R.length_m.to_numpy() * MILES_PER_M
limits = np.array([lo for lo, _ in STREAM_POWER_CLASSES])
names = [n for _, n in STREAM_POWER_CLASSES]
q_pts = np.vstack([E[f"peak_cfs_{y}"] for y in YEARS])
p_pts = np.vstack([E[f"stream_power_wm2_{y}"] for y in YEARS])
b_pts = np.vstack([E[f"bank_force_ratio_{y}"] for y in YEARS])

r1 = tables["rain_1day"].set_index("phase")
sem = seasons["Super El Niño"]["dec_may"]
SCENARIOS = [("All years (Stage 5 as published)", 1.0, 1.0, 1.0, False)]
for phase in ("Super La Niña", "La Niña", "Neutral", "El Niño", "Super El Niño"):
    SCENARIOS.append((phase, r1.loc[phase, "multiplier"], r1.loc[phase, "low"], r1.loc[phase, "high"], False))
SCENARIOS.append(("Super El Niño winter-spring, wet or frozen ground", sem["mean"], sem["low"], sem["high"], True))

out = E[["rank", "name", "lon", "lat", "area_sq_mi", "slope_pct", "steep_channel", "in_lake", "below_main_lake"]].copy()
summary_scen = []
keys = {}
for label, m, lo, hi, wet in SCENARIOS:
    key = ("all_years" if label.startswith("All") else label.lower().replace(" ", "_").replace("ñ", "n")
           .replace(",", "").replace("-", "_"))
    key = "super_el_nino_winter_wet" if wet else key
    keys[label] = key
    entry = dict(scenario=label, key=key, rain_multiplier=m, rain_multiplier_range=[lo, hi], wet_ground=wet,
                 storms={})
    for y in YEARS:
        res = {}
        for tag, mm in (("best", m), ("low", lo), ("high", hi)):
            fac = (enso.runoff_depth_ratio(rain24[y], area, cn, cn_wet if wet else cn, mm))
            q = q_pts[YEARS.index(y)] * fac
            power = enso.interp_loglog(q, q_pts, p_pts)
            cls = np.searchsorted(limits, power, side="right") - 1
            bank = enso.interp_loglog(q, q_pts, b_pts)
            res[tag] = dict(q=q, power=power, cls=cls, bank=bank, fac=fac)
        b = res["best"]
        if key != "all_years":
            out[f"peak_cfs_{y}_{key}"] = b["q"].round(0)
            out[f"stream_power_wm2_{y}_{key}"] = b["power"].round(0)
            out[f"erosion_class_{y}_{key}"] = np.where(valid, np.array(names)[b["cls"]],
                                                       "Not assessed (lake or below dam)")
        s = {"rain_in_24hr": round(rain24[y] * m, 2),
             "median_peak_change_pct": round(float((np.median(b["fac"][valid]) - 1) * 100), 1)}
        for tag in ("best", "low", "high"):
            c = res[tag]["cls"]
            s[f"miles_by_class_{tag}"] = {n: round(float(miles[valid & (c == i)].sum()), 1) for i, n in enumerate(names)}
            s[f"miles_major_or_severe_{tag}"] = round(float(miles[valid & (c >= 2)].sum()), 1)
        s["miles_by_class_steep"] = {n: round(float(miles[valid & steep & (b["cls"] == i)].sum()), 1)
                                     for i, n in enumerate(names)}
        s["miles_by_class_gentle"] = {n: round(float(miles[valid & ~steep & (b["cls"] == i)].sum()), 1)
                                      for i, n in enumerate(names)}
        s["share_banks_overpowered"] = round(float((b["bank"][valid] > 1).mean()), 3)
        entry["storms"][f"{y}yr"] = s
    summary_scen.append(entry)
out.to_csv(OUT / "reach_erosion_enso.csv", index=False)

# Reaches that move up into "Major" or "Severe" in a super La Niña 100-year storm
base_cls = E["erosion_class_100"]
sln = out[f"erosion_class_100_{keys['Super La Niña']}"]
up = valid & ~base_cls.isin(names[2:]).to_numpy() & sln.isin(names[2:]).to_numpy()

# How often today's design storms come round in each phase: in a year scaled by m, the
# 24-hour rain beats depth D when an ordinary year would beat D / m (read off Atlas 14).
periods = np.array([1, 2, 5, 10, 25, 50, 100, 200, 500, 1000], float)
depths = np.array([float(atlas.loc["24-hr", f"{int(t)}yr"]) for t in periods])


def return_period(depth):
    return float(np.exp(np.interp(np.log(depth), np.log(depths), np.log(periods))))


odds = {}
for label, m, lo, hi, wet in SCENARIOS[1:6]:
    odds[label] = {f"{y}yr": {"best": round(return_period(rain24[y] / m)), "range": [
        round(return_period(rain24[y] / hi)), round(return_period(rain24[y] / lo))]} for y in YEARS}

summary = {
    "now": {"season": f"{latest.season} {int(latest.year)}", "oni_c": float(latest.oni),
            "phase_if_it_holds": enso.phase_of(float(latest.oni)),
            "record_peak_before": float(years.peak_index.max()),
            "record_peak_year": years.loc[years.peak_index.idxmax(), "label"]},
    "index": {"years": [int(years.enso_year.min()), int(years.enso_year.max())],
              "hadisst_vs_oni_correlation_1950_on": round(float(overlap[["oni", "had_oni"]].corr().iloc[0, 1]), 3)},
    "years_by_phase": {p: years[years.phase == p].label.tolist() for p in enso.PHASE_NAMES},
    "rain_gauges": int(rain.gauge.nunique()), "rain_gauge_years": int(len(rain)),
    "rain_years": [int(used["min"].min()), int(used["max"].max())],
    "multipliers": {k: t.to_dict("records") for k, t in tables.items()},
    "season_storm_vs_yearly_average": seasons,
    "share_of_yearly_maxima_jun_nov": rain.groupby("phase").season_of_max.apply(
        lambda s: round(float((s == "Jun-Nov").mean()), 3)).to_dict(),
    "leave_one_year_out_rain_1day": loo,
    f"biggest_floods_{ENSO_MAIN_SLUG}": big.to_dict("records"),
    "reaches_up_to_major_or_severe_super_la_nina_100yr": int(up.sum()),
    "miles_up_to_major_or_severe_super_la_nina_100yr": round(float(miles[up].sum()), 1),
    "design_storm_odds_by_phase": odds,
    "scenarios": summary_scen,
}
json.dump(summary, open(OUT / "enso_summary.json", "w"), indent=2, ensure_ascii=False, default=float)
print("\nMiles 'Major' or 'Severe' (best / range), 100-year storm:")
for e in summary_scen:
    s = e["storms"]["100yr"]
    print(f"  {e['scenario']:<52} x{e['rain_multiplier']:.2f}  {s['miles_major_or_severe_best']:6.1f} "
          f"({s['miles_major_or_severe_low']:.1f}-{s['miles_major_or_severe_high']:.1f})  "
          f"peak {s['median_peak_change_pct']:+.0f}%  banks overpowered {s['share_banks_overpowered']:.0%}")
print("\nToday's 100-year 24-hour rain, in each phase, comes round once in about:")
for k, v in odds.items():
    print(f"  {k:<15} {v['100yr']['best']:>4} years  (range {v['100yr']['range'][0]}-{v['100yr']['range'][1]})")
print("Done.")
