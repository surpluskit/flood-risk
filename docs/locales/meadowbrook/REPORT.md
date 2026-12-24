# Washout risk around Meadowbrook Road, Tafton: summary for planners

*Washout Risk, Stage 10: Meadowbrook Road, Tafton, PA 18464 (Pike County, by Lake Wallenpaupack), run from national datasets plus PennDOT's culvert and bridge records. Written for a local planning group. Built by
`scripts/33_planner_report.py` from the model's result files; rerunning the model rewrites it.*

> **Screening tool only.** This report shows *where* flood damage looks most likely and *why*,
> so that a planning group knows where to look first. It is not an engineering study. It must
> not be used on its own for safety, insurance or construction decisions about any one
> property, road or structure.

**The map.** Open [`docs/locales/meadowbrook/map/index.html`](map/index.html) in any web browser (download the file
and double-click it; no install needed). It shows every stream, building, road crossing and
bridge in this report. Switch between the 100- and 500-year storm at the top left, and click
anything for its numbers and the reason it is flagged. The "Places to look at first" list zooms
to each hot spot and single point of failure below.

## The short version

1. **A 100-year storm** (6.8 inches of rain in 24 hours over the whole region) would put water
   around about **401 of the 22,512 buildings** in the study area that stand by streams,
   and **91** would be at High or Severe risk of structural damage or undermining. In a
   **500-year storm** (9.9 inches) those numbers rise to about **565** and **184**.
2. **Most of the danger to buildings is undercutting, not deep water.** Fast, steep streams
   tear out their banks, and 375 buildings stand within 50 ft of a bank the 100-year
   flood overpowers. Very few buildings stand in deep water.
3. **Far more people are cut off than flooded.** In a 100-year storm about 52 road crossings would have
   about a foot or more of water over them, and 400 to 429 buildings
   would have their own road closed. **130 road stretches would each, on their own,
   leave people with no road out**.
4. **The cheapest useful step is to find out what is under a few township and private roads.**
   3 of the 10 most important single points of failure rest on a stream crossing that no
   public dataset describes; the model had to guess the pipe size.
5. **Lake Wallenpaupack could rise 8.5 ft in a 100-year storm if the dam released nothing.**
   How the lake is run in a storm decides whether lakeside homes flood: releasing about
   11,590 cfs would hold the rise to 2 ft.
6. **The seasons matter.** Rain storms make the rare, big floods (June to November, often
   tropical remnants). Snowmelt and rain on frozen ground make many of the smaller, frequent
   floods (December to April). This winter is a **super El Niño** winter, which in the past has
   brought bigger winter storms (see "Seasons and the year ahead").

## What a 100-year and a 500-year storm would do

A "100-year storm" has a 1% chance of happening in any given year; over a 30-year mortgage
that is about a 1-in-4 chance. A "500-year storm" has a 0.2% chance in any year.

| | 100-year storm | 500-year storm |
|---|---|---|
| Rain in 24 hours (NOAA Atlas 14) | 6.8 in | 9.9 in |
| Buildings by streams the water reaches | 401 | 565 |
| ...in water deep or fast enough to damage the structure (hazard H5 or H6) | 25 | 65 |
| Buildings by streams at High or Severe washout risk (deep or fast water, undercut banks, or below a road fill that may give way) | 91 | 184 |
| Buildings within 50 ft of a bank the flood overpowers | 375 | 405 |
| Miles of stream that can tear out banks or road fills (Major or Severe) | 111 of 669 | 144 |
| Miles of road under water too deep or fast to drive | 6.0 | 12.5 |
| Road crossings closed (about 1 ft or more over the road) | 52 | 61 |
| State-road culverts with over 1 ft of water over the road | 22 of 318 | 40 |
| Buildings whose own road closes | 400 to 429 | 900 to 927 |
| Buildings with no open road out of the study area | 478 to 673 | 1,130 to 1,320 |
| Lake Wallenpaupack rise if the dam releases nothing | 8.5 ft | 14.3 ft |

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

