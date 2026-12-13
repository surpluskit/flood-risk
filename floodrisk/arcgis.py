"""Helper for downloading map data from public government GIS servers.

Most US agencies publish maps through "ArcGIS REST" servers. They allow
anonymous (guest) access: no account or password is needed.
"""
import json
import time

import requests


def _query_box(layer_url, bbox, where, page_size):
    """Download every feature in one rectangle, one page at a time."""
    west, south, east, north = bbox
    features = []
    offset = 0
    while True:
        params = {
            "where": where,
            "geometry": f"{west},{south},{east},{north}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,            # 4326 = ordinary latitude/longitude
            "outSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "orderByFields": "OBJECTID",
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": page_size,
        }
        for attempt in range(5):     # retry if the server hiccups
            try:
                r = requests.get(f"{layer_url}/query", params=params, timeout=180)
                r.raise_for_status()
                page = r.json()
                if "error" in page:
                    raise RuntimeError(page["error"])
                break
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(3 * 2 ** attempt)
        got = page.get("features", [])
        features.extend(got)
        if len(got) < page_size:
            return features
        offset += page_size


def query_layer(layer_url, bbox, where="1=1", page_size=500, tiles=1):
    """Download every feature of a map layer that touches the bbox.

    Big requests can time out, so the area can be cut into tiles x tiles
    smaller rectangles. Features on a tile edge arrive twice; we keep one.
    Returns a GeoJSON FeatureCollection (a standard map-data format).
    """
    west, south, east, north = bbox
    dx, dy = (east - west) / tiles, (north - south) / tiles
    seen, features = set(), []
    for i in range(tiles):
        for j in range(tiles):
            box = (west + i * dx, south + j * dy, west + (i + 1) * dx, south + (j + 1) * dy)
            for feat in _query_box(layer_url, box, where, page_size):
                key = feat.get("id", feat["properties"].get("OBJECTID"))
                if key not in seen:
                    seen.add(key)
                    features.append(feat)
    return {"type": "FeatureCollection", "features": features}


def save_geojson(collection, path):
    with open(path, "w") as f:
        json.dump(collection, f)
    print(f"  saved {len(collection['features']):>5} features -> {path}")
