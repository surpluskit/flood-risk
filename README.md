# Washout Risk: Lake Wallenpaupack pilot

A model of what **100-year and 500-year storms** would do to a region: where
the water goes, how much of it piles up downstream, and which **roads and
houses are at risk of being washed away**.

This repository is the pilot. It tests the method on the area around Lake
Wallenpaupack (Tafton, PA; Pike and Wayne counties). The end goal is a tool
that a local planning group can run for any populated area in the US.

> **Screening tool only.** It shows *where* risk looks highest and *why*, to
> help planners decide where to look closer. It is not an engineering study
> and must not be used on its own for safety or construction decisions.

## What the finished pilot should tell a planning group

1. **How much water**: the volume a 100-year or 500-year storm delivers to each stream, and the running total as streams join and flow into larger water bodies.
2. **How fast and how forceful**: peak flow, depth, speed, and erosive force in every channel.
3. **What gives way**: culverts that are overwhelmed, roads that may be overtopped, bridges that warrant a closer look, channels likely to scour.
4. **What is in the way**: the roads and buildings that sit where those failures would happen.

## The idea in one picture

```
 RAIN -> TERRAIN -> RUNOFF -> VOLUMES -> EROSIVE -> STRUCTURES -> ROADS AND
 100-yr   where it   how much   adding up   FORCE      culverts      HOUSES
 500-yr   collects   runs off   downstream  vs soil    overwhelmed   at risk
```

## Progress

- [x] **Stage 1: Data.** Rain history, design storms, terrain, streams, culverts, bridges, gauges
- [x] **Stage 2: Catchments.** Which land drains to each stream and culvert; first energy ranking
- [x] **Stage 3: Runoff and peak flow.** How much of a 100/500-year storm runs off (soil and land cover), and the peak flow in every reach
- [x] **Stage 4: Volumes downstream.** The flood followed hour by hour through the stream network and into the lakes; when each stream peaks; rise in lake level; and what changes when a storm sits over one valley instead of the whole region
- [x] **Stage 5: Erosive force.** Water depth, speed, and force on the channel vs. what each soil and material can resist; how El Niño and La Niña years (regular and super) change it
- [x] **Stage 6: Structures.** Flow vs. culvert capacity and where roads are overtopped; bridges ranked for a closer look (flood width and power at the opening, checked against PennDOT ratings). Bridge capacity itself is not computed
- [x] **Stage 7: Roads and houses at risk.** Buildings and road segments in the path of those failures, with a washout-risk score
- [x] **Stage 8: Check against history.** Compare with recorded floods (1955, 2004, 2006) at the USGS gauges. Result: flows too high, 1.5x on large streams, 3-4x on small ones; earlier results are upper-end estimates
- [ ] **Stage 9: Planner's map and report.** An interactive map and a plain-English summary
- [ ] **Stage 10: Any locale.** Run the same steps for another area from a single settings file, using national datasets only

## Stage 1 results

### The study area
![Study area map](docs/figures/01_study_area.png)

### Rain history
![Rain history](docs/figures/02_rain_history.png)

### Design storms
![Design storms](docs/figures/03_design_storms.png)

## Stage 2 results

Stage 2 traces where water flows across the terrain. For every stream reach
and every culvert it works out the **catchment area** (how much land drains
there) and the **channel slope**.

It then gives each 300 m reach a first-pass **energy index**:

```
energy index = channel slope x square root of catchment area
```

Steep channels fed by big catchments score highest. This is a stand-in for
the physics, good for ranking only. Stage 3 replaces it with real flow depths,
speeds, and forces.

### Where the energy is
![Stream energy map](docs/figures/04_stream_energy_map.png)

### Slope against catchment size
![Slope vs catchment](docs/figures/05_slope_vs_catchment.png)

### Top 10 minor streams (catchment under 10 square miles)

| # | Stream | Slope | Catchment | Drop over reach | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | Decker Creek | 8.8% | 1,676 acres | 89 ft in 1010 ft | 41.4363, -75.1518 |
| 2 | Unnamed tributary | 17.2% | 431 acres | 169 ft in 981 ft | 41.3612, -75.2765 |
| 3 | Decker Creek | 4.8% | 4,961 acres | 39 ft in 807 ft | 41.4645, -75.1248 |
| 4 | Unnamed tributary | 9.6% | 1,015 acres | 93 ft in 968 ft | 41.2954, -75.1378 |
| 5 | Unnamed tributary | 9.0% | 1,103 acres | 95 ft in 1056 ft | 41.4879, -75.0922 |
| 6 | Unnamed tributary | 7.9% | 1,133 acres | 92 ft in 1161 ft | 41.3535, -75.2400 |
| 7 | Unnamed tributary | 8.2% | 1,068 acres | 73 ft in 896 ft | 41.3404, -75.3135 |
| 8 | Unnamed tributary | 4.1% | 4,166 acres | 50 ft in 1214 ft | 41.4844, -75.3970 |
| 9 | Unnamed tributary | 7.0% | 1,422 acres | 74 ft in 1053 ft | 41.3524, -75.3881 |
| 10 | Unnamed tributary | 20.2% | 161 acres | 198 ft in 981 ft | 41.4741, -75.1548 |

Full list: `data/processed/reach_ranking.csv` (4,007 reaches).

### Does the model match reality?

USGS publishes the catchment area of each stream gauge. Comparing ours:

| USGS gauge | USGS area (sq mi) | Model area (sq mi) | Difference |
|---|---|---|---|
| Lackawaxen River at West Hawley | 206 | 3.38 | catchment extends beyond our terrain |
| Middle Creek near Hawley | 78.4 | 41.99 | catchment extends beyond our terrain |
| Lackawaxen River at Hawley | 290 | 49.7 | catchment extends beyond our terrain |
| Ariel Creek near Ledgedale | 15.6 | 15.58 | -0.1% |
| Mill Brook near Paupack | 4.84 | 4.84 | +0.0% |
| Unnamed tributary to Purdy Creek near Lakeville | 0.34 | 0.54 | +58.8% |
| Purdy Creek at Lakeville | 8.18 | 8.57 | +4.8% |
| Wallenpaupack Creek at Wilsonville (the dam) | 228 | 226.77 | -0.5% |
| Lackawaxen River near Baoba | 542 | 296.56 | catchment extends beyond our terrain |

### Culverts

Each of the 2,524 PennDOT pipes now has a catchment area and local slope
(`data/processed/culvert_catchments.csv`). 424 of them sit on a real
channel (25+ acres draining to them); the rest are roadside cross-drains.

## Stage 3 results

Stage 3 turns storm rainfall into water in the channels, using the US Soil
Conservation Service methods (explained line by line in `floodrisk/runoff.py`):

1. **Curve Number**: every 10 m cell gets a 0-100 runoff score from its soil
   group and land cover (`floodrisk/curve_numbers.py`).
2. **Runoff depth**: `Q = (P - 0.2S)^2 / (P + 0.8S)`, where `P` is rainfall and
   `S = 1000/CN - 10` is what the ground can soak up.
3. **Time of concentration**: how long water takes to arrive from the far end
   of the catchment (NRCS lag equation).
4. **Peak flow**: TR-55 graphical method, for a 24-hour storm with its most
   intense burst in the middle.

The catchment is 86% forest, but 95% of its soils are slow-draining (groups C
and D), so a large storm runs off far more than the forest cover suggests.

### How much of the rain runs off
![Runoff share map](docs/figures/06_runoff_share_map.png)

### Peak flow of the named streams
![Peak flows](docs/figures/07_peak_flows.png)

### Volume flowing into Lake Wallenpaupack

The lake's catchment is 226.3 square miles; its surface is about 5,457 acres.
Ranges in brackets come from NOAA's 90% confidence range for the rainfall.

| Storm | Rain in 24 hours | Runoff reaching the lake | Volume into the lake (acre-feet) | Lake rise if the dam released nothing |
|---|---|---|---|---|
| 10-year | 4.1 in (3.66-4.62) | 1.76 in | 21,195 (17,517-25,718) | 3.9 ft (3.2-4.7) |
| 100-year | 6.9 in (5.99-7.69) | 3.9 in | 47,043 (38,302-54,808) | 8.6 ft (7.0-10.0) |
| 500-year | 10.0 in (8.48-11.1) | 6.48 in | 78,167 (62,702-89,533) | 14.3 ft (11.5-16.4) |

The last column is a yardstick, not a forecast: the lake is a managed
hydroelectric reservoir and the operator would release water. It also ignores
the hours the flood wave takes to arrive. Stage 4 (below) adds that timing.

### Read these numbers with care

- **They are uncalibrated, and Stage 8 found them high:** about 1.5 times the gauges' 100-year floods on large streams and 3-4 times on small ones. Treat them as upper-end estimates.
- **A 100-year storm is not a 100-year flood.** Flood size also depends on how wet the ground already is.
- **Soil assumption matters.** Many soils here are rated "C/D" (C if drained, D if not). The model takes D, the cautious choice, which raises runoff.
- **Peaks are not given for basins that respond slower than 10 hours** (the main creek below the lake): the method is not valid there. Those need Stage 4's flood routing.
- **Whiskers show rainfall uncertainty only**, not uncertainty in soils, land cover, or the method.

Results: `data/processed/reach_flows.csv` (every reach), `culvert_flows.csv` (every culvert),
`named_stream_peaks.csv`, `lake_inflow_summary.json`.

## Stage 4 results

Stage 3 gave each stream one number. Stage 4 follows the water **through time**:
it cuts the land into 13,241 small units (the ground draining to each ~300 m
of stream), runs the storm over them in 5-minute steps, and passes the water
from unit to unit down the network and through 99 lakes and ponds. The method
is explained step by step in `floodrisk/network.py`:

1. **Rain to runoff**, as the storm goes on (the Stage 3 Curve Number method).
2. **Runoff to the stream**, spread out by each unit's response time (SCS unit hydrograph).
3. **Lakes and ponds** hold water back: they must rise before they spill more.
4. **Down the channel**: the flood wave takes time to travel and flattens as it
   goes. Once water is over the banks it spreads across the valley floor and
   slows sharply. The shape of every valley is measured from the terrain.

