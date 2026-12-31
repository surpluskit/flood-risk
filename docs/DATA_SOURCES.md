# Data sources: catalog and redistribution check

Reviewed 2026-12-14. This is a plain-language reading of each provider's published terms. It is
not legal advice.

**Why it matters here:** this repository is **public**, so anything
in `data/processed/` and `docs/figures/` is being redistributed to anyone. `data/raw/` is
git-ignored and is re-downloaded by the scripts, so it is **not** redistributed.

## Summary

| Verdict | Sources |
|---|---|
| **Yes**: public domain (US federal government work) | NOAA GHCN-Daily, NOAA Atlas 14, NOAA CPC ONI, USGS 3DEP, USGS NHD, USGS WBD, USGS NWIS (gauges, daily flows, peaks), USDA NRCS SSURGO, FHWA National Bridge Inventory (Stage 10), FEMA National Flood Hazard Layer, USACE and FHWA reference values |
| **Yes, with attribution** | ESA WorldCover 2021 (CC BY 4.0), PennDOT open data (credit PennDOT; no formal license published) |
| **Yes, under ODbL (share-alike)** | OpenStreetMap-based buildings and roads via Overture Maps (Stage 7 files, and the building and road data inside the Stage 9 map) |
| **Yes, but non-commercial only** | HadISST1 Niño 3.4 series (`enso_nino34_long.csv`), UK Crown copyright, Non-Commercial Government Licence |

**Decision (2026-12-14): the project is non-commercial.** On that basis every source may be kept
in the repo, HadISST included. Credits, a license and the USGS labelling are now in place (see
"Actions taken").

## Catalog

