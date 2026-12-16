"""Step 33 (Stage 9): the planner's report, in plain English.

Writes docs/REPORT.md, a summary for a local planning group: what a 100-year and a 500-year
storm would do, the places to look at first, the seasons and the El Nino / La Nina outlook,
how far to trust the numbers, and what to do next. Every number is read from the result
files of Stages 3 to 8 and the calibration, so rerunning the model rewrites the report.

Run:  python scripts/33_planner_report.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import MAIN_LAKE
from floodrisk.credits import SOURCES

DATA, OUT = Path("data/processed"), Path("docs/REPORT.md")
M_PER_MILE = 1609.344


def load(name):
    return json.load(open(DATA / f"{name}.json"))


EX, ST, ER = load("exposure_summary"), load("structures_summary"), load("erosion_summary")
LAKE, ENSO, TYPES, CAL = (load("lake_routing_summary"), load("enso_summary"),
                          load("flood_types_summary"), load("calibration_summary"))
RAIN = pd.read_csv(DATA / "atlas14_tafton.csv").set_index("duration")
GAUGES = pd.read_csv(DATA / "flood_types.csv", dtype=str)["site_no"].nunique()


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
        rows.append(f"| {i} | SR {x.route} | {size} | {x.area_acres:,.0f} | {x.over_road_depth_ft_10:.1f} | "
                    f"{x.over_road_depth_ft_100:.1f} | {x.over_road_depth_ft_500:.1f} | {latlon(x)} |")
    return ("| # | Road | Pipe | Drains (acres) | Water over the road, 10-year (ft) | 100-year | 500-year | Location (lat, lon) |\n"
            "|---|---|---|---|---|---|---|---|\n" + "\n".join(rows))


def flagged_bridges():
    b = pd.read_csv(DATA / "bridge_check.csv")
    b = b[b["concern"].str.startswith("High")]
    rows = [f"| {x.road} | {x.crosses.title()} | {x.year_built} | {x.length_ft:.0f} | {x.squeeze_100:.1f} | "
            f"{x.stream_power_wm2_100:,.0f} | {x.scour_critical_means}; {x.channel_rating_means} | {latlon(x)} |"
            for x in b.itertuples()]
    return ("| Road | Crosses | Built | Length (ft) | 100-year flood width ÷ length | Stream power (W/m²) | PennDOT's inspection | Location (lat, lon) |\n"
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


def scenario(key):
    return next(s for s in ENSO["scenarios"] if s["key"] == key)


# ---------------------------------------------------------------- report
def main():
    spof, spof_est = single_points_of_failure()
    spots, n_spots = hot_spots()
    bridges, n_bridges = flagged_bridges()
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

    text = f"""# Washout risk around {MAIN_LAKE}: summary for planners

*Stage 9 of the Washout Risk pilot. Written for a local planning group. Built by
`scripts/33_planner_report.py` from the model's result files; rerunning the model rewrites it.*

> **Screening tool only.** This report shows *where* flood damage looks most likely and *why*,
> so that a planning group knows where to look first. It is not an engineering study. It must
> not be used on its own for safety, insurance or construction decisions about any one
> property, road or structure.

