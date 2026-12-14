"""Erosive force: how deep and fast a flood runs, and how hard it pulls on the ground.

For every stream reach, at its peak flow (Stage 4), this module works out:

  1. WATER LEVEL.  Flow = channel flow + valley-floor flow. The channel is a
     rectangle sized from the catchment (Stage 4 settings). Above the banks,
     the water spreads over the valley floor, whose shape Stage 4 measured
     from the terrain. Speed in each part comes from Manning's formula:
         speed = depth^(2/3) * sqrt(slope) / roughness
     except that the channel speed is capped at "critical" speed, sqrt(g * depth).
     Steep natural streams build boulder steps and pools that hold them
     near that limit; without the cap, a 10% slope gives impossible speeds.
  2. FORCE ON THE BED (shear stress, newtons per m2 = pascals):
         force = water density * g * depth * slope
     The banks feel about 3/4 of that; the valley floor feels the same
     formula with its (shallower) depth.
  3. STREAM POWER per m2 of flooded width (watts per m2):
         power = water density * g * flow * slope / flood width
     Flood studies link this one number to what actually happened to
     channels, banks and roads (thresholds in config.py).
  4. LARGEST STONE MOVED: the bed force against a stone's weight in water
     (Shields' rule, with the higher threshold steep streams need, Lamb et al. 2008).
"""
import numpy as np

from .config import GRAVITY, MAX_FROUDE, STONE_DENSITY, WATER_DENSITY

# ---------------------------------------------------------------- what the ground can take
# Highest force (Pa) each material withstands before it starts to wash away:
# "permissible shear stress", Fischenich (2001), US Army Corps of Engineers
# ERDC TN-EMRRP-SR-29, Table 2 (given there in lb/ft2; 1 lb/ft2 = 47.88 Pa).
LB_FT2 = 47.88
SOIL_MATERIALS = {   # code: (label, permissible force in Pa, source line in Fischenich's table)
    1: ("Bedrock within 50 cm (20 in)", 4.0 * LB_FT2, "assumption: sound sandstone/shale ledge"),
    2: ("Stony or bouldery till", 1.1 * LB_FT2, "cobbles, 2.5 in"),
    3: ("Very channery or gravelly loam", 0.43 * LB_FT2, "graded silts to cobbles"),
    4: ("Channery or gravelly loam", 0.38 * LB_FT2, "graded loam to cobbles"),
    5: ("Clayey soil", 0.26 * LB_FT2, "stiff clay"),
    6: ("Silt loam or loam, few stones", 0.06 * LB_FT2, "silty loam to firm loam"),
    7: ("Sandy soil", 0.035 * LB_FT2, "sandy loam"),
    8: ("Muck, peat or wet silt", 0.045 * LB_FT2, "alluvial silts"),
    9: ("Unknown (open water, no survey)", 0.06 * LB_FT2, "taken as silt loam"),
}
UNKNOWN_MATERIAL = 9

# Plant cover protects the surface until the flood rips it out (Fischenich 2001,
# lower end of each range, since flood flows last hours). ESA WorldCover codes.
COVER_RESISTANCE = {
    10: ("Forest", 0.41 * LB_FT2),             # hardwood tree plantings 0.41-2.5
    20: ("Shrubs", 0.41 * LB_FT2),             # taken as for trees
    30: ("Grass", 0.7 * LB_FT2),               # short native and bunch grass 0.7-0.95
    40: ("Cropland", 0.0),                     # often bare: soil only
    50: ("Built-up", 0.0),                     # pavement is counted in Stage 6, not here
    60: ("Bare ground", 0.0),
    80: ("Open water", 0.0),
    90: ("Wetland plants", 0.1 * LB_FT2),      # reed plantings 0.1-0.6
    95: ("Mangroves", 0.41 * LB_FT2),
    100: ("Moss and lichen", 0.0),
}


