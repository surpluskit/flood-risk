# Data sources: catalog and redistribution check

Reviewed 2026-12-14. This is a plain-language reading of each provider's published terms. It is
not legal advice.

**Why it matters here:** this repository is **public** and has **no license file**, so anything
in `data/processed/` and `docs/figures/` is being redistributed to anyone. `data/raw/` is
git-ignored and is re-downloaded by the scripts, so it is **not** redistributed.

## Summary

| Verdict | Sources |
|---|---|
| **Yes**: public domain (US federal government work) | NOAA GHCN-Daily, NOAA Atlas 14, NOAA CPC ONI, USGS 3DEP, USGS NHD, USGS NWIS (gauges, daily flows, peaks), USDA NRCS SSURGO, USACE and FHWA reference values |
| **Yes, with attribution** | ESA WorldCover 2021 (CC BY 4.0), PennDOT open data (credit PennDOT; no formal license published) |
| **Yes, but non-commercial only** | HadISST1 Niño 3.4 series (`enso_nino34_long.csv`), UK Crown copyright, Non-Commercial Government Licence |

**Decision (2026-12-14): the project is non-commercial.** On that basis every source may be kept
in the repo, HadISST included. The credit lines that ESA WorldCover, PennDOT and HadISST require
are now in the README's "Where the data comes from" section.

## Catalog

| # | Data | Provider and access point | Stored in repo | Terms | Copy to repo? |
|---|---|---|---|---|---|
| 1 | Daily rain, 3 local + 31 regional gauges | NOAA NCEI **GHCN-Daily**, via NOAA Open Data Dissemination on AWS (`noaa-ghcn-pds.s3.amazonaws.com`) | `daily_rain_*.csv`, `enso_yearly_rain_maxima.csv`, `enso_rain_stations.csv` (raw `data/raw/enso_rain/` not stored) | US government work, public domain. GHCN's **non-US** station data carries a WMO Resolution 40 no-commercial-redistribution condition. **All 31 stations used here are US** (`USC`/`USW`), so it does not apply. NOAA asks for a citation. | **Yes** |
| 2 | Design storm depths | NOAA NWS HDSC **Atlas 14** PFDS (`hdsc.nws.noaa.gov`) | `atlas14_tafton*.csv` | US government work, public domain. Cite NOAA Atlas 14, Volume 2. | **Yes** |
| 3 | Elevation, 1/3 arc-second (10 m) | **USGS 3DEP** via The National Map (`prd-tnm.s3.amazonaws.com`) | Not stored (`data/raw/dem.tif`); derived catchments, slopes and figures are | USGS products are public domain; USGS asks for a citation. | **Yes** (raw left out only for size) |
| 4 | Streams and water bodies | **USGS NHD** MapServer (`hydro.nationalmap.gov`) | `streams.geojson`, `waterbodies.geojson` | Public domain. | **Yes** |
| 5 | Stream gauge sites, daily flows, annual peaks | **USGS NWIS** Water Services and peak-flow file | `stream_gauges.csv`, `usgs_daily_flow_*.csv`, `usgs_annual_peaks.csv` | Public domain. Recent values may be **provisional** and can be revised. USGS asks that provisional data be labelled as such. | **Yes**: note the download date and that recent values may be provisional |
| 6 | Soil groups, layers, rock fragments, depth to bedrock | **USDA NRCS SSURGO** via Soil Data Access (`sdmdataaccess.sc.egov.usda.gov`) | `soil_mapunits.csv`, `soil_strength.csv` (rasters not stored) | US government work, public domain. | **Yes** |
| 7 | Land cover, 10 m, 2021 | **ESA WorldCover** v200, ESA/VITO, on AWS (`esa-worldcover.s3...`) | Raw raster not stored. **Derived** data are: `lakes.csv`, runoff, erosion and land-cover-based figures | **CC BY 4.0**. Free for any use, including commercial, **with attribution**. Required credit: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium". Cite the dataset as ESA WorldCover 10 m 2021 v200, doi:10.5281/zenodo.7254221. Note that changes were made. | **Yes, with attribution** (currently **missing**) |
| 8 | Culverts and pipes, state roads (RMS pipe layer) | **PennDOT** open data ArcGIS services (`gis.penndot.pa.gov/.../opendata`) | `culverts.geojson`, `culvert_*.csv` | Published openly for public use. No formal license was found on the service. The state's catalog entry for the PennDOT portal lists "Public Domain", and PennDOT's data-feed terms ask that PennDOT be credited as the source. | **Yes, with credit to PennDOT** |
| 9 | State and local bridges (with NBI ratings 61, 71, 113 and traffic counts) | **PennDOT** open data (as above) | `bridges_state.geojson`, `bridges_local.geojson`, `bridge_check.csv` | As row 8. These are the **publicly published** layers. PennDOT's full bridge inspection system (BMS3) is **restricted** and some inspection detail is confidential to the bridge owner. Nothing from BMS3 is used here. | **Yes, with credit**. Do not add data from BMS3 or inspection reports |
| 10 | Oceanic Niño Index, 1950 to today | **NOAA CPC** (`cpc.ncep.noaa.gov`) | `enso_oni.csv` | US government work, public domain. | **Yes** |
| 11 | Niño 3.4 SST anomaly, 1870 to today | **HadISST1.1** (UK Met Office Hadley Centre), index computed and served by **NOAA PSL** (`psl.noaa.gov/.../nino34.long.anom.data`) | `enso_nino34_long.csv`; also feeds `enso_years.csv`, `enso_*` results and figures 15 to 18 | The index is NOAA-computed, but it is derived from HadISST1, which is **UK Crown copyright under the Non-Commercial Government Licence**. The Met Office offers it free "for the purposes of private study and scientific research". Required: cite Rayner et al. (2003), give the Crown copyright credit line, and acknowledge `www.metoffice.gov.uk/hadobs`. NOAA PSL separately asks to be acknowledged. | **Yes for non-commercial use, with attribution. Not for commercial use** |
| 12 | Engineering constants (permissible shear, HDS-5 culvert coefficients) | USACE Fischenich (2001), FHWA HDS-5 (2012) | Values in `floodrisk/erosion.py`, `floodrisk/structures.py` | US government publications, public domain. | **Yes** |
| 13 | Published coefficients (Bieger et al. 2015; Yochum et al. 2017; Lane 1955; Grant 1997) | Journal articles | A few numbers in `floodrisk/config.py` | Numeric facts and thresholds quoted with citation. This is ordinary scholarly use, not copying of a dataset. Do not paste figures or tables from the papers. | **Yes** (as cited numbers) |