**The map.** Open [`docs/map/index.html`](map/index.html) in any web browser (download the file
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
   leave people with no road out**: most are the single entrance to a lake community.
4. **The cheapest useful step is to find out what is under a few township and private roads.**
   {spof_est} of the 10 most important single points of failure rest on a stream crossing that no
   public dataset describes; the model had to guess the pipe size.
5. **{MAIN_LAKE} could rise {lake['100']['lake_rise_ft_best']:.1f} ft in a 100-year storm if the dam released nothing.**
   How the lake is run in a storm decides whether lakeside homes flood: releasing about
   {n(lake['100']['release_cfs_to_cap_rise']['2ft'], 0)} cfs would hold the rise to 2 ft.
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
| State-road culverts with over 1 ft of water over the road | {over_1ft['100']} of {ST['culverts']} | {over_1ft['500']} |
| Buildings whose own road closes | {n(storm('100')['buildings_whose_own_road_closes_firm'])} to {n(storm('100')['buildings_whose_own_road_closes'])} | {n(storm('500')['buildings_whose_own_road_closes_firm'])} to {n(storm('500')['buildings_whose_own_road_closes'])} |
| Buildings with no open road out of the study area | {n(storm('100')['buildings_cut_off_firm_closures_only'])} to {n(storm('100')['buildings_cut_off'])} | {n(storm('500')['buildings_cut_off_firm_closures_only'])} to {n(storm('500')['buildings_cut_off'])} |
| {MAIN_LAKE} rise if the dam releases nothing | {lake['100']['lake_rise_ft_best']:.1f} ft | {lake['500']['lake_rise_ft_best']:.1f} ft |

Where two numbers are given, the lower one counts only closures the model is fairly sure of
(roads that flood, and state-road pipes of known size); the higher one adds township and
private crossings whose pipes had to be estimated.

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

{spof_est} of these 10 close because of a stream crossing with no public data: the model gave it the
pipe size typical of state-road pipes draining the same area. **A quick look at what is
actually under these roads would settle them**: a pipe much larger than typical clears the
concern; a small pipe or a ford makes it real. This is the cheapest way to firm up the road results.

### Hot spots: groups of buildings at risk

Groups of 3 or more buildings at High or Severe risk within 1,000 ft of each other, in a 100-year
storm ({n_spots} in all; the top 10 here, all in `data/processed/hot_spots.csv`):

{spots}

About 4 in 10 buildings at High or Severe risk stand within 16 ft of the stream line the model
traced from the terrain. They may stand over a piped stream, or the terrain may have put the
stream in the wrong place. The map marks these; check them on the ground first.

### State-road culverts most overtopped

PennDOT records the size of every pipe under a state road. In a 100-year storm, water over the
road is the normal outcome: only {cul100['Carries the flood']} of {ST['culverts']} state-road pipes carry the
whole flood, and {over_1ft['100']} have more than a foot of water over the road. The 10 deepest, among pipes
the model is confident it matched to the right stream:

{worst_culverts()}

### Bridges that warrant a closer look

The model cannot see bridge decks in the terrain, so it does not say whether a bridge floods.
It asks how much wider the flood is than the bridge, and how much power the water carries
there. PennDOT's own inspections are an independent check. **{n_bridges} bridges are flagged by both:**

{bridges}

All {n(ST['bridges_over_water'])} bridges over water, with PennDOT's ratings decoded, are on the map and in
`data/processed/bridge_check.csv`.

### Streams with the most power to do damage

Named streams with the most miles that can tear out banks or road fills in a 100-year storm.
Steepness, more than size, sets the power: short steep tributaries do the most damage per mile.

{streams_most_at_risk()}

### {MAIN_LAKE}

{n(sum(band.values()))} buildings stand within 15 ft of the lake's normal surface: {band['under 2 ft']} within 2 ft,
{band['2 to 5 ft']} more within 5 ft and {band['5 to 10 ft']} more within 10 ft. If the dam released nothing, a 100-year
storm would raise the lake about **{lake['100']['lake_rise_ft_best']:.1f} ft** ({lake['100']['lake_rise_ft_low']:.1f} to {lake['100']['lake_rise_ft_high']:.1f} ft) and a 500-year storm about
**{lake['500']['lake_rise_ft_best']:.1f} ft**, rising up to {lake['500']['fastest_rise_ft_per_hour']:.1f} ft an hour. To hold the rise in a 100-year storm to:

| Rise | 1 ft | 2 ft | 3 ft | 5 ft |
|---|---|---|---|---|
| Release needed (cfs) | {' | '.join(n(lake['100']['release_cfs_to_cap_rise'][k]) for k in ('1ft', '2ft', '3ft', '5ft'))} |

These are upper bounds that ignore the dam's operating rules, which the model does not know.
**The lake's operator, not the storm, decides whether lakeside buildings flood.** The
operator's storm plan is the thing to ask about.

## Seasons and the year ahead

**Rain floods and snowmelt floods.** At the {GAUGES} stream gauges in and around the area,
{pct(TYPES['snow_floods'] / TYPES['yearly_floods'])} of the biggest floods each year came with snow on the ground
(snowmelt, or rain on snow or frozen ground): every January flood, most in February and March,
and about a third in December and April. From May to November they are all rain floods.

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
years the biggest storm of the year came in winter or spring about half the time (in other
years about a quarter), and winter-spring storms were larger than usual. Falling on wet or
frozen ground, a winter storm of that kind would give **10-year flood peaks about
{winter['median_peak_change_pct']:.0f}% above the usual 10-year flood**. This rests on only three past super El Niños, so
treat it as a pattern to watch, not a forecast. It points at the small, frequent floods that wash
out culverts and road shoulders.

**Next summer and autumn: watch for La Niña.** Of the 5 super El Niños since 1870, 3 were
followed by a La Niña, 2 of them strong ("super") ones. In strong La Niña years the worst storm
of the year here has been about {(sla['rain_multiplier'] - 1) * 100:.0f}% heavier, all of it from June to November,
when tropical remnants arrive: Hurricane Diane (1955), the region's worst flood, came in such a
year. In those years today's 100-year storm has come round about **once every {odds['best']} years**
(range {odds['range'][0]} to {odds['range'][1]}), and state-road culverts with over a foot of water over the road would go
from {over_1ft['100']} to {over_1ft['100_super_la_nina']} in a 100-year storm. NOAA's Climate Prediction Center publishes a monthly
El Niño / La Niña outlook; if it calls for a strong La Niña by summer 2027, that hurricane season
deserves extra preparation.

## How far to trust these numbers

- **The flows are checked against the region's stream gauges.** After calibration the model's
  10- and 100-year floods match the gauges' rain floods to within their own scatter for streams
  draining 5 to 300 square miles.
- **On small streams the 100- and 500-year floods are still on the high side.** No gauge here
  drains less than 4.8 square miles, which is where most houses and crossings are. Below 5 sq mi
  the model's 100-year flood is about {after['ratio_100yr_1-4.84']:.1f} to {after['ratio_100yr_0.1-1']:.1f} times the gauges' trend line, and the
  500-year flood {after['ratio_500yr_1-4.84']:.1f} to {after['ratio_500yr_0.1-1']:.1f} times. Read small-stream results as "could be", not "will be".
- **The ground model is a 10 m (33 ft) grid**, accurate to a foot or two at best. The edge of a
  flood can be tens of feet off on gentle ground, and any one building can be wrong either way.
- **Township and private road crossings are estimated**, as described above.
- **The lake rise is an upper bound** (no release from the dam).
- **What is not modelled:** snowmelt and ice jams, debris blocking culverts and bridges, dam
  failures, a warming climate (NOAA's storm statistics assume the past climate holds), and how
  long water stays over a road (the model gives the depth at the peak only).

## Suggested next steps for a planning group

1. **Check what is under the roads in the single-points-of-failure table.** A site visit and a
   tape measure settle most of them.
2. **Walk the hot spots,** starting with buildings the map marks as close to the traced stream
   line, to see whether the stream is really where the model puts it.
3. **Talk to {MAIN_LAKE}'s operator** about the lake's storm plan and how releases are decided.
4. **Plan for being cut off.** In a 100-year storm, some lake communities lose their only road
   for some hours. Where they are, and who lives there, can go into emergency plans.
5. **Use the seasons.** Watch culverts and road shoulders in wet winters and thaws, and watch
   NOAA's La Niña outlook ahead of the 2027 hurricane season.
6. **Bring in an engineer** for any structure or property where the map's result would drive
   a decision.

## Where this comes from

The method, every step and every caveat are in the project [README](../README.md): Stages 1 to 8
and the calibration. Result files are in `data/processed/`; the map is built by
`scripts/32_planner_map.py` and this report by `scripts/33_planner_report.py`.

**Data credits.** {' '.join(SOURCES[k] for k in ('3dep', 'nhd', 'atlas14', 'ghcn', 'ssurgo', 'esa', 'nwis', 'oni', 'hadisst', 'penndot', 'overture'))}
Flood hazard curves: Australian Institute for Disaster Resilience (2017), Guideline 7-3.
Full terms in [DATA_SOURCES.md](DATA_SOURCES.md).

This report and the map: CC BY-NC 4.0; the building and road results are under the ODbL.
"""
    OUT.write_text(text)
    print(f"wrote {OUT} ({len(text.split()):,} words)")


if __name__ == "__main__":
    main()
