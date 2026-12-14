"""Rain-to-runoff maths (US Soil Conservation Service / NRCS methods, TR-55).

Three questions, three formulas:

1. HOW MUCH RUNS OFF?   SCS Curve Number equation
       S  = 1000/CN - 10            "storage": inches the ground can soak up
       Ia = 0.2 * S                 rain lost before any runoff starts
       Q  = (P - Ia)^2 / (P + 0.8*S)   runoff depth for rainfall depth P (inches)

2. HOW FAST DOES IT ARRIVE?   NRCS lag equation
       lag = l^0.8 * (S + 1)^0.7 / (1900 * sqrt(Y))     hours
       Tc  = lag / 0.6              "time of concentration"
   l = longest flow path (feet), Y = average land slope (%).
   Tc is how long water from the far end of the catchment takes to arrive.
   Short Tc = flashy stream.

3. HOW HIGH IS THE PEAK?   TR-55 graphical peak discharge
       peak flow = qu * A * Q * Fp       cubic feet per second (cfs)
   qu = "unit peak" read from Tc (a 24-hour storm with its most intense burst
        in the middle: the SCS Type II storm), A = area (sq mi), Q = runoff (in),
   Fp = reduction for ponds and swamps that hold water back.

CALIBRATION (step 30). Two settings in config.py, fitted to the region's gauges:
   RUNOFF_STORAGE_FACTOR   multiplies S in the runoff equation (above 1 = the ground soaks up more)
   RESPONSE_TIME_FACTOR    multiplies the lag and Tc (above 1 = the catchment responds more slowly)
Both 1.0 = the textbook TR-55 values.
"""
import numpy as np

from floodrisk.config import RESPONSE_TIME_FACTOR, RUNOFF_STORAGE_FACTOR

# TR-55 Appendix F, Type II storm: log10(qu) = C0 + C1*log10(Tc) + C2*log10(Tc)^2
# rows: Ia/P, C0, C1, C2        (qu in cfs per square mile per inch of runoff)
_TYPE_II = np.array([
    [0.10, 2.55323, -0.61512, -0.16403],
    [0.30, 2.46532, -0.62257, -0.11657],
    [0.35, 2.41896, -0.61594, -0.08820],
    [0.40, 2.36409, -0.59857, -0.05621],
    [0.45, 2.29238, -0.57005, -0.02281],
    [0.50, 2.20282, -0.51599, -0.01259],
])
TC_MIN, TC_MAX = 0.1, 10.0          # hours: the range the TR-55 method is valid for

# TR-55 Table 4-2: peak reduction for ponds and swamps (% of catchment -> factor)
_POND_PCT = [0.0, 0.2, 1.0, 3.0, 5.0]
_POND_FACTOR = [1.00, 0.97, 0.87, 0.75, 0.72]

# A storm's heaviest rain never covers a big area evenly. "Areal reduction":
# average rain over a catchment vs. the point value (24-hour storms; approximate,
# after US Weather Bureau TP-40).  area in sq mi -> factor
_ARF_AREA = [0, 10, 50, 100, 200, 400]
_ARF = [1.00, 0.98, 0.94, 0.93, 0.92, 0.91]


def storage(cn):
    return 1000.0 / cn - 10.0


def runoff_depth(rain_in, cn, storage_factor=None):
    """Inches of runoff from `rain_in` inches of rain on ground with Curve Number cn."""
    s = storage(cn) * (RUNOFF_STORAGE_FACTOR if storage_factor is None else storage_factor)
    excess = np.maximum(rain_in - 0.2 * s, 0.0)
    return excess ** 2 / (rain_in + 0.8 * s)


def time_of_concentration(flow_length_ft, cn, land_slope_pct, response_factor=None):
    """Tc in hours. The NRCS lag equation uses the textbook S of the Curve Number; calibration
    then stretches the result by RESPONSE_TIME_FACTOR."""
    lag = flow_length_ft ** 0.8 * (storage(cn) + 1) ** 0.7 / (1900 * np.sqrt(np.maximum(land_slope_pct, 0.5)))
    return lag / 0.6 * (RESPONSE_TIME_FACTOR if response_factor is None else response_factor)


def areal_reduction(area_sq_mi):
    return np.interp(area_sq_mi, _ARF_AREA, _ARF)


def pond_factor(pond_pct):
    return np.interp(pond_pct, _POND_PCT, _POND_FACTOR)


def unit_peak(tc_hr, ia_over_p):
    """qu: peak flow per square mile per inch of runoff (cfs)."""
    t = np.log10(np.clip(tc_hr, TC_MIN, TC_MAX))
    ratio = np.clip(ia_over_p, 0.10, 0.50)
    coeffs = [np.interp(ratio, _TYPE_II[:, 0], _TYPE_II[:, k]) for k in (1, 2, 3)]
    return 10 ** (coeffs[0] + coeffs[1] * t + coeffs[2] * t ** 2)


def peak_flow(rain_in, area_sq_mi, cn, tc_hr, pond_pct, runoff_in=None):
    """Peak flow in cfs. `runoff_in` lets the caller supply a better runoff depth."""
    if runoff_in is None:
        runoff_in = runoff_depth(rain_in, cn)
    qu = unit_peak(tc_hr, 0.2 * storage(cn) * RUNOFF_STORAGE_FACTOR / rain_in)
    return qu * area_sq_mi * runoff_in * pond_factor(pond_pct)
