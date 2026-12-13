# Flood Risk: Lake Wallenpaupack

A personal research project that models **flash-flood and erosion risk** on the
small streams, brooks, and road crossings around Lake Wallenpaupack (Tafton, PA;
Pike and Wayne counties).

> **Screening tool only.** This shows *where* risk looks highest and *why*.
> It is not an engineering study and must not be used on its own for safety or
> construction decisions.

## The idea in one picture

```
 RAIN  ->  TERRAIN  ->  RUNOFF  ->  CHANNEL FLOW  ->  EROSION  ->  STRUCTURES
 how much   where it     how much    how deep and      can the      does the flow
 and how    collects     runs off    how fast          bed resist   exceed what the
 fast                    the soil                      it?          culvert can carry?
```

## Progress

- [x] **Stage 1: Data.** Rain history, design storms, terrain, streams, culverts, bridges, gauges
- [ ] **Stage 2: Catchments.** Work out which land drains to each stream and crossing
- [ ] **Stage 3: Runoff and flow.** Rain-to-runoff (SCS Curve Number) and channel flow (Manning's equation)
- [ ] **Stage 4: Erosion.** Water force on the stream bed vs. what each soil type can resist
- [ ] **Stage 5: Structures.** Peak flow vs. culvert and bridge capacity
- [ ] **Stage 6: Risk map.** An interactive map on the web

## Stage 1 results

### The study area
![Study area map](docs/figures/01_study_area.png)

### Rain history
![Rain history](docs/figures/02_rain_history.png)

### Design storms
![Design storms](docs/figures/03_design_storms.png)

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

## How to run it

```bash
pip install -r requirements.txt
python scripts/01_fetch_rain.py
python scripts/02_fetch_terrain.py
python scripts/03_fetch_features.py
python scripts/04_make_figures.py
```

## Folder guide

| Folder | What's in it |
|---|---|
| `floodrisk/` | Reusable code: settings and helpers |
| `scripts/` | Numbered steps, run in order |
| `data/processed/` | Small, cleaned data files |
| `docs/figures/` | Maps and charts the scripts produce |

## Known limits

- PennDOT culvert data covers **state roads only**; township and private road culverts are missing.
- Culvert height (pipe diameter) and length are recorded for nearly all 2,524 pipes, but PennDOT's erosion rating is filled in for only 423 of them.
- The two long-record rain gauges stopped in 2000 and 2017, so recent years rely on NOAA's design-storm statistics rather than local readings.
- Daily rain totals hide short, intense bursts, which are what drive flash floods. Short-duration intensity comes from NOAA Atlas 14.
