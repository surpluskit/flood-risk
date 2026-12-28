"""Step 35: compare the model's floods with FEMA's official flood maps.

FEMA's National Flood Hazard Layer (NFHL) is the official answer to "which buildings are in the
100-year flood". The model never uses it, so it is an independent check. For every building of
Stage 7:

  - FEMA: the highest-risk zone that any part of the building's outline is in: the 1% zone (100-year),
    the 0.2% zone (500-year), mapped but outside both, or not mapped (FEMA's zone D, or no map at all)
  - model: whether the water reaches the building's lowest corner (step 23)

FEMA's maps show where water goes. They do not show bank erosion, and they leave out most streams that drain
less than about a square mile, so the two are not expected to agree there.

If FEMA's service can't be reached, the comparison is left out, the report says so, and the run carries on.

Run:  python scripts/35_fema_check.py   (needs step 23; run before step 33)
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import rasterio
import rasterio.mask
import shapely
from rasterio.warp import transform, transform_geom

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import schema
from floodrisk.arcgis import query_layer
from floodrisk.config import BBOX, FIGURES, FT_PER_M, MAIN_LAKE, PROCESSED, RAW, STAGE7_STORMS
from floodrisk.credits import save_figure

NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
CACHE, SUMMARY, TABLE = RAW / "fema_zones.geojson", PROCESSED / "fema_summary.json", PROCESSED / "fema_check.csv"
FIGURE = FIGURES / "30_fema_check.png"
SQ_MI = 2.589988                                     # km2
IN_1, IN_02, OUTSIDE, UNMAPPED = ZONES = ["1% zone (100-year)", "0.2% zone (500-year)", "outside both zones", "not mapped"]
SMALL, LARGE, OTHER_LAKE, LAKE, NOT_JUDGED = PLACES = [
    "streams draining under 1 sq mi", "streams draining 1 sq mi or more", "other lakes", "main lake", "not judged by the model"]
HIGH = ("High", "Severe")


def fetch():
    """FEMA's flood zones in the area, downloaded once. None if FEMA can't be reached."""
    if not CACHE.exists():
        print("Downloading FEMA's flood zones...")
        try:
            zones = query_layer(f"{NFHL}/28", BBOX, tiles=3, page_size=1000)
        except Exception as e:                           # any network or server fault
            print(f"  NOTE: FEMA's flood maps can't be reached ({type(e).__name__}). The comparison is left out; "
                  "run this step and step 33 again later to add it.")
            return None
        zones, notes = schema.conform_features("flood_zones", zones)
        schema.record(PROCESSED, "flood_zones", notes, len(zones["features"]))
        part = CACHE.with_name(CACHE.name + ".part")
        part.write_text(json.dumps(zones))
        part.replace(CACHE)
    return json.loads(CACHE.read_text())["features"]


def leave_out(why):
    """Say why there is no comparison, and clear any older one, which would no longer match the model."""
    TABLE.unlink(missing_ok=True)
    FIGURE.unlink(missing_ok=True)
    SUMMARY.write_text(json.dumps({"available": False, "why": why}, indent=1) + "\n")


def zone_kind(p):
    sub = (p.get("ZONE_SUBTY") or "").upper()
    if p.get("SFHA_TF") == "T":
        return IN_1
    if "0.2 PCT" in sub:
        return IN_02
    if p.get("FLD_ZONE") in (None, "", "D", "AREA NOT INCLUDED", "OPEN WATER"):
        return UNMAPPED
    return OUTSIDE


def main_lake_level(feats, shapes):
    """FEMA's 1% level for the main lake, against the lake surface on the terrain map."""
    lakes = [shapely.make_valid(shapely.geometry.shape(f["geometry"]))
             for f in json.load(open(PROCESSED / "waterbodies.geojson"))["features"]
             if f["properties"].get("GNIS_NAME") == MAIN_LAKE]
    if not lakes:
        return None
    lake = max(lakes, key=lambda g: g.area)
    share = {}
    for f, g in zip(feats, shapes):
        p = f["properties"]
        if (p.get("STATIC_BFE") or -9999) > 0 and p.get("V_DATUM") == "NAVD88" and g.intersects(lake):
            share[p["STATIC_BFE"]] = share.get(p["STATIC_BFE"], 0) + g.intersection(lake).area / lake.area
    if not share or max(share.values()) < 0.1:           # no level given for the lake itself
        return None
    level = max(share, key=share.get)
    with rasterio.open(RAW / "dem_utm.tif") as src:
        z, _ = rasterio.mask.mask(src, [transform_geom("EPSG:4326", src.crs, shapely.geometry.mapping(lake))],
                                  crop=True, nodata=-9999)
    surface = float(np.median(z[z > -9000])) * FT_PER_M
    return {"fema_level_ft_navd88": float(level), "surface_on_terrain_map_ft": round(surface, 1),
            "fema_rise_ft": round(level - surface, 1)}