def classify_soil(horizons, bedrock_cm, compname):
    """Pick one material class for a soil from its layers (USDA soil survey).

    horizons: list of dicts with top_cm, bottom_cm, texture, sand, clay,
    pass_no10 (% by weight finer than 2 mm), cobbles, boulders (% by volume).
    Looks at the mineral layers in the top metre, weighted by thickness.
    """
    if compname and "rock outcrop" in compname.lower():
        return 1
    if bedrock_cm is not None and bedrock_cm < 50:
        return 1
    organic = ("MPM", "SPM", "HPM", "MUCK", "PEAT", "MK", "PT")
    weight = organic_w = 0.0
    sums = dict(sand=0.0, clay=0.0, gravel=0.0, big=0.0)
    for h in horizons:
        top, bottom = h["top_cm"], h["bottom_cm"]
        if top is None or bottom is None or top >= 100:
            continue
        bottom = min(bottom, 100)
        if bottom <= top:
            continue
        tex = (h["texture"] or "").upper()
        if tex in ("BR", "WB", "UWB", "CEM"):
            if top < 50:
                return 1
            continue
        thick = bottom - top
        if any(tex == o or tex.endswith("-" + o) for o in organic) or tex in ("W", "WATER"):
            organic_w += thick
            continue
        if h["sand"] is None:
            continue
        weight += thick
        sums["sand"] += thick * h["sand"]
        sums["clay"] += thick * (h["clay"] or 0)
        sums["gravel"] += thick * (100 - (h["pass_no10"] if h["pass_no10"] is not None else 100))
        sums["big"] += thick * ((h["cobbles"] or 0) + (h["boulders"] or 0))
    if organic_w >= 30 or weight == 0:
        return 8 if organic_w > 0 else UNKNOWN_MATERIAL
    m = {k: v / weight for k, v in sums.items()}
    if m["big"] >= 25:
        return 2
    if m["gravel"] >= 35:
        return 3
    if m["gravel"] >= 15:
        return 4
    if m["clay"] >= 35:
        return 5
    if m["sand"] >= 50:
        return 7
    return 6


# ---------------------------------------------------------------- hydraulics
def flood_hydraulics(q, slope, w, bank, valley_area, valley_width, level_step, n_channel, n_valley):
    """Water depth, speed and force at peak flow, for many reaches at once (metric units).

    q, slope, w, bank:  flow (m3/s), slope, channel width and bank height (m)
    valley_area, valley_width: tables [reach, level] of the valley-floor
        cross-section (m2) and water width (m) when the water stands
        level * level_step metres above the banks (Stage 4, from the terrain).
    """
    n_levels = valley_area.shape[1]
    root_s = np.sqrt(slope)
    rows = np.arange(q.size)

    def valley_at(h):
        pos = np.clip(h / level_step, 0, n_levels - 1 - 1e-9)
        k = pos.astype(int)
        f = pos - k
        a = valley_area[rows, k] * (1 - f) + valley_area[rows, k + 1] * f
        b = valley_width[rows, k] * (1 - f) + valley_width[rows, k + 1] * f
        return a, b

    def flows(depth):
        v_ch = np.minimum(depth ** (2 / 3) * root_s / n_channel, MAX_FROUDE * np.sqrt(GRAVITY * depth))
        q_ch = v_ch * w * depth
        a, b = valley_at(np.maximum(depth - bank, 0))
        r = a / np.maximum(b, 1e-6)
        q_v = a * r ** (2 / 3) * root_s / n_valley
        return q_ch, q_v, v_ch, a, b

    lo = np.zeros_like(q)
    hi = bank + level_step * (n_levels - 1)
    beyond = sum(flows(hi)[:2]) < q                 # more water than the measured valley can hold (depth is capped)
    for _ in range(60):                              # bisection on the channel depth
        mid = 0.5 * (lo + hi)
        q_ch, q_v, *_ = flows(mid)
        too_low = q_ch + q_v < q
        lo, hi = np.where(too_low, mid, lo), np.where(too_low, hi, mid)
    depth = 0.5 * (lo + hi)
    q_ch, q_v, v_ch, a, b = flows(depth)
    over = np.maximum(depth - bank, 0)
    width = w + b
    valley_depth = np.where(b > 0, a / np.maximum(b, 1e-6), 0.0)
    bed_force = WATER_DENSITY * GRAVITY * depth * slope
    theta_c = 0.15 * slope ** 0.25                   # Lamb et al. (2008) threshold for steep beds
    stone = bed_force / (theta_c * (STONE_DENSITY - WATER_DENSITY) * GRAVITY)
    return dict(
        depth_m=depth, over_bank_m=over, flood_width_m=width,
        channel_speed_ms=v_ch, valley_speed_ms=np.where(a > 0, q_v / np.maximum(a, 1e-6), 0.0),
        valley_depth_m=valley_depth, share_on_valley_floor=q_v / np.maximum(q_ch + q_v, 1e-9),
        froude=v_ch / np.sqrt(GRAVITY * np.maximum(depth, 1e-6)),
        bed_force_pa=bed_force,
        valley_force_pa=WATER_DENSITY * GRAVITY * valley_depth * slope,
        stream_power_wm2=WATER_DENSITY * GRAVITY * q * slope / width,
        stone_moved_m=stone, beyond_valley_table=beyond)
