"""The 3D storm viewer's data: the terrain as a compact grid, and each stream's flow in one byte per half hour.

Step 34 works out the storm once and writes two pages from it: the flat map (animation/index.html) and this one
(animation/3d.html, from storm3d_template.html). Nothing here changes a model result; it only packs what is shown.

Everything is inside the page, which has to open from a folder with no server: browsers do not let such a page
read other files. The grid and the flows are stored as differences from their neighbours, compressed (zlib) and
written as text (base64). The page undoes that with the browser's own DecompressionStream. The 3D drawing is
plain WebGL 2, with no library to download, pin or credit.
"""
import base64
import json
import re
import zlib
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject
from scipy import ndimage

from . import sea

TEMPLATE = Path(__file__).with_name("storm3d_template.html")
STEP_M = 30.0                 # distance between the grid's points; the model itself works at 10 m
MAX_POINTS = 1_000_000        # a very big area gets a coarser grid
HEIGHT_UNIT_M = 0.25          # heights are kept to this
SEA_FINER = 2                 # the shoreline is kept on a grid this much finer
FLOW_LOW_CFS, FLOW_PER_TENFOLD = 0.1, 36        # one byte: 1 = 0.1 cfs, each step 6.6% more; 0 = less than that
M_PER_DEG = 111_320.0


# ------------------------------------------------------------------ packing
def squeeze(raw):
    return base64.b64encode(zlib.compress(bytes(raw), 9)).decode("ascii")


def pack_heights(z, unit=HEIGHT_UNIT_M):
    """(lowest height, text) for a grid of heights. Each value is kept as its difference from what its left,
    upper and upper-left neighbours suggest, which is close to 0 on real ground."""
    low = float(np.floor(z.min()))
    v = np.round((np.asarray(z, "float64") - low) / unit)
    if v.max() > 65535:
        raise ValueError("the terrain is too high to pack")
    v = np.pad(v.astype("int64"), ((1, 0), (1, 0)))
    d = (v[1:, 1:] - v[1:, :-1] - v[:-1, 1:] + v[:-1, :-1]).astype("uint16").view("int16").astype("int32")
    zigzag = ((d << 1) ^ (d >> 15)).astype("uint16").ravel()            # small either way -> small and positive
    return low, squeeze((zigzag & 255).astype("uint8").tobytes() + (zigzag >> 8).astype("uint8").tobytes())


def unpack_heights(low, text, shape, unit=HEIGHT_UNIT_M):
    """What the page does, for the tests."""
    b = np.frombuffer(zlib.decompress(base64.b64decode(text)), "uint8")
    zigzag = b[:b.size // 2].astype("int64") + 256 * b[b.size // 2:].astype("int64")
    d = np.where(zigzag & 1, -(zigzag >> 1) - 1, zigzag >> 1).reshape(shape)
    return low + (np.cumsum(np.cumsum(d, axis=0), axis=1) % 65536) * unit


def flow_code(cfs):
    """A flow in one byte, on a log scale."""
    q = np.maximum(np.asarray(cfs, "float64"), 1e-9)
    code = 1 + np.round(FLOW_PER_TENFOLD * np.log10(q / FLOW_LOW_CFS))
    return np.where(q < FLOW_LOW_CFS, 0, np.clip(code, 1, 255)).astype("uint8")


def flow_of(code):
    code = np.asarray(code, "float64")
    return np.where(code > 0, FLOW_LOW_CFS * 10 ** ((code - 1) / FLOW_PER_TENFOLD), 0.0)


def pack_flows(cfs):
    """(..., pictures) of flows -> text: each picture's code less the one before it."""
    code = flow_code(cfs).astype("int16")
    return squeeze(np.diff(code, axis=-1, prepend=0).astype("uint8").tobytes())


def unpack_flows(text, shape):
    d = np.frombuffer(zlib.decompress(base64.b64decode(text)), "uint8").reshape(shape)
    return flow_of(np.cumsum(d.astype("int64"), axis=-1) % 256)


# ------------------------------------------------------------------ terrain
def grid_shape(bbox, step_m=STEP_M, max_points=MAX_POINTS):
    """(rows, columns): points about step_m apart, the outer ones on the box's edges."""
    west, south, east, north = bbox
    wide = (east - west) * M_PER_DEG * np.cos(np.radians((south + north) / 2))
    high = (north - south) * M_PER_DEG
    step_m = max(step_m, float(np.sqrt(wide * high / max_points)))
    return max(2, round(high / step_m) + 1), max(2, round(wide / step_m) + 1)


def _onto(path, bbox, shape, method):
    """A saved raster on the page's grid: north row first, points on the box's edges. NaN = no data."""
    west, south, east, north = bbox
    dx, dy = (east - west) / (shape[1] - 1), (north - south) / (shape[0] - 1)
    out = np.full(shape, np.nan, "float32")
    with rasterio.open(path) as src:
        band = src.read(1).astype("float32")
        if src.nodata is not None:
            band[band == src.nodata] = np.nan
        reproject(band, out, src_transform=src.transform, src_crs=src.crs, src_nodata=np.nan, dst_nodata=np.nan,
                  dst_transform=rasterio.Affine(dx, 0, west - dx / 2, 0, -dy, north + dy / 2), dst_crs="EPSG:4326",
                  resampling=method)
    return out


def terrain(raw, bbox):
    """(heights in metres, sea or None) on the page's grid, or None if the area's terrain is not on this PC.

    A point's height is the average of the ground around it. The sea is flat at 0, the height the terrain is
    measured from; it comes back on a grid SEA_FINER times finer, for a sharper shore."""
    path = next((raw / f for f in ("dem.tif", "dem_utm.tif") if (raw / f).exists()), None)
    if path is None:
        return None
    shape = grid_shape(bbox)
    z = _onto(path, bbox, shape, Resampling.average)
    wet = None
    if sea.load(raw) is not None:
        fine = tuple((n - 1) * SEA_FINER + 1 for n in shape)
        wet = np.nan_to_num(_onto(raw / sea.FILE, bbox, fine, Resampling.average)) >= 0.5
        wet = wet if wet.any() else None
    if wet is not None:
        z[wet[::SEA_FINER, ::SEA_FINER]] = 0.0
    gone = np.isnan(z)
    if gone.all():
        raise ValueError(f"{path} does not cover the area")
    if gone.any():                                       # no data: take the nearest height
        z = z[tuple(ndimage.distance_transform_edt(gone, return_distances=False, return_indices=True))]
    return z, wet


# ------------------------------------------------------------------ the page
def page(place, data, cfs, ground):
    """The finished page. data: what the flat map shows; cfs: (storms, reaches in data's order, pictures);
    ground: what terrain() gave."""
    z, wet = ground
    low, heights = pack_heights(z)
    meta = data | dict(grid=dict(rows=z.shape[0], cols=z.shape[1], low=low, unit=HEIGHT_UNIT_M, finer=SEA_FINER),
                       flow=dict(low=FLOW_LOW_CFS, per=FLOW_PER_TENFOLD))
    parts = {"META": squeeze(json.dumps(meta, separators=(",", ":"), allow_nan=False).encode("utf-8")),
             "HEIGHTS": heights, "FLOWS": pack_flows(cfs),
             "SEA": "" if wet is None else squeeze(np.packbits(wet).tobytes())}
    text = TEMPLATE.read_text(encoding="utf-8").replace("{{PLACE}}", re.sub(r"[<>&]", "", place))
    for name, value in parts.items():
        assert f"/*{name}*/" in text, name
        text = text.replace(f"/*{name}*/", value)
    return text
