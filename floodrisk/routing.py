"""The quickest legal way from A to B, and the quickest way that keeps off interstates and out of cities.

The search runs over directions of road pieces, not junctions, so a banned turn, a one-way street and the time a
turn takes are all part of it. A route from B to A is a search of its own: on divided highways and at ramps the
two differ.

Drive time = length / speed + junction delays, with speed = the signed limit (or, where the data has none, a usual
one for the class of road) x the share of it traffic usually manages on that class. No live or usual congestion,
stops, tolls or weather is in it.

A bug-out route minimises time x "reluctance": each minute on an interstate or in a big town counts as many. So it
gives way only where every other way round is far worse, and what is left is reported.
"""
import math
from dataclasses import dataclass

import numba as nb
import numpy as np
import shapely

from . import library
from .roadnet import CLASSES, CLOSED, MILE, MPH, OPEN, PRIVATE, metres

#             motorway trunk primary secondary tertiary unclassified residential living_street
USUAL_MPH = np.array([62, 55, 48, 43, 37, 32, 27, 12.0])      # where the data has no limit
USUAL_LINK = np.array([42, 38, 32, 30, 28, 25, 22, 12.0])     # ramps
SHARE = np.array([1.00, 0.95, 0.92, 0.90, 0.87, 0.82, 0.75, 0.75])      # of the limit, as driven
UNPAVED_MPH = 25.0
PRIVATE_WITHIN_M = 2000                                  # a private road may be used this close to either end
JUNCTION_S = np.array([0, 1.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0])  # going straight on at a junction, by class of road
TURN = 45.0                                              # degrees: less than this is straight on
U_TURN = 160.0


