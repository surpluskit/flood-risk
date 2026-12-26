# Washout risk around Ludlow, Vermont: summary for planners

*Washout Risk, Stage 10: Ludlow, Vermont (upper Black River, Windsor County), run from national datasets only. Written for a local planning group. Built by
`scripts/33_planner_report.py` from the model's result files; rerunning the model rewrites it.*

> **Screening tool only.** This report shows *where* flood damage looks most likely and *why*,
> so that a planning group knows where to look first. It is not an engineering study. It must
> not be used on its own for safety, insurance or construction decisions about any one
> property, road or structure.

**The map.** Open [`docs/locales/ludlow/map/index.html`](map/index.html) in any web browser (download the file
and double-click it; no install needed). It shows every stream, building, road crossing and
bridge in this report. Switch between the 100- and 500-year storm at the top left, and click
anything for its numbers and the reason it is flagged. The "Places to look at first" list zooms
to each hot spot and single point of failure below.

## The short version

1. **A 100-year storm** (6.5 inches of rain in 24 hours over the whole region) would put water
   around about **252 of the 6,348 buildings** in the study area that stand by streams,
   and **112** would be at High or Severe risk of structural damage or undermining. In a
   **500-year storm** (8.3 inches) those numbers rise to about **354** and **216**.
2. **Most of the danger to buildings is undercutting, not deep water.** Fast, steep streams
   tear out their banks, and 364 buildings stand within 50 ft of a bank the 100-year
   flood overpowers. Very few buildings stand in deep water.
3. **Far more people are cut off than flooded.** In a 100-year storm about 24 road crossings would have
   about a foot or more of water over them, and 313 to 379 buildings
   would have their own road closed. **110 road stretches would each, on their own,
   leave people with no road out**.
4. **The cheapest useful step is to find out what is under a few roads.**
   4 of the 10 most important single points of failure rest on a stream crossing whose pipe no public dataset describes; the model sized it by the rule an engineer would have used to build it.
5. **Lake Rescue could rise about 8.7 ft in a 100-year storm** as the flood spills over its
   outlet, letting out up to 3,440 cfs to the stream below. The shape of the real outlet
   (a dam, a spillway, a culvert) decides how high it goes.
6. **The seasons matter.** Rain storms make the rare, big floods (June to November, often
   tropical remnants). Snowmelt and rain on frozen ground make many of the smaller, frequent
   floods (December to April). This winter is a **super El Niño** winter, which in the past has
   brought bigger winter storms (see "Seasons and the year ahead").

## What a 100-year and a 500-year storm would do

A "100-year storm" has a 1% chance of happening in any given year; over a 30-year mortgage
that is about a 1-in-4 chance. A "500-year storm" has a 0.2% chance in any year.

| | 100-year storm | 500-year storm |
|---|---|---|
| Rain in 24 hours (NOAA Atlas 14) | 6.5 in | 8.3 in |
| Buildings by streams the water reaches | 252 | 354 |
| ...in water deep or fast enough to damage the structure (hazard H5 or H6) | 15 | 68 |
| Buildings by streams at High or Severe washout risk (deep or fast water, undercut banks, or below a road fill that may give way) | 112 | 216 |
| Buildings within 50 ft of a bank the flood overpowers | 364 | 387 |
| Miles of stream that can tear out banks or road fills (Major or Severe) | 169 of 493 | 238 |
| Miles of road under water too deep or fast to drive | 4.2 | 8.8 |
| Road crossings closed (about 1 ft or more over the road) | 24 | 100 |
| Culverts (sizes assumed) with over 1 ft of water over the road | 26 of 673 | 94 |
| Buildings whose own road closes | 313 to 379 | 600 to 828 |
| Buildings with no open road out of the study area | 380 to 459 | 951 to 1,535 |
| Lake Rescue rise (spilling over its outlet) | 8.7 ft | 12.3 ft |

Where two numbers are given, the lower one counts only closures the model is fairly sure of
(roads that flood); the higher one adds crossings whose pipes had to be assumed.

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

