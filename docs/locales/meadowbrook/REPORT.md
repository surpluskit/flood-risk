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
   around about **412 of the 22,512 buildings** in the study area that stand by streams,
   and **110** would be at High or Severe risk of structural damage or undermining. In a
   **500-year storm** (9.9 inches) those numbers rise to about **580** and **201**.
2. **Most of the danger to buildings is undercutting, not deep water.** Fast, steep streams
   tear out their banks, and 383 buildings stand within 50 ft of a bank the 100-year
   flood overpowers. Very few buildings stand in deep water.
3. **Far more people are cut off than flooded.** In a 100-year storm about 55 road crossings would have
   about a foot or more of water over them, and 456 to 485 buildings
   would have their own road closed. **137 road stretches would each, on their own,
   leave people with no road out**.
4. **The cheapest useful step is to find out what is under a few township and private roads.**
   6 of the 10 most important single points of failure rest on a stream crossing that no
   public dataset describes; the model had to guess the pipe size.
5. **Lake Wallenpaupack could rise 7.9 ft in a 100-year storm if the dam released nothing.**
   How the lake is run in a storm decides whether lakeside homes flood: releasing about
   10,670 cfs would hold the rise to 2 ft.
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
| Buildings by streams the water reaches | 412 | 580 |
| ...in water deep or fast enough to damage the structure (hazard H5 or H6) | 23 | 83 |
| Buildings by streams at High or Severe washout risk (deep or fast water, undercut banks, or below a road fill that may give way) | 110 | 201 |
| Buildings within 50 ft of a bank the flood overpowers | 383 | 406 |
| Miles of stream that can tear out banks or road fills (Major or Severe) | 124 of 669 | 149 |
| Miles of road under water too deep or fast to drive | 6.0 | 12.9 |
| Road crossings closed (about 1 ft or more over the road) | 55 | 182 |
| State-road culverts with over 1 ft of water over the road | 27 of 318 | 54 |
| Buildings whose own road closes | 456 to 485 | 971 to 1,282 |
| Buildings with no open road out of the study area | 540 to 735 | 2,221 to 4,197 |
| Lake Wallenpaupack rise if the dam releases nothing | 7.9 ft | 13.4 ft |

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
| 1 | (service road, unnamed) | 75 | 100-year and up | stream crossing with no pipe data: estimated 1.7 ft over the road | 41.4273, -75.2601 |
| 2 | (residential road, unnamed) | 58 | 100-year and up | stream crossing with no pipe data: estimated 1.7 ft over the road | 41.4430, -75.3024 |
| 3 | Salem Park Lane | 51 | 500-year only | stream crossing with no pipe data: estimated 1.0 ft over the road | 41.3796, -75.3062 |
| 4 | Comanche Circle | 47 | 500-year only | the road itself floods: 1.1 ft of water over 33 ft of road | 41.3929, -75.2884 |
| 5 | Tinkwig Drive | 33 | 500-year only | stream crossing with no pipe data: estimated 1.0 ft over the road | 41.5113, -75.1301 |
| 6 | Lakeland Colony North Road | 31 | 100-year and up | stream crossing with no pipe data: estimated 1.7 ft over the road | 41.3863, -75.2759 |
| 7 | Covered Bridge Road | 30 | 500-year only | the road itself floods: 2.8 ft of water over 392 ft of road | 41.4923, -75.1570 |
| 8 | Air Park Road | 27 | 500-year only | stream crossing with no pipe data: estimated 1.0 ft over the road | 41.5139, -75.2489 |
| 9 | Perry Road | 27 | 500-year only | the road itself floods: 1.0 ft of water over 326 ft of road | 41.3293, -75.2003 |
| 10 | Pebble Rock Road | 27 | 500-year only | the road itself floods: 1.4 ft of water over 32 ft of road | 41.5003, -75.0216 |

6 of these 10 close because of a stream crossing with no public data: the model gave it the
pipe size typical of state-road pipes draining the same area. **A quick look at what is
actually under these roads would settle them**: a pipe much larger than typical clears the
concern; a small pipe or a ford makes it real. This is the cheapest way to firm up the road results.

### Hot spots: groups of buildings at risk

Groups of 3 or more buildings at High or Severe risk within 1,000 ft of each other, in a 100-year
storm (15 in all; the top 10 here, all in `data/locales/meadowbrook/processed/hot_spots.csv`):

