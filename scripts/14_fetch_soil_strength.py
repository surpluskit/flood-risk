"""Step 14 (Stage 5): what the ground along the streams is made of, and how much force it can take.

For every soil in the USDA soil survey (SSURGO) this asks for its layers:
texture, sand and clay, how much is stones and gravel, and how deep the
bedrock is. Each soil is put in one material class with a "permissible
force" (the force at which it starts to wash away), from the US Army Corps
of Engineers table (see floodrisk/erosion.py). The result is a grid of
material classes that lines up with the terrain.

Needs data/raw/soil_mukey.tif from step 7.
Run:  python scripts/14_fetch_soil_strength.py     (a minute)
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import PROCESSED, RAW
from floodrisk.erosion import SOIL_MATERIALS, UNKNOWN_MATERIAL, classify_soil

RAW, OUT = RAW, PROCESSED
SDA = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"


def soil_query(sql):
    for attempt in range(5):
        try:
            r = requests.post(SDA, json={"format": "JSON", "query": sql}, timeout=300)
            r.raise_for_status()
            return r.json().get("Table", [])
        except Exception:
            if attempt == 4:
                raise
            time.sleep(3 * 2 ** attempt)


with rasterio.open(RAW / "soil_mukey.tif") as src:
    mukey_grid, profile = src.read(1), src.profile
mukeys = [int(m) for m in np.unique(mukey_grid) if m > 0]
print(f"Asking the USDA soil survey about the layers of {len(mukeys)} soils...")
cols = ["mukey", "compname", "comppct", "top_cm", "bottom_cm", "sand", "clay", "pass_no10",
        "cobbles", "boulders", "texture", "bedrock_cm"]
rows = []
for i in range(0, len(mukeys), 200):
    chunk = ",".join(f"'{m}'" for m in mukeys[i:i + 200])
    rows += soil_query(
        "SELECT mu.mukey, c.compname, c.comppct_r, ch.hzdept_r, ch.hzdepb_r, ch.sandtotal_r, ch.claytotal_r, "
        "ch.sieveno10_r, ch.frag3to10_r, ch.fraggt10_r, tg.texture, ma.brockdepmin "
        "FROM mapunit mu JOIN component c ON c.mukey = mu.mukey AND c.majcompflag = 'Yes' "
        "LEFT JOIN chorizon ch ON ch.cokey = c.cokey "
        "LEFT JOIN chtexturegrp tg ON tg.chkey = ch.chkey AND tg.rvindicator = 'Yes' "
        "LEFT JOIN muaggatt ma ON ma.mukey = mu.mukey "
        f"WHERE mu.mukey IN ({chunk})")
H = pd.DataFrame(rows, columns=cols)
for c in cols:
    if c not in ("compname", "texture"):
        H[c] = pd.to_numeric(H[c])
H = H.astype(object).where(H.notna(), None)

# The material of each soil = that of its largest major component
records = []
for mukey, g in H.groupby("mukey"):
    top = max(g.compname.unique(), key=lambda c: g.comppct[g.compname == c].iloc[0] or 0)
    layers = g[g.compname == top].to_dict("records")
    code = classify_soil(layers, layers[0]["bedrock_cm"], top)
    records.append(dict(mukey=int(mukey), component=top, bedrock_cm=layers[0]["bedrock_cm"], material=code))
M = pd.DataFrame(records)
S = pd.read_csv(OUT / "soil_mapunits.csv")[["mukey", "symbol", "soil_name"]]
M = M.merge(S, on="mukey", how="left")[["mukey", "symbol", "soil_name", "component", "bedrock_cm", "material"]]
M["material"] = M.material.fillna(UNKNOWN_MATERIAL).astype(int)
M["material_label"] = [SOIL_MATERIALS[c][0] for c in M.material]
M["permissible_force_pa"] = [round(SOIL_MATERIALS[c][1], 1) for c in M.material]
M.to_csv(OUT / "soil_strength.csv", index=False)

lookup = np.full(max(int(mukey_grid.max()), int(M.mukey.max())) + 1, UNKNOWN_MATERIAL, dtype="uint8")
lookup[M.mukey.to_numpy()] = M.material.to_numpy()
material = lookup[mukey_grid]
with rasterio.open(RAW / "soil_material.tif", "w", **{**profile, "dtype": "uint8", "nodata": 0}) as dst:
    dst.write(material, 1)
codes, counts = np.unique(material, return_counts=True)
for c, n in zip(codes, counts):
    print(f"  {SOIL_MATERIALS[int(c)][0]:<38} {n / material.size:6.1%} of the area")
print("Done.")