| # | Road | Buildings left with no road out | Closes in | What closes it | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | Branch Brook Road | 38 | 500-year only | stream crossing with no pipe data: estimated 1.4 ft over the road | 43.4276, -72.7720 |
| 2 | Squirrel Hill Extended | 31 | 500-year only | stream crossing with no pipe data: estimated 1.3 ft over the road | 43.3918, -72.6710 |
| 3 | Pollard Road | 27 | 500-year only | stream crossing with no pipe data: estimated 1.3 ft over the road | 43.4713, -72.6834 |
| 4 | Pleasant Street | 27 | 500-year only | the road itself floods: 3.3 ft of water over 325 ft of road | 43.3944, -72.6922 |
| 5 | Greven Road | 23 | 500-year only | the road itself floods: 1.1 ft of water over 162 ft of road | 43.3785, -72.6400 |
| 6 | Scott Terrace | 21 | 500-year only | the road itself floods: 4.3 ft of water over 221 ft of road | 43.4693, -72.6994 |
| 7 | Weaver Hill Road | 21 | 500-year only | stream crossing with no pipe data: estimated 1.2 ft over the road | 43.4716, -72.6838 |
| 8 | Mountain Road | 20 | 500-year only | the road itself floods: 1.2 ft of water over 32 ft of road | 43.4029, -72.7190 |
| 9 | Meadow Street | 19 | 500-year only | the road itself floods: 1.8 ft of water over 390 ft of road | 43.3959, -72.6920 |
| 10 | Fishing Access Road | 19 | 100-year and up | the road itself floods: 3.3 ft of water over 65 ft of road | 43.4554, -72.7018 |

4 of these 10 close because of a stream crossing with no public data: the model assumed the pipe an engineer would size for that road and stream. **A quick look at what is actually under these roads would settle them**: a pipe much larger than typical clears the
concern; a small pipe or a ford makes it real. This is the cheapest way to firm up the road results.

### Hot spots: groups of buildings at risk

Groups of 3 or more buildings at High or Severe risk within 1,000 ft of each other, in a 100-year
storm (13 in all; the top 10 here, all in `data/locales/ludlow/processed/hot_spots.csv`):

| # | Buildings at High or Severe risk | Stream | Typical water depth at them (ft) | Why | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | 26 | Black River, Jewell Brook | 0.3 | deep or fast water, overpowered banks | 43.3913, -72.7051 |
| 2 | 7 | Jewell Brook | 0.0 | overpowered banks | 43.3761, -72.7177 |
| 3 | 4 | Grant Brook, Jewell Brook | 0.1 | overpowered banks, below a road crossing | 43.3706, -72.7201 |
| 4 | 4 | (unnamed) | 0.1 | overpowered banks | 43.3404, -72.6800 |
| 5 | 4 | Patch Brook | 0.8 | overpowered banks | 43.4642, -72.7061 |
| 6 | 4 | (unnamed) | 0.1 | overpowered banks | 43.3999, -72.7316 |
| 7 | 3 | (unnamed) | 8.0 | deep or fast water | 43.4302, -72.7005 |
| 8 | 3 | (unnamed) | 1.2 | overpowered banks | 43.4020, -72.7073 |
| 9 | 3 | Alder Meadow Brook, Darby Brook | 0.0 | deep or fast water, overpowered banks, below a road crossing | 43.4755, -72.5915 |
| 10 | 3 | Elm Brook | 0.0 | overpowered banks, below a road crossing | 43.4080, -72.5949 |

About 4 in 10 buildings at High or Severe risk stand within 16 ft of the stream line the model
traced from the terrain. They may stand over a piped stream, or the terrain may have put the
stream in the wrong place. The map marks these; check them on the ground first.

### Culverts most overtopped (sizes assumed)

No national dataset records the pipes under roads. The model put one wherever a road crosses a
stream draining up to about 4 square miles, and sized it the way an engineer would design it for
that road (for a 10- to 100-year flood, depending on the road), so these results show where floods
exceed what roads are usually built for, not what any real pipe does. In a 100-year storm only
9 of 673 assumed pipes carry the whole flood, and 26 have more than a foot of water
over the road. The 10 deepest:

| # | Road | Pipe | Drains (acres) | Water over the road, 10-year (ft) | 100-year | 500-year | Location (lat, lon) |
|---|---|---|---|---|---|---|---|
| 1 | (unnamed road) | 84 in | 1,979 | 0.0 | 1.7 | 2.6 | 43.4749, -72.5909 |
| 2 | (unnamed road) | 72 in | 1,477 | 0.0 | 1.7 | 2.9 | 43.4550, -72.6505 |
| 3 | (unnamed road) | 84 in | 1,670 | 0.0 | 1.5 | 2.1 | 43.4912, -72.8387 |
| 4 | (unnamed road) | 84 in | 2,050 | 0.0 | 1.5 | 2.6 | 43.4121, -72.6030 |
| 5 | (unnamed road) | 72 in | 1,613 | 0.0 | 1.5 | 2.1 | 43.4698, -72.8034 |
| 6 | (unnamed road) | 84 in | 1,766 | 0.0 | 1.5 | 2.0 | 43.4710, -72.6056 |
| 7 | (unnamed road) | 66 in | 1,297 | 0.0 | 1.4 | 2.3 | 43.3697, -72.7217 |
| 8 | (unnamed road) | 66 in | 889 | 0.0 | 1.4 | 2.4 | 43.4139, -72.8296 |
| 9 | (unnamed road) | 66 in | 863 | 0.0 | 1.3 | 2.0 | 43.3717, -72.6919 |
| 10 | (unnamed road) | 66 in | 1,079 | 0.0 | 1.3 | 2.2 | 43.4110, -72.5982 |

