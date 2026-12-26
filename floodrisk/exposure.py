"""Stage 7: which buildings and roads stand where the flood does its damage, and how badly.

THREE WAYS A FLOOD WASHES OUT A HOUSE OR A ROAD

  1. DEEP, FAST WATER.  How far a building or road sits above the stream its
     ground drains to ("height above nearest drainage", the method Stage 4 used
     to measure every valley) says whether the flood reaches it, and how deep.
     Depth alone does not knock a house down; depth times speed does. The
     Australian Disaster Resilience flood hazard curves (AIDR 2017, Guideline
     7-3, built from laboratory tests on people, cars and buildings) grade the
     water from H1 to H6:
         H1  depth x speed up to 0.3 m2/s, depth up to 0.3 m   safe for most
         H2  up to 0.6, depth up to 0.5 m                      unsafe for small cars
         H3  up to 0.6, depth up to 1.2 m                      unsafe for all cars, children
         H4  up to 1.0, depth up to 2.0 m                      unsafe for all people
         H5  up to 4.0, depth up to 4.0 m, speed up to 4 m/s   buildings damaged, light ones fail
         H6  beyond                                            any building may fail
  2. THE BANK GIVES WAY.  A house or road on top of a bank that the flood is
     tearing out falls in, however high above the water it stands. Stage 5
     says where the force on the bank beats what the soil can take, and where
     the stream power reaches the levels at which floods have torn banks out
     and moved channels (Yochum et al. 2017: 480 and 700 W/m2).
  3. A ROAD FILL BURSTS UPSTREAM.  Where a road across the stream is cut
     (Stage 6), the water ponded behind the fill is let go in a surge. The
     houses just downstream get a bigger, faster flood than the storm alone.

WASHOUT LEVELS (each storm, each building or stretch of road):
    0  dry, or water around it but no harm expected
    1  water reaches it: shallow, slow (H1-H2)
    2  flooded: deep enough to float a car or knock a person over (H3-H4)
    3  damage likely: buildings damaged (H5), or on an eroding bank
    4  may be washed out: H6, or on a bank the flood is very likely to tear out

THE WASHOUT-RISK SCORE (0-100) weighs each storm's level by how often that
storm comes: a level reached in a 10-year storm counts in full, in a 100-year
storm at 0.7, in a 500-year storm at 0.4. The score is the highest of the three:
    score = 100 x max over storms of (level / 4 x weight)
So "may be washed out in a 10-year storm" scores 100, the same in a 100-year
storm 70, and "flooded" (level 2) in a 10-year storm 50. The weights are my
screening choice, set so that a likely event outranks a rare one of the same
severity; they are settings in config.py.
"""
import numpy as np
from numba import njit

# AIDR (2017) hazard classes: (most depth x speed m2/s, most depth m, most speed m/s), for H1..H5.
# Anything beyond H5 is H6.
AIDR_LIMITS = [(0.3, 0.3, 2.0), (0.6, 0.5, 2.0), (0.6, 1.2, 2.0), (1.0, 2.0, 2.0), (4.0, 4.0, 4.0)]
LEVEL_NAMES = ["No harm expected", "Water reaches it", "Flooded",
               "Damage likely", "May be washed out"]


@njit(cache=True)
def drains_to(down, order, is_stream):
    """For every cell, the index of the stream cell its water first reaches."""
    target = np.arange(down.size)
    for k in range(order.size - 1, -1, -1):          # lowest cells first
        i = order[k]
        if not is_stream[i] and down[i] != i:
            target[i] = target[down[i]]
    return target


def aidr_class(depth_m, speed_ms):
    """AIDR hazard class 1-6 (0 where dry)."""
    dv = depth_m * speed_ms
    out = np.full(np.shape(depth_m), 6, dtype=np.int64)
    for h, (dv_max, d_max, v_max) in reversed(list(enumerate(AIDR_LIMITS, start=1))):
        out = np.where((dv <= dv_max) & (depth_m <= d_max) & (speed_ms <= v_max), h, out)
    return np.where(depth_m > 0, out, 0)


def level_from_water(hazard):
    """Washout level from the AIDR class alone (meaning 1 above)."""
    return np.select([hazard == 0, hazard <= 2, hazard <= 4, hazard == 5], [0, 1, 2, 3], 4)


def level_from_bank(on_bank, bank_overpowered, power, in_flood_corridor, limits=(480, 700)):
    """Washout level from bank erosion and channel change (meaning 2 above).

    on_bank: within the bank strip of the stream. in_flood_corridor: on the flooded valley floor,
    where a channel that jumps its course (avulsion) can cut a new path.
    """
    major, severe = limits
    lvl = np.zeros(np.shape(power), dtype=np.int64)
    lvl = np.where(on_bank & bank_overpowered & (power >= major), 3, lvl)
    lvl = np.where(on_bank & bank_overpowered & (power >= severe), 4, lvl)
    lvl = np.where(in_flood_corridor & (power >= severe), np.maximum(lvl, 3), lvl)
    return lvl


def washout_score(levels, weights):
    """Score 0-100 from the levels in each storm. levels: dict storm -> array; weights: storm -> weight."""
    best = np.zeros(np.shape(next(iter(levels.values()))))
    for storm, lvl in levels.items():
        best = np.maximum(best, np.asarray(lvl) / 4 * weights[storm])
    return np.round(100 * best).astype(int)


def risk_class(score, bands):
    """Name of the risk band a score falls in. bands: [(lowest score, name), ...] in rising order."""
    names = np.array([n for _, n in bands], dtype=object)
    lows = np.array([lo for lo, _ in bands])
    return names[np.searchsorted(lows, score, side="right") - 1]
