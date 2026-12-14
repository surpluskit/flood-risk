"""The flood-routing engine: follows a storm's water through the stream network, hour by hour.

The land is cut into thousands of small "units": the patch of ground draining
to each ~300 m stream reach. For every unit, in order from the hilltops down:

  1. RAIN -> RUNOFF.   The Curve Number equation (see runoff.py), applied as
     the storm goes on, gives how much runs off in each 5-minute step.
  2. RUNOFF -> THE STREAM.   Runoff does not arrive all at once. A "unit
     hydrograph" (the SCS standard shape: quick rise, slow tail) spreads it
     out according to the unit's response time.
  3. PONDS AND LAKES.   A lake holds water back: it must rise before it can
     spill more. ("Level-pool routing", with the outlet treated as a spillway.)
  4. DOWN THE CHANNEL.   The flood wave takes time to travel each reach and
     flattens as it goes ("Muskingum-Cunge routing"). Wave speed comes from
     the slope, the roughness and the shape of the valley (Manning's formula).
     Once water is over the banks it spreads across the valley floor, which
     is wide and rough, and the wave slows sharply. The shape of every
     valley is measured from the terrain.
  5. Add it to whatever arrives from the other branches, and repeat.

Everything is in metric units inside; results are converted on the way out.
"""
import numpy as np
from numba import njit

UH_SHAPE = 3.7          # SCS unit hydrograph shape (peak rate factor 484)


@njit(cache=True)
def label_units(down, order, is_pour):
    """Give every cell the id of the first "pour point" its water reaches."""
    label = np.full(down.size, -1, dtype=np.int64)
    for k in range(order.size - 1, -1, -1):          # lowest cells first
        i = order[k]
        if is_pour[i]:
            label[i] = i
        elif down[i] != i:
            label[i] = label[down[i]]
    return label


@njit(cache=True)
def local_longest_path(down, step, order, is_pour, in_lake):
    """Longest flow path (m) INSIDE each unit, not counting distance across open water."""
    length = np.zeros(down.size)
    for i in order:
        j = down[i]
        if j != i and not is_pour[i]:
            add = 0.0 if in_lake[i] else step[i]
            if length[i] + add > length[j]:
                length[j] = length[i] + add
    return length


@njit(cache=True)
def height_above_stream(down, order, z, is_stream):
    """How far each cell sits above the stream its water drains to (metres).
    Low values mark the valley floor: the ground a flood spreads over first."""
    stream_z = z.copy()
    for k in range(order.size - 1, -1, -1):          # lowest cells first
        i = order[k]
        if not is_stream[i] and down[i] != i:
            stream_z[i] = stream_z[down[i]]
    return z - stream_z


@njit(cache=True)
def trace_links(pours, down, step, z, is_pour, lake_id):
    """From each pour point, follow the channel to the next one.

    Returns the next pour point (-1 = leaves the map), the channel length and
    drop between them (lake crossings not counted: a lake passes a flood wave
    on almost instantly), and the lake the channel enters, if any.
    """
    n = pours.size
    nxt = np.full(n, -1, dtype=np.int64)
    length, drop = np.zeros(n), np.zeros(n)
    into_lake = np.zeros(n, dtype=np.int64)
    for k in range(n):
        p = pours[k]
        cur = p
        while True:
            j = down[cur]
            if j == cur:
                break
            if lake_id[cur] == 0 and lake_id[j] == 0:
                length[k] += step[cur]
                drop[k] += z[cur] - z[j]
            if into_lake[k] == 0 and lake_id[j] > 0 and lake_id[p] == 0:
                into_lake[k] = lake_id[j]
            cur = j
            if is_pour[cur]:
                nxt[k] = cur
                break
    return nxt, length, drop, into_lake