| # | Data | Provider and access point | Stored in repo | Terms | Copy to repo? |
|---|---|---|---|---|---|
| 1 | Daily rain, 3 local + 31 regional gauges; 28 gauges during the 1955, 2004 and 2006 floods (Stage 8); daily snow depth at 91 stations (calibration) | NOAA NCEI **GHCN-Daily**, via NOAA Open Data Dissemination on AWS (`noaa-ghcn-pds.s3.amazonaws.com`) | `daily_rain_*.csv`, `enso_yearly_rain_maxima.csv`, `enso_rain_stations.csv`, `history_rain*.csv`, `historic_rain.csv`, `snow_stations.csv`, `flood_types.csv` (raw `data/raw/enso_rain/`, `data/raw/ghcn_snow/` not stored) | US government work, public domain. GHCN's **non-US** station data carries a WMO Resolution 40 no-commercial-redistribution condition. **All stations used here are US** (`USC`/`USW`, and CoCoRaHS `US1` in Stage 8), so it does not apply. NOAA asks for a citation. | **Yes** |
| 2 | Design storm depths | NOAA NWS HDSC **Atlas 14** PFDS (`hdsc.nws.noaa.gov`) | `atlas14_tafton*.csv` | US government work, public domain. Cite NOAA Atlas 14, Volume 2. | **Yes** |
| 3 | Elevation, 1/3 arc-second (10 m) | **USGS 3DEP** via The National Map (`prd-tnm.s3.amazonaws.com`) | Not stored (`data/raw/dem.tif`); derived catchments, slopes and figures are | USGS products are public domain; USGS asks for a citation. | **Yes** (raw left out only for size) |
| 4 | Streams and water bodies | **USGS NHD** MapServer (`hydro.nationalmap.gov`) | `streams.geojson`, `waterbodies.geojson` | Public domain. | **Yes** |
| 5 | Stream gauge sites, daily flows, annual peaks | **USGS Water Data API** (`api.waterdata.usgs.gov`), plus `data/usgs_peaks_saved.csv`: 555 floods, or notes on floods, that USGS's older service had and this one lacks | `stream_gauges.csv`, `usgs_daily_flow_*.csv`, `usgs_annual_peaks.csv`; Stage 8: `history_gauges.csv`, `history_peaks.csv`, `history_daily_flow.csv` (downloaded 2026-12-14) | Public domain. Recent values may be **provisional** and can be revised. USGS asks that provisional data be labelled as such. | **Yes**: note the download date and that recent values may be provisional |
| 6 | Soil groups, layers, rock fragments, depth to bedrock | **USDA NRCS SSURGO** via Soil Data Access (`sdmdataaccess.sc.egov.usda.gov`) | `soil_mapunits.csv`, `soil_strength.csv` (rasters not stored) | US government work, public domain. | **Yes** |
| 7 | Land cover, 10 m, 2021 | **ESA WorldCover** v200, ESA/VITO, on AWS (`esa-worldcover.s3...`) | Raw raster not stored. **Derived** data are: `lakes.csv`, runoff, erosion and land-cover-based figures | **CC BY 4.0**. Free for any use, including commercial, **with attribution**. Required credit: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium". Cite the dataset as ESA WorldCover 10 m 2021 v200, doi:10.5281/zenodo.7254221. Note that changes were made. | **Yes, with attribution** (credited in README and figures) |
| 8 | Culverts and pipes, state roads (RMS pipe layer) | **PennDOT** open data ArcGIS services (`gis.penndot.pa.gov/.../opendata`) | `culverts.geojson`, `culvert_*.csv` | Published openly for public use. No formal license was found on the service. The state's catalog entry for the PennDOT portal lists "Public Domain", and PennDOT's data-feed terms ask that PennDOT be credited as the source. | **Yes, with credit to PennDOT** |
| 9 | State and local bridges (with NBI ratings 61, 71, 113 and traffic counts) | **PennDOT** open data (as above) | `bridges_state.geojson`, `bridges_local.geojson`, `bridge_check.csv` | As row 8. These are the **publicly published** layers. PennDOT's full bridge inspection system (BMS3) is **restricted** and some inspection detail is confidential to the bridge owner. Nothing from BMS3 is used here. | **Yes, with credit**. Do not add data from BMS3 or inspection reports |
| 10 | Oceanic Niño Index, 1950 to today | **NOAA CPC** (`cpc.ncep.noaa.gov`) | `enso_oni.csv` | US government work, public domain. | **Yes** |
| 11 | Niño 3.4 SST anomaly, 1870 to today | **HadISST1.1** (UK Met Office Hadley Centre), index computed and served by **NOAA PSL** (`psl.noaa.gov/.../nino34.long.anom.data`) | `enso_nino34_long.csv`; also feeds `enso_years.csv`, `enso_*` results and figures 15 to 18 | The index is NOAA-computed, but it is derived from HadISST1, which is **UK Crown copyright under the Non-Commercial Government Licence**. The Met Office offers it free "for the purposes of private study and scientific research". Required: cite Rayner et al. (2003), give the Crown copyright credit line, and acknowledge `www.metoffice.gov.uk/hadobs`. NOAA PSL separately asks to be acknowledged. | **Yes for non-commercial use, with attribution. Not for commercial use** |
| 12 | Engineering constants (permissible shear, HDS-5 culvert coefficients) | USACE Fischenich (2001), FHWA HDS-5 (2012) | Values in `floodrisk/erosion.py`, `floodrisk/structures.py` | US government publications, public domain. | **Yes** |
| 13 | Published coefficients (Bieger et al. 2015; Yochum et al. 2017; Lane 1955; Grant 1997; AIDR 2017 Guideline 7-3 flood hazard thresholds) | Journal articles | A few numbers in `floodrisk/config.py` | Numeric facts and thresholds quoted with citation. This is ordinary scholarly use, not copying of a dataset. Do not paste figures or tables from the papers. | **Yes** (as cited numbers) |
| 14 | Building outlines; all roads and junctions (Stage 7) | **Overture Maps Foundation** release in `floodrisk/config.py`, on AWS (`overturemaps-us-west-2`) | Raw not stored (`data/raw/overture_*.parquet`). **Derived** files are: `building_risk.csv`, `road_risk.csv`, `road_crossings.csv`, `hot_spots.csv`, `exposure_summary.json`; figures 22 to 24 | Roads and most buildings come from **OpenStreetMap, ODbL 1.0**; other building outlines (Microsoft, Google) come under permissive terms (CDLA-Permissive 2.0 / ODbL as Overture redistributes them). ODbL requires the credit "© OpenStreetMap contributors" and is **share-alike**: a database built from it that is shared publicly must itself be offered under ODbL. Figures are "produced works" and need only the credit. | **Yes, under ODbL**: the derived files are licensed ODbL in LICENSE, not CC BY-NC |
| 15 | Background maps in the planner's map (Stage 9) | **USGS The National Map** base maps (`basemap.nationalmap.gov`, topographic and aerial photo); **OpenStreetMap** standard tiles (`tile.openstreetmap.org`) | **Not stored.** The viewer's browser fetches them live when the map is opened | USGS base maps are public domain. OpenStreetMap tiles are © OpenStreetMap contributors (ODbL data); the OSM tile usage policy allows light, interactive use with the credit shown, and forbids bulk downloading. The map shows both credits. | **Not copied** (fetched by the browser) |
| 16 | Map library (Stage 9) | **Leaflet 1.9.4**, from the npm registry (`registry.npmjs.org`), checked against a pinned SHA-256 | Inside `docs/map/index.html` (the package is cached in `data/raw/leaflet/`, not stored) | BSD 2-Clause: may be redistributed with its copyright notice and licence, which the page keeps. | **Yes**, with its licence |
| 17 | Bridges and large culverts with inspection ratings (items 61, 62, 71, 113), every area but the pilot (Stage 10) | **FHWA National Bridge Inventory**, NBI of June 20, 2025, as published in the US DOT/BTS **National Transportation Atlas Database** (`services.arcgis.com/xOi1kZaI0eWDREZv`). Back-ups: its June 15, 2023 copy (`geo.dot.gov`, the one the Ludlow results used), then FHWA's own delimited files (`www.fhwa.dot.gov/bridge/nbi/`) | `data/locales/<name>/processed/bridges_nbi.csv`, `bridge_check.csv` | US government work, public domain. The NBI is the public bridge inventory; the detailed inspection reports behind it are held by the bridge owners and are not used. | **Yes** |
| 18 | Watershed units (HUC-12), to size the terrain for a new area (Stage 10) | **USGS Watershed Boundary Dataset** MapServer (`hydro.nationalmap.gov`) | Only the derived box, in `locale_settings.json` | Public domain. | **Yes** |
| 19 | Official flood zones, to check the model against (step 35) | **FEMA National Flood Hazard Layer** (`hazards.fema.gov`) | Zones not stored (`data/raw/fema_zones.geojson`); derived: `fema_check.csv`, `fema_summary.json`, figure 30 | US government work, public domain. FEMA's own maps are the official ones; this comparison is not a flood zone determination. | **Yes** |