### Bridges that warrant a closer look

The model cannot see bridge decks in the terrain, so it does not say whether a bridge floods.
It asks how much wider the flood is than the bridge, and how much power the water carries
there. The NBI's own inspections are an independent check. **No bridge is flagged by both.**

All 53 bridges over water, with the NBI's ratings decoded, are on the map and in
`data/locales/ludlow/processed/bridge_check.csv`.

### Streams with the most power to do damage

Named streams with the most miles that can tear out banks or road fills in a 100-year storm.
Steepness, more than size, sets the power: short steep tributaries do the most damage per mile.

| Stream | Miles in the Major or Severe classes, 100-year | Highest stream power (W/m²) |
|---|---|---|
| Branch Brook | 4.6 | 1,959 |
| Twentymile Stream | 3.7 | 1,458 |
| Williams River | 3.6 | 1,067 |
| Patch Brook | 3.4 | 1,682 |
| Tracer Brook | 3.3 | 1,215 |
| Jewell Brook | 3.2 | 2,505 |
| Sanders Brook | 2.4 | 2,775 |
| Elm Brook | 2.4 | 1,276 |

### Lake Rescue

132 buildings stand within 15 ft of the lake's normal surface: 25 within 2 ft,
31 more within 5 ft and 40 more within 10 ft. Spilling over its outlet,
the lake would rise about **8.7 ft** in a 100-year storm (5.5 to 13.1 ft) and
about **12.3 ft** in a 500-year storm, rising up to 1.9 ft an hour, and let out up to
3,440 and 5,790 cfs to the stream below.

The model has no plans of the outlet. It takes it to be a spillway as wide as the stream below
the lake: a narrower outlet, or one blocked by debris, would raise the lake higher and let the
flood out more slowly. **The outlet's real shape is the thing to find out.**

## Seasons and the year ahead

**Rain floods and snowmelt floods.** At the 32 stream gauges in and around the area,
35% of the biggest floods each year came with snow on the ground
(snowmelt, or rain on snow or frozen ground): most in December, January, February and March,
about a third in April, and a few in November and May. From June to October they are all rain
floods.

- **For the rare floods (100- and 500-year), rain is what matters.** Rain floods alone make
  97% of the 100-year flood's chance at the typical gauge, and the biggest flood on
  record at 25 of 32 gauges was a rain flood. The maps in this report are rain-flood maps,
  and for these storm sizes they are also the answer for all causes.
- **For the frequent floods (2- to 10-year), snowmelt adds real risk from December to April.**
  The model does not make snowmelt floods, so it understates these: rain floods make only about
  77% of the 2-year flood at the typical gauge. Winter floods come on frozen or soaked
  ground, so even modest rain runs off fast. Culverts, road shoulders and ditches that the map
  shows overtopped in a 10-year storm are the ones to watch in a wet winter or a quick thaw.
  Ice jams are not modelled at all.

**This winter (December 2026 to May 2027): a super El Niño.** NOAA's El Niño index stood at
**+2.73 °C** for September to November 2026, the highest in NOAA's records since 1950. In past super El Niño
years the biggest storm of the year came in winter or spring about half the time (in other
years about a quarter), and winter-spring storms were larger than usual. Falling on wet or
frozen ground, a winter storm of that kind would give **10-year flood peaks about
6% above the usual 10-year flood**. This rests on only three past super El Niños, so
treat it as a pattern to watch, not a forecast. It points at the small, frequent floods that wash
out culverts and road shoulders.

**Next summer and autumn: watch for La Niña.** Of the 5 super El Niños since 1870, 3 were
followed by a La Niña, 2 of them strong ("super") ones. In strong La Niña years the worst storm
of the year here has been about 21% heavier, mostly from June to November. In those years today's 100-year storm has come round about **once every 30 years**
(range 16 to 61), and culverts with over a foot of water over the road would go
from 26 to 72 in a 100-year storm. NOAA's Climate Prediction Center publishes a monthly
El Niño / La Niña outlook; if it calls for a strong La Niña by summer 2027, that hurricane season
deserves extra preparation.

## How far to trust these numbers

- **The flows are checked against the region's stream gauges.** After calibration the model's
  10- and 100-year floods match the gauges' rain floods to within their own scatter for streams
  draining 1 to 700 square miles.
