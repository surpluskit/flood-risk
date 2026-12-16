"""Road crossings: how much water a culvert or bridge can pass before the road goes under.

All of the maths here is in US customary units (feet, cubic feet per second),
because the culvert formulas and their coefficients are published that way.

CULVERTS (US Federal Highway Administration, "Hydraulic Design of Highway
Culverts", HDS-5, 3rd edition 2012). Water backs up behind a pipe until it is
deep enough to push the flow through. That depth, the HEADWATER, is set by
whichever of two limits is worse:

  1. INLET CONTROL: the pipe's mouth is the bottleneck (short, steep pipes).
     HDS-5 gives two curves fitted to laboratory tests, with x = Q / (A * D^0.5):
         mouth not yet under water (x <= 3.5):  HW/D = Hc/D + K * x^M - 0.5 * S
                                   (box form):  HW/D = K * x^M
         mouth under water         (x >= 4.0):  HW/D = c * x^2 + Y - 0.5 * S
     with a straight line between the two. Q flow, A pipe area, D pipe height,
     S pipe slope, Hc the "critical head" (critical depth + its velocity head).
  2. OUTLET CONTROL: the pipe barrel is the bottleneck (long, flat, rough pipes).
         HW = h0 + (1 + ke + 29 n^2 L / R^1.33) * V^2 / 2g  -  S * L
     h0 is the water level at the outlet (the stream's own depth below the road,
     or halfway between critical depth and the pipe top, whichever is higher),
     ke the entrance loss, n the pipe's roughness, L its length, R = area / wetted
     perimeter, V = Q / A.

ROAD OVERTOPPING. Once the water is higher than the road, the road becomes a
broad weir and the flow over it is
         Q_road = Cw * sum over the flooded road of (water level - road level)^1.5 * dx
The road's height along its length comes from the terrain, so a road in a dip
floods over a short stretch and a road across a flat valley over a long one.
The water level is the one at which pipe flow + road flow = the flood peak.

BRIDGES. The 10 m terrain cannot measure the gap under a small bridge, so a
bridge is judged by how much wider the flood is than the bridge, the flood's
power there, and PennDOT's inspection ratings (US National Bridge Inventory
items 61, 71 and 113, decoded below from the FHWA Recording and Coding Guide, 1995).
"""
import numpy as np

G = 32.174            # ft/s2

# HDS-5 (2012) inlet control coefficients: (form, K, M, c, Y)
INLET_ROUND = (1, 0.0078, 2.0, 0.0379, 0.69)   # corrugated metal pipe, headwall
INLET_BOX = (2, 0.026, 1.0, 0.0347, 0.81)      # box, wingwalls flared 30-75 degrees


# NBI item 71, waterway adequacy: how often the bridge or its approach roads go under.
# "Remote" means more than 100 years between floods, "slight" 11-100 years, "occasional" 3-11,
# "frequent" under 3. The wording for codes 6 to 3 depends on the road's class; this is the gist.
WATERWAY_ADEQUACY = {
    "9": "Remote chance of overtopping", "8": "Remote chance of overtopping",
    "7": "Slight chance of overtopping deck and approaches",
    "6": "Slight chance for the deck; approaches occasionally overtopped",
    "5": "Occasional overtopping", "4": "Occasional to frequent overtopping",
    "3": "Frequent overtopping of approaches, occasional of deck", "2": "Frequent overtopping of deck and approaches",
    "0": "Bridge closed", "N": "Not over water",
}
# NBI item 113, scour critical bridges: is the foundation safe from the stream digging under it?
SCOUR_CRITICAL = {
    "9": "Foundation on dry land", "8": "Stable: scour above the footing", "7": "Scour countermeasures installed",
    "6": "Scour not yet evaluated", "5": "Stable: scour within the footing",
    "4": "Stable, but exposed foundation needs protection", "3": "Scour critical: unstable for calculated scour",
    "2": "Scour critical: extensive scour", "1": "Scour critical: failure imminent", "0": "Failed",
    "U": "Foundation unknown", "N": "Not over water",
}
# NBI item 61, channel and channel protection
CHANNEL_RATING = {
    "9": "No problems", "8": "Banks protected or well vegetated", "7": "Minor bank damage or debris",
    "6": "Banks beginning to slump; some debris", "5": "Bank protection eroded; trees restrict the channel",
    "4": "Bank and fill protection severely undermined", "3": "Bank protection failed; channel moving",
    "2": "Channel change threatens the bridge", "1": "Bridge closed", "0": "Bridge closed", "N": "Not applicable",
}


def _round_area(d):
    return np.pi * d ** 2 / 4