The storm's timing follows NOAA's figures for every duration from 5 minutes
to 24 hours, with the heaviest burst in the middle (`floodrisk/storms.py`).

### Lake Wallenpaupack, hour by hour
![Lake inflow and rise](docs/figures/08_lake_inflow_and_rise.png)

Region-wide 24-hour storm. Ranges in brackets come from NOAA's 90% confidence
range for the rainfall. "Rise" assumes the dam releases nothing.

| Storm | Rain over the catchment | Volume into the lake (acre-feet) | Peak flow from streams | Lake rise after four days | Fastest rise in one hour | Half / 90% of the water is in by |
|---|---|---|---|---|---|---|
| 10-year | 3.77 in | 20,663 (17,041-25,124) | 18,330 cfs | 3.9 ft (3.2-4.7) | 0.35 ft | hour 18 / hour 32 |
| 100-year | 6.34 in | 46,235 (37,569-53,943) | 46,890 cfs | 8.7 ft (7.1-10.2) | 0.85 ft | hour 17 / hour 29 |
| 500-year | 9.19 in | 77,156 (61,779-88,467) | 85,120 cfs | 14.6 ft (11.7-16.7) | 1.49 ft | hour 17 / hour 28 |

The volumes match Stage 3 to within 2%, which is a check that the routing
neither loses nor invents water. What is new is the timing: about half the
water is in the lake within five hours of the heaviest rain.

**What the dam would have to release.** The lake is a managed reservoir, so
the real rise is the operator's decision. This table turns the question
around: the steady release, started when the storm starts, that would keep
the rise under a given limit.

| Storm | Rise held to 1 ft | 2 ft | 3 ft | 5 ft |
|---|---|---|---|---|
| 100-year | 16,150 | 13,510 | 10,970 | 6,250 |
| 500-year | 29,710 | 26,920 | 24,250 | 19,050 |

(cubic feet per second. I have not checked these against what the dam and power plant can physically pass.)

### Which streams bring the water (100-year storm)

| Stream entering the lake | Catchment (sq mi) | Volume (acre-feet) | Share | Peak flow (cfs) | Hours from heaviest rain to peak | 500-year volume |
|---|---|---|---|---|---|---|
| Wallenpaupack Creek | 178.4 | 35,657 | 77% | 40,270 | 3.4 | 59,873 |
| Unnamed streams | 11.9 | 2,521 | 6% | - | - | 4,190 |
| Purdy Creek | 8.9 | 1,828 | 4% | 1,980 | 0.4 | 3,056 |
| Mill Brook | 5.0 | 944 | 2% | 4,490 | 0.7 | 1,608 |
| Kleinhans Creek | 4.0 | 794 | 2% | 3,480 | 0.5 | 1,340 |
| Spinner Brook | 2.7 | 562 | 1% | 1,790 | 0.8 | 938 |
| Rain on the lake and its shoreline | 10.8 | 2,998 | 6% | - | - | 4,588 |

Wallenpaupack Creek (its West and East branches join above the lake) brings
about three quarters of the water. Full list: `data/processed/lake_inflow_by_stream.csv`.

### When each stream peaks
![Flood timing map](docs/figures/09_flood_timing_map.png)

Most small streams peak within an hour of the heaviest rain: little warning.
The large creeks peak two to four hours later. Streams below a lake or pond
peak latest and lowest, because the lake holds the water back.

### One valley, several valleys, or the whole region

A real storm has a footprint. A thunderstorm cell can drench one valley and
leave the next one dry; a tropical remnant soaks every valley at once. Rain
can straddle a ridge, but once it lands the runoff stays in its own valley.
The model now has three storm types (settings in `floodrisk/config.py`):

| Storm type | Lasts | Distance at which the rain has halved | Rain at the centre (100-year / 500-year) | Most it can put in the lake, 100-year | 500-year |
|---|---|---|---|---|---|
| One-valley storm | 3 hours | 5 km (3 miles) | 3.44 in / 4.78 in | 2,056 acre-feet, 0.39 ft (4%) | 3,592 acre-feet, 0.68 ft (5%) |
| Several-valley storm | 6 hours | 12 km (7.5 miles) | 4.3 in / 6.01 in | 12,282 acre-feet, 2.32 ft (27%) | 21,667 acre-feet, 4.09 ft (28%) |
| Region-wide storm | 24 hours | everywhere | 6.34 in / 9.19 in | 46,235 acre-feet, 8.7 ft (100%) | 77,156 acre-feet, 14.6 ft (100%) |

For the two local storms, the model tried 289 positions (a storm centre every
2.5 km) and the table shows the position that sends the most water to the lake.

![Three storm types](docs/figures/10_storm_types.png)

**For any stream, the worst place a storm could sit.** For every reach and
culvert the model records which storm position hits it hardest
(`reach_worst_storm.csv`, `culvert_worst_storm.csv`). The table shows that
peak as a share of the same stream's peak in the region-wide storm (typical
value, 100-year storms):

| Stream's catchment | Reaches | One-valley storm, worst position | Several-valley storm, worst position |
|---|---|---|---|
| under 1 sq mi | 3,069 | 66% | 84% |
| 1 to 5 sq mi | 459 | 59% | 80% |
| 5 to 20 sq mi | 211 | 48% | 74% |
| 20 to 100 sq mi | 111 | 25% | 64% |
| over 100 sq mi | 14 | 14% | 44% |

![Worst placement map](docs/figures/11_worst_placement_map.png)

What this says:

- **Small streams do not need a regional disaster.** One well-placed cell delivers about two thirds of a small stream's region-wide peak. Many more cells than regional storms pass over an area, so the roads and culverts on small streams are exposed far more often than "100-year" suggests.
- **The lake needs a big storm.** A single cell can raise it by well under a foot. Lake level and the big creeks are a regional-storm problem.
- **The region-wide storm is still the worst case everywhere in this model**, because its 24 hours include the same intense burst, falling on ground that is already soaked.

### Read these numbers with care

- **Still uncalibrated, and high.** The routed 100-year peaks are within about 25% of Stage 3's. Stage 8 found them about 1.5 times the gauges on large streams and 3-4 times on small ones.
- **A storm placement is a "what if", not a forecast.** The model says what happens if a storm of that size sits there. It does not say how likely that position is, and it does not model storms that move.
- **The storm sizes are my assumptions**, chosen as typical: a cell whose rain halves 5 km from its centre, a cluster that halves at 12 km. They are settings, and worth checking against local radar records.
- **Ponds and small lakes are simplified.** Each starts full and spills over an outlet assumed to be as wide as the stream below it. Real dams and outlets differ, so individual pond results (`lakes_routed.csv`) are rough; a few small ponds show unrealistic rises.
- **The main lake's surface is taken as fixed** at 5,299 acres (measured from the satellite land-cover map; Stage 3 used 5,457 acres from the USGS outline). A rising lake spreads, so large rises are somewhat overstated.
- **Valley shapes come from the 10 m terrain**, which cannot see the channel under the water line or small banks and berms.
- **Below the dam** the model shows only local runoff, since it holds all lake water back.

Results: `reach_routed.csv` and `culvert_routed.csv` (peak, time of peak and volume at every reach and
culvert), `lake_hourly.csv`, `lake_routing_summary.json`, `lake_inflow_by_stream.csv`, `lakes_routed.csv`,
`gauge_routed.csv` (for the Stage 8 check), `storm_placements.csv`, `storm_type_summary.json`.

## Stage 5 results

Stage 4 gave the peak flow in every reach. Stage 5 asks what that water
**does to the ground**. For each of the 4,007 reaches, at the flood peak, it
works out (method in `floodrisk/erosion.py`):

1. **Depth and width.** The flow is split between the channel and the valley
   floor, using the valley shapes Stage 4 measured from the terrain.
2. **Speed.** Manning's formula, with the channel speed capped at "critical"
   speed: steep natural streams build boulder steps and pools that hold them
   near that limit.