@njit(cache=True)
def wave_speed(q, root_s, conveyance, section, top_width, w_ch, d_bank, n_ch):
    """Speed of a flood wave (m/s) and the water-surface width (m) at flow q.

    The wave speed is "how much more flow per extra bit of cross-section":
    high in a confined channel, low once extra water just spreads sideways
    over the valley floor. The tables (built in scripts/10) give, for a row of
    water levels above the banks, the valley's cross-section and its
    "conveyance" (flow = conveyance * sqrt(slope), Manning's formula).
    """
    k_needed = q / root_s
    if k_needed <= conveyance[0]:                     # still inside the banks
        depth = (k_needed * n_ch / w_ch) ** 0.6
        return min(max(5.0 / 3.0 * q / (w_ch * depth), 0.2), 6.0), w_ch
    k = 0
    while k < conveyance.size - 2 and conveyance[k + 1] < k_needed:
        k += 1
    speed = root_s * (conveyance[k + 1] - conveyance[k]) / (section[k + 1] - section[k])
    return min(max(speed, 0.2), 6.0), w_ch + top_width[k + 1]


@njit(cache=True)
def simulate(dn, area_m2, tp_s, qtab, qtab_step, rain_factor, rain_cum, dt,
             length, slope, w_ch, d_bank, conveyance, section, top_width, qref, n_ch,
             lake_area, weir_w, weir_coef, hold, main):
    """Run one storm through the network.

    dn[u]         unit downstream of unit u (-1 = none). Units are ordered upstream-first.
    qtab[u, k]    runoff depth (inches) of unit u after k*qtab_step inches of rain
    rain_factor   share of the centre rain that each unit gets (the storm footprint)
    rain_cum[t]   rain so far at the storm centre (inches)
    length, slope the channel from unit u down to the next unit
    w_ch, d_bank  channel width and bank height
    conveyance, section, top_width   the valley cross-section tables (see wave_speed)
    qref          a typical flood flow at each unit, used to set the wave speed
    Returns flow[u, t] in m3/s at every unit outlet, lake results, and the wave speeds used.
    """
    n, nt = dn.size, rain_cum.size
    flow = np.zeros((n, nt), dtype=np.float32)
    lake_peak_in = np.zeros(n)
    lake_rise = np.zeros(n)
    main_in = np.zeros(nt)
    speeds = np.zeros(n)
    kmax = qtab.shape[1] - 1
    kernel = np.zeros(nt)
    q = np.zeros(nt)
    for u in range(n):
        # ---- 1. rain -> runoff in each step (m3/s if it all arrived at once)
        # ---- 2. spread it out with the unit hydrograph
        tp = max(tp_s[u], 0.5 * dt)
        m = min(nt, int(6.0 * tp / dt) + 2)
        total = 0.0
        for k in range(m):
            x = (k + 0.5) * dt / tp
            kernel[k] = (x * np.exp(1.0 - x)) ** UH_SHAPE
            total += kernel[k]
        for t in range(nt):
            q[t] = flow[u, t]                       # what has arrived from upstream
        prev = 0.0
        for t in range(nt):
            pos = min(rain_cum[t] * rain_factor[u] / qtab_step, kmax - 1e-6)
            k0 = int(pos)
            now = qtab[u, k0] + (qtab[u, k0 + 1] - qtab[u, k0]) * (pos - k0)
            e = (now - prev) * 0.0254 * area_m2[u] / dt
            prev = now
            if e > 0.0:
                e /= total
                for k in range(min(m, nt - t)):
                    q[t + k] += e * kernel[k]
        # ---- 3. a lake at this unit's outlet holds water back
        if lake_area[u] > 0.0:
            h = 0.0
            out_prev = 0.0
            in_prev = 0.0
            for t in range(nt):
                if q[t] > lake_peak_in[u]:
                    lake_peak_in[u] = q[t]
                if u == main:
                    main_in[t] = q[t]
                inflow = 0.5 * (q[t] + in_prev)
                in_prev = q[t]
                if hold[u]:
                    h += inflow * dt / lake_area[u]
                    out = 0.0
                else:
                    # find the new lake level by bisection (water in - water out = change in storage)
                    lo, hi = 0.0, h + inflow * dt / lake_area[u] + 1e-9
                    for _ in range(40):
                        mid = 0.5 * (lo + hi)
                        out = weir_coef * weir_w[u] * mid ** 1.5
                        if lake_area[u] * (mid - h) / dt - inflow + 0.5 * (out + out_prev) > 0.0:
                            hi = mid
                        else:
                            lo = mid
                    h = 0.5 * (lo + hi)
                    out = weir_coef * weir_w[u] * h ** 1.5
                    out_prev = out
                if h > lake_rise[u]:
                    lake_rise[u] = h
                q[t] = out
        for t in range(nt):
            flow[u, t] = q[t]
        # ---- 4. send it down the channel to the next unit
        d = dn[u]
        if d < 0:
            continue
        if length[u] <= 0.0:
            for t in range(nt):
                flow[d, t] += q[t]
            continue
        # The channel below belongs to the next unit: use its size and its flood
        qr = max(qref[d], 0.05)
        speed, top = wave_speed(qr, np.sqrt(slope[u]), conveyance[d], section[d], top_width[d],
                                w_ch[d], d_bank[d], n_ch)
        speeds[u] = speed
        K = length[u] / speed                                     # travel time, s
        X = 0.5 * (1.0 - qr / (slope[u] * top * speed * length[u]))   # 0.5 = no flattening
        X = min(X, dt / (2.0 * K), 1.0 - dt / (2.0 * K))           # keeps the sums stable
        den = 2.0 * K * (1.0 - X) + dt
        c0, c1, c2 = (dt - 2.0 * K * X) / den, (dt + 2.0 * K * X) / den, (2.0 * K * (1.0 - X) - dt) / den
        out = 0.0
        for t in range(nt):
            out = c0 * q[t] + c1 * (q[t - 1] if t > 0 else 0.0) + c2 * out
            flow[d, t] += out
    return flow, lake_peak_in, lake_rise, main_in, speeds


