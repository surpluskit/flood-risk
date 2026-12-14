"""Roads and houses in the flood's way: how deep and fast the water is where they stand.

Stage 5 gave every stream reach its flood level at the peak. This module carries
that level out across the valley to each building and each stretch of road.

  1. WHERE THE WATER REACHES.  Every 10 m cell of ground drains to some point
     on a stream (or into a lake). Its "height above nearest drainage" (HAND)
     is how far it sits above that point. Stage 4 measured each valley's shape
     the same way, with the stream line as the top of the banks, so a cell is
     under water when the reach's water level above its banks (Stage 5) is
     higher than the cell's HAND:
         depth here = water level above the banks - HAND
     This is the method the US National Water Model uses to map floods across
     the whole country (Nobre et al. 2011; Zheng et al. 2018).
  2. HOW FAST.  Manning's formula with the local depth and the reach's slope,
     using the valley-floor roughness (Stage 4 settings), capped at "critical"
     speed as in Stage 5.  A lake rises without a current: speed 0.
  3. WHAT THAT MEANS.  Depth x speed against the combined flood hazard curves
     of the Australian Institute for Disaster Resilience (2017, Guideline 7-3,
     "Flood Hazard"). They were drawn from laboratory tests of people, cars and
     buildings in moving water, and are one of the few published scales that
     says when a building is at risk of failing, not just of getting wet:
         H1  depth <= 0.3 m, speed <= 2 m/s, depth x speed <= 0.3   generally safe
         H2  depth <= 0.5,   speed <= 2,     depth x speed <= 0.6   unsafe for small cars
         H3  depth <= 1.2,   speed <= 2,     depth x speed <= 0.6   unsafe for all vehicles
         H4  depth <= 2.0,   speed <= 2,     depth x speed <= 1.0   unsafe for vehicles and people
         H5  depth <= 4.0,   speed <= 4,     depth x speed <= 4.0   buildings can be structurally damaged
         H6  beyond                                                all building types can fail
  4. UNDERMINING.  A building or road close to a stream whose banks the flood
     overpowers (Stage 5) can be undercut even where the water around it is
     shallow. Stream power marks how likely that is: in the 2013 Colorado
     floods, road fills were lost above 480 W/m2 and banks were very likely
     torn out above 700 W/m2 (Yochum et al. 2017).
"""
import numpy as np
from numba import njit

from .config import GRAVITY, MAX_FROUDE

# AIDR (2017) combined hazard curves: (class, max depth m, max speed m/s, max depth x speed m2/s)
HAZARD_LIMITS = [(1, 0.3, 2.0, 0.3), (2, 0.5, 2.0, 0.6), (3, 1.2, 2.0, 0.6),
                 (4, 2.0, 2.0, 1.0), (5, 4.0, 4.0, 4.0)]
HAZARD_MEANS = {0: "Dry", 1: "H1 generally safe", 2: "H2 unsafe for small cars",
                3: "H3 unsafe for all vehicles", 4: "H4 unsafe for vehicles and people",
                5: "H5 buildings can be damaged", 6: "H6 any building can fail"}


@njit(cache=True)
def drain_points(down, order, is_base):
    """For every cell, the first base cell (stream or lake) its water reaches, or -1."""
    to = np.full(down.size, -1, dtype=np.int64)
    for k in range(order.size - 1, -1, -1):          # lowest cells first
        i = order[k]
        if is_base[i]:
            to[i] = i
        elif down[i] != i:
            to[i] = to[down[i]]
    return to


def hazard_class(depth_m, speed_ms):
    """AIDR (2017) flood hazard class 0 (dry) to 6, element by element."""
    d, v = np.asarray(depth_m, float), np.asarray(speed_ms, float)
    dv = d * v
    cls = np.full(d.shape, 6, dtype=np.int64)
    for k, dmax, vmax, dvmax in reversed(HAZARD_LIMITS):
        cls = np.where((d <= dmax) & (v <= vmax) & (dv <= dvmax), k, cls)
    return np.where(d > 0, cls, 0)


def local_speed(depth_m, slope, n_valley):
    """Speed (m/s) of water this deep on the valley floor: Manning, capped at critical speed."""
    d = np.maximum(np.asarray(depth_m, float), 0)
    v = d ** (2 / 3) * np.sqrt(slope) / n_valley
    return np.minimum(v, MAX_FROUDE * np.sqrt(GRAVITY * d))


def washout_index(depth_m, speed_ms, bank_power_wm2, power_threshold):
    """One number for ranking, 100 = the threshold at which failure becomes likely.

    The larger of:
      - the flood around it against the H6 boundary (4 m depth, 4 m/s, or 4 m2/s depth x speed)
      - for things at an overpowered bank: stream power against `power_threshold`
        (700 W/m2 for buildings: banks very likely torn out; 480 for roads: road fills lost)
    It ranks; it is not a probability.
    """
    d, v = np.asarray(depth_m, float), np.asarray(speed_ms, float)
    flood = np.maximum.reduce([d / 4.0, v / 4.0, d * v / 4.0])
    bank = np.nan_to_num(np.asarray(bank_power_wm2, float)) / power_threshold
    return 100 * np.maximum(flood, bank)
