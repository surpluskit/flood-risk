"""Water-routing maths: how water moves across a terrain grid.

These functions are written with "numba", which turns plain Python loops into
fast machine code. Without it, looping over 17 million cells would take hours.
"""
import heapq

import numpy as np
from numba import njit

# The 8 neighbours of a cell: (row step, column step)
NEIGHBOURS = np.array([(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)])


@njit(cache=True)
def fill_dips(dem, eps):
    """Raise every false dip just enough that water can always flow out.

    Method: "Priority-Flood" (Barnes et al., 2014). Imagine the sea rising
    from the map edges. We always step inland from the lowest shoreline cell.
    If the next cell inland is lower than the water that reached it, it is a
    dip: raise it to the water level plus a hair (eps) so it still tilts
    toward the way out. Lakes come out as almost-flat surfaces that drain
    toward their outlet.
    """
    nrow, ncol = dem.shape
    z = dem.copy()
    done = np.zeros((nrow, ncol), dtype=np.bool_)
    heap = [(z[0, 0], 0, 0)]
    done[0, 0] = True
    for r in range(nrow):
        for c in range(ncol):
            if (r == 0 or c == 0 or r == nrow - 1 or c == ncol - 1) and not done[r, c]:
                heapq.heappush(heap, (z[r, c], r, c))
                done[r, c] = True
    while len(heap) > 0:
        level, r, c = heapq.heappop(heap)
        for k in range(8):
            r2, c2 = r + NEIGHBOURS[k, 0], c + NEIGHBOURS[k, 1]
            if r2 < 0 or c2 < 0 or r2 >= nrow or c2 >= ncol or done[r2, c2]:
                continue
            done[r2, c2] = True
            if z[r2, c2] <= level:
                z[r2, c2] = level + eps
            heapq.heappush(heap, (z[r2, c2], r2, c2))
    return z


@njit(cache=True)
def flow_pointers(z, cell):
    """For every cell, find the neighbour it drains to: the steepest way down.

    Returns `down` (the index of the downstream cell; edge outlets point to
    themselves) and `step` (the distance travelled to get there, in metres).
    """
    nrow, ncol = z.shape
    down = np.empty(nrow * ncol, dtype=np.int64)
    step = np.zeros(nrow * ncol, dtype=np.float64)
    for r in range(nrow):
        for c in range(ncol):
            i = r * ncol + c
            best, down[i] = 0.0, i
            for k in range(8):
                r2, c2 = r + NEIGHBOURS[k, 0], c + NEIGHBOURS[k, 1]
                if r2 < 0 or c2 < 0 or r2 >= nrow or c2 >= ncol:
                    continue
                dist = cell * (1.4142135623730951 if k % 2 == 1 else 1.0)
                s = (z[r, c] - z[r2, c2]) / dist
                if s > best:
                    best, down[i], step[i] = s, r2 * ncol + c2, dist
    return down, step


@njit(cache=True)
def accumulate(down, order, weights):
    """Pass each cell's weight downstream, highest cells first.

    With weights of 1 the result is "how many cells drain through here".
    """
    total = weights.copy()
    for i in order:
        j = down[i]
        if j != i:
            total[j] += total[i]
    return total


def cells_upstream(down, order, sea=None):
    """How many cells drain through each cell. None through the sea, so no stream is traced or looked for there."""
    acc = accumulate(down, order, np.ones(down.size))
    if sea is not None:
        acc[sea.ravel()] = 0
    return acc


def trace_branches(down, is_stream, ncol):
    """Split the stream network into branches (junction to junction).

    Returns a list of arrays of cell indices, each ordered downstream.
    """
    stream_idx = np.flatnonzero(is_stream)
    feeders = np.zeros(is_stream.size, dtype=np.int32)       # stream cells flowing into each cell
    np.add.at(feeders, down[stream_idx][down[stream_idx] != stream_idx], 1)
    starts = stream_idx[feeders[stream_idx] != 1]            # headwaters and junctions
    branches = []
    for s in starts:
        path = [s]
        cur = down[s]
        # Stop just BEFORE the next junction: that cell belongs to the bigger
        # stream below, and counting it would credit this branch with the
        # bigger stream's whole catchment.
        while cur != path[-1] and is_stream[cur] and feeders[cur] == 1:
            path.append(cur)
            cur = down[cur]
        if len(path) > 1:
            branches.append(np.array(path))
    return branches


@njit(cache=True)
def longest_path(down, step, order):
    """For every cell, the length (m) of the longest flow path arriving from upstream."""
    length = np.zeros(down.size)
    for i in order:
        j = down[i]
        if j != i and length[i] + step[i] > length[j]:
            length[j] = length[i] + step[i]
    return length


def route(dem, cell, sea=None):
    """Do all the terrain routing in one go. Returns a small bundle of grids:
    filled elevations, downstream pointers, step lengths, processing order.
    Water that reaches a sea cell (floodrisk/sea.py) has left the land: it goes no further."""
    z = fill_dips(dem.astype("float64"), 1e-5)
    down, step = flow_pointers(z, float(cell))
    if sea is not None:
        cells = np.flatnonzero(sea)
        down[cells], step[cells] = cells, 0.0
    order = np.argsort(-z, axis=None, kind="stable")
    return z, down, step, order