| # | Road | Buildings left with no road out | Closes in | What closes it | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | (service road, unnamed) | 75 | 100-year and up | stream crossing with no pipe data: estimated 1.6 ft over the road | 41.4273, -75.2601 |
| 2 | (residential road, unnamed) | 58 | 100-year and up | stream crossing with no pipe data: estimated 1.6 ft over the road | 41.4430, -75.3024 |
| 3 | Comanche Circle | 47 | 500-year only | the road itself floods: 0.9 ft of water over 33 ft of road | 41.3929, -75.2884 |
| 4 | Lakeland Colony North Road | 31 | 100-year and up | stream crossing with no pipe data: estimated 1.6 ft over the road | 41.3863, -75.2759 |
| 5 | Covered Bridge Road | 30 | 500-year only | the road itself floods: 2.7 ft of water over 360 ft of road | 41.4923, -75.1570 |
| 6 | Pebble Rock Road | 27 | 500-year only | the road itself floods: 1.1 ft of water over 32 ft of road | 41.5003, -75.0216 |
| 7 | Columbus Avenue | 23 | 100-year and up | the road itself floods: 2.5 ft of water over 196 ft of road | 41.4804, -75.2018 |
| 8 | Greeley Lake Road | 23 | 500-year only | the road itself floods: 3.3 ft of water over 818 ft of road | 41.4059, -75.0313 |
| 9 | Beaverdam Road | 22 | 100-year and up | the road itself floods: 1.8 ft of water over 64 ft of road | 41.4214, -75.1789 |
| 10 | Springbrook Lane | 16 | 500-year only | the road itself floods: 1.3 ft of water over 64 ft of road | 41.3105, -75.2141 |

3 of these 10 close because of a stream crossing with no public data: the model gave it the
pipe size typical of state-road pipes draining the same area. **A quick look at what is
actually under these roads would settle them**: a pipe much larger than typical clears the
concern; a small pipe or a ford makes it real. This is the cheapest way to firm up the road results.

### Hot spots: groups of buildings at risk

Groups of 3 or more buildings at High or Severe risk within 1,000 ft of each other, in a 100-year
storm (12 in all; the top 10 here, all in `data/locales/meadowbrook/processed/hot_spots.csv`):

| # | Buildings at High or Severe risk | Stream | Typical water depth at them (ft) | Why | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | 8 | Purdy Creek | 2.8 | deep or fast water, below a road crossing | 41.4380, -75.2781 |
| 2 | 7 | (unnamed) | 0.4 | overpowered banks | 41.4828, -75.1809 |
| 3 | 5 | (unnamed) | 0.4 | overpowered banks | 41.3608, -75.2695 |
| 4 | 5 | (unnamed) | 0.4 | overpowered banks | 41.3927, -75.2876 |
| 5 | 5 | Middle Creek | 6.8 | deep or fast water | 41.4908, -75.2411 |
| 6 | 4 | (unnamed) | 0.8 | overpowered banks | 41.3796, -75.2428 |
| 7 | 4 | (unnamed) | 0.0 | overpowered banks | 41.4878, -75.1871 |
| 8 | 4 | (unnamed) | 0.7 | overpowered banks | 41.3611, -75.3075 |
| 9 | 3 | Middle Creek | 5.3 | deep or fast water, overpowered banks | 41.4771, -75.1848 |
| 10 | 3 | Swan Creek | 0.0 | overpowered banks | 41.4278, -75.2392 |

About 5 in 10 buildings at High or Severe risk stand within 16 ft of the stream line the model
traced from the terrain. They may stand over a piped stream, or the terrain may have put the
stream in the wrong place. The map marks these; check them on the ground first.

### State-road culverts most overtopped

PennDOT records the size of every pipe under a state road. In a 100-year storm, water over the
road is the normal outcome: only 21 of 318 state-road pipes carry the
whole flood, and 22 have more than a foot of water over the road. The 10 deepest, among pipes
the model is confident it matched to the right stream:

| # | Road | Pipe | Drains (acres) | Water over the road, 10-year (ft) | 100-year | 500-year | Location (lat, lon) |
|---|---|---|---|---|---|---|---|
| 1 | SR 3040 | 40 in | 2,139 | 1.6 | 2.7 | 3.4 | 41.4377, -75.2809 |
| 2 | SR 590 | 36 in | 2,011 | 1.5 | 2.4 | 3.1 | 41.4889, -75.0605 |
| 3 | SR 2002 | 60 in | 939 | 0.9 | 1.9 | 2.6 | 41.4335, -75.2651 |
| 4 | SR 4006 | 48 in | 2,044 | 0.6 | 1.2 | 1.6 | 41.4807, -75.0931 |
| 5 | SR 3015 | 36 in | 516 | 0.7 | 1.2 | 1.6 | 41.4095, -75.2860 |
| 6 | SR 590 | 48 in | 475 | 0.0 | 1.1 | 1.6 | 41.4866, -75.0270 |
| 7 | SR 2006 | 60 x 48 in | 901 | 0.0 | 1.1 | 1.7 | 41.5199, -75.2334 |
| 8 | SR 590 | 48 in | 710 | 0.2 | 1.0 | 1.3 | 41.4120, -75.3252 |
| 9 | SR 739 | 36 in | 320 | 0.5 | 0.9 | 1.2 | 41.4071, -75.0680 |
| 10 | SR 191 | 48 x 60 in | 1,280 | 0.5 | 0.9 | 1.2 | 41.3108, -75.3192 |

### Bridges that warrant a closer look

The model cannot see bridge decks in the terrain, so it does not say whether a bridge floods.
It asks how much wider the flood is than the bridge, and how much power the water carries
there. PennDOT's own inspections are an independent check. **1 bridges are flagged by both:**

| Road | Crosses | Built | Length (ft) | 100-year flood width ÷ length | Stream power (W/m²) | PennDOT's inspection | Location (lat, lon) |
|---|---|---|---|---|---|---|---|
| SR 3006 LEDGDLE RD | Br Wallenpaupack Creek | 1950 | 20 | 3.2 | 1,047 | Stable: scour above the footing; Bank and fill protection severely undermined | 41.3791, -75.3459 |

All 131 bridges over water, with PennDOT's ratings decoded, are on the map and in
`data/locales/meadowbrook/processed/bridge_check.csv`.

### Streams with the most power to do damage

Named streams with the most miles that can tear out banks or road fills in a 100-year storm.
Steepness, more than size, sets the power: short steep tributaries do the most damage per mile.

| Stream | Miles in the Major or Severe classes, 100-year | Highest stream power (W/m²) |
|---|---|---|
| Blooming Grove Creek | 3.6 | 2,455 |
| Middle Creek | 2.5 | 2,614 |
| West Falls Creek | 1.5 | 1,777 |
| Tinkwig Creek | 1.3 | 1,233 |
| Steam Mill Run | 1.2 | 3,383 |
| Kirkham Creek | 1.1 | 3,220 |
| Little Blooming Grove Creek | 1.1 | 2,009 |
| Mill Creek | 1.1 | 1,549 |

### Lake Wallenpaupack

110 buildings stand within 15 ft of the lake's normal surface: 2 within 2 ft,
2 more within 5 ft and 30 more within 10 ft. If the dam released nothing, a 100-year
storm would raise the lake about **8.5 ft** (6.9 to 10.0 ft) and a 500-year storm about
**14.3 ft**, rising up to 1.1 ft an hour. To hold the rise in a 100-year storm to:

| Rise | 1 ft | 2 ft | 3 ft | 5 ft |
|---|---|---|---|---|
| Release needed (cfs) | 13,890 | 11,590 | 9,390 | 5,250 |

These are upper bounds that ignore the dam's operating rules, which the model does not know.
**The lake's operator, not the storm, decides whether lakeside buildings flood.** The
operator's storm plan is the thing to ask about.

## Seasons and the year ahead

**Rain floods and snowmelt floods.** At the 15 stream gauges in and around the area,
37% of the biggest floods each year came with snow on the ground
(snowmelt, or rain on snow or frozen ground): every January flood, most in February and March,
and about a third in December and April. From May to November they are all rain floods.

- **For the rare floods (100- and 500-year), rain is what matters.** Rain floods alone make
  99% of the 100-year flood's chance at the typical gauge, and the biggest flood on
  record at 13 of 15 gauges was a rain flood. The maps in this report are rain-flood maps,
  and for these storm sizes they are also the answer for all causes.