def critical_depth(q, d, b, is_box):
    """Critical depth (ft) for flow q (cfs) in a round pipe of diameter d or a box of width b."""
    box_dc = np.cbrt((q / np.maximum(b, 1e-6)) ** 2 / G)
    lo, hi = np.full_like(q, 1e-4), d * 0.999
    for _ in range(50):                             # round pipe: Q^2 T / (g A^3) = 1
        y = 0.5 * (lo + hi)
        theta = 2 * np.arccos(1 - 2 * y / d)
        area = d ** 2 / 8 * (theta - np.sin(theta))
        top = d * np.sin(theta / 2)
        sub = q ** 2 * top / (G * area ** 3) > 1
        lo, hi = np.where(sub, y, lo), np.where(sub, hi, y)
    round_dc = 0.5 * (lo + hi)
    return np.minimum(np.where(is_box, box_dc, round_dc), d)


def _critical_head(q, d, b, is_box):
    dc = critical_depth(q, d, b, is_box)
    theta = 2 * np.arccos(np.clip(1 - 2 * dc / d, -1, 1))
    area = np.where(is_box, b * dc, d ** 2 / 8 * (theta - np.sin(theta)))
    return dc + (q / np.maximum(area, 1e-9)) ** 2 / (2 * G)


def inlet_headwater(q, d, b, is_box, slope):
    """Headwater depth (ft above the inlet floor) under inlet control."""
    area = np.where(is_box, b * d, _round_area(d))
    x = q / (area * np.sqrt(d))
    r_form, r_k, r_m, r_c, r_y = INLET_ROUND
    b_form, b_k, b_m, b_c, b_y = INLET_BOX
    k, m = np.where(is_box, b_k, r_k), np.where(is_box, b_m, r_m)
    c, yy = np.where(is_box, b_c, r_c), np.where(is_box, b_y, r_y)
    s_term = np.where(is_box, 0.0, -0.5 * slope)     # form 2 has no slope term

    def unsub(xx):
        qq = xx * area * np.sqrt(d)
        form1 = _critical_head(qq, d, b, is_box) / d + k * xx ** m + s_term
        return np.where(is_box, k * xx ** m, form1)

    def sub(xx):
        return c * xx ** 2 + yy + s_term

    blend = np.clip((x - 3.5) / 0.5, 0, 1)
    hw_d = np.where(x <= 3.5, unsub(x), np.where(x >= 4.0, sub(x),
                    (1 - blend) * unsub(np.full_like(x, 3.5)) + blend * sub(np.full_like(x, 4.0))))
    return np.maximum(hw_d, 0) * d


def outlet_headwater(q, d, b, is_box, length, slope, tailwater, n, ke):
    """Headwater depth (ft above the inlet floor) under outlet control, barrel flowing full."""
    area = np.where(is_box, b * d, _round_area(d))
    perim = np.where(is_box, 2 * (b + d), np.pi * d)
    r = area / perim
    v = q / area
    loss = (1 + ke + 29 * n ** 2 * length / r ** 1.33) * v ** 2 / (2 * G)
    dc = critical_depth(q, d, b, is_box)
    h0 = np.maximum(tailwater, (dc + d) / 2)
    return np.maximum(h0 + loss - slope * length, 0)


def culvert_headwater(q, d, b, is_box, length, slope, tailwater, n, ke):
    """Headwater (ft) for flow q: the worse of inlet and outlet control. Also says which governs."""
    hi = inlet_headwater(q, d, b, is_box, slope)
    ho = outlet_headwater(q, d, b, is_box, length, slope, tailwater, n, ke)
    return np.maximum(hi, ho), np.where(hi >= ho, "inlet", "outlet")


def culvert_flow(hw, d, b, is_box, length, slope, tailwater_of_q, n, ke):
    """Flow (cfs) a culvert passes at headwater hw (ft): the inverse of culvert_headwater.

    tailwater_of_q: function giving the stream's depth below the road for a given flow.
    """
    area = np.where(is_box, b * d, _round_area(d))
    lo, hi = np.zeros_like(hw), 80 * area * np.sqrt(d)
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        need, _ = culvert_headwater(np.maximum(mid, 1e-6), d, b, is_box, length, slope, tailwater_of_q(mid), n, ke)
        ok = need <= hw
        lo, hi = np.where(ok, mid, lo), np.where(ok, hi, mid)
    return lo


def outward_barrier(z, centre):
    """For a profile z[k, i] along a road, the highest point between the crossing and each point.

    Water can only reach a point on the road if it is higher than everything
    between that point and the stream. centre[k] is the crossing's index.
    """
    nk, ni = z.shape
    barrier = np.empty_like(z)
    for k in range(nk):
        c = centre[k]
        barrier[k, c:] = np.maximum.accumulate(z[k, c:])
        barrier[k, :c + 1] = np.maximum.accumulate(z[k, :c + 1][::-1])[::-1]
    return barrier


