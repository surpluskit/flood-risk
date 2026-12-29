# Locales: running the model for any area (Stage 10)

Each file here describes one study area. The whole pipeline reads its settings from the file
named by the `FLOODRISK_LOCALE` environment variable (a name here, or a path to a `.toml`
file). Without it, the pilot (`wallenpaupack.toml`) is used.

| File | Area | Data |
|---|---|---|
| `wallenpaupack.toml` | Lake Wallenpaupack, Pennsylvania (the pilot) | National data, plus PennDOT's culvert and bridge records |
| `ludlow.toml` | Ludlow, Vermont (upper Black River) | National data only |
| `meadowbrook.toml` | Meadowbrook Road, Tafton, Pennsylvania (the pilot's region, centred on one road) | National data, plus PennDOT's culvert and bridge records |

## Run a new area

In PA, NY, NJ or CT, `python scripts/new_area.py "Town" NY` writes the settings file for you (and the
menu in [`docs/RUN_ON_YOUR_PC.md`](../docs/RUN_ON_YOUR_PC.md) does all of this by double-click).
Anywhere in the US, by hand:

1. Copy `ludlow.toml` to `locales/<name>.toml` and set the first block:

   ```toml
   name = "<name>"                                 # folder names: letters, digits, _ or -
   place = "Ludlow, Vermont"                       # in titles and the report
   place_long = "Ludlow, Vermont (upper Black River, Windsor County)"
   bbox = [-72.84, 43.33, -72.58, 43.50]           # west, south, east, north (degrees)
   reference_point = { name = "Ludlow", state = "VT", lon = -72.6995, lat = 43.3962 }
   ```

   Keep the box to about the pilot's size (0.3 by 0.2 degrees, roughly 25 by 25 km): run time
   and memory grow with its area.

2. Run everything:

   ```bash
   python scripts/run_locale.py <name>
   ```

   It takes one to three hours. Results go to `data/locales/<name>/processed/`, figures to
   `docs/locales/<name>/figures/`, and the map, report and storm animation (flat and 3D) to `docs/locales/<name>/`. Downloads go
   to `data/locales/<name>/raw/`, which is not stored on GitHub. If a step fails, fix it and
   carry on with `--resume`, or from a chosen step with `--from <step>` (add `--pass second` for the calibrated pass).

## What step 00 works out

Only the first block is needed. `scripts/00_setup_locale.py` fills in the rest from national
data and saves it as `data/locales/<name>/processed/locale_settings.json`:

| Setting | How |
|---|---|
| `states` | The states of the HUC-12 units (USGS Watershed Boundary Dataset) in the box |
| `terrain_bbox` | A box round every HUC-12 unit that drains into the area, so catchments are whole (at most 1.5 degrees on a side) |
| `utm` | The NAD83 UTM zone of the area's centre |
| `main_lake` | The largest named lake or reservoir in the box (USGS NHD) |
| `rain_stations` | The 3 NOAA GHCN-Daily rain gauges within 30 km of the reference point with the longest records (30 years or more) |
| `history_bbox`, `history_below_dam` | The gauges used to check the model (Stage 8), and those whose floods USGS mostly flags as changed by dams |
| `enso_flow_gauges` | The 3 longest natural stream-gauge records with daily flows (El Niño and La Niña, Stage 5) |
| `history_events` | Up to 3 of the biggest rain floods (May to November, 1950 on) felt at most gauges, one per year, with the days of rain that made each |
| check gauge | A gauge whose whole catchment is in the model, with 15 or more years of floods and a rain gauge within 15 km (step 26; `check_gauge.json`) |

Any of these can be fixed by hand in a `[derived]` table in the locale file (see
`wallenpaupack.toml`). The file can also take `main_lake`, `main_lake_operator`, a
`[calibration]` table (to skip fitting), `[figures]` and `[notes]` (wording on the Stage 8 charts).

## National data only

Everything an area needs comes from national datasets, the same everywhere in the US: USGS
3DEP elevation, NHD streams and lakes, WBD watersheds, NWIS stream gauges; NOAA Atlas 14 design
storms and GHCN-Daily rain gauges; USDA SSURGO soils; ESA WorldCover land cover; Overture Maps
buildings and roads; NOAA's El Niño indices; and FHWA's National Bridge Inventory (read from
the US DOT's National Transportation Atlas Database, June 2025). FEMA's flood maps are used only to
check the result (step 35). `python scripts/check_feeds.py` tests that every source is up and current.

Two things differ from the pilot, which used PennDOT's records:

- **Culverts.** There is no national culvert inventory. A culvert is placed wherever a mapped
  road crosses a modelled stream draining up to 10 km² (about 4 sq mi) and no bridge is
  there. Its size is the one a designer would choose: the smallest standard pipe (or box) that
  passes the design flood with the water no deeper than 1.2 pipe heights at the inlet. The
  design flood is the 100-year for motorways, 50-year for trunk and primary roads, 25-year for
  secondary and tertiary roads, and 10-year for every other road (typical state DOT practice),
  from the model's calibrated flows. Pipe material and length are assumed. Every culvert result is
  therefore marked as resting on an assumed size: it shows where a flood is bigger than what
  roads are usually built for, not what a real pipe does.
- **Bridges.** From the National Bridge Inventory (bridges over 20 ft), with the same inspection
  ratings the pilot read from PennDOT's copy: waterway adequacy (item 71), scour (113) and
  channel condition (61).

NOAA Atlas 14 does not cover a few north-western states (Idaho, Montana, Oregon, Washington and
Wyoming). Step 01 stops there: those areas need another source of design storms.

## The data library

`python scripts/download_library.py` keeps the source data for whole states (PA, NY, NJ and CT) in
`data/library/`, which is not stored on GitHub. The fetch steps look there first and go online only for
what is missing. Without it nothing changes: each area downloads what it needs. `floodrisk/library.py`
explains how it is filed.

It also outlives Overture's releases: only the last two or so stay online.

River gauges come from USGS's Water Data API (`api.waterdata.usgs.gov`), read by `floodrisk/usgs.py`. It
replaces the services USGS switches off in February 2027 ([USGS notice](https://waterdata.usgs.gov/blog/api-waterservices-decom)).
USGS limits how many requests an address may make in an hour; the steps wait when told to. A free key from
USGS raises the limit: put it in the `USGS_API_KEY` environment variable. It is optional. Some floods and notes
on floods did not make it into the new service, so `data/usgs_peaks_saved.csv` keeps them for the four states
and their neighbours. They are used only where the new service has nothing.