- **For the frequent floods (2- to 10-year), snowmelt adds real risk from December to April.**
  The model does not make snowmelt floods, so it understates these: rain floods make only about
  71% of the 2-year flood at the typical gauge. Winter floods come on frozen or soaked
  ground, so even modest rain runs off fast. Culverts, road shoulders and ditches that the map
  shows overtopped in a 10-year storm are the ones to watch in a wet winter or a quick thaw.
  Ice jams are not modelled at all.

**This winter (December 2026 to May 2027): a super El Niño.** NOAA's El Niño index stood at
**+2.73 °C** for September to November 2026, the highest in NOAA's records since 1950. In past super El Niño
years the biggest storm of the year came in winter or spring about half the time (in other
years about a quarter), and winter-spring storms were larger than usual. Falling on wet or
frozen ground, a winter storm of that kind would give **10-year flood peaks about
26% above the usual 10-year flood**. This rests on only three past super El Niños, so
treat it as a pattern to watch, not a forecast. It points at the small, frequent floods that wash
out culverts and road shoulders.

**Next summer and autumn: watch for La Niña.** Of the 5 super El Niños since 1870, 3 were
followed by a La Niña, 2 of them strong ("super") ones. In strong La Niña years the worst storm
of the year here has been about 31% heavier, mostly from June to November: the biggest flood on record on the Lackawaxen River at Hawley (1955) came in such a year. In those years today's 100-year storm has come round about **once every 30 years**
(range 15 to 64), and state-road culverts with over a foot of water over the road would go
from 22 to 37 in a 100-year storm. NOAA's Climate Prediction Center publishes a monthly
El Niño / La Niña outlook; if it calls for a strong La Niña by summer 2027, that hurricane season
deserves extra preparation.

## How far to trust these numbers

- **The flows are checked against the region's stream gauges.** After calibration the model's
  10- and 100-year floods match the gauges' rain floods to within their own scatter for streams
  draining 5 to 300 square miles.
- **On small streams the 100- and 500-year floods are still on the high side.** No gauge here
  drains less than 4.84 square miles, which is where most houses and crossings are. Below 4.84 sq mi
  the model's 100-year flood is about 1.4 to 1.6 times the gauges' trend line (extended below the gauges), and the
  500-year flood 1.7 to 2.2 times. Read small-stream results as "could be", not "will be".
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
3. **Talk to Lake Wallenpaupack's operator** about the lake's storm plan and how releases are decided.
4. **Plan for being cut off.** In a 100-year storm, some places lose their only road
   for some hours. Where they are, and who lives there, can go into emergency plans.
5. **Use the seasons.** Watch culverts and road shoulders in wet winters and thaws, and watch
   NOAA's La Niña outlook ahead of the 2027 hurricane season.
6. **Bring in an engineer** for any structure or property where the map's result would drive
   a decision.

## Where this comes from

The method, every step and every caveat are in the project [README](../../../README.md): Stages 1 to 8
and the calibration. Result files are in `data/locales/meadowbrook/processed/`; the map is built by
`scripts/32_planner_map.py` and this report by `scripts/33_planner_report.py`.

**Data credits.** Elevation: USGS 3DEP. Streams and lakes: USGS National Hydrography Dataset. Design storms: NOAA Atlas 14. Rain gauges: NOAA NCEI GHCN-Daily. Soils: USDA NRCS SSURGO. Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. CC BY 4.0; reclassified for this project. Stream gauges and flows: USGS NWIS (recent values may be provisional). El Niño index 1950 onward: NOAA CPC Oceanic Niño Index. Niño 3.4 before 1950: HadISST1 © British Crown Copyright, Met Office, Non-Commercial Government Licence (metoffice.gov.uk/hadobs); index computed by NOAA PSL. Non-commercial use only. Culverts and bridges: PennDOT open data. Buildings and roads: © OpenStreetMap contributors (ODbL), Overture Maps Foundation; some building outlines from Microsoft and Google.
Flood hazard curves: Australian Institute for Disaster Resilience (2017), Guideline 7-3.
Full terms in [DATA_SOURCES.md](../../DATA_SOURCES.md).

This report and the map: CC BY-NC 4.0; the building and road results are under the ODbL.