**Other areas (Stage 10)** use the same national sources as rows 1 to 7, 10, 11 and 14 to 16, plus
rows 17 to 19, and no state data. Rows 8 and 9 (PennDOT) are used for the pilot only. Their
culverts are not data at all: they are placed where mapped roads cross modelled streams and
sized by a design rule (see `locales/README.md`).

Everything listed was fetched anonymously from public endpoints. No source required an account
or a click-through agreement.

## Actions taken (2026-12-14)

1. **Attributions.** The required credits for ESA WorldCover, HadISST and PennDOT are in the
   README ("Where the data comes from"). Every figure in `docs/figures/` now has a strip at the
   bottom crediting the sources it draws on. The strip is added by `floodrisk/credits.py`
   (`save_figure`), which every figure script uses, so regenerated figures keep their credits.
   `scripts/25_add_figure_credits.py` adds a strip to any figure that lacks one and skips figures
   that already have one. The figure contents themselves are unchanged.
2. **HadISST kept**, because the project is non-commercial. If that ever changes (for example,
   the tool is sold, or a consultancy runs it for paying clients), switch to the public-domain
   **NOAA ERSST v5** Niño 3.4 series (1854 to today, served by PSL and CPC). That removes the
   only non-commercial dependency.
3. **LICENSE added.** The code is MIT. The project's own results and figures are
   CC BY-NC 4.0, which matches the non-commercial HadISST terms and passes on ESA's
   attribution requirement. Third-party data keeps its providers' terms. To make the whole repo
   non-commercial, or to release the outputs more freely, change the LICENSE; the HadISST-based
   files must stay non-commercial either way.