3. **Force on the bed, banks and valley floor** (`water weight x depth x slope`).
4. **Stream power** (`water weight x flow x slope / flood width`, in watts per
   square metre). This is the one number that flood studies have tied to what
   actually happened to channels and roads. The thresholds come from 531
   reaches surveyed after the 2013 Colorado Front Range flood
   ([Yochum et al. 2017](https://fs.usda.gov/biology/nsaec/assets/yochumetal2017streampowerframeworkgeomorphicchange.pdf)):
   over **230 W/m²** substantial channel widening becomes credible; over **480**,
   the stream may jump its course and **road embankments are lost**; over **700**,
   eroded banks are very likely.
5. **Largest stone moved**: the force on the bed against a stone's weight in water.
6. **What the ground can take.** The banks and floodplain are classed from the
   USDA soil survey (texture, stones, depth to bedrock) and given the force at
   which each material starts to wash away (US Army Corps of Engineers,
   Fischenich 2001). Plant cover from the land-cover map can raise it (roots
   and sod protect weak soil). The ratio of force to resistance shows where
   the banks are overpowered and by how much.

### Where the flood has the power to do damage
![Erosion class map](docs/figures/12_erosion_class_map.png)

### Steepness, not size, sets the power
![Stream power chart](docs/figures/13_stream_power.png)

| Storm | Miles of stream in each class (gentle streams, slope 3% or less) | Steep streams (over 3%) | Banks overpowered (force over what the soil and roots resist) |
|---|---|---|---|
| 10-year | Low 376 · Widening 21 · Major 4 · Severe 2 | Low 72 · Widening 60 · Major 38 · Severe 88 | 78% of reaches |
| 100-year | Low 356 · Widening 32 · Major 7 · Severe 8 | Low 62 · Widening 53 · Major 32 · Severe 112 | 81% |
| 500-year | Low 343 · Widening 36 · Major 11 · Severe 13 | Low 51 · Widening 56 · Major 30 · Severe 122 | 83% |

(662 miles of stream assessed. Reaches inside lakes and below the dam are left out.)

The pattern is clear even if the exact numbers are not: **the damage potential
sits on the short, steep streams coming off the ridges**, many of them
crossed by roads, not on the large creeks. The large creeks carry far more
water, but over gentle slopes and wide valley floors, so the water is deep
but its power per square metre is modest. Steep streams have a defence the
thresholds do not count: their beds are paved with boulders. Yochum et al.
found that channels over 3% slope resisted more than their thresholds
suggest, so the steep-stream columns are an upper bound. Even so, in a
100-year flood these streams can roll stones 2 to 4 feet across (below).

Typical values at the 100-year peak, by catchment size:

| Stream's catchment | Reaches | Water depth in channel | Speed in channel | Stream power | Largest stone moved | Reaches over 480 W/m² |
|---|---|---|---|---|---|---|
| under 1 sq mi | 2,983 | 2.5 ft | 7.6 ft/s | 81 W/m² | 7 in | 24% |
| 1 to 5 sq mi | 478 | 5.2 ft | 8.9 ft/s | 96 W/m² | 8 in | 23% |
| 5 to 20 sq mi | 228 | 8.6 ft | 9.1 ft/s | 99 W/m² | 8 in | 18% |
| 20 to 100 sq mi | 138 | 14.9 ft | 11.9 ft/s | 192 W/m² | 12 in | 21% |

### Top 10 reaches by stream power (catchment 1 sq mi or more, 100-year storm)

| # | Stream | Catchment (sq mi) | Slope | Peak flow (cfs) | Depth (ft) | Speed (ft/s) | Stream power (W/m²) | Stone moved (in) | Bank soil | Location (lat, lon) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Unnamed tributary | 3.5 | 15.7% | 1,580 | 5.8 | 13.7 | 9,269 | 71 | Channery or gravelly loam | 41.4999, -75.3502 |
| 2 | Unnamed tributary | 1.3 | 10.8% | 971 | 5.4 | 13.2 | 6,933 | 49 | Stony or bouldery till | 41.3532, -75.2693 |
| 3 | Unnamed tributary | 1.7 | 9.0% | 1,033 | 5.2 | 13.0 | 4,057 | 42 | Channery or gravelly loam | 41.4879, -75.0922 |
| 4 | Unnamed tributary | 2.2 | 7.0% | 1,823 | 6.7 | 14.7 | 3,706 | 45 | Very channery or gravelly loam | 41.3524, -75.3881 |
| 5 | Unnamed tributary | 1.8 | 7.9% | 1,504 | 6.5 | 14.5 | 3,561 | 47 | Channery or gravelly loam | 41.3535, -75.2400 |
| 6 | Unnamed tributary | 1.8 | 7.5% | 1,103 | 5.4 | 13.2 | 3,457 | 37 | Channery or gravelly loam | 41.4830, -75.0932 |
| 7 | East Branch Wallenpaupack Creek | 14.5 | 9.4% | 1,607 | 4.3 | 11.7 | 3,383 | 35 | Stony or bouldery till | 41.3193, -75.2713 |
| 8 | Unnamed tributary | 1.5 | 8.8% | 804 | 4.5 | 12.0 | 3,300 | 35 | Channery or gravelly loam | 41.2951, -75.1412 |
| 9 | Blooming Grove Creek | 18.8 | 4.4% | 4,783 | 7.8 | 15.8 | 2,876 | 36 | Bedrock within 50 cm (20 in) | 41.4039, -75.1040 |
| 10 | Unnamed tributary | 1.9 | 6.1% | 1,193 | 5.0 | 12.7 | 2,819 | 30 | Channery or gravelly loam | 41.4811, -75.0929 |

Several of these are the same steep reaches Stage 2's rough energy index
picked out, which is a useful consistency check. Slopes over about 10% on a
reach this size are worth checking on the ground: the 10 m terrain can make
a slope look steeper where a road fill crosses the stream.

### What the banks are made of
![Bank material map](docs/figures/14_bank_material_map.png)

Most stream banks here (410 of 662 miles) are in **channery loam**: glacial
till, silt with flat sandstone fragments. It resists about 0.38 lb/ft². In a 100-year flood, the typical force on these banks is
18 times that on steep streams and 4 times on gentle ones. Only
about 8 miles run over bedrock within 20 inches of the surface. The weakest
banks (muck, peat and wet silt) mostly line slow wetland streams, where the
force is also low; their median force-to-resistance ratio is 0.4, so they
mostly hold.

### Read these numbers with care

- **They inherit Stage 3-4's peak flows**, which are uncalibrated and look high
  for the small streams. Almost every reach overtops its banks even in a
  10-year flood, which suggests either that the peaks are high or that the
  standard channel-size formula makes channels too small here. Stage 8 found
  the peaks high: 1.5 times the gauges on large streams, 3-4 times on small ones.
- **The ranking means more than the totals.** The force ratios say that 80% of
  banks are overpowered in a 100-year flood. That is plausible for long
  floods in till country, but the permissible-force values are for clean,
  uniform materials and long-lasting flows. Use the ratios to compare
  reaches, not as a prediction that every bank fails.
- **Stream power thresholds were set on a different landscape** (the Colorado
  Front Range, channels under 3% slope). They are the best published link
  between power and damage, but they are not local.
- **Bedrock resistance (4 lb/ft²) is my assumption.** The Corps table has no
  value for sound rock.
- **The soil survey maps the top 5 feet of ground**, not the gravel and
  boulders in a stream bed. Bank classes use the soil within 50 ft of the
  stream line.
- **Large creeks are mostly not assessed.** Wallenpaupack Creek's lower reaches
  run through open water and wetland in the land-cover map. Below the dam,
  the Lackawaxen River needs the dam release and the river's flow from north
  of the map (Stage 8 and Stage 10).

Results: `data/processed/reach_erosion.csv` (every reach: depth, width, speed, force, stream power,
stone size, bank and floodplain material, force ratios, erosion class; 10-, 100- and 500-year),
`erosion_summary.json`, `soil_strength.csv` (material class of every soil).

## Stage 5 results, part 2: El Niño and La Niña

The design storms above come from NOAA Atlas 14, which averages over **all
years**. But years are not all alike. Every 2 to 7 years the tropical Pacific
swings warm (**El Niño**) or cool (**La Niña**), and that shifts the jet stream
and the Atlantic hurricane season. This part asks whether flood rain here is
heavier or lighter in each phase, and what that does to the erosion picture.

**Right now a super El Niño is under way.** NOAA's index stood at
**+2.73 °C for September to November 2026**. That is the highest in NOAA's
official record since 1950 (2015-16 peaked at +2.6) and level with the
strongest in the reconstructed record back to 1870 (1877-78).

### How it was done (method in `floodrisk/enso.py`)

1. **A phase for every year since 1870.** NOAA's Oceanic Niño Index (the
   3-month average sea temperature anomaly in the Niño 3.4 box of the Pacific)
   from 1950, and the same index rebuilt from the HadISST sea temperature record
   before 1950. The two agree closely where they overlap (correlation 0.99).
   An "ENSO year" runs June to May. Each year is graded by the event under way
   between August and February:

   | Phase | Peak anomaly | Years since 1870 | The strongest |
   |---|---|---|---|
   | Super La Niña | -1.5 °C or below | 10 | 1973-74, 1889-90, 1988-89, 2007-08, 1916-17 |
   | La Niña | -1.5 to -0.5 | 35 | |
   | Neutral | between | 63 | |
   | El Niño | 0.5 to 2.0 | 43 | |
   | Super El Niño | 2.0 or more | 5 | 1877-78, 1888-89, 1982-83, 1997-98, 2015-16 |

   NOAA calls 1.5 and up "strong". "Super El Niño" is the common name for 2.0
   and up. Only one La Niña has reached -2.0 (1973-74, at -2.04), so "super
   La Niña" here means NOAA's strong class (-1.5 or below). The other super
   La Niña years are 1955-56, 1975-76, 1998-99, 1999-2000 and 2010-11.
2. **The worst storm of every year at 31 rain gauges.** One gauge sees too few
   super events (the long Hawley record has 3 super El Niños), so every NOAA
   gauge within 60 km of Tafton with 40+ years of records is used: 1,844
   gauge-years, 1880 to 2025. Each gauge is compared with its own typical year,
   so wet and dry sites can be pooled.
3. **The ratio** of each phase's average worst storm to the all-years average.
   The range comes from re-drawing the years at random; a permutation test asks
   how often chance alone gives a difference that large. The same is done for
   the highest daily flow of each year on the Lackawaxen River at Hawley (118
   years of records) as an independent check.
4. **Through Stage 5 again.** The design rain is multiplied by each phase's
   ratio; runoff is recomputed with every catchment's Curve Number (runoff grows
   faster than rain); peak flows scale with runoff; and depth, force and stream
   power at the new peak are read off the curve each reach's 10-, 100- and
   500-year results trace. That assumes a phase scales every storm size alike,
   the standard "index flood" assumption.

### What the phases do to the worst storm of the year
![ENSO timeline](docs/figures/15_enso_timeline.png)
![Storm multipliers](docs/figures/16_enso_storm_multipliers.png)

| Phase | Worst 1-day rain of the year | June-November | December-May | Highest daily flow at Hawley | Years with a top-10% storm |
|---|---|---|---|---|---|
| **Super La Niña** | **+31%** (+10 to +52%) | **+36%** | +1% | +24% | **1 in 3** |
| La Niña | +4% | +4% | 0% | -8% | 1 in 7 |
| Neutral | -4% | -3% | -2% | -9% | 1 in 14 |
| El Niño | -6% | -7% | +1% | +13% | 1 in 19 |
| Super El Niño | 0% | -15% | +25% | -23% | 1 in 22 |

(Against the average of all years. Bold: clearly more than chance (p below
0.05). The Super El Niño row rests on only 3 years; its +25% in December-May
just misses that test, at p = 0.052.)

- **Super La Niña years are the dangerous ones.** It is the only result that is
  clearly more than chance (p = 0.003), and it holds when any single year is
  left out (+20% to +38%). All of it comes in **June to November**: La Niña
  makes the Atlantic hurricane season more active, and tropical remnants make
  the worst rain here. Three of the region's big storms came in super La Niña
  years: **Hurricane Diane (August 1955)**, the record flood at Hawley
  (51,900 cfs); Hurricane Floyd (September 1999); and the storm of
  30 September to 1 October 2010 (remnants of Tropical Storm Nicole). The June
  1973 flood, the 9th largest at Hawley, also came in a super La Niña year.
