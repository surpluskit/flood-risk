"""Step 33 (Stage 9): the planner's report, in plain English.

Writes docs/REPORT.md, a summary for a local planning group: what a 100-year and a 500-year
storm would do, the places to look at first, the seasons and the El Nino / La Nina outlook,
how far to trust the numbers, and what to do next. Every number is read from the result
files of Stages 3 to 8 and the calibration, so rerunning the model rewrites the report.

Run:  python scripts/33_planner_report.py
"""
import json
import os
import sys
import textwrap
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import (ATLAS14, ENSO_MAIN_SHORT, ENSO_MAIN_SLUG, FIGURES, INSPECTORS, MAIN_LAKE, MAIN_LAKE_HOLDS, MAP_DIR,
                              PILOT, PLACE, PLACE_LONG, PROCESSED, REPORT, ROOT, SIZE_ASSUMED)
from floodrisk.credits import SOURCES, STRUCTURES
from floodrisk.history import band_label, gauged_bands

DATA, OUT = PROCESSED, REPORT
M_PER_MILE = 1609.344


def load(name):
    return json.load(open(DATA / f"{name}.json"))


EX, ST, ER = load("exposure_summary"), load("structures_summary"), load("erosion_summary")
LAKE, ENSO, TYPES, CAL = (load("lake_routing_summary"), load("enso_summary"),
                          load("flood_types_summary"), load("calibration_summary"))
RAIN = pd.read_csv(DATA / f"{ATLAS14}.csv").set_index("duration")
GAUGES = pd.read_csv(DATA / "flood_types.csv", dtype=str)["site_no"].nunique()
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def link(path):
    """A path relative to the report, for a Markdown link."""
    return os.path.relpath(os.path.abspath(path), os.path.abspath(OUT.parent))


def rel(path):
    """A path relative to the repository, as text."""
    return os.path.relpath(os.path.abspath(path), ROOT)


def about(share):
    """0.52 -> 'about half': the nearest simple fraction, in words."""
    words = {1 / 10: "about one in ten", 1 / 5: "about one in five", 1 / 4: "about a quarter",
             1 / 3: "about a third", 1 / 2: "about half", 2 / 3: "about two thirds", 3 / 4: "about three quarters"}
    return words[min(words, key=lambda f: abs(f - share))]