def above_lake_level(geo, level):
    """Of these outlines, how many have even their lowest corner above the lake's flood level, and by how much."""
    if level is None or not len(geo):
        return None
    xy, owner = shapely.get_coordinates(geo, return_index=True)
    with rasterio.open(RAW / "dem_utm.tif") as src:
        x, y = transform("EPSG:4326", src.crs, xy[:, 0], xy[:, 1])
        ground = np.array([v[0] for v in src.sample(zip(x, y))]) * FT_PER_M
    over = pd.Series(ground).groupby(owner).min() - level
    return {"buildings_in_1pct_zone": len(over), "standing_above_fema_level": int((over > 0).sum()),
            "median_height_above_it_ft": round(float(over.median()), 1)}


def compare(B, y):
    """Counts of agreement for one storm, over the buildings both sources judge."""
    b = B[(B.fema_zone != UNMAPPED) & (B.place != NOT_JUDGED)]
    fema = b.fema_zone.isin([IN_1] if y == 100 else [IN_1, IN_02])
    wet = b[f"wet_{y}"]

    def count(m):
        return {"both": int((wet & fema & m).sum()), "model_only": int((wet & ~fema & m).sum()),
                "fema_only": int((~wet & fema & m).sum()), "neither": int((~wet & ~fema & m).sum())}
    return count(pd.Series(True, index=b.index)) | {"by_place": {p: count(b.place == p) for p in PLACES[:-1]}}


def figure(S, B):
    ink, grey = "#111111", "#777777"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlelocation": "left"})
    fig, (a, b) = plt.subplots(1, 2, figsize=(14, 5.2), gridspec_kw={"width_ratios": [1, 1.1]})
    kinds = [("both", "Both", "#4f8a3a"), ("model_only", "Model only", "#d4601f"), ("fema_only", "FEMA only", "#5b8db8")]
    rows = [p for p in PLACES[:-1] if any(S["storms"]["100yr"]["by_place"][p][k] for k, _, _ in kinds)]
    for i, (k, label, colour) in enumerate(kinds):
        v = [S["storms"]["100yr"]["by_place"][p][k] for p in rows]
        bars = a.barh(np.arange(len(rows)) + (i - 1) * 0.27, v, height=0.25, color=colour, label=label)
        a.bar_label(bars, fmt="{:,.0f}", padding=3, fontsize=8.5, color=ink)
    a.set_yticks(range(len(rows)), [r[0].upper() + r[1:] for r in rows])
    a.invert_yaxis()
    a.margins(x=0.12)
    a.set_xlabel("Buildings")
    a.set_title("Who puts a building in the 100-year flood?")
    a.legend(frameon=False, fontsize=9)
    colours = ["#2f6ea3", "#9cc3e0", "#d9d9d9", "#ffffff"]
    left = np.zeros(2)
    for z, c in zip(ZONES, colours):
        v = np.array([S["high_or_severe"][f"{y}yr"][z] for y in STAGE7_STORMS])
        bars = b.barh(range(2), v, left=left, color=c, edgecolor=grey, lw=0.5, height=0.5, label=f"FEMA: {z}")
        b.bar_label(bars, labels=[f"{n:,}" if n > 0.04 * max(1, sum(S["high_or_severe"][f"{y}yr"].values())) else ""
                                  for n, y in zip(v, STAGE7_STORMS)],
                    label_type="center", fontsize=9, color="white" if c == colours[0] else ink)
        left += v
    b.set_yticks(range(2), [f"{y}-year storm" for y in STAGE7_STORMS])
    b.invert_yaxis()
    b.set_xlim(0, max(1, left.max()) * 1.04)
    b.set_xlabel("Buildings by streams at High or Severe washout risk")
    b.set_title("Where FEMA maps the model's at-risk buildings")
    b.legend(frameon=False, fontsize=9, ncols=2, loc="upper center", bbox_to_anchor=(0.45, -0.14))
    fig.text(0.01, 0.01, "FEMA's maps show water, not bank erosion, and leave out most of the smallest streams.",
             fontsize=8.5, color=grey)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    save_figure(fig, FIGURE, dpi=130)
    plt.close(fig)