| # | Buildings at High or Severe risk | Stream | Typical water depth at them (ft) | Why | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | 8 | Purdy Creek | 2.8 | deep or fast water, below a road crossing | 41.4380, -75.2781 |
| 2 | 7 | (unnamed) | 0.5 | overpowered banks | 41.4828, -75.1809 |
| 3 | 6 | (unnamed) | 0.3 | overpowered banks | 41.3931, -75.2877 |
| 4 | 5 | (unnamed) | 0.6 | overpowered banks | 41.3608, -75.2695 |
| 5 | 4 | (unnamed) | 1.1 | overpowered banks | 41.3796, -75.2428 |
| 6 | 4 | (unnamed) | 0.3 | overpowered banks | 41.3149, -75.3033 |
| 7 | 4 | (unnamed) | 0.9 | overpowered banks | 41.3611, -75.3075 |
| 8 | 4 | (unnamed) | 0.0 | overpowered banks | 41.4878, -75.1871 |
| 9 | 4 | Middle Creek | 6.9 | deep or fast water | 41.4908, -75.2415 |
| 10 | 3 | Middle Creek | 5.0 | deep or fast water, overpowered banks | 41.4771, -75.1848 |

About 5 in 10 buildings at High or Severe risk stand within 16 ft of the stream line the model
traced from the terrain. They may stand over a piped stream, or the terrain may have put the
stream in the wrong place. The map marks these; check them on the ground first.

### State-road culverts most overtopped

PennDOT records the size of every pipe under a state road. In a 100-year storm, water over the
road is the normal outcome: only 17 of 318 state-road pipes carry the
whole flood, and 27 have more than a foot of water over the road. The 10 deepest, among pipes
the model is confident it matched to the right stream:

| # | Road | Pipe | Drains (acres) | Water over the road, 10-year (ft) | 100-year | 500-year | Location (lat, lon) |
|---|---|---|---|---|---|---|---|
| 1 | SR 3040 | 40 in | 2,139 | 1.5 | 2.7 | 3.6 | 41.4377, -75.2809 |
| 2 | SR 590 | 36 in | 2,011 | 1.6 | 2.6 | 3.4 | 41.4889, -75.0605 |
| 3 | SR 2002 | 60 in | 939 | 1.0 | 2.1 | 2.9 | 41.4335, -75.2651 |
| 4 | SR 3015 | 36 in | 516 | 0.8 | 1.3 | 1.8 | 41.4095, -75.2860 |
| 5 | SR 590 | 48 in | 475 | 0.0 | 1.3 | 1.7 | 41.4866, -75.0270 |
| 6 | SR 2006 | 60 x 48 in | 901 | 0.0 | 1.2 | 1.9 | 41.5199, -75.2334 |
| 7 | SR 4006 | 48 in | 2,044 | 0.5 | 1.2 | 1.7 | 41.4807, -75.0931 |
| 8 | SR 2006 | 72 in | 735 | 0.0 | 1.1 | 1.8 | 41.5123, -75.2479 |
| 9 | SR 590 | 48 in | 710 | 0.3 | 1.1 | 1.5 | 41.4120, -75.3252 |
| 10 | SR 739 | 36 in | 320 | 0.6 | 1.0 | 1.3 | 41.4071, -75.0680 |

### Bridges that warrant a closer look

The model cannot see bridge decks in the terrain, so it does not say whether a bridge floods.
It asks how much wider the flood is than the bridge, and how much power the water carries
there. PennDOT's own inspections are an independent check. **1 bridges are flagged by both:**

| Road | Crosses | Built | Length (ft) | 100-year flood width ÷ length | Stream power (W/m²) | PennDOT's inspection | Location (lat, lon) |
|---|---|---|---|---|---|---|---|
| SR 3006 LEDGDLE RD | Br Wallenpaupack Creek | 1950 | 20 | 3.3 | 1,115 | Stable: scour above the footing; Bank and fill protection severely undermined | 41.3791, -75.3459 |

All 131 bridges over water, with PennDOT's ratings decoded, are on the map and in
`data/locales/meadowbrook/processed/bridge_check.csv`.

### Streams with the most power to do damage

Named streams with the most miles that can tear out banks or road fills in a 100-year storm.
Steepness, more than size, sets the power: short steep tributaries do the most damage per mile.

| Stream | Miles in the Major or Severe classes, 100-year | Highest stream power (W/m²) |
|---|---|---|
| Blooming Grove Creek | 3.3 | 2,427 |
| Middle Creek | 2.5 | 2,505 |
| Tinkwig Creek | 1.3 | 1,265 |
| West Falls Creek | 1.3 | 1,898 |
| Kirkham Creek | 1.2 | 3,433 |
| Steam Mill Run | 1.2 | 3,768 |
| Little Blooming Grove Creek | 1.1 | 2,417 |
| Mill Creek | 1.1 | 1,776 |

### Lake Wallenpaupack

110 buildings stand within 15 ft of the lake's normal surface: 2 within 2 ft,
2 more within 5 ft and 31 more within 10 ft. If the dam released nothing, a 100-year
storm would raise the lake about **7.9 ft** (6.3 to 9.3 ft) and a 500-year storm about
**13.4 ft**, rising up to 1.1 ft an hour. To hold the rise in a 100-year storm to:

| Rise | 1 ft | 2 ft | 3 ft | 5 ft |
|---|---|---|---|---|
| Release needed (cfs) | 13,050 | 10,670 | 8,390 | 4,170 |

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
34% above the usual 10-year flood**. This rests on only three past super El Niños, so
treat it as a pattern to watch, not a forecast. It points at the small, frequent floods that wash
out culverts and road shoulders.