- **Ordinary El Niño and La Niña years barely differ from normal** (within
  about 6%, not clearly more than chance). The flood record says the same:
  the 2nd and 3rd largest floods at Hawley (May 1942, June 2006) came in El
  Niño years. **A big flood can happen in any phase.**
- **Super El Niño years move the danger into winter and spring.** Their
  worst storm of the year is no bigger, but it comes in December to May in
  half of them (in other years three quarters come June to November). Their
  winter-spring storms average 86% of the year-round worst storm, against 67%
  in a normal winter. Only 3 super El Niños fall within the rain records
  (1982-83, 1997-98, 2015-16), so this is a pattern to watch, not a firm
  number.

### Today's design storms in each phase

In a year whose storms run heavier, today's 100-year storm comes round more often:

| Phase | 10-year storm (4.1 in) comes round once in | 100-year storm (6.9 in) | 500-year storm (10.0 in) |
|---|---|---|---|
| **Super La Niña** | **3 years** (2-6) | **31 years** (16-65) | **156 years** (80-325) |
| La Niña | 8 | 84 | 418 |
| Neutral | 12 | 118 | 588 |
| El Niño | 13 | 129 | 642 |
| Super El Niño | 10 | 102 (68-178) | 508 |

![Odds and erosion by phase](docs/figures/17_enso_odds_and_erosion.png)

### What it does to erosion

| Scenario | Design rain | Peak flows (median reach) | Major or Severe miles: 10-year | 100-year | 500-year | Banks overpowered (100-year) |
|---|---|---|---|---|---|---|
| All years (Stage 5 as published) | x1.00 | | 132 | 159 | 177 | 81% |
| **Super La Niña** | **x1.31** | **+45%** | **147** (138-155) | **173** (162-184) | **207** (185-217) | 83% |
| La Niña | x1.04 | +6% | 134 | 160 | 180 | 82% |
| Neutral | x0.96 | -6% | 130 | 157 | 176 | 81% |
| El Niño | x0.94 | -8% | 129 | 156 | 174 | 81% |
| Super El Niño (whole year) | x1.00 | -1% | 132 | 159 | 177 | 81% |
| Super El Niño winter-spring, wet or frozen ground | x0.86 | +24% (10-yr), +8% (100-yr) | 140 | 161 | 178 | 82% |

(Miles of the 662 assessed. Brackets: the range of the rain multiplier.)

- **In a super La Niña year, a 100-year storm puts 15 more miles of stream
  (81 reaches) into the Major or Severe classes**, mostly short tributaries
  that were one class short in Stage 5 (map below). Under the 500-year storm it
  is 30 more miles, and the gentle streams' Severe miles double (13 to 27).
- **The totals move less than the flows** because most steep streams are
  already in the top class in Stage 5. The change is at the margin: gentle
  streams and the reaches just below a threshold.
- **The coming winter and spring (December 2026 to May 2027).** Winter storms
  are smaller than summer ones, but they fall on ground that is frozen,
  saturated or covered in melting snow, so far more of the rain runs off. This
  scenario takes the super El Niño winter-spring storm (86% of the year-round
  design rain) on wet ground (NRCS "antecedent condition III" Curve Numbers).
  The result: **10-year peak flows 24% above the year-round 10-year flood**,
  and 8 more miles in Major or Severe in a 10-year storm. For the more common floods (the size
  that undermines culverts and road shoulders), this winter carries more risk
  than a normal year.
- **After a super El Niño, a La Niña often follows.** Of the 5 super El Niños
  since 1870, 3 were followed by a La Niña, 2 of them super La Niñas (1889-90
  and 1998-99). If that happens, the 2027 hurricane season (June to November
  2027) is the season the super La Niña results above describe. NOAA's ENSO
  outlook (Climate Prediction Center, updated monthly) is the place to watch.

### Where a super La Niña tips streams into the top classes
![Super La Niña map](docs/figures/18_enso_super_la_nina_map.png)

### Read these numbers with care

- **Small samples.** Over 150 years there are only 10 super La Niñas and 5 super
  El Niños, and only 9 and 3 of them fall within the rain records. The super
  La Niña result is solid; the super El Niño results are suggestive.
- **Pooled gauges are not independent.** One storm hits many gauges at once;
  the ranges and tests re-draw whole years to allow for that.
- **The same ratio for every storm size is an assumption.** For super La Niña
  the evidence suggests the biggest storms grow even more (1 in 3 such years
  has a top-10% storm, against 1 in 10 overall), so the 100- and 500-year
  results may be on the low side.
- **Daily rain gauges** record calendar-day totals, which understate the worst
  24 hours. The ratios are not affected much; the absolute depths still come
  from Atlas 14.
- **Hawley's flow** has been partly controlled by Prompton Dam since 1960, and
  reflects snowmelt and ice as well as rain. It agrees on super La Niña but not
  for ordinary El Niño (+13% flow, -6% rain), which is a reminder that winter
  floods are about more than rain.
- **Frozen ground in the winter scenario is modelled crudely**, as the
  standard wet-ground Curve Number. Snowmelt on top of the rain is not added,
  so real rain-on-snow floods (January 1996) can be larger.
- **The scenarios read flows off each reach's three Stage 5 results** rather
  than re-solving the hydraulics. Super La Niña 500-year flows go beyond the
  500-year result and are extended from its last segment.
- **A warming climate** is a separate shift, not included here. Atlas 14 assumes
  the past climate holds.

Results: `enso_years.csv` (phase and peak of every year since 1870),
`enso_multipliers.csv`, `enso_yearly_rain_maxima.csv`, `enso_big_floods.csv`,
`reach_erosion_enso.csv` (every reach: peak flow, stream power and erosion class
in each scenario and storm), `enso_summary.json`. Index and gauge downloads:
`enso_oni.csv`, `enso_nino34_long.csv`, `enso_rain_stations.csv`,
`usgs_annual_peaks.csv`, `usgs_daily_flow_*.csv`.

## Stage 6 results

Stage 5 asked what a flood does to the channel. Stage 6 asks what it does
where a **road crosses the stream**: can the culvert or bridge pass the water,
and if not, how deep does it run over the road? The method is in
`floodrisk/structures.py`.

**Culverts** (the 425 PennDOT pipes on a real channel; one more has no size on record):

1. **What the pipe can carry.** The US Federal Highway Administration's culvert
   formulas (HDS-5, 2012): water backs up behind the pipe until it is deep
   enough to push the flow through, limited either by the pipe's mouth or by
   friction along the pipe, whichever is worse. Pipe size and length come from
   PennDOT's records.
2. **How high the road is.** PennDOT records how far each pipe sits below the
   road (median 5 ft). The road's height on either side of the pipe is read
   from the terrain, along the line of the road, which is found from the other
   PennDOT pipes on the same route.
3. **Pipe and road together.** Once the water is higher than the road, the road
   acts as a weir and the flood splits between pipe and road. The model finds
   the water level at which the two together pass the Stage 4 flood peak.
4. **How deep the water is over the road**, grouped into bands (under 6 in,
   6 in to 1 ft, over 1 ft) so crossings can be compared. **These bands are
   screening choices made for this project. They are not engineering standards
   or design criteria, and they do not predict damage at any one crossing.**
   For background only: pavement protects the top of a fill, and damage tends
   to start where water pours down its downstream face, growing with depth and
   with how long it lasts (Clopper and Chen 1988, FHWA); the National Weather
   Service warns that 6 inches of moving water can stall and push a car and
   1 foot can float many.

> **Note on these results:** the flows behind them are uncalibrated. Checked
> against measured floods (Stage 8), they are high: about 1.5 times the gauges on
> large streams and 3-4 times on small ones. Read the depths and capacity shares as a ranking of
> crossings, not as predictions. The same note is in `structures_summary.json`
> and on the figures.

![Crossing map](docs/figures/19_crossing_map.png)

### Most state-road culverts here are far smaller than the floods

![Culvert capacity](docs/figures/20_culvert_capacity.png)

| Pipe height | Culverts | Typical catchment | Typical pipe can carry, water at road level | 10-year peak | 100-year peak | Overtopped in a 10-year storm | Typical depth over the road, 100-year |
|---|---|---|---|---|---|---|---|
| under 24 in | 243 | 58 acres | 13 cfs | 74 cfs | 147 cfs | 100% | 0.8 ft |
| 24 to 35 in | 90 | 79 acres | 27 cfs | 99 cfs | 196 cfs | 99% | 0.9 ft |
| 36 to 47 in | 47 | 82 acres | 69 cfs | 99 cfs | 194 cfs | 68% | 0.8 ft |
| 4 ft and over | 45 | 251 acres | 173 cfs | 216 cfs | 484 cfs | 53% | 1.0 ft |

The typical pipe carries **12% of the 100-year peak** before the road goes
under; the rest goes over the road. 388 of the 425 cannot carry even a 10-year
peak. That would still be true of 338 of them if the model's flows were twice
too high, which they may be (Stage 3): **the finding that most of these pipes
are overtopped in a big storm does not hang on the exact flows.**

**What happens at the crossing.** "Well matched" leaves out 257 pipes that may
not be the stream crossing at all (below): an 18-inch pipe credited with a
100-acre catchment, or a road that runs along the stream rather than across it.

| Storm | Carries the flood | Ponds against the fill, road dry | Water over road, under 6 in | 6 in to 1 ft | Over 1 ft |
|---|---|---|---|---|---|
| 10-year, all 425 | 11 | 26 | 182 | 139 | 67 |
| 10-year, 168 well matched | 5 | 16 | 100 | 40 | 7 |
| 100-year, all | 2 | 5 | 77 | 176 | 165 |
| 100-year, well matched | 0 | 4 | 44 | 81 | 39 |
| 500-year, all | 2 | 1 | 36 | 149 | 237 |
| 500-year, well matched | 0 | 0 | 20 | 81 | 67 |
| **100-year in a super La Niña year** (rain x1.31) | 2 | 3 | 36 | 153 | 231 |
| same, well matched | 0 | 2 | 19 | 82 | 65 |

