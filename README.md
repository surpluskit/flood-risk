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
- [ ] **Stage 4: Volumes downstream.** Flood volumes added up along the network and into lakes; timing of the flood wave; rise in lake level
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
the hours the flood wave takes to arrive. Stage 4 adds that timing.

### Read these numbers with care

- **They are uncalibrated.** Nothing has been tuned against measured floods yet (Stage 8). Peak flows for the small streams look high to me for a "100-year flood"; treat them as an upper-side estimate until checked.
- **A 100-year storm is not a 100-year flood.** Flood size also depends on how wet the ground already is.
- **Soil assumption matters.** Many soils here are rated "C/D" (C if drained, D if not). The model takes D, the cautious choice, which raises runoff.
- **Peaks are not given for basins that respond slower than 10 hours** (the main creek below the lake): the method is not valid there. Those need Stage 4's flood routing.
- **Whiskers show rainfall uncertainty only**, not uncertainty in soils, land cover, or the method.

Results: `data/processed/reach_flows.csv` (every reach), `culvert_flows.csv` (every culvert),
`named_stream_peaks.csv`, `lake_inflow_summary.json`.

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
```

## Folder guide

| Folder | What's in it |
|---|---|
| `floodrisk/` | Reusable code: settings, download helper, and the water-routing maths (`hydro.py`), runoff maths (`runoff.py`), Curve Number table (`curve_numbers.py`) |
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
