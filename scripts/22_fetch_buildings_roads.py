"""Step 22 (Stage 7): download every building outline and every road in the study area.

Source: Overture Maps Foundation, a free national (in fact worldwide) map
published as open files on Amazon S3. No account is needed.
  - Buildings: outlines merged from OpenStreetMap, Microsoft and Google
    (traced from aerial photos), so rural houses are covered, not just towns.
  - Roads: every road, including township, private and forest roads, with
    the junctions ("connectors") that join them. PennDOT's data (Stage 6)
    covers state roads only.
Licences: buildings ODbL and CDLA-Permissive; roads ODbL (OpenStreetMap).

Files go to data/raw/ (re-downloaded, not stored on GitHub).

Run:  python scripts/22_fetch_buildings_roads.py     (about two minutes)
"""
import os
import sys
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.fs as pfs
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import BBOX, OVERTURE_RELEASE

RAW = Path("data/raw")
RAW.mkdir(parents=True, exist_ok=True)
BUCKET = f"overturemaps-us-west-2/release/{OVERTURE_RELEASE}"

# Anonymous access. If this computer reaches the internet through a proxy, use it.
opts = dict(anonymous=True, region="us-west-2")
proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
if proxy:
    opts["proxy_options"] = proxy
for ca in (os.environ.get("SSL_CERT_FILE"), os.environ.get("REQUESTS_CA_BUNDLE")):
    if ca and Path(ca).exists():
        opts["tls_ca_file_path"] = ca
        break
fs = pfs.S3FileSystem(**opts)

west, south, east, north = BBOX
in_box = ((ds.field("bbox", "xmin") < east) & (ds.field("bbox", "xmax") > west) &
          (ds.field("bbox", "ymin") < north) & (ds.field("bbox", "ymax") > south))


def fetch(theme, kind, columns, extra=None, out=None):
    d = ds.dataset(f"{BUCKET}/theme={theme}/type={kind}/", filesystem=fs, format="parquet")
    t = d.to_table(filter=in_box if extra is None else in_box & extra, columns=columns)
    pq.write_table(t, out, compression="zstd")
    print(f"  saved {t.num_rows:>6} {kind}s -> {out}")
    return t


print(f"Downloading building outlines (Overture {OVERTURE_RELEASE})...")
b = fetch("buildings", "building", ["id", "subtype", "class", "height", "num_floors", "geometry", "bbox"],
          out=RAW / "overture_buildings.parquet")

print("Downloading roads...")
r = fetch("transportation", "segment", ["id", "subtype", "class", "names", "connectors", "road_flags",
                                        "road_surface", "routes", "geometry"],
          extra=ds.field("subtype") == "road", out=RAW / "overture_roads.parquet")
print(pc.value_counts(r["class"]).to_pylist())
print("Done.")