def hav(lon1, lat1, lon2, lat2):
    """Distance in metres (arrays or numbers)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    h = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(np.asarray(lon2) - lon1) / 2) ** 2
    return 2 * 6371008.8 * np.arcsin(np.sqrt(h))


def cells_for(pairs, stretch=1.22, extra_m=15000):
    """The one-degree cells a sensible route between any of these pairs of (lon, lat) could use: those where
    going by way of the cell is at most `stretch` times the straight distance."""
    out = set()
    for a, b in pairs:
        room = stretch * hav(*a, *b) + extra_m
        pad = 2
        for lat in range(math.floor(min(a[1], b[1])) - pad, math.floor(max(a[1], b[1])) + pad + 1):
            for lon in range(math.floor(min(a[0], b[0])) - pad, math.floor(max(a[0], b[0])) + pad + 1):
                x, y = np.meshgrid(np.linspace(lon, lon + 1, 11), np.linspace(lat, lat + 1, 11))
                inside = any(lon <= p[0] <= lon + 1 and lat <= p[1] <= lat + 1 for p in (a, b))
                if inside or (hav(*a, x, y) + hav(x, y, *b)).min() <= room:
                    out.add(library.cell_name(lat + 1, lon))
    return sorted(out)


# ------------------------------------------------------------------ costs
def seconds(net):
    """Drive time of every direction of every piece, without junction delays."""
    P, link = net.piece, net.link[net.piece["seg"]]
    usual = np.where(link, USUAL_LINK[P["cls"]], USUAL_MPH[P["cls"]])
    out = np.zeros(2 * len(P))
    for d, f in enumerate(("mph_f", "mph_b")):
        mph = np.where(P[f] > 0, P[f], usual) * SHARE[P["cls"]]
        mph = np.where(link & (P[f] > 0), np.minimum(mph, 45), mph)
        mph = np.where(P["unpaved"], np.minimum(mph, UNPAVED_MPH), mph)
        out[d::2] = net.length / (mph * MPH)
    return out


def reluctance(net, rules, crowd):
    """How many minutes one minute on each piece counts as, for a bug-out route. crowd: 0 open country,
    1 large town, 2 city (see towns.py)."""
    P = net.piece
    f = np.ones(len(P))
    f = np.where(crowd == 1, rules["town_factor"], f)
    f = np.where(crowd == 2, rules["city_factor"], f)
    f = np.where(P["unpaved"], f * rules["unpaved_factor"], f)
    return np.where(P["interstate"], np.maximum(f, rules["interstate_factor"]), f)


def adjacency(net):
    """Directions leaving each junction: out[first[n]:first[n + 1]]."""
    n = int(max(net.a.max(), net.b.max())) + 1
    leave = np.empty(2 * len(net.a), "i4")
    leave[0::2], leave[1::2] = net.a, net.b
    order = np.argsort(leave, kind="stable").astype("i4")
    return np.searchsorted(leave[order], np.arange(n + 1)).astype("i8"), order


@nb.njit(cache=True)
def _turn_seconds(diff, degree, cls_from, cls_to, link_to, straight):
    """Time lost at a junction. degree: how many pieces meet there (2 = the road just carries on)."""
    if degree <= 2:
        return 0.0
    t = straight[cls_from]
    if link_to or cls_from == 0:
        return t                                         # ramps and merges
    a = abs(diff)
    if a > 45.0:
        t += 10.0 if diff < 0 else 5.0                   # left waits for oncoming traffic, right does not
        if cls_to < cls_from or cls_to <= 2:
            t += 5.0                                     # on to a busier road: a stop sign or light
    return t


@nb.njit(cache=True)
def _search(first, order, head, cost, factor, bout, bin_, cls, link, straight, ban_from, ban_to, extra_from, extra_to,
            src, src_cost, dst, dst_cost, u_turn, fuss):
    """Dijkstra over directions. Returns (last direction, the direction before each, total cost)."""
    n = len(cost)
    best = np.full(n, np.inf)
    prev = np.full(n, -1, np.int64)
    done = np.zeros(n, np.bool_)
    target = np.full(n, -1.0)
    for i in range(len(dst)):
        target[dst[i]] = dst_cost[i]
    heap = [(0.0, np.int64(-1), np.int64(-1))]
    heap.pop()
    for i in range(len(src)):
        best[src[i]] = src_cost[i]
        heapq_push(heap, (src_cost[i], np.int64(src[i]), np.int64(0)))
    end, end_cost = np.int64(-1), np.inf
    while len(heap):
        c, e, _ = heapq_pop(heap)
        if c >= end_cost:
            break
        if done[e]:
            continue
        done[e] = True
        if target[e] >= 0 and c - target[e] < end_cost:  # target: the part of this piece beyond the destination
            end, end_cost = e, c - target[e]
        v = head[e]
        lo, hi = first[v], first[v + 1]
        degree = hi - lo
        b0 = np.searchsorted(ban_from, e)
        banned_here = b0 < len(ban_from) and ban_from[b0] == e
        x_here = False
        for k in range(len(extra_from)):
            if extra_from[k] == e:
                x_here = True
        for j in range(lo, hi):
            f = np.int64(order[j])
            if done[f] or cost[f] == np.inf or (f >> 1) == (e >> 1):
                continue
            diff = (bout[f] - bin_[e] + 540.0) % 360.0 - 180.0
            if degree > 2 and abs(diff) > u_turn:
                continue
            if banned_here:
                k, bad = b0, False
                while k < len(ban_from) and ban_from[k] == e:
                    if ban_to[k] == f:
                        bad = True
                        break
                    k += 1
                if bad:
                    continue
            if x_here:
                bad = False
                for k in range(len(extra_from)):
                    if extra_from[k] == e and extra_to[k] == f:
                        bad = True
                if bad:
                    continue
            wait = _turn_seconds(diff, degree, cls[e >> 1], cls[f >> 1], link[f >> 1], straight)
            new = c + cost[f] + wait * factor[f >> 1]
            if degree > 2 and (abs(diff) > 45.0 or (link[f >> 1] and not link[e >> 1])):
                new += fuss                              # a simpler route is worth a little time
            if new < best[f]:
                best[f] = new
                prev[f] = e
                heapq_push(heap, (new, f, np.int64(0)))
    return end, prev, end_cost


@nb.njit(cache=True)
def heapq_push(heap, item):
    heap.append(item)
    i = len(heap) - 1
    while i > 0:
        up = (i - 1) >> 1
        if heap[up][0] <= item[0]:
            break
        heap[i] = heap[up]
        i = up
    heap[i] = item


@nb.njit(cache=True)
def heapq_pop(heap):
    top = heap[0]
    last = heap.pop()
    n = len(heap)
    if n:
        i = 0
        while True:
            c = 2 * i + 1
            if c >= n:
                break
            if c + 1 < n and heap[c + 1][0] < heap[c][0]:
                c += 1
            if heap[c][0] >= last[0]:
                break
            heap[i] = heap[c]
            i = c
        heap[i] = last
    return top


# ------------------------------------------------------------------ places on the network
@dataclass
class Stop:
    """A point on a road: the piece it is on and how far along it."""
    piece: int
    along: float                                         # metres from the piece's start, as drawn
    lon: float
    lat: float
    off_m: float                                         # how far the asked-for point is from the road


class Router:
    def __init__(self, net):
        self.net = net
        self.first, self.order = adjacency(net)
        P = net.piece
        m = 2 * len(P)
        self.time = seconds(net)
        self.head = np.empty(m, "i4")
        self.head[0::2], self.head[1::2] = net.b, net.a
        self.bout, self.bin = np.empty(m, "f4"), np.empty(m, "f4")
        self.bout[0::2], self.bout[1::2] = P["out"], (P["in"] + 180) % 360
        self.bin[0::2], self.bin[1::2] = P["in"], (P["out"] + 180) % 360
        self.access = np.empty(m, "i1")
        self.access[0::2], self.access[1::2] = P["acc_f"], P["acc_b"]
        self.link = net.link[P["seg"]]

    def snap(self, lon, lat, street=None):
        """The nearest point on a road (on a street of this name if given) that cars may use."""
        P = self.net.piece
        near = (np.abs(P["lat"] - lat) < 0.15) & (np.abs(P["lon"] - lon) < 0.2)
        near &= (P["acc_f"] != CLOSED) | (P["acc_b"] != CLOSED)
        near &= P["cls"] != 0                            # nobody starts out on a motorway
        near &= ~self.link
        found = np.flatnonzero(near)
        if street:
            names = {i for i in set(P["seg"][found].tolist()) if self.net.name[i].lower() == street.lower()}
            found = np.array([p for p in found if int(P["seg"][p]) in names], dtype="i8")
        if not len(found):
            raise LookupError(f"no road{' called ' + street if street else ''} found near there")
        found = found[np.argsort(hav(lon, lat, P["lon"][found], P["lat"][found]))][:400]
        k = math.cos(math.radians(lat))
        best = None
        for p in found:
            xy = self.net.line(2 * int(p))
            line = shapely.LineString(np.column_stack([xy[:, 0] * k, xy[:, 1]]))
            pt = shapely.Point(lon * k, lat)
            off = line.distance(pt) * 111132
            if best is None or off < best[0]:
                q = line.interpolate(line.project(pt))
                share = line.project(pt) / line.length
                best = off, int(p), share, q.x / k, q.y
        off, p, share, x, y = best
        return Stop(p, share * float(self.net.length[p]), x, y, off)

    def street_middle(self, street, lon, lat, within_m, outline=None):
        """The middle of the named street in a place: (Stop, how many streets of that name are near, metres, whether
        it is inside the place's outline). Inside the outline the longest wins; else the nearest.

        The data has no house numbers, so a street is all an address can be matched to."""
        P = self.net.piece
        d = hav(lon, lat, P["lon"], P["lat"])
        found = [int(p) for p in np.flatnonzero(d < within_m) if self.net.name[int(P["seg"][p])].lower() == street.lower()]
        if not found:
            raise LookupError(f'no street called "{street}" within {within_m / MILE:.0f} miles of there')
        group = {}                                       # pieces that share a junction are one street
        for p in found:
            ends = {int(self.net.a[p]), int(self.net.b[p])}
            same = [g for g in group if group[g][0] & ends]
            joined = (ends.union(*(group[g][0] for g in same)), sum((group[g][1] for g in same), [p]))
            for g in same:
                del group[g]
            group[p] = joined
        streets = [g[1] for g in group.values()]
        inside = [0.0 if outline is None else sum(float(self.net.length[p]) for p in g if outline.covers(shapely.Point(P["lon"][p], P["lat"][p])))
                  for g in streets]
        k = int(np.argmax(inside)) if max(inside) > 0 else int(np.argmin([min(d[p] for p in g) for g in streets]))
        pieces = streets[k]
        x = np.average(P["lon"][pieces], weights=self.net.length[pieces])
        y = np.average(P["lat"][pieces], weights=self.net.length[pieces])
        return self.snap(x, y, street), len(streets), float(self.net.length[pieces].sum()), inside[k] > 0

    def route(self, start, end, factor=None, fuss=0.0):
        """The best way from one Stop to another, or None. factor: see reluctance(). fuss: seconds of detour worth
        taking to save one turn or exit (used to choose the way, not counted in its time)."""
        net, P = self.net, self.net.piece
        factor = np.ones(len(P)) if factor is None else factor
        near = np.minimum(hav(start.lon, start.lat, P["lon"], P["lat"]), hav(end.lon, end.lat, P["lon"], P["lat"]))
        ok = (self.access == OPEN) | ((self.access == PRIVATE) & np.repeat(near < PRIVATE_WITHIN_M, 2))
        cost = np.where(ok, self.time * np.repeat(factor, 2), np.inf)

        def part(stop, d, before):
            """The share of a direction that lies before (or after) the stop."""
            s = stop.along / max(float(net.length[stop.piece]), 0.01)
            s = 1 - s if d & 1 else s
            return s if before else 1 - s
        src = [d for d in (2 * start.piece, 2 * start.piece + 1) if ok[d]]
        dst = [d for d in (2 * end.piece, 2 * end.piece + 1) if ok[d]]
        if start.piece == end.piece:
            raise ValueError("both ends are on the same piece of road")
        if not src or not dst:
            return None
        src_cost = np.array([cost[d] * part(start, d, False) for d in src])
        dst_cost = np.array([cost[d] * part(end, d, False) for d in dst])
        extra = np.zeros((0, 2), "i8")
        for _ in range(12):
            last, prev, total = _search(self.first, self.order, self.head, cost, factor, self.bout, self.bin, P["cls"],
                                        self.link, JUNCTION_S, net.ban_from, net.ban_to, extra[:, 0], extra[:, 1],
                                        np.array(src, "i8"), src_cost, np.array(dst, "i8"), dst_cost, U_TURN,
                                        float(fuss))
            if last < 0:
                return None
            path = [int(last)]
            while prev[path[-1]] >= 0:
                path.append(int(prev[path[-1]]))
            path.reverse()
            broken = self.long_bans_broken(path)
            if not broken:
                return Route(self, path, part(start, path[0], True), 1 - part(end, path[-1], False), float(total))
            extra = np.vstack([extra, broken])           # that last turn is ruled out, and the search run again
        raise RuntimeError("no route found that keeps to every turn rule")

    def long_bans_broken(self, path):
        """The last turn of every ban over several roads that this path breaks."""
        if not hasattr(self, "_long"):
            self._long = {}
            for frm, via, last in self.net.long_bans:
                for f in frm:
                    self._long.setdefault(f, []).append((via, set(last)))
        seg, out = self.net.piece["seg"], []
        for i, d in enumerate(path):
            for via, last in self._long.get(d, ()):
                j, k = i + 1, 0
                while k < len(via) and j < len(path) and seg[path[j] >> 1] == via[k]:
                    while j < len(path) and seg[path[j] >> 1] == via[k]:
                        j += 1
                    k += 1
                if k == len(via) and j < len(path) and (path[j - 1], path[j]) in last:
                    out.append((path[j - 1], path[j]))
        return out


# ------------------------------------------------------------------ a finished route
class Route:
    def __init__(self, router, path, skip, stop_at, cost):
        net, P = router.net, router.net.piece
        self.net, self.path, self.cost = net, path, cost
        self.p = np.array([d >> 1 for d in path])
        full = net.length[self.p].astype(float)
        share = np.ones(len(path))
        share[0] -= skip
        share[-1] -= 1 - stop_at
        self.metres = full * share
        self.end = np.cumsum(self.metres)                # distance from the start at the end of each piece
        self.begin = self.end - self.metres
        self.seconds = router.time[path] * share
        self.waits = np.zeros(len(path))
        for i, (e, f) in enumerate(zip(path, path[1:])):
            v = router.head[e]
            diff = self.turn(router, e, f)
            degree = router.first[v + 1] - router.first[v]
            self.waits[i] = _turn_seconds(diff, degree, P["cls"][e >> 1], P["cls"][f >> 1], bool(router.link[f >> 1]), JUNCTION_S)
        self.clock = np.cumsum(self.seconds + self.waits)
        self.link = router.link[self.p]
        self.degree = np.array([router.first[router.head[d] + 1] - router.first[router.head[d]] for d in path])
        self.router = router
        lines = [net.line(d) for d in path]
        lines[0] = cut(lines[0], skip, 1)
        lines[-1] = cut(lines[-1], 0, stop_at)
        self.bridge, self.tunnel = self._decks(lines, skip * full[0])
        self.piece_of_point = np.concatenate([np.full(len(l) - (i > 0), i) for i, l in enumerate(lines)])
        self.xy = np.vstack([l if i == 0 else l[1:] for i, l in enumerate(lines)])
        cum = metres(self.xy)
        self.at = cum * (self.end[-1] / cum[-1])         # distance from the start at each point

    def _decks(self, lines, skipped):
        """For each short line of the route, whether it is on a bridge and whether it is in a tunnel."""
        out = []
        for i, (d, l) in enumerate(zip(self.path, lines)):
            flags = np.zeros((len(l) - 1, 2), bool)
            p = self.net.piece[d >> 1]
            decks = self.net.deck.get(int(p["seg"]), ())
            if decks:
                cum = metres(l) + (skipped if i == 0 else 0)
                mid = (cum[1:] + cum[:-1]) / 2
                mid = p["to_m"] - mid if d & 1 else p["from_m"] + mid
                for lo, hi, tunnel in decks:
                    flags[(mid > lo) & (mid < hi), int(tunnel)] = True
            out.append(flags)
        out = np.vstack(out)
        return out[:, 0], out[:, 1]

    @staticmethod
    def turn(router, e, f):
        """Degrees turned from one direction into the next: left is negative."""
        return float((router.bout[f] - router.bin[e] + 540) % 360 - 180)

    @property
    def miles(self):
        return self.end[-1] / MILE

    @property
    def minutes(self):
        return self.clock[-1] / 60

    def miles_where(self, flag):
        """Miles of the route on pieces for which a per-piece array is true."""
        return float(self.metres[np.asarray(flag)[self.p]].sum() / MILE)

    def label(self, i):
        """What a driver would call the road: its numbers, else its name."""
        P = self.net.piece[self.p[i]]
        return self.net.refs[P["ref"]] or self.net.name[P["seg"]]

    def place(self, i):
        """label(), for a list: never empty."""
        return self.label(i).replace("; ", " / ") or ("ramp" if self.link[i] else "unnamed road")

    def breaks_rules(self):
        """Anything on this route a car may not do (a check on the search itself: always empty)."""
        r, out = self.router, []
        bans = set(zip(self.net.ban_from.tolist(), self.net.ban_to.tolist()))
        for i, d in enumerate(self.path):
            if r.access[d] == CLOSED:
                out.append(("closed or one-way", i))
        for i, (e, f) in enumerate(zip(self.path, self.path[1:])):
            if (e, f) in bans:
                out.append(("banned turn", i))
            leaves = self.net.b[f >> 1] if f & 1 else self.net.a[f >> 1]
            if r.head[e] != leaves:
                out.append(("gap", i))
        return out + [("banned turn", t) for t in r.long_bans_broken(self.path)]

    # -------------------------------------------------------------- directions in words
    def turns(self):
        """The turn list: [{"mile", "text", "miles" (until the next), "lon", "lat"}]."""
        steps, P = [], self.net.piece
        words = [("Turn sharp left", -180, -120), ("Turn left", -120, -45), ("Bear left", -45, -20),
                 ("Continue", -20, 20), ("Bear right", 20, 45), ("Turn right", 45, 120), ("Turn sharp right", 120, 181)]

        def add(i, text):
            j = np.searchsorted(self.at, self.begin[i])
            j = min(j, len(self.xy) - 1)
            steps.append({"mile": round(self.begin[i] / MILE, 1), "text": text, "i": i,
                          "lon": float(self.xy[j][0]), "lat": float(self.xy[j][1])})

        def road(i):
            seg = P["seg"][self.p[i]]
            ref, name = self.net.refs[P["ref"][self.p[i]]].replace("; ", " / "), self.net.name[seg]
            return f"{ref} ({name})" if ref and name and name not in ref else ref or name or "an unnamed road"

        first = self._compass(0)
        add(0, f"Start {first} on {road(0)}")
        i, n = 1, len(self.path)
        here = self.label(0)
        while i < n:
            diff = self.turn(self.router, self.path[i - 1], self.path[i])
            if self.link[i] and not self.link[i - 1]:    # a ramp: described once, with the road it leads to
                j = i
                while j < n and self.link[j]:
                    j += 1
                sign = self._sign(i - 1, j)
                far = f" onto {road(j)}" if j < n else ""
                same = j < n and set(self.label(j).split("; ")) & set(here.split("; ")) and self.label(j)
                side = "left" if diff < -45 else "right" if diff > 45 else ""
                if self.end[j - 1] - self.begin[i] < 60 and side:      # a slip lane at an ordinary junction
                    text = f"Turn {side}{far}"
                elif P["cls"][self.p[i - 1]] == 0:
                    text = f"Take the exit{sign}{far}" if not same else f"Keep on the ramp{sign} to stay on {road(j)}"
                else:
                    text = f"Take the ramp{' on the ' + side if side else ''}{sign}{far}"
                if j < n and P["cls"][self.p[j]] <= 1:
                    text += f", {self._compass(j)}"
                add(i, text)
                i = j
                here = self.label(j) if j < n else here
                i += 1
                continue
            new = self.label(i)
            shared = set(new.split("; ")) & set(here.split("; ")) if new else {""}
            word = next(w for w, lo, hi in words if lo <= diff < hi)
            real = self.degree[i - 1] > 2
            if not shared and (real or new) and self._lasts(i, new):
                if word == "Continue":
                    add(i, f"Continue onto {road(i)}")
                else:
                    add(i, f"{word} onto {road(i)}")
                here = new
            elif shared and real and abs(diff) >= 60 and new:
                add(i, f"{word} to stay on {road(i)}")
                here = new
            elif shared and new:
                here = new
            i += 1
        for s, t in zip(steps, steps[1:] + [None]):
            stop = self.begin[t["i"]] if t else self.end[-1]
            s["miles"] = round((stop - self.begin[s.pop("i")]) / MILE, 1)
        steps.append({"mile": round(self.miles, 1), "text": "Arrive", "miles": 0.0,
                      "lon": float(self.xy[-1][0]), "lat": float(self.xy[-1][1])})
        return steps

    def _lasts(self, i, label):
        """Whether a new road name holds for 100 m or a real turn is made: names flicker at junctions."""
        diff = abs(self.turn(self.router, self.path[i - 1], self.path[i]))
        j = i
        while j < len(self.path) and self.label(j) == label:
            j += 1
        return diff >= 45 or self.end[j - 1] - self.begin[i] > 100

    def _compass(self, i):
        """The way the route heads over its next 3 miles, or up to its next turn."""
        j = i
        while j + 1 < len(self.path) and self.end[j] - self.begin[i] < 5000 and abs(self.turn(self.router, self.path[j], self.path[j + 1])) < 45:
            j += 1
        a = np.searchsorted(self.at, self.begin[i])
        b = min(np.searchsorted(self.at, min(self.end[j], self.begin[i] + 5000)), len(self.xy) - 1)
        a = min(a, b)
        dx = (self.xy[b][0] - self.xy[a][0]) * math.cos(math.radians(self.xy[a][1]))
        ang = math.degrees(math.atan2(dx, self.xy[b][1] - self.xy[a][1])) % 360
        return ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][round(ang / 45) % 8]

    def _sign(self, i, j):
        """What the signs for this ramp say, from the data: " (signed Albany, Utica)"."""
        ways = {int(self.net.sid[self.net.piece["seg"][self.p[k]]]) for k in range(i + 1, min(j + 1, len(self.p)))}
        from .roadnet import key64
        for k in range(i, min(j, len(self.p))):
            for _, _, to, _, labels in self.net.dest.get(int(self.net.piece["seg"][self.p[k]]), ()):
                if key64(to) in ways and labels:
                    return f" (signed {', '.join(labels[:4])})"
        return ""


def cut(xy, a, b):
    """The part of a line between two shares of its length."""
    cum = metres(xy)
    lo, hi = a * cum[-1], b * cum[-1]
    end = lambda d: [np.interp(d, cum, xy[:, 0]), np.interp(d, cum, xy[:, 1])]
    return np.vstack([end(lo), xy[(cum > lo) & (cum < hi)], end(hi)])
