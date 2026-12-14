"""Storms: how the rain is spread over TIME and over the MAP.

TIME.  NOAA Atlas 14 tells us the depth of, say, the 100-year storm for every
duration from 5 minutes to 24 hours. A "nested" design storm packs all of
those into one event: the worst 5 minutes sits inside the worst 15 minutes,
which sits inside the worst hour, and so on, with the heaviest burst in the
middle. (This is the standard "alternating block" method.)

MAP.  A storm has a footprint. Depth is greatest at the centre and fades with
distance:
       depth(r) = centre depth * 0.5 ^ ((r / half_radius)^2)
so at one half_radius from the centre the depth has halved, and at two it is
down to 1/16. A region-wide storm instead puts the same depth everywhere,
trimmed slightly because no storm rains its point maximum over a whole region.
"""
import numpy as np


def depth_for_duration(table, storm, hours):
    """Storm depth (inches) for any duration, read between NOAA's published durations."""
    t = table[table.hours <= 24.0]
    return np.exp(np.interp(np.log(hours), np.log(t.hours.to_numpy()), np.log(t[storm].to_numpy())))


def nested_storm(table, storm, hours, step_min):
    """Rain in each time step (inches) at the storm centre. Heaviest burst in the middle."""
    n = int(round(hours * 60 / step_min))
    cumulative = depth_for_duration(table, storm, np.arange(1, n + 1) * step_min / 60.0)
    blocks = np.diff(np.concatenate([[0.0], cumulative]))        # biggest first
    blocks = np.sort(np.maximum(blocks, 0.0))[::-1]
    rain = np.zeros(n)
    mid = n // 2
    left, right = mid - 1, mid
    for k, b in enumerate(blocks):                               # place alternately right, left
        if (k % 2 == 0 and right < n) or left < 0:
            rain[right] = b; right += 1
        else:
            rain[left] = b; left -= 1
    return rain


def footprint(x, y, centre_x, centre_y, half_radius_m):
    """Share of the centre depth that falls at each point (0 to 1)."""
    r2 = (x - centre_x) ** 2 + (y - centre_y) ** 2
    return 0.5 ** (r2 / half_radius_m ** 2)
