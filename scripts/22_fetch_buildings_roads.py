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
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import library, schema
from floodrisk.config import BBOX, OVERTURE_PINNED, PROCESSED, RAW, record_setting

RAW.mkdir(parents=True, exist_ok=True)
local = library.overture_local(BBOX, OVERTURE_PINNED)
if local:
    release, building_files, road_files = local
    source = {"buildings": building_files, "roads": road_files}
    print(f"Using the data library's copy of Overture {release}.")
else:
    release = library.overture_pick(OVERTURE_PINNED)
    fs = library.overture_fs()
    source = {}


def fetch(kind, out):
    columns = library.OVERTURE_COLUMNS[kind]
    if kind in source:
        t = pa.concat_tables([ds.dataset(p).to_table(filter=library.overture_filter(kind, BBOX), columns=columns)
                              for p in source[kind]])
        # A feature on the line between two cells is in both files: keep one
        first = pc.index_in(t["id"], pc.unique(t["id"])).to_pandas().drop_duplicates().index
        t = t.take(pa.array(first))
    else:
        t = library.overture_dataset(kind, release, fs).to_table(
            filter=library.overture_filter(kind, BBOX), columns=columns)
    pq.write_table(t, out, compression="zstd")
    print(f"  saved {t.num_rows:>6} {kind} -> {out}")
    return t


print(f"Building outlines (Overture {release})...")
fetch("buildings", RAW / "overture_buildings.parquet")
print("Roads...")
r = fetch("roads", RAW / "overture_roads.parquet")
record_setting("overture_release", release)
schema.record(PROCESSED, "roads", schema.conform("roads", r.select(["class"]).to_pylist()), r.num_rows)
print(pc.value_counts(r["class"]).to_pylist())
print("Done.")
