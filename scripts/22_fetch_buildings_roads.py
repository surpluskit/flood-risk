"""Step 22 (Stage 7): download buildings, roads and FEMA's flood zones for the study area.

Sources, all public and needing no account:
  - BUILDINGS: Overture Maps Foundation, "buildings" theme. One national
    footprint layer built from OpenStreetMap, Microsoft's and Google's
    footprints traced from aerial photos. Every building, not only houses.
  - ROADS: Overture Maps, "transportation" theme (from OpenStreetMap). Unlike
    PennDOT's data it has township, private and forest roads and driveways.
  - FLOOD ZONES: FEMA's National Flood Hazard Layer (the official flood maps,
    "FIRMs"). Used only as an independent check on Stage 7, never as an input.

Overture publishes as GeoParquet files on Amazon S3. pyarrow reads only the
row groups whose bounding boxes touch the study rectangle, so the whole
country is never downloaded.

Run:  python scripts/22_fetch_buildings_roads.py      (a few minutes)
"""
import sys
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.fs as pfs
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.arcgis import query_layer, save_geojson
from floodrisk.config import BBOX, OVERTURE_RELEASE

RAW, OUT = Path("data/raw"), Path("data/processed")
RAW.mkdir(parents=True, exist_ok=True)
S3 = f"overturemaps-us-west-2/release/{OVERTURE_RELEASE}"
FEMA = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
W, S, E, N = BBOX
s3 = pfs.S3FileSystem(anonymous=True, region="us-west-2")
IN_BOX = ((pc.field("bbox", "xmin") <= E) & (pc.field("bbox", "xmax") >= W)
          & (pc.field("bbox", "ymin") <= N) & (pc.field("bbox", "ymax") >= S))


def fetch(path, columns, extra_filter=None):
    """Rows of one Overture layer inside the study rectangle, as a list of dicts with a shapely geometry."""
    data = ds.dataset(f"{S3}/{path}", filesystem=s3, format="parquet")
    flt = IN_BOX if extra_filter is None else IN_BOX & extra_filter
    table = data.to_table(columns=columns + ["geometry"], filter=flt)
    geoms = shapely.from_wkb(table.column("geometry").to_numpy(zero_copy_only=False))
    rows = table.drop(["geometry"]).to_pylist()
    return rows, geoms


def save(rows, geoms, path):
    feats = [{"type": "Feature", "geometry": shapely.geometry.mapping(g), "properties": r}
             for r, g in zip(rows, geoms)]
    save_geojson({"type": "FeatureCollection", "features": feats}, path)


print(f"Downloading building footprints (Overture {OVERTURE_RELEASE})...")
rows, geoms = fetch("theme=buildings/type=building/", ["id", "subtype", "class", "height", "num_floors", "sources"])
for r in rows:
    src = r.pop("sources") or [{}]
    r["source"] = src[0].get("dataset")
save(rows, geoms, RAW / "buildings.geojson")

print(f"Downloading roads (Overture {OVERTURE_RELEASE})...")
rows, geoms = fetch("theme=transportation/type=segment/", ["id", "class", "subclass", "names", "road_flags"],
                    pc.field("subtype") == "road")
for r in rows:
    r["name"] = (r.pop("names") or {}).get("primary")
    # Parts of the segment that are a bridge, as [start, end] fractions of its length
    r["bridge_parts"] = [f.get("between") or [0.0, 1.0] for f in (r.pop("road_flags") or [])
                         if "is_bridge" in (f.get("values") or [])]
save(rows, geoms, OUT / "roads.geojson")

print("Downloading FEMA flood zones (National Flood Hazard Layer)...")
save_geojson(query_layer(f"{FEMA}/28", BBOX, tiles=3, page_size=1000), RAW / "fema_flood_zones.geojson")
print("Done.")
