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
3. **What gives way**: culverts and bridges that are overwhelmed, road embankments likely to be overtopped and cut, channels likely to scour.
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
- [ ] **Stage 5: Erosive force.** Water depth, speed, and force on the channel vs. what each soil and material can resist
- [ ] **Stage 6: Structures.** Flow vs. culvert and bridge capacity; where roads are overtopped and embankments cut
- [ ] **Stage 7: Roads and houses at risk.** Buildings and road segments in the path of those failures, with a washout-risk score
- [ ] **Stage 8: Check against history.** Compare with recorded floods (1955, 2004, 2006) at the USGS gauges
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

- **They are uncalibrated.** Nothing has been tuned against measured floods yet (Stage 8). Peak flows for the small streams look high to me for a "100-year flood"; treat them as an upper-side estimate until checked.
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

- **Still uncalibrated.** Nothing has been tuned against measured floods (Stage 8). Peak flows remain on the high side: the routed 100-year peaks are within about 25% of Stage 3's, and Stage 3's already looked high.
- **A storm placement is a "what if", not a forecast.** The model says what happens if a storm of that size sits there. It does not say how likely that position is, and it does not model storms that move.
- **The storm sizes are my assumptions**, chosen as typical: a cell whose rain halves 5 km from its centre, a cluster that halves at 12 km. They are settings, and worth checking against local radar records.
- **Ponds and small lakes are simplified.** Each starts full and spills over an outlet assumed to be as wide as the stream below it. Real dams and outlets differ, so individual pond results (`lakes_routed.csv`) are rough; a few small ponds show unrealistic rises.
- **The main lake's surface is taken as fixed** at 5,299 acres (measured from the satellite land-cover map; Stage 3 used 5,457 acres from the USGS outline). A rising lake spreads, so large rises are somewhat overstated.
- **Valley shapes come from the 10 m terrain**, which cannot see the channel under the water line or small banks and berms.
- **Below the dam** the model shows only local runoff, since it holds all lake water back.

Results: `reach_routed.csv` and `culvert_routed.csv` (peak, time of peak and volume at every reach and
culvert), `lake_hourly.csv`, `lake_routing_summary.json`, `lake_inflow_by_stream.csv`, `lakes_routed.csv`,
`gauge_routed.csv` (for the Stage 8 check), `storm_placements.csv`, `storm_type_summary.json`.

## Where the data comes from

All sources are public and need no account.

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
```

## Folder guide

| Folder | What's in it |
|---|---|
| `floodrisk/` | Reusable code: settings, download helper, and the water-routing maths (`hydro.py`), runoff maths (`runoff.py`), Curve Number table (`curve_numbers.py`), storm timing and footprint (`storms.py`), flood routing through the network (`network.py`) |
| `scripts/` | Numbered steps, run in order |
| `data/processed/` | Small, cleaned data files |
| `docs/figures/` | Maps and charts the scripts produce |

## Known limits

- The energy index is a ranking stand-in, not a physical quantity. It does not yet know about soil, bedrock, channel width, or vegetation.
- The 10 m terrain cannot see a culvert under a road embankment, so the model sometimes treats an embankment as a small dam. Slopes right at road crossings can be off.
- A culvert is matched to the largest channel within 20 m (capped at 10 km2). Where a road runs beside a stream, a small cross-drain can be wrongly credited with the stream's catchment. Treat the top of the culvert list as "check these", not as findings.
- Very small catchments are less reliable: the one small gauged basin (0.34 sq mi) came out 59% too large.
- Streams entering from the north (Lackawaxen River, Middle Creek) start outside our terrain, so their catchments are marked `area_is_minimum`.

- PennDOT culvert data covers **state roads only**; township and private road culverts are missing.
- Culvert height (pipe diameter) and length are recorded for nearly all 2,524 pipes, but PennDOT's erosion rating is filled in for only 423 of them.
- The two long-record rain gauges stopped in 2000 and 2017, so recent years rely on NOAA's design-storm statistics rather than local readings.
- Daily rain totals hide short, intense bursts, which are what drive flash floods. Short-duration intensity comes from NOAA Atlas 14.