def and_list(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def snow_flood_months():
    """Which months' yearly floods came with snow on the ground, in words."""
    share = {int(m): v for m, v in TYPES["snow_share_by_month"].items()}
    winter = lambda m: (m - 10) % 12                                    # October first
    groups = [("every", lambda v: v >= 0.995), ("most", lambda v: 0.5 <= v < 0.995),
              ("about a third", lambda v: 0.25 <= v < 0.5), ("a few", lambda v: 0 < v < 0.25)]
    parts = []
    for word, test in groups:
        ms = sorted([m for m in share if test(share[m])], key=winter)
        if not ms:
            continue
        names = and_list([MONTHS[m - 1] for m in ms])
        parts.append(f"every {names} flood" if word == "every" and len(ms) == 1 else
                     f"every flood in {names}" if word == "every" else f"{word} in {names}")
    if not parts:
        text = "none of them."
    elif len(parts) == 1:
        text = parts[0] + "."
    else:
        text = ", ".join(parts[:-1]) + (", and " if len(parts) > 2 or " and " in parts[-2] else " and ") + parts[-1] + "."
    rain_only = [m for m in range(1, 13) if share.get(m, 0) == 0]
    if rain_only and parts:
        runs, start = [], rain_only[0]
        for a, b in zip(rain_only, rain_only[1:] + [None]):
            if b != a + 1:
                runs.append((start, a))
                start = b
        if len(runs) == 1 and runs[0][1] > runs[0][0]:
            text += f" From {MONTHS[runs[0][0] - 1]} to {MONTHS[runs[0][1] - 1]} they are all rain floods."
        else:
            text += f" In {and_list([MONTHS[m - 1] for m in rain_only])} they are all rain floods."
    return textwrap.fill("(snowmelt, or rain on snow or frozen ground): " + text, width=96)


def ft(v):
    """Feet to one decimal, rounding halves up (1.25 -> 1.3)."""
    return f"{v + 1e-9:.1f}"


def n(v, d=0):
    """1234.5 -> '1,235'."""
    return f"{v:,.{d}f}"


def pct(v):
    return f"{100 * v:.0f}%"


def latlon(r):
    return f"{r.lat:.4f}, {r.lon:.4f}"


def rain(s):
    return RAIN.loc["24-hr", f"{s}yr"]


def storm(s):
    return EX["storms"][f"{s}yr"]


def reached(s):
    return sum(storm(s)["buildings_by_hazard_streams"].values())


def high_severe(s, where="streams"):
    c = storm(s)[f"buildings_by_class_{where}"]
    return c["High: structural damage possible"] + c["Severe: could be destroyed or undermined"]


def crossings_closed(s):
    return sum(storm(s)["crossings_closed_by_structure"].values())


# ---------------------------------------------------------------- tables
def single_points_of_failure(k=10):
    r = pd.read_csv(DATA / "road_risk.csv")
    r = r[r["cut_off_if_only_this_closes"] > 0].sort_values("cut_off_if_only_this_closes", ascending=False).head(k)
    rows = []
    for i, x in enumerate(r.itertuples(), 1):
        name = x.name if isinstance(x.name, str) else f"({x.road_class} road, unnamed)"
        s = "100" if x.closes_in.startswith("100") else "500"
        flooded, depth = getattr(x, f"flooded_ft_{s}"), getattr(x, f"max_depth_ft_{s}")
        over = getattr(x, f"crossing_index_{s}")
        if flooded > 0 and (pd.isna(over) or over < 100):
            why = f"the road itself floods: {ft(depth)} ft of water over {flooded:,.0f} ft of road"
        elif not getattr(x, f"closed_firm_{s}"):
            why = f"stream crossing with no pipe data: estimated {ft(over / 100)} ft over the road"
        else:
            why = f"stream crossing: {ft(over / 100)} ft over the road"
        when = "100-year and up" if s == "100" else "500-year only"
        rows.append(f"| {i} | {name} | {x.cut_off_if_only_this_closes:,.0f} | {when} | {why} | {latlon(x)} |")
    head = ("| # | Road | Buildings left with no road out | Closes in | What closes it | Location (lat, lon) |\n"
            "|---|---|---|---|---|---|")
    estimated = sum("no pipe data" in row for row in rows)
    return head + "\n" + "\n".join(rows), estimated


def hot_spots(k=10):
    h = pd.read_csv(DATA / "hot_spots.csv").head(k)
    rows = [f"| {i} | {x.buildings} | {x.stream} | {x.median_depth_ft:.1f} | {x.reasons} | {latlon(x)} |"
            for i, x in enumerate(h.itertuples(), 1)]
    return ("| # | Buildings at High or Severe risk | Stream | Typical water depth at them (ft) | Why | Location (lat, lon) |\n"
            "|---|---|---|---|---|---|\n" + "\n".join(rows)), len(pd.read_csv(DATA / "hot_spots.csv"))


def worst_culverts(k=10):
    c = pd.read_csv(DATA / "culvert_capacity.csv")
    c = c[~c["check_match"].astype(bool)].sort_values("over_road_depth_ft_100", ascending=False).head(k)
    rows = []
    for i, x in enumerate(c.itertuples(), 1):
        size = f"{x.height_in:.0f} in" if x.height_in == x.width_in else f"{x.width_in:.0f} x {x.height_in:.0f} in"
        road = f"SR {x.route}" if not SIZE_ASSUMED else (x.route if isinstance(x.route, str) else "(unnamed road)")
        rows.append(f"| {i} | {road} | {size} | {x.area_acres:,.0f} | {x.over_road_depth_ft_10:.1f} | "
                    f"{x.over_road_depth_ft_100:.1f} | {x.over_road_depth_ft_500:.1f} | {latlon(x)} |")
    return ("| # | Road | Pipe | Drains (acres) | Water over the road, 10-year (ft) | 100-year | 500-year | Location (lat, lon) |\n"
            "|---|---|---|---|---|---|---|---|\n" + "\n".join(rows))


def flagged_bridges():
    b = pd.read_csv(DATA / "bridge_check.csv")
    b = b[b["concern"].str.startswith("High")]
    rows = [f"| {x.road} | {x.crosses.title()} | {x.year_built} | {x.length_ft:.0f} | {x.squeeze_100:.1f} | "
            f"{x.stream_power_wm2_100:,.0f} | {x.scour_critical_means}; {x.channel_rating_means} | {latlon(x)} |"
            for x in b.itertuples()]
    return (f"| Road | Crosses | Built | Length (ft) | 100-year flood width ÷ length | Stream power (W/m²) | {INSPECTORS[0].upper() + INSPECTORS[1:]} inspection | Location (lat, lon) |\n"
            "|---|---|---|---|---|---|---|---|\n" + "\n".join(rows)), len(b)


def streams_most_at_risk(k=8):
    """Named streams with the most miles in the Major or Severe classes, 100-year storm."""
    geo = json.load(open(DATA / "stream_reaches.geojson"))["features"]
    length = {f["properties"]["rank"]: f["properties"]["length_m"] for f in geo}
    e = pd.read_csv(DATA / "reach_erosion.csv")
    e["miles"] = e["rank"].map(length) / M_PER_MILE
    top = e["erosion_class_100"].str.startswith(("Major", "Severe"))
    g = (e[top & e["name"].notna()].groupby("name")
         .agg(miles=("miles", "sum"), severe=("erosion_class_100", lambda c: c.str.startswith("Severe").sum()),
              power=("stream_power_wm2_100", "max"))
         .sort_values("miles", ascending=False).head(k))
    rows = [f"| {name} | {x.miles:.1f} | {x.power:,.0f} |" for name, x in g.iterrows()]
    return ("| Stream | Miles in the Major or Severe classes, 100-year | Highest stream power (W/m²) |\n"
            "|---|---|---|\n" + "\n".join(rows))


def fema_section():
    """The check against FEMA's flood maps (step 35), in words."""
    path = DATA / "fema_summary.json"
    F = json.load(open(path)) if path.exists() else {"available": False, "why": "the check has not been run"}
    head = "### Check against FEMA's flood maps\n\n"
    if not F["available"]:
        return head + (f"Not included: {F['why']}. FEMA's maps are at msc.fema.gov. "
                       "Rerun `scripts/35_fema_check.py`, then this report, to add the check.")
    s, risk = F["storms"]["100yr"], F["high_or_severe"]["100yr"]
    p = s["by_place"]
    small, large, lake = p["streams draining under 1 sq mi"], p["streams draining 1 sq mi or more"], p["main lake"]
    total, out = sum(risk.values()), risk["outside both zones"]
    fema = lambda c: c["both"] + c["fema_only"]
    model = lambda c: c["both"] + c["model_only"]
    unmapped = F["buildings"] - F["mapped"]
    text = head + f"""FEMA's maps are the official answer to "is this building in the 100-year flood zone?", and the ones
that count for insurance and permits. The model does not use them, so they are an independent check.

| Buildings in the 100-year flood | Both agree | Model only | FEMA only |
|---|---|---|---|
""" + "\n".join(f"| {k[0].upper() + k[1:] if k != 'main lake' else MAIN_LAKE} | {n(c['both'])} | {n(c['model_only'])} | {n(c['fema_only'])} |"
                 for k, c in p.items()) + f"""
| **All** | **{n(s['both'])}** | **{n(s['model_only'])}** | **{n(s['fema_only'])}** |

Both leave the other {n(s['neither'])} buildings dry."""
    if unmapped:
        text += f" FEMA has not mapped the ground under {n(unmapped)} building{'s' if unmapped != 1 else ''}."
    text += f"""

![FEMA check]({link(FIGURES / '30_fema_check.png')})

- **{n(out)} of the {n(total)} buildings by streams at High or Severe risk are outside both of FEMA's flood zones** (the
  100- and 500-year). FEMA maps where water goes, not banks that tear out, and leaves out most of the
  smallest streams. FEMA's map would not warn these owners; the model may also be wrong about some.
- **On streams draining a square mile or more, FEMA puts {n(fema(large))} buildings in the 100-year flood and the
  model {n(model(large))}; they agree on {n(large['both'])}.** """
    text += ("The model's flood is narrower than FEMA's here, so do not read a building it leaves dry as safe."
             if model(large) < 0.9 * fema(large) else
             "The model's flood is wider than FEMA's here." if model(large) > 1.1 * fema(large) else
             "The totals are close, but which buildings differ shows how uncertain a flood's edge is.")
    text += f"""
- **On smaller streams the model puts {n(model(small))} buildings in the flood and FEMA {n(fema(small))}.** Neither is well tested there.
"""
    L = F["main_lake_level"]
    if L:
        text += (f"- **{MAIN_LAKE}.** FEMA's 100-year level is {n(L['fema_level_ft_navd88'])} ft above sea level, {ft(L['fema_rise_ft'])} ft above the lake on "
                 f"the terrain map;\n  the model's rise is {ft(LAKE['storms']['100yr']['lake_rise_ft_best'])} ft.")
        shore = L["shore"]
        if shore and shore["standing_above_fema_level"] > 0.5 * shore["buildings_in_1pct_zone"]:
            text += (f" Yet {shore['standing_above_fema_level']} of the {shore['buildings_in_1pct_zone']} lakeside buildings in FEMA's zone stand on "
                     f"ground above that level\n  (typically {shore['median_height_above_it_ft']:.0f} ft above), so there FEMA's drawn edge and the terrain disagree.")
        text += "\n"
    return text + f"\nAny building in a FEMA zone is in it officially, whatever this model says. Building by building: `{rel(DATA)}/fema_check.csv`."


def scenario(key):
    return next(s for s in ENSO["scenarios"] if s["key"] == key)


# ---------------------------------------------------------------- report
def main():
    spof, spof_est = single_points_of_failure()
    spots, n_spots = hot_spots()
    bridges, n_bridges = flagged_bridges()
    both_line = (f"**{n_bridges} bridges are flagged by both:**\n\n{bridges}" if n_bridges else
                 "**No bridge is flagged by both.**")
    lake = {s: LAKE["storms"][f"{s}yr"] for s in ("10", "100", "500")}
    band = EX["buildings_by_main_lake_band"]
    winter = scenario("super_el_nino_winter_wet")["storms"]["10yr"]
    sla = scenario("super_la_nina")
    odds = ENSO["design_storm_odds_by_phase"]["Super La Niña"]["100yr"]
    cul100 = ST["culvert_classes"]["100"]
    over_1ft = {s: ST["culvert_classes"][s]["Water over the road, over 1 ft"] for s in ("10", "100", "500", "100_super_la_nina")}
    snow_months = [m for m, v in TYPES["snow_share_by_month"].items() if v >= 0.35]
    after = CAL["after"]
    mi = lambda s: ER["storms"][f"{s}yr"]["miles_by_class"]
    top_miles = lambda s: mi(s)["Major: road fills at risk"] + mi(s)["Severe: banks very likely torn out"]

    # What differs between the pilot (a state's culvert records) and an area run on national data alone
    if SIZE_ASSUMED:
        estimated_who = "crossings whose pipes had to be assumed"
        firm_who = "(roads that flood)"
        culvert_row = "Culverts (sizes assumed) with over 1 ft of water over the road"
        no_data = ("a stream crossing whose pipe no public dataset describes; the model sized it by the "
                   "rule an engineer would have used to build it")
        settle_where = ("the model assumed the pipe an engineer would size for that road and stream. **A quick look "
                        "at what is actually under these roads would settle them**")
        cheap_step = "find out what is under a few roads"
        unknown_crossings = "**Every culvert size is assumed**: there is no national culvert inventory"
    else:
        estimated_who = "township and\nprivate crossings whose pipes had to be estimated"
        firm_who = "(roads that flood, and state-road pipes of known size)"
        culvert_row = "State-road culverts with over 1 ft of water over the road"
        no_data = "a stream crossing that no\n   public dataset describes; the model had to guess the pipe size"
        settle_where = ("the model gave it the\npipe size typical of state-road pipes draining the same area. **A quick look at what is\n"
                        "actually under these roads would settle them**")
        cheap_step = "find out what is under a few township and private roads"
        unknown_crossings = "**Township and private road crossings are estimated**"
    culverts = (f"""### State-road culverts most overtopped

PennDOT records the size of every pipe under a state road. In a 100-year storm, water over the
road is the normal outcome: only {cul100['Carries the flood']} of {ST['culverts']} state-road pipes carry the
whole flood, and {over_1ft['100']} have more than a foot of water over the road. The 10 deepest, among pipes
the model is confident it matched to the right stream:

{worst_culverts()}""" if not SIZE_ASSUMED else f"""### Culverts most overtopped (sizes assumed)

No national dataset records the pipes under roads. The model put one wherever a road crosses a
stream draining up to about 4 square miles, and sized it the way an engineer would design it for
that road (for a 10- to 100-year flood, depending on the road), so these results show where floods
exceed what roads are usually built for, not what any real pipe does. In a 100-year storm only
{cul100['Carries the flood']} of {ST['culverts']} assumed pipes carry the whole flood, and {over_1ft['100']} have more than a foot of water
over the road. The 10 deepest:

{worst_culverts()}""")
    bands, fit = gauged_bands(DATA)
    fit = [tuple(b) for b in CAL.get("bands_in_fit", [])] or fit
    small, top = fit[0][0], fit[-1][1]
    if CAL.get("poor_fit"):
        flows_checked = f"""- **DO NOT RELY ON THESE RESULTS YET: the model does not match the region's stream gauges.** Even after
  calibration its floods are typically {10 ** CAL["score_after"] ** 0.5:.1f} times too big or too small. The cause has to be found first."""
    else:
        flows_checked = f"""- **The flows are checked against the region's stream gauges.** After calibration the model's
  10- and 100-year floods match the gauges' rain floods to within their own scatter for streams
  draining {small:.{0 if small >= 0.5 else 1}f} to {top:.0f} square miles."""
    settings = DATA / "locale_settings.json"
    on_coast = settings.exists() and json.loads(settings.read_text()).get("sea_share_of_grid", 0) > 0
    coast = ("""- **Flooding from the sea is not modelled:** no tides, storm surge or waves. Buildings and roads by the shore
  can be at far more risk than shown here. FEMA's flood maps cover coastal flooding.
""" if on_coast else "")
    below = [b for b in bands if b[1] <= small]          # (sizes above the fit are ones this area has no streams of)
    if below and not PILOT:
        r100 = sorted({round(after[f"ratio_100yr_{band_label(b)}"], 1) for b in below})
        r500 = sorted({round(after[f"ratio_500yr_{band_label(b)}"], 1) for b in below})
        span = lambda r: f"{r[0]:.1f}" if len(r) == 1 else f"{r[0]:.1f} to {r[-1]:.1f}"
        if r100[0] > 1.15:
            side, read = "still on the high side", 'Read small-stream results as "could be", not "will be".'
        elif r100[-1] < 0.87:
            side, read = "on the low side", "Small streams could flood more than shown."
        else:
            side, read = "close to the gauges' trend, but unchecked", "No gauge confirms them."
        small_streams = f"""- **On small streams the 100- and 500-year floods are {side}.** No gauge here
  drains less than {small:g} square miles, which is where most houses and crossings are. Below {small:g} sq mi
  the model's 100-year flood is about {span(r100)} times the gauges' trend line (extended below the gauges), and the
  500-year flood {span(r500)} times. {read}
"""
    elif below:
        lo, hi = band_label(below[-1]), band_label(below[0])
        small_streams = f"""- **On small streams the 100- and 500-year floods are still on the high side.** No gauge here
  drains less than {small:.1f} square miles, which is where most houses and crossings are. Below {small:.0f} sq mi
  the model's 100-year flood is about {after[f'ratio_100yr_{lo}']:.1f} to {after[f'ratio_100yr_{hi}']:.1f} times the gauges' trend line, and the
  500-year flood {after[f'ratio_500yr_{lo}']:.1f} to {after[f'ratio_500yr_{hi}']:.1f} times. Read small-stream results as "could be", not "will be".
"""
    else:
        small_streams = ""
    on_line = pd.read_csv(DATA / "building_risk.csv", usecols=["washout_class_100", "check_location"])
    on_line = on_line.check_location[on_line.washout_class_100.astype(str).str.startswith(("High", "Severe"))].mean()
    sev = ENSO["share_of_yearly_maxima_jun_nov"]
    winter_super = about(1 - sev["Super El Niño"])
    winter_other = about(1 - sum(v for k, v in sev.items() if k != "Super El Niño") / (len(sev) - 1))
    if PILOT:
        la_nina_flood = ("all of it from June to November,\nwhen tropical remnants arrive: Hurricane Diane (1955), "
                         "the region's worst flood, came in such a\nyear")
    else:
        sv = ENSO["season_storm_vs_yearly_average"]
        summer = sv["Super La Niña"]["jun_nov"]["mean"] / sv["Neutral"]["jun_nov"]["mean"]
        winter_sl = sv["Super La Niña"]["dec_may"]["mean"] / sv["Neutral"]["dec_may"]["mean"]
        la_nina_flood = "mostly from June to November" if summer > winter_sl else "mostly from December to May"
        biggest = (ENSO.get(f"biggest_floods_{ENSO_MAIN_SLUG}") or [{}])[0]
        if biggest.get("phase") == "Super La Niña":
            la_nina_flood += (f": the biggest flood on record on the {ENSO_MAIN_SHORT} ({biggest['date'][:4]}) "
                              "came in such a year")
    lake_communities = ": most are the single entrance to a lake community" if PILOT else ""
    cut_off_who = "some lake communities lose their only road" if PILOT else "some places lose their only road"
    stage_line = ("Stage 9 of the Washout Risk pilot" if PILOT else
                  f"Washout Risk, Stage 10: {PLACE_LONG}, run from national datasets "
                  + ("only" if SIZE_ASSUMED else "plus PennDOT's culvert and bridge records"))
    if MAIN_LAKE_HOLDS:
        lake_point = f"""5. **{MAIN_LAKE} could rise {lake['100']['lake_rise_ft_best']:.1f} ft in a 100-year storm if the dam released nothing.**
   How the lake is run in a storm decides whether lakeside homes flood: releasing about
   {n(lake['100']['release_cfs_to_cap_rise']['2ft'], 0)} cfs would hold the rise to 2 ft."""
        lake_how = "if the dam releases nothing"
        lake_section = f"""If the dam released nothing, a 100-year
storm would raise the lake about **{lake['100']['lake_rise_ft_best']:.1f} ft** ({lake['100']['lake_rise_ft_low']:.1f} to {lake['100']['lake_rise_ft_high']:.1f} ft) and a 500-year storm about
**{lake['500']['lake_rise_ft_best']:.1f} ft**, rising up to {lake['500']['fastest_rise_ft_per_hour']:.1f} ft an hour. To hold the rise in a 100-year storm to:

| Rise | 1 ft | 2 ft | 3 ft | 5 ft |
|---|---|---|---|---|
| Release needed (cfs) | {' | '.join(n(lake['100']['release_cfs_to_cap_rise'][k]) for k in ('1ft', '2ft', '3ft', '5ft'))} |

These are upper bounds that ignore the dam's operating rules, which the model does not know.
**The lake's operator, not the storm, decides whether lakeside buildings flood.** The
operator's storm plan is the thing to ask about."""
        lake_caveat = "**The lake rise is an upper bound** (no release from the dam)."
        lake_step = f"**Talk to {MAIN_LAKE}'s operator** about the lake's storm plan and how releases are decided."
    else:
        lake_point = f"""5. **{MAIN_LAKE} could rise about {lake['100']['lake_rise_ft_best']:.1f} ft in a 100-year storm** as the flood spills over its
   outlet, letting out up to {n(lake['100']['peak_outflow_cfs'])} cfs to the stream below. The shape of the real outlet
   (a dam, a spillway, a culvert) decides how high it goes."""
        lake_how = "(spilling over its outlet)"
        lake_section = f"""Spilling over its outlet,
the lake would rise about **{lake['100']['lake_rise_ft_best']:.1f} ft** in a 100-year storm ({lake['100']['lake_rise_ft_low']:.1f} to {lake['100']['lake_rise_ft_high']:.1f} ft) and
about **{lake['500']['lake_rise_ft_best']:.1f} ft** in a 500-year storm, rising up to {lake['500']['fastest_rise_ft_per_hour']:.1f} ft an hour, and let out up to
{n(lake['100']['peak_outflow_cfs'])} and {n(lake['500']['peak_outflow_cfs'])} cfs to the stream below.

The model has no plans of the outlet. It takes it to be a spillway as wide as the stream below
the lake: a narrower outlet, or one blocked by debris, would raise the lake higher and let the
flood out more slowly. **The outlet's real shape is the thing to find out.**"""
        lake_caveat = "**The lake rise rests on an assumed outlet** (a spillway as wide as the stream below)."
        lake_step = (f"**Find out how {MAIN_LAKE}'s outlet works** (its dam or spillway, who looks after it, and "
                     "how it behaved in past floods).")
    text = f"""# Washout risk around {PLACE}: summary for planners

*{stage_line}. Written for a local planning group. Built by
`scripts/33_planner_report.py` from the model's result files; rerunning the model rewrites it.*

> **Screening tool only.** This report shows *where* flood damage looks most likely and *why*,
> so that a planning group knows where to look first. It is not an engineering study. It must
> not be used on its own for safety, insurance or construction decisions about any one
> property, road or structure.

**The map.** Open [`{rel(MAP_DIR / 'index.html')}`]({link(MAP_DIR / 'index.html')}) in any web browser (download the file
and double-click it; no install needed). It shows every stream, building, road crossing and
bridge in this report. Switch between the 100- and 500-year storm at the top left, and click
anything for its numbers and the reason it is flagged. The "Places to look at first" list zooms
to each hot spot and single point of failure below.

## The short version

1. **A 100-year storm** ({rain('100'):.1f} inches of rain in 24 hours over the whole region) would put water
   around about **{n(reached('100'))} of the {n(EX['buildings'])} buildings** in the study area that stand by streams,
   and **{n(high_severe('100'))}** would be at High or Severe risk of structural damage or undermining. In a
   **500-year storm** ({rain('500'):.1f} inches) those numbers rise to about **{n(reached('500'))}** and **{n(high_severe('500'))}**.
2. **Most of the danger to buildings is undercutting, not deep water.** Fast, steep streams
   tear out their banks, and {n(storm('100')['buildings_at_overpowered_bank'])} buildings stand within 50 ft of a bank the 100-year
   flood overpowers. Very few buildings stand in deep water.
3. **Far more people are cut off than flooded.** In a 100-year storm about {n(crossings_closed('100'))} road crossings would have
   about a foot or more of water over them, and {n(storm('100')['buildings_whose_own_road_closes_firm'])} to {n(storm('100')['buildings_whose_own_road_closes'])} buildings
   would have their own road closed. **{n(storm('100')['stretches_that_alone_cut_off_buildings'])} road stretches would each, on their own,
   leave people with no road out**{lake_communities}.
4. **The cheapest useful step is to {cheap_step}.**
   {spof_est} of the 10 most important single points of failure rest on {no_data}.
{lake_point}
6. **The seasons matter.** Rain storms make the rare, big floods (June to November, often
   tropical remnants). Snowmelt and rain on frozen ground make many of the smaller, frequent
   floods (December to April). This winter is a **super El Niño** winter, which in the past has
   brought bigger winter storms (see "Seasons and the year ahead").

## What a 100-year and a 500-year storm would do

A "100-year storm" has a 1% chance of happening in any given year; over a 30-year mortgage
that is about a 1-in-4 chance. A "500-year storm" has a 0.2% chance in any year.

| | 100-year storm | 500-year storm |
|---|---|---|
| Rain in 24 hours (NOAA Atlas 14) | {rain('100'):.1f} in | {rain('500'):.1f} in |
| Buildings by streams the water reaches | {n(reached('100'))} | {n(reached('500'))} |
| ...in water deep or fast enough to damage the structure (hazard H5 or H6) | {n(storm('100')['buildings_by_hazard_streams'].get('H5 buildings can be damaged', 0) + storm('100')['buildings_by_hazard_streams'].get('H6 any building can fail', 0))} | {n(storm('500')['buildings_by_hazard_streams'].get('H5 buildings can be damaged', 0) + storm('500')['buildings_by_hazard_streams'].get('H6 any building can fail', 0))} |
| Buildings by streams at High or Severe washout risk (deep or fast water, undercut banks, or below a road fill that may give way) | {n(high_severe('100'))} | {n(high_severe('500'))} |
| Buildings within 50 ft of a bank the flood overpowers | {n(storm('100')['buildings_at_overpowered_bank'])} | {n(storm('500')['buildings_at_overpowered_bank'])} |
| Miles of stream that can tear out banks or road fills (Major or Severe) | {top_miles('100'):.0f} of {ER['miles_assessed']:.0f} | {top_miles('500'):.0f} |
| Miles of road under water too deep or fast to drive | {storm('100')['road_miles_hazard_h2_plus']:.1f} | {storm('500')['road_miles_hazard_h2_plus']:.1f} |
| Road crossings closed (about 1 ft or more over the road) | {n(crossings_closed('100'))} | {n(crossings_closed('500'))} |
| {culvert_row} | {over_1ft['100']} of {ST['culverts']} | {over_1ft['500']} |
| Buildings whose own road closes | {n(storm('100')['buildings_whose_own_road_closes_firm'])} to {n(storm('100')['buildings_whose_own_road_closes'])} | {n(storm('500')['buildings_whose_own_road_closes_firm'])} to {n(storm('500')['buildings_whose_own_road_closes'])} |
| Buildings with no open road out of the study area | {n(storm('100')['buildings_cut_off_firm_closures_only'])} to {n(storm('100')['buildings_cut_off'])} | {n(storm('500')['buildings_cut_off_firm_closures_only'])} to {n(storm('500')['buildings_cut_off'])} |
| {MAIN_LAKE} rise {lake_how} | {lake['100']['lake_rise_ft_best']:.1f} ft | {lake['500']['lake_rise_ft_best']:.1f} ft |

Where two numbers are given, the lower one counts only closures the model is fairly sure of
{firm_who}; the higher one adds {estimated_who}.

**What the risk classes mean.** *Flooded*: water reaches the building. *High*: water deep or
fast enough to damage the structure, or a bank the flood is tearing out within 50 ft, or a road
fill just upstream that may give way. *Severe*: the building could be destroyed or undermined.
The depth and speed limits come from the Australian Institute for Disaster Resilience's flood
hazard curves (2017), which are based on laboratory tests of people, cars and buildings in
moving water; the bank limits come from what the 2013 Colorado floods did.

## Where to look first

### Roads that are the only way out

These road stretches would, on their own, leave people with no road out of the area. They are
the most useful result for emergency planning.

{spof}

{spof_est} of these 10 close because of a stream crossing with no public data: {settle_where}: a pipe much larger than typical clears the
concern; a small pipe or a ford makes it real. This is the cheapest way to firm up the road results.

### Hot spots: groups of buildings at risk

Groups of 3 or more buildings at High or Severe risk within 1,000 ft of each other, in a 100-year
storm ({n_spots} in all; the top 10 here, all in `{rel(DATA)}/hot_spots.csv`):

{spots}

About {round(10 * on_line)} in 10 buildings at High or Severe risk stand within 16 ft of the stream line the model
traced from the terrain. They may stand over a piped stream, or the terrain may have put the
stream in the wrong place. The map marks these; check them on the ground first.

{culverts}

### Bridges that warrant a closer look

The model cannot see bridge decks in the terrain, so it does not say whether a bridge floods.
It asks how much wider the flood is than the bridge, and how much power the water carries
there. {INSPECTORS[0].upper() + INSPECTORS[1:]} own inspections are an independent check. {both_line}

All {n(ST['bridges_over_water'])} bridges over water, with {INSPECTORS} ratings decoded, are on the map and in
`{rel(DATA)}/bridge_check.csv`.

### Streams with the most power to do damage

Named streams with the most miles that can tear out banks or road fills in a 100-year storm.
Steepness, more than size, sets the power: short steep tributaries do the most damage per mile.

{streams_most_at_risk()}

### {MAIN_LAKE}

{n(sum(band.values()))} buildings stand within 15 ft of the lake's normal surface: {band['under 2 ft']} within 2 ft,
{band['2 to 5 ft']} more within 5 ft and {band['5 to 10 ft']} more within 10 ft. {lake_section}

## Seasons and the year ahead

**Rain floods and snowmelt floods.** At the {GAUGES} stream gauges in and around the area,
{pct(TYPES['snow_floods'] / TYPES['yearly_floods'])} of the biggest floods each year came with snow on the ground
{snow_flood_months()}

- **For the rare floods (100- and 500-year), rain is what matters.** Rain floods alone make
  {pct(TYPES['median_rain_share_of_100yr_chance'])} of the 100-year flood's chance at the typical gauge, and the biggest flood on
  record at {TYPES['largest_flood_by_type']['rain']} of {TYPES['largest_flood_by_type']['rain'] + TYPES['largest_flood_by_type']['snow']} gauges was a rain flood. The maps in this report are rain-flood maps,
  and for these storm sizes they are also the answer for all causes.
- **For the frequent floods (2- to 10-year), snowmelt adds real risk from December to April.**
  The model does not make snowmelt floods, so it understates these: rain floods make only about
  {pct(TYPES['median_rain_q2_over_all_q2'])} of the 2-year flood at the typical gauge. Winter floods come on frozen or soaked
  ground, so even modest rain runs off fast. Culverts, road shoulders and ditches that the map
  shows overtopped in a 10-year storm are the ones to watch in a wet winter or a quick thaw.
  Ice jams are not modelled at all.

**This winter (December 2026 to May 2027): a super El Niño.** NOAA's El Niño index stood at
**+{ENSO['now']['oni_c']:.2f} °C** for {ENSO['now']['season'].replace('SON', 'September to November')}, the highest in NOAA's records since 1950. In past super El Niño
years the biggest storm of the year came in winter or spring {winter_super} the time (in other
years {winter_other}), and winter-spring storms were larger than usual. Falling on wet or
frozen ground, a winter storm of that kind would give **10-year flood peaks about
{winter['median_peak_change_pct']:.0f}% above the usual 10-year flood**. This rests on only three past super El Niños, so
treat it as a pattern to watch, not a forecast. It points at the small, frequent floods that wash
out culverts and road shoulders.

**Next summer and autumn: watch for La Niña.** Of the 5 super El Niños since 1870, 3 were
followed by a La Niña, 2 of them strong ("super") ones. In strong La Niña years the worst storm
of the year here has been about {(sla['rain_multiplier'] - 1) * 100:.0f}% heavier, {la_nina_flood}. In those years today's 100-year storm has come round about **once every {odds['best']} years**
(range {odds['range'][0]} to {odds['range'][1]}), and {'culverts' if SIZE_ASSUMED else 'state-road culverts'} with over a foot of water over the road would go
from {over_1ft['100']} to {over_1ft['100_super_la_nina']} in a 100-year storm. NOAA's Climate Prediction Center publishes a monthly
El Niño / La Niña outlook; if it calls for a strong La Niña by summer 2027, that hurricane season
deserves extra preparation.

## How far to trust these numbers

{flows_checked}
{small_streams}{coast}- **The ground model is a 10 m (33 ft) grid**, accurate to a foot or two at best. The edge of a
  flood can be tens of feet off on gentle ground, and any one building can be wrong either way.
- {unknown_crossings}, as described above.
- {lake_caveat}
- **What is not modelled:** snowmelt and ice jams, debris blocking culverts and bridges, dam
  failures, a warming climate (NOAA's storm statistics assume the past climate holds), and how
  long water stays over a road (the model gives the depth at the peak only).

{fema_section()}

## Suggested next steps for a planning group

1. **Check what is under the roads in the single-points-of-failure table.** A site visit and a
   tape measure settle most of them.
2. **Walk the hot spots,** starting with buildings the map marks as close to the traced stream
   line, to see whether the stream is really where the model puts it.
3. {lake_step}
4. **Plan for being cut off.** In a 100-year storm, {cut_off_who}
   for some hours. Where they are, and who lives there, can go into emergency plans.
5. **Use the seasons.** Watch culverts and road shoulders in wet winters and thaws, and watch
   NOAA's La Niña outlook ahead of the 2027 hurricane season.
6. **Bring in an engineer** for any structure or property where the map's result would drive
   a decision.

## Where this comes from

The method, every step and every caveat are in the project [README]({link(ROOT / 'README.md')}): Stages 1 to 8
and the calibration. Result files are in `{rel(DATA)}/`; the map is built by
`scripts/32_planner_map.py` and this report by `scripts/33_planner_report.py`.

**Data credits.** {' '.join(SOURCES[k] for k in ('3dep', 'nhd', 'atlas14', 'ghcn', 'ssurgo', 'esa', 'nwis', 'oni', 'hadisst', STRUCTURES, 'overture', 'fema'))}
Flood hazard curves: Australian Institute for Disaster Resilience (2017), Guideline 7-3.
Full terms in [DATA_SOURCES.md]({link(ROOT / 'docs' / 'DATA_SOURCES.md')}).

This report and the map: CC BY-NC 4.0; the building and road results are under the ODbL.
"""
    OUT.write_text(text)
    print(f"wrote {OUT} ({len(text.split()):,} words)")


if __name__ == "__main__":
    main()