- **Water over the road is the normal outcome, not the exception.** In a
  10-year storm the typical crossing has 6 inches of water over about 80 ft of
  road; in a 100-year storm, 10 inches over about 115 ft, and nearly nine tenths
  of the flood goes over the road rather than through the pipe.
- **A super La Niña 100-year storm does to the roads what an ordinary 500-year
  storm does**: about 230 crossings with more than a foot of water over the road,
  against 165.
- **Depth is not the whole story.** Most of these floods peak within an hour of
  the heaviest rain (Stage 4) and pass quickly; a long, deep overtopping does far
  more harm than a short one. The model gives the depth at the peak only.

### Top 10 culverts by depth of water over the road (well matched, 100-year storm)

| # | Road | Pipe | Catchment (acres) | Pipe carries at road level (cfs) | 10-year peak (cfs) | 100-year peak (cfs) | Depth over road, 10-yr (ft) | 100-yr (ft) | Road under water, 100-yr (ft) | Road falls away on one side | Location (lat, lon) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | SR 3040 | 40 in | 2,139 | 86 | 587 | 1,408 | 2.0 | 3.2 | 164 | yes | 41.4377, -75.2809 |
| 2 | SR 2002 | 60 in | 939 | 131 | 528 | 1,170 | 1.8 | 3.1 | 115 |  | 41.4335, -75.2651 |
| 3 | SR 590 | 24 in | 1,242 | 59 | 627 | 1,533 | 2.0 | 2.9 | 279 |  | 41.4022, -75.3895 |
| 4 | SR 3015 | 36 in | 516 | 36 | 515 | 1,032 | 1.5 | 2.2 | 197 |  | 41.4095, -75.2860 |
| 5 | SR 507 | 60 in x 84 in | 298 | 308 | 352 | 737 | 0.4 | 1.8 | 66 | yes | 41.4124, -75.2133 |
| 6 | SR 3004 | 64 in x 43 in | 680 | 173 | 759 | 1,534 | 1.2 | 1.7 | 623 | yes | 41.3755, -75.4120 |
| 7 | SR 4006 | 48 in | 1,198 | 134 | 515 | 1,193 | 1.0 | 1.7 | 377 |  | 41.4807, -75.0931 |
| 8 | SR 507 | 24 in | 207 | 26 | 229 | 470 | 1.1 | 1.6 | 115 | yes | 41.4175, -75.2054 |
| 9 | SR 6 | 24 in | 134 | 20 | 172 | 352 | 1.0 | 1.6 | 66 | yes | 41.4820, -75.1828 |
| 10 | SR 590 | 48 in | 710 | 174 | 392 | 865 | 1.0 | 1.6 | 213 |  | 41.4120, -75.3252 |

A 24-inch pipe under a 1,242-acre catchment (#3) is either a real problem or
a sign that the larger crossing on that stream is a bridge or a pipe missing
from PennDOT's data. Either way, these are the places to look first.

### Bridges

The 10 m terrain cannot measure the gap under a small bridge (the terrain model
has the decks removed, and it smooths the approach fills into the valley), so
the model does not try to say whether the water reaches the deck. Instead, for
the 132 bridges over a stream it can assess, it asks two things it can answer:

- **How much wider is the flood than the bridge?** Where the 100-year flood is
  much wider, the water must squeeze through the opening, backing up and
  speeding up and digging under the foundations, or go round over the approach road.
- **How much power does the flood carry there?** (Stage 5.)

PennDOT inspects every bridge and rates, among other things, how often it or
its approaches flood ("waterway adequacy"), whether its foundations are at risk
from scour, and the state of the channel. Those ratings are an independent
check, and they agree with the model's ranking:

![Bridge check](docs/figures/21_bridge_check.png)

| PennDOT's waterway adequacy rating | Bridges | 100-year flood width ÷ bridge length (median) |
|---|---|---|
| 9 or 8: remote chance of overtopping | 66 | 3.0 |
| 7: slight chance | 32 | 5.2 |
| 6 or below: approaches overtopped occasionally or more | 15 | 7.3 |

117 of the 132 see a 100-year flood wider than the bridge, and 108 a flood at
least twice as wide; 40 carry over 480 W/m² (the power at which floods in
Colorado took out road fills). The model flags a bridge when both hold (26
bridges). PennDOT's ratings flag 16 (scour critical, waterway adequacy 5 or
below, or a channel rating of 4 or below). **Four bridges are flagged by both:**

| Road | Crosses | Built | Length (ft) | Flood width ÷ length | Stream power (W/m²) | PennDOT: waterway / scour / channel | Location (lat, lon) |
|---|---|---|---|---|---|---|---|
| SR 3006 Ledgedale Rd | Branch of Wallenpaupack Creek | 1950 | 20 | 4.4 | 1,466 | 9 / 8 / 4 (channel protection undermined) | 41.3791, -75.3459 |
| SR 507 | Mill Creek | 1959 | 31 | 3.6 | 852 | 8 / 4 (exposed foundation) / 4 | 41.2840, -75.3595 |
| SR 3011 Uban Rd | West Branch Wallenpaupack Creek | 1958 | 74 | 2.7 | 639 | 9 / **3 (scour critical)** / 6 | 41.3641, -75.3740 |
| SR 196 | Branch of Butternut Creek | 1954 | 15 | 3.6 | 620 | 7 / **3 (scour critical)** / 4 | 41.3245, -75.3911 |

PennDOT rates 9 bridges here scour critical; the full list, with every rating
decoded, is in `bridge_check.csv`.

### Read these numbers with care

- **The flows are uncalibrated and probably high** for small streams (Stages 3
  to 5), and this stage inherits them. The capacity side is firmer: it rests on
  PennDOT's pipe sizes and standard formulas. Read "capacity as a share of the
  peak" as a ranking, and see the "twice too high" check above.