class Network:
    """The stream network and everything needed to run a storm through it."""

    def __init__(self, path, weir_coef, step_min):
        d = np.load(path)
        for k in d.files:
            setattr(self, k, d[k])
        self.n = self.dn.size
        self.weir_coef = float(weir_coef)
        self.dt = step_min * 60.0
        self.step_min = step_min
        self.qref0 = 1.0 * self.up_area_km2          # first guess: 1 m3/s per km2

    def unit_rain_factor(self, centre_x=None, centre_y=None, half_radius_m=None, uniform=1.0):
        """Share of the centre rain falling on each unit (averaged over points 100 m apart)."""
        if half_radius_m is None:
            return np.full(self.n, uniform)
        f = 0.5 ** (((self.sample_x - centre_x) ** 2 + (self.sample_y - centre_y) ** 2) / half_radius_m ** 2)
        return np.bincount(self.sample_unit, f, self.n) / np.maximum(np.bincount(self.sample_unit, minlength=self.n), 1)

    def run(self, rain_steps, rain_factor, run_hours, passes=2):
        """Run a storm. rain_steps = inches per time step at the storm centre.
        The wave speed depends on how big the flood is, so we run twice: once
        to size the flood, once more with the wave speeds that flood implies."""
        nt = int(round(run_hours * 60 / self.step_min))
        cum = np.zeros(nt)
        cum[:len(rain_steps)] = np.cumsum(rain_steps)
        cum[len(rain_steps):] = cum[len(rain_steps) - 1]
        qref = self.qref0
        for _ in range(passes):
            out = simulate(self.dn, self.area_m2, self.tp_s, self.qtab, float(self.qtab_step),
                           np.ascontiguousarray(rain_factor, dtype=np.float64), cum, self.dt,
                           self.length_m, self.slope, self.channel_width_m, self.bank_height_m,
                           self.conveyance, self.section_m2, self.top_width_m, qref, float(self.n_channel),
                           self.lake_area_m2, self.weir_width_m, self.weir_coef, self.hold, int(self.main))
            qref = np.maximum(0.67 * out[0].max(axis=1), 0.05)
        return out