**Next summer and autumn: watch for La Niña.** Of the 5 super El Niños since 1870, 3 were
followed by a La Niña, 2 of them strong ("super") ones. In strong La Niña years the worst storm
of the year here has been about 31% heavier, mostly from June to November: the biggest flood on record on the Lackawaxen River at Hawley (1955) came in such a year. In those years today's 100-year storm has come round about **once every 30 years**
(range 15 to 64), and state-road culverts with over a foot of water over the road would go
from 27 to 46 in a 100-year storm. NOAA's Climate Prediction Center publishes a monthly
El Niño / La Niña outlook; if it calls for a strong La Niña by summer 2027, that hurricane season
deserves extra preparation.

## How far to trust these numbers

- **The flows are checked against the region's stream gauges.** After calibration the model's
  10- and 100-year floods match the gauges' rain floods to within their own scatter for streams
  draining 5 to 300 square miles.
- **On small streams the 100- and 500-year floods are still on the high side.** No gauge here
  drains less than 4.84 square miles, which is where most houses and crossings are. Below 4.84 sq mi
  the model's 100-year flood is about 1.5 to 1.9 times the gauges' trend line (extended below the gauges), and the
  500-year flood 2.0 to 2.7 times. Read small-stream results as "could be", not "will be".
- **The ground model is a 10 m (33 ft) grid**, accurate to a foot or two at best. The edge of a
  flood can be tens of feet off on gentle ground, and any one building can be wrong either way.
- **Township and private road crossings are estimated**, as described above.
- **The lake rise is an upper bound** (no release from the dam).
- **What is not modelled:** snowmelt and ice jams, debris blocking culverts and bridges, dam
  failures, a warming climate (NOAA's storm statistics assume the past climate holds), and how
  long water stays over a road (the model gives the depth at the peak only).

### Check against FEMA's flood maps

FEMA's maps are the official answer to "is this building in the 100-year flood zone?", and the ones
that count for insurance and permits. The model does not use them, so they are an independent check.

| Buildings in the 100-year flood | Both agree | Model only | FEMA only |
|---|---|---|---|
| Streams draining under 1 sq mi | 7 | 247 | 58 |
| Streams draining 1 sq mi or more | 64 | 52 | 79 |
| Other lakes | 4 | 45 | 7 |
| Lake Wallenpaupack | 4 | 10 | 112 |
| **All** | **79** | **354** | **256** |

Both leave the other 20,061 buildings dry. FEMA has not mapped the ground under 3 buildings.

![FEMA check](figures/30_fema_check.png)

- **89 of the 110 buildings by streams at High or Severe risk are outside both of FEMA's flood zones** (the
  100- and 500-year). FEMA maps where water goes, not banks that tear out, and leaves out most of the
  smallest streams. FEMA's map would not warn these owners; the model may also be wrong about some.
- **On streams draining a square mile or more, FEMA puts 143 buildings in the 100-year flood and the
  model 116; they agree on 64.** The model's flood is narrower than FEMA's here, so do not read a building it leaves dry as safe.
- **On smaller streams the model puts 254 buildings in the flood and FEMA 65.** Neither is well tested there.
- **Lake Wallenpaupack.** FEMA's 100-year level is 1,191 ft above sea level, 6.9 ft above the lake on the terrain map;
  the model's rise is 7.9 ft. Yet 113 of the 116 lakeside buildings in FEMA's zone stand on ground above that level
  (typically 16 ft above), so there FEMA's drawn edge and the terrain disagree.

Any building in a FEMA zone is in it officially, whatever this model says. Building by building: `data/locales/meadowbrook/processed/fema_check.csv`.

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

**Data credits.** Elevation: USGS 3DEP. Streams and lakes: USGS National Hydrography Dataset. Design storms: NOAA Atlas 14. Rain gauges: NOAA NCEI GHCN-Daily. Soils: USDA NRCS SSURGO. Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. CC BY 4.0; reclassified for this project. Stream gauges and flows: USGS NWIS (recent values may be provisional). El Niño index 1950 onward: NOAA CPC Oceanic Niño Index. Niño 3.4 before 1950: HadISST1 © British Crown Copyright, Met Office, Non-Commercial Government Licence (metoffice.gov.uk/hadobs); index computed by NOAA PSL. Non-commercial use only. Culverts and bridges: PennDOT open data. Buildings and roads: © OpenStreetMap contributors (ODbL), Overture Maps Foundation; some building outlines from Microsoft and Google. Flood zones: FEMA National Flood Hazard Layer.
Flood hazard curves: Australian Institute for Disaster Resilience (2017), Guideline 7-3.
Full terms in [DATA_SOURCES.md](../../DATA_SOURCES.md).

This report and the map: CC BY-NC 4.0; the building and road results are under the ODbL.