4. **USGS provisional data labelled.** The README gives the download dates (gauges 2026-12-13;
   flows and peaks 2026-12-14, data to 2026-12-13) and notes that recent values are provisional.
5. **Stage 7 (added when Stage 7 was merged).** Buildings and roads from Overture Maps are
   credited on figures 22 to 24 and in the README. Because OpenStreetMap's ODbL is share-alike,
   the five Stage 7 data files are licensed under ODbL in LICENSE rather than CC BY-NC.
   Overture's per-source terms were taken from the Stage 7 script and Overture's general
   documentation, not re-read live; check https://docs.overturemaps.org/attribution/ before any
   commercial use.
6. **Ongoing rule: PennDOT data stays to the public layers.** If later stages use bridge
   inspection reports or BMS3 extracts, keep those files out of the public repo.

## Where the terms come from

- ESA WorldCover license and credit line: https://worldcover2021.esa.int/download ;
  https://registry.opendata.aws/esa-worldcover-vito/
- HadISST1 terms: https://www.metoffice.gov.uk/hadobs/hadisst/terms_and_conditions.html ;
  https://www.metoffice.gov.uk/hadobs/hadisst/
- NOAA PSL Niño 3.4 (HadISST1.1): https://psl.noaa.gov/data/timeseries/month/Nino34/
- GHCN-Daily non-US restriction (WMO Resolution 40): GHCN-Daily documentation (NCEI)
- USGS public domain and provisional data: https://www.usgs.gov/faqs/what-usgs-policy-release-scientific-data-are-any-usgs-products-restricted ;
  https://waterdata.usgs.gov/provisional-data-statement/
- PennDOT: https://data.pa.gov/Geospatial-Data/Department-of-Transportation-PennDOT-Open-Data-Por/snxf-fzkx ;
  https://www.pa.gov/services/penndot/request-access-to-transportation-related-data-feeds ;
  PennDOT "Confidentiality and Security of Bridge Information" (2026)

**Not checked live:** the Met Office, NOAA PSL and PennDOT GIS hosts were blocked from this
environment. Their terms come from search results that quote those pages, not from reading the
pages directly. Confirm on the pages themselves before relying on them for a commercial decision.

## When a source changes its columns or categories

Each source's fields are listed once, in `floodrisk/schema.py`, with their units, the categories the model
knows and any other names a source has used for them. Data is checked against that list as it arrives:

| What changed | What happens |
|---|---|
| A column the model needs is missing, or mostly blank or unreadable | The run stops and names it |
| An optional column is missing | A note; the run carries on without it |
| A category the model does not know | A note; it is treated as "not rated" or "other" |
| A new column | Kept, not used |

Notes are shown during the run and saved in the area's `data_format.json`. (Notes on bridges read from the data
library are in the download's log instead.) *Check the online data sources* in the menu checks the map layers' columns
without running anything.

To follow a renamed column, first check that it means the same thing. Then add the new name to that field's `also` in
`floodrisk/schema.py`, keep the old name, and add a sample of the new data in `tests/samples`.

Not covered by the list: stream gauges (`floodrisk/usgs.py`) stop the run if a column is gone, but skip a
note on a flood that they do not know without saying so. Land cover is a fixed 2021 edition.

**Before saving a change to the code:**

1. Run the tests: `python -m unittest discover -s tests` (see `tests/README.md`).
2. If it could change results, run an area before and after, then compare: `python scripts/compare_results.py --folders OLD NEW`.
   Compare two fresh runs, not a fresh run with old saved results: the sources themselves change over time.