- **On small streams the 100- and 500-year floods are on the low side.** No gauge here
  drains less than 0.82 square miles, which is where most houses and crossings are. Below 0.82 sq mi
  the model's 100-year flood is about 0.8 times the gauges' trend line (extended below the gauges), and the
  500-year flood 0.7 times. Small streams could flood more than shown.
- **The ground model is a 10 m (33 ft) grid**, accurate to a foot or two at best. The edge of a
  flood can be tens of feet off on gentle ground, and any one building can be wrong either way.
- **Every culvert size is assumed**: there is no national culvert inventory, as described above.
- **The lake rise rests on an assumed outlet** (a spillway as wide as the stream below).
- **What is not modelled:** snowmelt and ice jams, debris blocking culverts and bridges, dam
  failures, a warming climate (NOAA's storm statistics assume the past climate holds), and how
  long water stays over a road (the model gives the depth at the peak only).

### Check against FEMA's flood maps

FEMA's maps are the official answer to "is this building in the 100-year flood zone?", and the ones
that count for insurance and permits. The model does not use them, so they are an independent check.

| Buildings in the 100-year flood | Both agree | Model only | FEMA only |
|---|---|---|---|
| Streams draining under 1 sq mi | 13 | 103 | 131 |
| Streams draining 1 sq mi or more | 82 | 37 | 102 |
| Other lakes | 17 | 5 | 4 |
| Lake Rescue | 61 | 23 | 38 |
| **All** | **173** | **168** | **275** |

Both leave the other 5,514 buildings dry.

![FEMA check](figures/30_fema_check.png)

- **66 of the 112 buildings by streams at High or Severe risk are outside both of FEMA's flood zones** (the
  100- and 500-year). FEMA maps where water goes, not banks that tear out, and leaves out most of the
  smallest streams. FEMA's map would not warn these owners; the model may also be wrong about some.
- **On streams draining a square mile or more, FEMA puts 184 buildings in the 100-year flood and the
  model 119; they agree on 82.** The model's flood is narrower than FEMA's here, so do not read a building it leaves dry as safe.
- **On smaller streams the model puts 116 buildings in the flood and FEMA 144.** Neither is well tested there.

Any building in a FEMA zone is in it officially, whatever this model says. Building by building: `data/locales/ludlow/processed/fema_check.csv`.

## Suggested next steps for a planning group

1. **Check what is under the roads in the single-points-of-failure table.** A site visit and a
   tape measure settle most of them.
2. **Walk the hot spots,** starting with buildings the map marks as close to the traced stream
   line, to see whether the stream is really where the model puts it.
3. **Find out how Lake Rescue's outlet works** (its dam or spillway, who looks after it, and how it behaved in past floods).
4. **Plan for being cut off.** In a 100-year storm, some places lose their only road
   for some hours. Where they are, and who lives there, can go into emergency plans.
5. **Use the seasons.** Watch culverts and road shoulders in wet winters and thaws, and watch
   NOAA's La Niña outlook ahead of the 2027 hurricane season.
6. **Bring in an engineer** for any structure or property where the map's result would drive
   a decision.

## Where this comes from

The method, every step and every caveat are in the project [README](../../../README.md): Stages 1 to 8
and the calibration. Result files are in `data/locales/ludlow/processed/`; the map is built by
`scripts/32_planner_map.py` and this report by `scripts/33_planner_report.py`.

**Data credits.** Elevation: USGS 3DEP. Streams and lakes: USGS National Hydrography Dataset. Design storms: NOAA Atlas 14. Rain gauges: NOAA NCEI GHCN-Daily. Soils: USDA NRCS SSURGO. Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. CC BY 4.0; reclassified for this project. Stream gauges and flows: USGS NWIS (recent values may be provisional). El Niño index 1950 onward: NOAA CPC Oceanic Niño Index. Niño 3.4 before 1950: HadISST1 © British Crown Copyright, Met Office, Non-Commercial Government Licence (metoffice.gov.uk/hadobs); index computed by NOAA PSL. Non-commercial use only. Bridges: FHWA National Bridge Inventory. Culverts: placed where roads cross streams, sizes assumed from a design rule (no national culvert records). Buildings and roads: © OpenStreetMap contributors (ODbL), Overture Maps Foundation; some building outlines from Microsoft and Google. Flood zones: FEMA National Flood Hazard Layer.
Flood hazard curves: Australian Institute for Disaster Resilience (2017), Guideline 7-3.
Full terms in [DATA_SOURCES.md](../../DATA_SOURCES.md).

This report and the map: CC BY-NC 4.0; the building and road results are under the ODbL.