- **Many pipes may be matched to the wrong stream** (Stage 2's known limit).
  257 of 425 are flagged: 188 where the road seems to run along the stream
  (within 30°) and 141 small pipes (under 24 in) credited with over 50 acres.
  The well-matched rows above leave them out.
- **Every pipe is treated as corrugated metal with a headwall (an assumption).**
  PennDOT's material and inlet codes are not decoded in the published data.
  The assumption is recorded in `floodrisk/config.py` (`PIPE_MATERIAL_ASSUMED`),
  in every row of `culvert_capacity.csv` (`pipe_material_assumed`) and in
  `structures_summary.json`. A smooth
  concrete pipe would carry more under the 72% of crossings where friction
  along the pipe is the limit at the 100-year peak.
- **Blockage is not modelled.** Real culverts in a flood catch branches and
  stones; a half-blocked pipe makes every result here worse.
- **Water held back behind a road is not routed.** A high fill can store water
  and lower the peak downstream; where a pipe is very small this matters.
  The model passes the full Stage 4 peak through every crossing.
- **Road heights come from 10 m terrain**, which smooths road fills: it shows
  a median fill of 2.4 ft where PennDOT records 5 ft. The pipe's depth below
  the road comes from PennDOT (413 pipes) or is assumed (pipe height + 2 ft).
  At 246 crossings the road keeps falling on one side, so water that tops it
  runs off down the road (a common way roads wash out). The model then counts
  only the stretch within half the flood's width, as if level; the depth there
  is a rough estimate.
- **Only state roads.** PennDOT's pipe data covers state roads; township and
  private road culverts, often smaller, are missing.
- **Bridges are judged on width and power, not deck height.** A bridge on a
  high fill can pass a wide flood with room to spare. The "squeeze" ranks
  bridges, as the check against PennDOT shows; it does not say a bridge floods.

Results: `culvert_capacity.csv` (every culvert: capacity, how often it is
exceeded, and for each storm and the super La Niña 100-year storm the water
level, which control governs, flow through the pipe and over the road, depth
over the road, length of road under water, and class), `bridge_check.csv`
(every bridge over water: flood width, power, squeeze, PennDOT ratings decoded,
flags), `structures_summary.json`.

## Stage 7 results

Stage 6 asked what happens where a road crosses a stream. Stage 7 asks **who
and what is in the flood's way**: which buildings the water reaches, how deep
and fast it runs there, which stretches of road go under or get undercut, and
who is cut off when the roads close. The method is in `floodrisk/exposure.py`.

**What is checked.** Every building outline of 540 sq ft or more (22,136; small
sheds left out) and every drivable road (1,144 miles, including township,
private and forest roads), from [Overture Maps](https://overturemaps.org), a
free national map built from OpenStreetMap, Microsoft and Google data. PennDOT's
data, used in Stage 6, covers state roads only. Storms: the 100- and 500-year
region-wide storms (Stage 4 flows, Stage 5 water levels).

1. **Where the water reaches.** Every patch of ground drains to some point on a
   stream or into a lake. Its *height above that point* is read from the
   terrain. Stage 4 measured each valley's shape the same way, so the ground is
   under water when the reach's flood level (Stage 5) is higher. This is the
   "height above nearest drainage" method the US National Water Model uses to
   map floods across the country. A building counts as reached when the water
   reaches its lowest corner.
2. **How fast.** Manning's formula with the local depth and the reach's slope,
   capped at critical speed (as in Stage 5). A lake rises without a current.
3. **What that means.** Depth and speed go through the combined flood hazard
   curves of the Australian Institute for Disaster Resilience (2017, Guideline
   7-3). They are drawn from laboratory tests of people, cars and buildings in
   moving water, and are one of the few published scales that says when a
   building may *fail*, not just get wet:

   | Class | Depth up to | Speed up to | Depth x speed up to | Means |
   |---|---|---|---|---|
   | H1 | 1 ft | 6.6 ft/s | 3.2 sq ft/s | generally safe |
   | H2 | 1.6 ft | 6.6 ft/s | 6.5 sq ft/s | unsafe for small cars |
   | H3 | 3.9 ft | 6.6 ft/s | 6.5 sq ft/s | unsafe for all vehicles |
   | H4 | 6.6 ft | 6.6 ft/s | 10.8 sq ft/s | unsafe for vehicles and people |
   | H5 | 13 ft | 13 ft/s | 43 sq ft/s | buildings can be structurally damaged |
   | H6 | beyond | | | any building can fail |

4. **Undermining.** A building or road close to a stream whose banks the flood
   overpowers (Stage 5) can be undercut even where the water around it is
   shallow. "Close" means within 50 ft of the top of the bank, on ground no
   more than about 3 ft above the flood. The stream power there is compared with what
   the 2013 Colorado floods did: road fills lost above 480 W/m², banks very
   likely torn out above 700.
5. **Below a crossing that may wash out.** A road fill with over a foot of water
   pouring over it (Stage 6) can give way and release the water it holds back.
   Buildings the flood reaches within 1,000 m (3,300 ft) downstream are flagged.

**Washout classes for buildings:**

| Class | When |
|---|---|
| Severe: could be destroyed or undermined | hazard H6, or within 50 ft of an overpowered bank carrying over 700 W/m² on a stream of 3% slope or less |
| High: structural damage possible | hazard H5; or an overpowered bank with over 480 W/m² (steep streams stop here: Stage 5's thresholds were set on gentler channels); or flooded below a crossing that may wash out |
| Flooded | the water reaches the building (H1 to H4) |
| At the flood's edge | ground within 1 ft above the flood (the terrain is not that exact) |

The **washout index** ranks buildings and roads on one scale: 100 is the
point where failure becomes likely. That is the H6 boundary or the bank power
threshold for buildings. For roads it is 480 W/m² at a bank, or 1 ft of water
over a crossing (Stage 6's deepest band). It is a ranking, not a probability.
`building_risk.csv` gives the reason behind every High or Severe building.

**These distances and margins (50 ft, 3 ft, 1,000 m, 1 ft, 540 sq ft) are
screening choices made for this project, not engineering standards.**

> **Note on these results:** they inherit the uncalibrated flows of Stages 3 to
> 6 (probably high for small streams) and add the error of 10 m terrain, which is
> often a foot or more. Read them as a list of places to look at first. Any one
> building or road can be wrong in either direction.

### Buildings

![Building risk map](docs/figures/22_building_risk_map.png)

| Storm | Where | At the flood's edge | Flooded | High | Severe | Water reaches the building |
|---|---|---|---|---|---|---|
| 100-year | by streams | 152 | 382 | 236 | 7 | 583 |
| 100-year | by Lake Wallenpaupack (no release, upper bound) | 9 | 18 | 1 | 0 | 19 |
| 500-year | by streams | 210 | 407 | 387 | 29 | 780 |
| 500-year | by Lake Wallenpaupack (no release, upper bound) | 32 | 83 | 13 | 1 | 96 |

(High and Severe also count dry buildings at an overpowered bank, so the
classes add up to more than the last column.)

- **About 600 buildings by streams get water in a 100-year storm, and about 800
  in a 500-year storm,** out of 22,136. Of those reached in a 100-year storm,
  107 stand in water deep or fast enough to damage the structure (H5 and H6).
  In a 500-year storm, 239 do.
- **The flood's speed matters as much as its depth.** The flooded High buildings
  typically stand in only about 2 ft of water (median, 100-year storm). Next to
  steep streams that water typically runs at 4 to 7 ft/s. 154 of the 243 High or
  Severe buildings in a 100-year storm are next to a stream steeper than 3%.
- **Undercutting is a separate risk.** 402 buildings stand within 50 ft of a
  bank the 100-year flood overpowers. For 139 of them, the stream carries over
  480 W/m² there.
- **78 buildings (100-year) and 159 (500-year) are flooded just below a road
  crossing that may wash out.** If the fill gives way, they get a surge the
  model does not size.
- **Severe is rare**: 7 buildings in a 100-year storm, mostly in deep water
  along Wallenpaupack Creek and the other larger creeks. In a 500-year storm
  there are 29, most of them in H6 water.
- **92 of the 243 High or Severe buildings sit within 16 ft of the traced
  stream line** (`check_location`). They may stand over a piped stream, or the
  10 m terrain may have put the stream line in the wrong place. Check these on
  the ground before acting on them.
- **Lake Wallenpaupack.** 104 buildings stand within 15 ft of the lake's
  surface: 1 within 2 ft, 2 more within 5 ft, 29 more within 10 ft. Stage 4's
  rise assumes the dam releases nothing (8.7 ft in a 100-year storm, 14.6 ft
  in a 500-year storm). Releasing about 13,500 cfs would hold the 100-year rise
  to 2 ft (Stage 4). How the lake is run decides whether these buildings flood.

**Hot spots** (groups of 3 or more High or Severe buildings within 1,000 ft of
each other, 100-year storm; all are in `hot_spots.csv`):

| # | Buildings (high or severe) | Stream | Median depth at the buildings (ft) | Why | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | 13 | Wallenpaupack Creek | 5.3 | deep or fast water | 41.3055, -75.3199 |
| 2 | 12 | (unnamed, Hawley) | 1.7 | deep or fast water, overpowered banks, below a road crossing | 41.4825, -75.1817 |
| 3 | 9 | Wallenpaupack Creek | 2.3 | deep or fast water, below a road crossing | 41.3107, -75.3186 |
| 4 | 9 | (unnamed) | 1.9 | deep or fast water, below a road crossing | 41.4043, -75.4128 |
| 5 | 9 | Ariel Creek | 0.9 | below a road crossing | 41.4546, -75.3829 |
| 6 | 8 | Purdy Creek | 3.7 | deep or fast water, below a road crossing | 41.4381, -75.2780 |
| 7 | 7 | (unnamed) | 1.9 | deep or fast water, overpowered banks | 41.3805, -75.2414 |
| 8 | 7 | Middle Creek | 1.5 | deep or fast water, overpowered banks, below a road crossing | 41.4833, -75.3960 |
| 9 | 6 | Lackawaxen River | 0.8 | overpowered banks, below a road crossing | 41.4874, -75.1872 |
| 10 | 6 | (unnamed) | 1.2 | deep or fast water, overpowered banks | 41.3672, -75.3278 |

![Exposure counts](docs/figures/23_exposure_counts.png)

### Roads

Roads are checked every 10 m (33 ft), and every place a road
crosses a stream line is found: **1,044 crossings**. Another 92 places where a
road meets the stream line at under 30° are dropped, because the road most
likely runs beside the stream. PennDOT has data for 320 of the 1,044 crossings
(199 culverts, 121 bridges). The other 724 are township, private and forest
road crossings (705 pipes or fords, 19 small bridges) that no public dataset
describes.

**Crossings with no pipe data.** These get the depth over the road typical of
PennDOT's pipes with the same catchment size (Stage 6, median by size band).
Interstates and main highways are not estimated this way. **This is an
estimate, shown in grey in the figures and flagged in the files. All crossings
in a size band move together, so it is a scenario ("if township pipes are like
state pipes"), not a finding about any one crossing.**

| Catchment | 100-year: typical depth over the road at PennDOT pipes | 500-year |
|---|---|---|
| under 50 acres | 0.5 ft | 0.7 ft |
| 50 to 200 acres | 0.9 ft | 1.2 ft |
| 200 to 1,000 acres | 1.6 ft | 2.0 ft |
| over 1,000 acres | 1.8 ft | 2.3 ft |

**When is a road closed?** When the flood along it reaches hazard H2 (unsafe
for small cars). At a crossing, water pours over the road at about two thirds
of its depth upstream and runs at critical speed, which reaches H2 at about 1 ft
over the road. The National Weather Service warns that 6 inches of moving water
can stall a car, so this is a lenient test. Bridges are never counted as closed:
the 10 m terrain cannot see the deck (Stage 6).

| | 100-year | 500-year |
|---|---|---|
| Miles of road under water (away from crossings) | 16.3 | 24.7 |
| ...of which too deep or fast to drive (H2 and up) | 11.3 | 19.3 |
| Miles within 50 ft of a bank the flood overpowers | 4.8 | 5.0 |
| ...with over 480 W/m² (road fills lost in Colorado) | 1.4 | 1.8 |
| PennDOT culvert crossings closed | 51 | 82 |
| Crossings with no pipe data closed (estimated) | 156 | 483 |
| PennDOT bridges where a powerful flood is squeezed (washout index 100+) | 24 | 34 |

### Who is cut off

The roads are treated as a network, joined at their junctions. Every closed
stretch is taken out, and each building is linked to the nearest road within
650 ft.

| | 100-year | 500-year |
|---|---|---|
| Buildings whose own road closes | 843 to 1,158 | 1,313 to 2,605 |
| Buildings with no open road out of the study area | 1,287 to 6,760 | 7,598 to 17,515 |
| Road stretches that on their own would cut someone off | 323 | 613 |
| Buildings that one such closure would cut off | 1,770 | 3,587 |

The lower number uses only the firmer closures (flooded roads and PennDOT
pipes); the higher one adds the estimated township and private crossings.
**The middle row is very sensitive to those estimates.** In a region-wide
500-year storm, the road network breaks into pieces with no way out of the
area, but which pieces depends on crossings no one has measured. Read it as:
in a storm this size, outside help may not reach large parts of the area by
road for some hours.

**Single points of failure** are the most useful roads result. These are
stretches that on their own leave people with no road out. Most are the one
entrance to a lake community, crossing a stream on a private or township road:

| # | Road | Buildings with no road out if only this stretch closes | Closes in | What closes it | Location (lat, lon) |
|---|---|---|---|---|---|
| 1 | Lakeland Drive | 219 | 500-yr only | stream crossing with no pipe data, 63 acres: estimated 1.2 ft over the road | 41.3920, -75.2920 |
| 2 | View Drive | 154 | 100-yr and up | stream crossing with no pipe data, 1,242 acres (Wilson Creek): estimated 1.8 ft over the road | 41.2910, -75.2390 |
| 3 | Lakeland Drive | 115 | 500-yr only | stream crossing with no pipe data, 188 acres: estimated 1.2 ft over the road | 41.3854, -75.2876 |
| 4 | (residential road, unnamed) | 79 | 100-yr and up | stream crossing with no pipe data, 752 acres: estimated 1.6 ft over the road | 41.4230, -75.3579 |
| 5 | (service road, unnamed) | 75 | 100-yr and up | stream crossing with no pipe data, 1,013 acres: estimated 1.8 ft over the road | 41.4270, -75.2599 |
| 6 | Indian Drive | 70 | 500-yr only | stream crossing with no pipe data, 68 acres: estimated 1.2 ft over the road | 41.3927, -75.2907 |
| 7 | South Fairway Drive | 59 | 500-yr only | stream crossing with no pipe data, 99 acres: estimated 1.2 ft over the road | 41.4539, -75.3251 |
| 8 | (residential road, unnamed) | 58 | 100-yr and up | stream crossing with no pipe data, 1,585 acres: estimated 1.8 ft over the road | 41.4430, -75.3024 |
| 9 | Tauschman Road | 57 | 500-yr only | stream crossing with no pipe data, 166 acres: estimated 1.2 ft over the road | 41.3288, -75.2006 |
| 10 | Boulder Road | 52 | 500-yr only | stream crossing with no pipe data, 69 acres: estimated 1.2 ft over the road | 41.4493, -75.3386 |

Every one of the top ten rests on an estimated crossing. **The cheapest useful
next step is to find out what is under these ten roads.** A pipe much larger
than typical clears the concern; a small pipe or a ford makes it real. Among
the firmer closures, the largest is Comanche Circle (47 buildings; the road
itself is under 2 ft of fast water in a 100-year storm, 41.3929, -75.2884),
then Waynewood Road (39, 500-year) and West Shore Drive (38, 500-year).

![Road closures](docs/figures/24_road_closures.png)

### Read these numbers with care

- **The flows are uncalibrated and high** (Stage 8: 3-4 times the gauges on small
  streams), and this stage inherits them twice: in the water level and in the speed.
- **10 m terrain.** Heights above the stream are good to a foot or two at
  best, so the edge of the flood is uncertain by tens of feet on a gentle
  slope. Road fills are smoothed (Stage 6). Where a stream line runs right
  along a road, often the roadside ditch, the terrain cannot tell road from
  channel. Those 10.7 miles of road are not judged.
- **Heights are measured on the real ground.** Routing water across the
  terrain fills in the dip behind every road fill, as though the road were a
  dam. Measured on that surface, long stretches of embankment (I-84 among
  them) would sit at stream level. Stage 7 measures from the unfilled ground
  instead. Water ponding behind a fill is Stage 6's subject.
- **Speeds are an estimate for the valley floor** (Manning with the reach's
  slope). Water speeds up between buildings and slows behind them; that is not
  modelled.
- **Overture's building outlines** come from aerial-photo tracing and
  OpenStreetMap. A few buildings are missing or merged, and what a building is
  used for is rarely known. Some of the 22,136 are barns or garages.
- **"Cut off" assumes every closed road stays closed** and every open one is
  usable. It ignores debris, washed-out approaches to bridges, and the fact that
  most of these floods pass in hours (Stage 4).
- **Township and private crossings are guesses by size band** (above). Finding
  out what is there is the cheapest way to firm up the road results.

Results: `building_risk.csv` (every building reached, near the flood, or cut
off: depth, speed, hazard class, bank power, washout class and index, the
reason, and whether its road closes or it is cut off), `road_risk.csv` (every
road stretch between junctions that floods, sits at an overpowered bank or
closes: miles flooded, depth, hazard, bank power, washout index, closed, and
how many buildings it alone would cut off), `road_crossings.csv` (every
road/stream crossing: structure, catchment, peak flow, stream power, depth over
the road and whether it is estimated, washout index, closed), `hot_spots.csv`,
`exposure_summary.json`.

## Stage 8 results

Stages 3 to 7 all rest on flows that had never been checked against a real flood.
Stage 8 checks them, four ways (method in `floodrisk/history.py`, steps 26-28):

1. **Mill Brook, flood by flood.** Mill Brook near Paupack (4.84 sq mi) is the only
   gauge with a flood record whose whole catchment is in the model. USGS measured its
   biggest flood each year from 1960 to 1980, and a NOAA rain gauge stood 1 km away.
2. **Flood frequency at every gauge nearby.** 17 USGS gauges in and around the area
   have flood records. 12 have 15 or more years of **natural** flow (years when a
   flood-control dam held the water back are left out, using USGS's own codes). For
   each, the 10-, 100- and 500-year floods come from its own record, by the method US
   agencies use (log-Pearson type III, Bulletin 17B). A line through them gives the
   typical flood for any catchment size from 4.8 to 290 sq mi.
3. **The three historic floods** (1955, 2004, 2006): how rare the rain was, how rare
   the flood was at each gauge, and the model rerun with the rain that actually fell.
4. **How much water ran off** in those floods, from the gauges' daily flows, against
   the model's runoff for the same rain.

### The answer: the model's floods are too big, most of all on small streams

![Flood frequency check](docs/figures/25_flood_frequency_check.png)

| Catchment | Stream reaches | Model's 100-year flood vs. the gauges' line (median) | 10-year | 500-year |
|---|---|---|---|---|
| 30-300 sq mi | 95 | **1.5x** | 1.3x | 1.6x |
| 4.8-30 sq mi | 252 | **1.9x** | 1.4x | 2.3x |
| 1-4.8 sq mi | 448 | **2.8x** | 2.1x | 3.4x |
| 0.1-1 sq mi | 1,766 | **4.2x** | 3.0x | 5.4x |

The line through the gauges has a typical scatter of 1.4x either way. No gauge here
drains under 4.8 sq mi, so the last two rows compare with the line extended
downwards: a fair guide, not a measurement.

- **Large streams** (30 sq mi and up) come out about 1.5 times the gauges: high,
  but near the edge of the gauges' own scatter.
- **Small streams are far too high.** At Mill Brook the model's 10-, 100- and 500-year
  floods are **1,955, 4,562 and 7,418 cfs**. In 21 years the brook never passed
  **553 cfs**; its own record puts the 100-year flood at **600 cfs** (90% range 410-790).
  Mill Brook is low even for this area (the line says about 1,190 cfs, and its record
  holds no big storm: the wettest, in July 1969, was about a 4-year rain), but the
  model is still nearly **4 times** the line there.

### The three historic floods

![Historic floods](docs/figures/26_historic_floods.png)

| Flood | Rain on the modelled area (rain gauges within 30 km) | How rare the rain was (NOAA Atlas 14) | How rare the flood was at the natural gauges |
|---|---|---|---|
| **1955**, Hurricane Diane, a week after Connie | 9.8 in in 2 days (7 gauges) | about a 300-year storm | 23 to 86 years (Middle Creek 86, Lackawaxen at Hawley 77, Tenmile 64) |
| **2004**, Ivan, nine days after Frances | 6.6 in in 3 days (2 gauges) | about 40-year (the wettest day about 100-year) | Dyberry Creek above its reservoir 82 years; most others 3-8 |
| **2006**, five days of rain on a stalled front | 7.0 in in 6 days (3 gauges) | about 20-year (wettest day 4-year) | West Branch Lackawaxen near Aldenville 85 years; Mill Creek 11 |

Two lessons:

- **A rare storm does not make an equally rare flood.** Diane's rain was about a
  300-year storm here; at the gauges it made 23- to 86-year floods. The model, like most
  design methods, assumes a 100-year storm makes a 100-year flood.
- **Rerun with the rain that fell, the model is again too high.** In 1955 the part of
  Middle Creek inside the model (42 of its 78 sq mi) gives 12,500 cfs, as much as the
  gauge measured for the whole creek (12,000). Per square mile the model's streams of
  40-80 sq mi ran at 400-700 cfs per sq mi; the gauges at 100-180. Flood-control dams
  built around 1960 (Prompton, Dyberry and others) held back most 2004 and 2006 peaks
  north of the area, so those floods test the model less.

### Where the extra water comes from

![Runoff check](docs/figures/27_runoff_check.png)

- **The volume is a little high.** Over the 8 natural gauge floods with daily flows,
  **53%** of the rain ran off (median); the model's soils and land cover give **69%**
  for the same rain, about **1.3 times** too much. Choosing the wetter soil class (D,
  Stage 3) is the likely cause.
- **The peaks on small streams are far too sharp.** That 1.3x cannot explain 3-6x. At
  Mill Brook, halving the runoff AND making the catchment respond twice as slowly still
  leaves the model 2.3 times the brook's own record (1.4-1.6 times the regional line)
  (`millbrook_sensitivity.csv`). The design storm adds to it: it drops NOAA's most
  intense 5 minutes on every square mile at once.
- **Mill Brook flood by flood:** its two rain floods in the record (July 1969, 5.2 in;
  June 1972, 3.6 in, Agnes) were overstated **7x and 5x**. Most of its other yearly
  floods came in winter and spring with snowmelt, which the model does not include, so
  there the model is often far too low. In August 1973 the brook ran 553 cfs while the
  rain gauge 1 km away caught only half an inch: a thunderstorm can miss a rain gauge.

### What this means for Stages 3 to 7

**Stage 8 changes no earlier result.** Read them in this light:

- Flows, depths, stream power, overtopped roads and buildings at risk are **upper-end
  estimates**, closest to right on the large streams and furthest off on small ones.
- **The ranking holds better than the numbers.** The model overstates every small
  stream in much the same way, so the steepest, most powerful places still come first.
- The **lake rise** (Stage 4) rests on volume, which is only about 1.3 times too high.

The next step is a decision: calibrate the model (tune its runoff and response time
until it matches the gauges' line and the historic volumes, then rerun Stages 4-7), or
go on to Stage 9 with today's numbers marked as upper-end estimates.

### Read these numbers with care

- **Few, short records.** 12 gauges qualify. Mill Brook has 20 natural years, and its
  100-year flood is uncertain by a third either way. The 500-year floods are stretched
  far beyond every record here.
- **No gauge drains under 4.8 sq mi**, the size of most stream reaches in the model.
- **Gauges mostly lie north of the modelled area**, on similar glaciated plateau, but
  their rain differed. Where more ran off than the nearby rain gauges caught (the 2006
  floods), the rain was clearly missed, and those floods are left out of the volume check.
- **The skew** of the flood curves is blended with a regional skew of +0.38 worked out
  from the 6 long records here, not USGS's own regional value for Pennsylvania.
- **Daily rain only.** Historic rain is spread through each day with the design storm's
  shape. Real bursts differ, and that matters most on small streams.
- **The model starts every storm on ground of average wetness.** Diane fell a week
  after Connie, so the real ground was wetter than modelled: that makes the model's
  high 1955 result more telling, not less.

Results: `flood_frequency.csv` (every gauge: years used, 2- to 500-year floods with 90%
ranges, largest flood), `regional_flood_curve.csv`, `model_vs_regional.csv`,
`millbrook_floods.csv`, `millbrook_sensitivity.csv`, `historic_floods.csv` (every gauge
in every historic flood: peak, return period, rain, runoff measured and modelled),
`historic_rain.csv`, `history_summary.json`. Downloads: `history_gauges.csv`,
`history_peaks.csv`, `history_daily_flow.csv`, `history_rain_stations.csv`, `history_rain.csv`.

## Where the data comes from

All sources are public and need no account.
Most are US government works in the public domain. Four carry conditions, which this
non-commercial project meets; see [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) for every
source's terms.

**Required credits:**
- Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021)
  processed by ESA WorldCover consortium. Licensed CC BY 4.0
  (doi:10.5281/zenodo.7254221); reclassified here into Curve Numbers and erosion classes.
- Niño 3.4 back to 1870: HadISST1 data © British Crown Copyright, Met Office, provided under a
  Non-Commercial Government Licence (www.metoffice.gov.uk/hadobs). Rayner, N.A. et al. (2003),
  J. Geophys. Res. 108(D14), 4407. Index computed by NOAA Physical Sciences Laboratory, Boulder,
  Colorado (https://psl.noaa.gov). For non-commercial use only.
- Culverts and bridges: Pennsylvania Department of Transportation (PennDOT) open data.
- Buildings and roads (Stage 7): © OpenStreetMap contributors, Overture Maps Foundation.
  OpenStreetMap data is licensed under the Open Database License (ODbL); some building outlines
  come from Microsoft and Google via Overture. Overture release in `floodrisk/config.py`.

Each figure in `docs/figures/` carries a strip along the bottom crediting the sources it draws on
(`floodrisk/credits.py`).

**USGS stream data dates.** Gauge locations (`stream_gauges.csv`) were downloaded on 2026-12-13.
Daily flows and yearly peaks (`usgs_daily_flow_*.csv`, `usgs_annual_peaks.csv`) were downloaded
on 2026-12-14 and run to 2026-12-13. USGS publishes recent values as **provisional** until they
are reviewed, typically for several months to a year, and may revise them. Treat the last year
or so of daily flows as provisional; rerunning `scripts/17_fetch_enso.py` fetches the latest values.

| Data | Source | File |
|---|---|---|
| Daily rain history | NOAA GHCN-Daily rain gauges | `data/processed/daily_rain_*.csv` |
| Design storms | NOAA Atlas 14 | `data/processed/atlas14_tafton.csv` |
| Elevation (10 m grid) | USGS 3DEP | `data/raw/dem.tif` (re-downloaded, not stored on GitHub) |
| Streams and lakes | USGS National Hydrography Dataset | `data/processed/streams.geojson`, `waterbodies.geojson` |
| Culverts and pipes | PennDOT open data (state roads) | `data/processed/culverts.geojson` |
| Bridges | PennDOT open data | `data/processed/bridges_*.geojson` |
| Stream gauges | USGS Water Services | `data/processed/stream_gauges.csv` |
| Soil types | USDA soil survey (SSURGO) | `data/processed/soil_mapunits.csv`, `data/raw/soil_group.tif` |
| Land cover (10 m) | ESA WorldCover 2021 (global) | `data/raw/land_cover.tif` |
| Stream reaches and ranking | Calculated in Stage 2 | `data/processed/stream_reaches.geojson`, `reach_ranking.csv` |
| Culvert catchments | Calculated in Stage 2 | `data/processed/culvert_catchments.csv` |
| Lakes and ponds (10 acres and up) | Found in the land-cover map in Stage 4 | `data/processed/lakes.csv` |
| Soil layers, stones, depth to bedrock | USDA soil survey (SSURGO) | `data/processed/soil_strength.csv`, `data/raw/soil_material.tif` |
| How much force each material withstands | US Army Corps of Engineers, Fischenich (2001), ERDC TN-EMRRP-SR-29 | `floodrisk/erosion.py` |
| El Niño / La Niña index, 1950-today | NOAA Climate Prediction Center, Oceanic Niño Index | `data/processed/enso_oni.csv` |
| Niño 3.4 sea temperature, 1870-today | HadISST, via NOAA Physical Sciences Laboratory | `data/processed/enso_nino34_long.csv` |
| Daily rain, 31 regional gauges | NOAA GHCN-Daily | `data/raw/enso_rain/` (re-downloaded), `data/processed/enso_rain_stations.csv` |
| Yearly flood peaks and daily flows | USGS peak-flow file and Water Services | `data/processed/usgs_annual_peaks.csv`, `usgs_daily_flow_*.csv` |
| How much a culvert carries | US Federal Highway Administration, HDS-5 (2012) | `floodrisk/structures.py` |
| Pipe size, length, depth below the road | PennDOT open data (state roads) | `data/processed/culverts.geojson` |
| Bridge inspection ratings (waterway adequacy, scour, channel) | PennDOT open data (National Bridge Inventory items 61, 71, 113) | `data/processed/bridges_*.geojson` |
| Building outlines and all roads, with junctions | Overture Maps Foundation, release 2026-11-18.0 (OpenStreetMap, Microsoft and Google buildings; ODbL / CDLA-Permissive) | `data/raw/overture_*.parquet` (re-downloaded) |
| Flood peaks, daily flows and catchment areas at 17 gauges, 1909-2025 | USGS peak-flow file and Water Services | `data/processed/history_peaks.csv`, `history_daily_flow.csv`, `history_gauges.csv` |
| Daily rain during the 1955, 2004 and 2006 floods, 28 gauges | NOAA GHCN-Daily | `data/processed/history_rain.csv`, `history_rain_stations.csv` |
| Flood-frequency method | Interagency Advisory Committee on Water Data (1982), Bulletin 17B | `floodrisk/history.py` |
| Flood hazard to people, vehicles and buildings | Australian Institute for Disaster Resilience (2017), Guideline 7-3 "Flood Hazard" | `floodrisk/exposure.py` |

## How to run it

```bash
pip install -r requirements.txt
python scripts/01_fetch_rain.py
python scripts/02_fetch_terrain.py
python scripts/03_fetch_features.py
python scripts/04_make_figures.py
python scripts/05_catchments.py
python scripts/06_stage2_figures.py
python scripts/07_fetch_soil_landcover.py
python scripts/08_runoff_peakflow.py
python scripts/09_stage3_figures.py
python scripts/10_build_network.py
python scripts/11_flood_routing.py
python scripts/12_storm_placement.py     # 5-15 minutes
python scripts/13_stage4_figures.py
python scripts/14_fetch_soil_strength.py
python scripts/15_erosive_force.py
python scripts/16_stage5_figures.py
python scripts/17_fetch_enso.py
python scripts/18_enso_analysis.py
python scripts/19_enso_figures.py
python scripts/20_structures.py
python scripts/21_stage6_figures.py
python scripts/22_fetch_buildings_roads.py
python scripts/23_roads_houses.py      # needs data/raw/dem_utm.tif (steps 2 and 5)
python scripts/24_stage7_figures.py
python scripts/26_fetch_flood_history.py
python scripts/27_check_history.py      # needs data/raw/network.npz (steps 2, 5, 7 and 10)
python scripts/28_stage8_figures.py
python scripts/25_add_figure_credits.py  # checks every figure carries its data credits
```

## Folder guide

| Folder | What's in it |
|---|---|
| `floodrisk/` | Reusable code: settings, download helper, and the water-routing maths (`hydro.py`), runoff maths (`runoff.py`), Curve Number table (`curve_numbers.py`), storm timing and footprint (`storms.py`), flood routing through the network (`network.py`), erosive force and material strength (`erosion.py`), El Niño and La Niña phases and storm multipliers (`enso.py`), culvert and road-overtopping hydraulics and bridge rating codes (`structures.py`), flood depth, speed and hazard at buildings and roads (`exposure.py`), flood-frequency curves and historic-storm reruns (`history.py`), data credits printed under each figure (`credits.py`) |
| `scripts/` | Numbered steps, run in order |
| `data/processed/` | Small, cleaned data files |
| `docs/figures/` | Maps and charts the scripts produce, each with its data credits |
| `docs/DATA_SOURCES.md` | Every data source, its terms, and whether it may be copied here |

## Known limits

- The energy index is a ranking stand-in, not a physical quantity. It does not yet know about soil, bedrock, channel width, or vegetation.
- The 10 m terrain cannot see a culvert under a road embankment, so the model sometimes treats an embankment as a small dam. Slopes right at road crossings can be off.
- A culvert is matched to the largest channel within 20 m (capped at 10 km2). Where a road runs beside a stream, a small cross-drain can be wrongly credited with the stream's catchment. Treat the top of the culvert list as "check these", not as findings. Stage 6 flags the likely cases (`check_match` in `culvert_capacity.csv`).
- Very small catchments are less reliable: the one small gauged basin (0.34 sq mi) came out 59% too large.
- Streams entering from the north (Lackawaxen River, Middle Creek) start outside our terrain, so their catchments are marked `area_is_minimum`.

- PennDOT culvert data covers **state roads only**; township and private road culverts are missing.
- Culvert height (pipe diameter) and length are recorded for nearly all 2,524 pipes, but PennDOT's erosion rating is filled in for only 423 of them.
- The two long-record rain gauges stopped in 2000 and 2017, so recent years rely on NOAA's design-storm statistics rather than local readings.
- Daily rain totals hide short, intense bursts, which are what drive flash floods. Short-duration intensity comes from NOAA Atlas 14.
- No public dataset describes township and private road culverts. Stage 7 estimates them from state-road pipes of the same catchment size.

## License

Code (`floodrisk/`, `scripts/`): MIT. This project's own results and figures: CC BY-NC 4.0.
Third-party data keeps its providers' terms; one source (the HadISST Niño 3.4 series) is
**non-commercial only**. The Stage 7 building and road files are built from OpenStreetMap data
and are under the **ODbL** instead. Details in [LICENSE](LICENSE) and [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