def main():
    try:
        feats = fetch()
    except schema.SchemaError as e:                      # the rest of the run does not depend on this comparison
        print(f"  NOTE: FEMA's flood maps have changed: {e}")
        return leave_out("FEMA's flood map data has changed and can't be read yet")
    if feats is None:
        return leave_out("FEMA's flood map service could not be reached")
    feats = [f for f in feats if f.get("geometry")]
    kinds = np.array([zone_kind(f["properties"]) for f in feats])
    if not len(feats) or (kinds == UNMAPPED).all():
        print("  NOTE: FEMA has no digital flood map here. The comparison is left out.")
        return leave_out("FEMA has no digital flood map of this area")
    shapes = shapely.make_valid(np.array([shapely.geometry.shape(f["geometry"]) for f in feats]))

    B = pd.read_parquet(RAW / "buildings_all.parquet")
    outline = pq.read_table(RAW / "overture_buildings.parquet", columns=["id", "geometry"]).to_pandas()
    outline = outline.drop_duplicates("id").set_index("id").geometry.loc[B.building_id]
    geo = shapely.make_valid(shapely.from_wkb(outline.to_numpy()))
    i, z = shapely.STRtree(shapes).query(geo, predicate="intersects")
    best = np.full(len(B), len(ZONES) - 1)               # the highest-risk zone any part of it is in
    np.minimum.at(best, i, np.array([ZONES.index(k) for k in kinds])[z])
    B["fema_zone"] = np.array(ZONES)[best]

    area = pd.read_csv(PROCESSED / "reach_flows.csv").set_index("rank").area_km2.reindex(B.reach_rank).to_numpy()
    B["place"] = np.select([~B.assessed_100, B.by_main_lake, B.lake, area < SQ_MI],
                           [NOT_JUDGED, LAKE, OTHER_LAKE, SMALL], LARGE)
    risk = pd.read_csv(PROCESSED / "building_risk.csv").set_index("building_id")
    at_risk = {}
    for y in STAGE7_STORMS:
        cls = risk[f"washout_class_{y}"].reindex(B.building_id).fillna("").to_numpy().astype(str)
        B[f"high_or_severe_{y}"] = np.char.startswith(cls, HIGH[0]) | np.char.startswith(cls, HIGH[1])
        streams = B[B[f"high_or_severe_{y}"] & ~B.by_main_lake]
        at_risk[f"{y}yr"] = {k: int((streams.fema_zone == k).sum()) for k in ZONES}

    S = {"available": True, "buildings": len(B), "mapped": int((B.fema_zone != UNMAPPED).sum()),
         "in_fema_zone": {k: int((B.fema_zone == k).sum()) for k in ZONES},
         "not_judged_but_in_1pct_zone": int(((B.place == NOT_JUDGED) & (B.fema_zone == IN_1)).sum()),
         "storms": {f"{y}yr": compare(B, y) for y in STAGE7_STORMS}, "high_or_severe": at_risk,
         "main_lake_level": main_lake_level(feats, shapes)}
    if S["main_lake_level"]:
        shore = ((B.place == LAKE) & (B.fema_zone == IN_1)).to_numpy()
        S["main_lake_level"]["shore"] = above_lake_level(geo[shore], S["main_lake_level"]["fema_level_ft_navd88"])
    SUMMARY.write_text(json.dumps(S, indent=1) + "\n")
    show = B.fema_zone.isin([IN_1, IN_02]) | B.wet_100 | B.wet_500 | B.high_or_severe_100 | B.high_or_severe_500
    cols = ["building_id", "fema_zone", "place"] + [f"{c}_{y}" for y in STAGE7_STORMS for c in ("wet", "high_or_severe")]
    B.loc[show, cols].to_csv(TABLE, index=False)
    figure(S, B)
    print(json.dumps(S, indent=1))


if __name__ == "__main__":
    main()