Everything listed was fetched anonymously from public endpoints. No source required an account
or a click-through agreement.

## Recommended actions

1. **Attributions: done in the README.** Still to do: add a short credit to the captions of the
   affected figures (land-cover-based maps and the El Niño figures 15 to 18). Exact text:
   - ESA: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021)
     processed by ESA WorldCover consortium. Licensed CC BY 4.0; reclassified to Curve Numbers
     and erosion classes for this project."
   - HadISST: "HadISST1 data © British Crown Copyright, Met Office, provided under a
     Non-Commercial Government Licence (www.metoffice.gov.uk/hadobs). Rayner, N.A. et al. (2003),
     J. Geophys. Res. 108(D14), 4407. Niño 3.4 index computed by NOAA PSL, Boulder, Colorado."
   - PennDOT: "Culvert and bridge data: Pennsylvania Department of Transportation open data."
2. **HadISST: kept, because the project is non-commercial.** Revisit this only if that changes
   (for example, if the tool is sold, or a consultancy runs it for paying clients). In that case
   switch to the public-domain **NOAA ERSST v5** Niño 3.4 series (1854 to today, also served by
   PSL and CPC), which removes the only non-commercial dependency.
3. **Add a LICENSE that matches the data.** Without one, others have no right to reuse the
   code. Whatever license you choose for the code, state that it does not cover `data/` and
   `docs/figures/`, which keep their providers' terms (this file). In particular, the HadISST-based
   files stay non-commercial even if the code is released under a permissive license.
4. **Label USGS provisional data.** In the README, give the date the flows and peaks were
   downloaded and note that recent values may be provisional.
5. **Keep PennDOT data to the public layers.** If later stages use bridge inspection reports or
   BMS3 extracts, keep those files out of the public repo.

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
