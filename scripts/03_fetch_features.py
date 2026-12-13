"""Step 3: download map features: streams, lakes, culverts, bridges, gauges.

All from public servers with guest access:
  - USGS National Hydrography Dataset: stream lines and lake outlines
  - PennDOT open data: drainage pipes/culverts and bridges on public roads
  - USGS Water Services: stream gauges (measured water flow)

Run:  python scripts/03_fetch_features.py
"""
import io
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.arcgis import query_layer, save_geojson
from floodrisk.config import BBOX

OUT = Path("data/processed")
OUT.mkdir(parents=True, exist_ok=True)

NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer"
PENNDOT = "https://gis.penndot.pa.gov/arcgis/rest/services/opendata"

print("Downloading streams and lakes (USGS)...")
save_geojson(query_layer(f"{NHD}/6", BBOX, tiles=4), OUT / "streams.geojson")
save_geojson(query_layer(f"{NHD}/12", BBOX, tiles=2), OUT / "waterbodies.geojson")

print("Downloading culverts and bridges (PennDOT)...")
save_geojson(query_layer(f"{PENNDOT}/rmspipe/MapServer/0", BBOX), OUT / "culverts.geojson")
save_geojson(query_layer(f"{PENNDOT}/pennsylvaniastatebridges/MapServer/0", BBOX),
             OUT / "bridges_state.geojson")
save_geojson(query_layer(f"{PENNDOT}/pennsylvanialocalbridges/MapServer/0", BBOX),
             OUT / "bridges_local.geojson")

print("Downloading stream gauge list (USGS)...")
w, s, e, n = BBOX
r = requests.get("https://waterservices.usgs.gov/nwis/site/", timeout=120, params={
    "format": "rdb", "bBox": f"{w},{s},{e},{n}", "siteType": "ST,LK",
    "hasDataTypeCd": "dv,iv,pk"})
lines = [l for l in r.text.splitlines() if not l.startswith("#")]
gauges = pd.read_csv(io.StringIO("\n".join(lines[:1] + lines[2:])), sep="\t", dtype=str)
gauges = gauges[["site_no", "station_nm", "dec_lat_va", "dec_long_va"]]
gauges.columns = ["site_no", "name", "lat", "lon"]
gauges.to_csv(OUT / "stream_gauges.csv", index=False)
print(f"  saved {len(gauges):>5} gauges   -> {OUT/'stream_gauges.csv'}")
