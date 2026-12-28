"""Step 3: download map features: streams, lakes, culverts, bridges, gauges.

All from public servers with guest access:
  - USGS National Hydrography Dataset: stream lines and lake outlines
  - bridges: the National Bridge Inventory (FHWA), every public road bridge over 20 ft;
    in the pilot, PennDOT open data instead, which adds every pipe under a state road
  - USGS Water Services: stream gauges (measured water flow)

There is no national record of road pipes. Outside the pilot, step 5 puts a culvert wherever a
mapped road (Overture, step 22) crosses a stream and no bridge is recorded.

Run:  python scripts/03_fetch_features.py
"""
import io
import math
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library, schema
from floodrisk.arcgis import query_layer, save_geojson
from floodrisk.bridges import fetch_nbi
from floodrisk.config import BBOX, NBI_YEAR, PILOT, PROCESSED, record_setting, STATE_DATA, STATES, TERRAIN_BBOX

OUT = PROCESSED
OUT.mkdir(parents=True, exist_ok=True)

NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer"
PENNDOT = "https://gis.penndot.pa.gov/arcgis/rest/services/opendata"


def save(source, collection, name):
    """Check a layer against floodrisk/schema.py, put it in the project's own format and save it."""
    collection, notes = schema.conform_features(source, collection)
    save_geojson(collection, OUT / name)
    schema.record(OUT, source, notes, len(collection["features"]))


print("Downloading streams and lakes (USGS)...")
# Big areas are fetched in tiles so the server does not time out (the pilot's box: 4 x 4 and 2 x 2)
span = max(BBOX[2] - BBOX[0], BBOX[3] - BBOX[1])
save("streams", library.nhd("NHDFlowline", BBOX) or
     query_layer(f"{NHD}/6", BBOX, tiles=max(4, math.ceil(span / 0.085 - 0.01))), "streams.geojson")
save("lakes", library.nhd("NHDWaterbody", BBOX) or
     query_layer(f"{NHD}/12", BBOX, tiles=max(2, math.ceil(span / 0.17 - 0.01))), "waterbodies.geojson")

if STATE_DATA == "penndot":
    print("Downloading culverts and bridges (PennDOT)...")
    for name, service, out in (("penndot_pipes", "rmspipe", "culverts"),
                               ("penndot_state_bridges", "pennsylvaniastatebridges", "bridges_state"),
                               ("penndot_local_bridges", "pennsylvanialocalbridges", "bridges_local")):
        save(name, library.layer(name, BBOX) or query_layer(f"{PENNDOT}/{service}/MapServer/0", BBOX), f"{out}.geojson")
else:
    print(f"Downloading bridges (National Bridge Inventory: {', '.join(STATES)})...")
    years = [NBI_YEAR] if NBI_YEAR else range(date.today().year, date.today().year - 4, -1)
    nbi, year = fetch_nbi(STATES, BBOX, years)
    nbi.to_csv(OUT / "bridges_nbi.csv", index=False)
    schema.record(OUT, "nbi", nbi.attrs.get("notes", []), len(nbi), show=False)      # (already shown)
    print(f"  saved {len(nbi):>5} bridges and large culverts (NBI {year}) -> {OUT / 'bridges_nbi.csv'}")
    if year != NBI_YEAR:
        record_setting("nbi_year", year)

print("Downloading stream gauge list (USGS)...")
# The pilot looked in its own box; elsewhere the whole terrain grid, so gauges just downstream count too
w, s, e, n = BBOX if PILOT else TERRAIN_BBOX
text = library.gauge_list("active", (w, s, e, n))
lines = [l for l in text.splitlines() if not l.startswith("#")]
if not lines:
    lines = ["agency_cd\tsite_no\tstation_nm\tdec_lat_va\tdec_long_va", "5s\t15s\t50s\t16s\t16s"]
gauges = pd.read_csv(io.StringIO("\n".join(lines[:1] + lines[2:])), sep="\t", dtype=str)
gauges = gauges[["site_no", "station_nm", "dec_lat_va", "dec_long_va"]]
gauges.columns = ["site_no", "name", "lat", "lon"]
gauges.to_csv(OUT / "stream_gauges.csv", index=False)
print(f"  saved {len(gauges):>5} gauges   -> {OUT/'stream_gauges.csv'}")