def road_flow(level, zrel, barrier, dx, cw):
    """Flow (cfs) over the road for water standing `level` ft above the reference.

    zrel, barrier: road heights (ft above the same reference) along the road, and the
    outward barrier of each point. dx: spacing of the points (ft).
    """
    depth = np.where(barrier < level[:, None], np.maximum(level[:, None] - zrel, 0), 0.0)
    return cw * dx * (depth ** 1.5).sum(axis=1), dx * (depth > 0).sum(axis=1)


def solve_crossing(q_peak, culvert_q_at, zrel, barrier, dx, cw, top):
    """Water level (ft above the pipe floor) at which pipe flow + road flow = the flood peak.

    culvert_q_at: function giving the pipe's flow at a headwater level.
    top: highest level searched (ft). Returns level, pipe flow, road flow, flooded road length (ft).
    """
    lo, hi = np.zeros_like(q_peak), np.full_like(q_peak, top)
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        total = culvert_q_at(mid) + road_flow(mid, zrel, barrier, dx, cw)[0]
        short = total < q_peak
        lo, hi = np.where(short, mid, lo), np.where(short, hi, mid)
    level = 0.5 * (lo + hi)
    q_pipe = np.minimum(culvert_q_at(level), q_peak)
    q_road, wet_length = road_flow(level, zrel, barrier, dx, cw)
    return level, q_pipe, np.maximum(q_peak - q_pipe, 0), wet_length, level >= top * 0.999


def return_period_of(q, q10, q100, q500):
    """Return period (years) at which a flow is reached, read off the 10/100/500-year peaks.

    Straight lines between the three points on log-flow vs log-return-period axes;
    flows below the 10-year peak give None ("more often than every 10 years").
    """
    out = np.full(q.shape, np.nan)
    for (qa, ta), (qb, tb) in (((q10, 10), (q100, 100)), ((q100, 100), (q500, 500))):
        m = (q >= qa) & (q < qb) & (qb > qa)
        f = np.log(q[m] / qa[m]) / np.log(qb[m] / qa[m])
        out[m] = np.exp(np.log(ta) + f * np.log(tb / ta))
    out[q >= q500] = np.inf
    return out


def flow_at_return_period(T, q10, q100, q500):
    """The flow at return period T (years), between the 10/100/500-year peaks (log-log, as above)."""
    T = np.asarray(T, float)
    lo = np.where(T <= 100, q10, q100)
    hi = np.where(T <= 100, q100, q500)
    t0, t1 = np.where(T <= 100, 10.0, 100.0), np.where(T <= 100, 100.0, 500.0)
    f = np.log(T / t0) / np.log(t1 / t0)
    return np.exp(np.log(np.maximum(lo, 1e-3)) + f * (np.log(np.maximum(hi, 1e-3)) - np.log(np.maximum(lo, 1e-3))))


def design_culvert(q_design, slope, length, n, ke, hw_d, pipes_in, box_h_in, box_step_in, box_max_in):
    """The pipe a designer would choose: the smallest standard size that passes q_design (cfs) with the
    headwater at most hw_d x its height (inlet and outlet control, no tailwater; HDS-5).

    pipes_in: standard round sizes (inches), tried in order; past the largest, a concrete box
    box_h_in high, widened box_step_in at a time up to box_max_in (then the widest box is kept).
    Returns height_in, width_in (equal for a round pipe), is_box.
    """
    q_design = np.asarray(q_design, float)
    k = q_design.size
    height, width = np.full(k, np.nan), np.full(k, np.nan)
    box = np.zeros(k, dtype=bool)
    todo = np.ones(k, dtype=bool)
    zero = lambda qq: np.zeros_like(qq)
    sizes = [(d, d, False) for d in pipes_in] + [(box_h_in, w, True) for w in range(box_step_in * 3, box_max_in + 1, box_step_in)]
    for h_in, w_in, is_box in sizes:
        if not todo.any():
            break
        d, b = np.full(todo.sum(), h_in / 12), np.full(todo.sum(), w_in / 12)
        ib = np.full(todo.sum(), is_box)
        hw, _ = culvert_headwater(np.maximum(q_design[todo], 1e-3), d, b, ib, length[todo], slope[todo], 0.0, n, ke)
        ok = hw <= hw_d * d
        idx = np.flatnonzero(todo)[ok]
        height[idx], width[idx], box[idx] = h_in, w_in, is_box
        todo[idx] = False
    height[todo], width[todo], box[todo] = box_h_in, box_max_in, True        # bigger than any box tried
    return height, width, box
