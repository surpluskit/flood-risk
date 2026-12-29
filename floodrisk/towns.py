"""Towns and cities: outlines and populations, for keeping bug-out routes out of the big ones.

From the USGS state files the library keeps (boundaries/<state>.gpkg): the Census Bureau's incorporated places
(cities, boroughs, villages) and unincorporated ones, with their 2020 population. A "city" has at least
city_people, a "large town" at least town_people. In Connecticut, Massachusetts and Vermont the places are the
built-up centres and cities; a rural "town" there has no outline of its own in this data and counts as country.
"""
from dataclasses import dataclass

import numpy as np
import shapely

from . import library
from .roadnet import MILE, state_file

TABLES = ("GU_IncorporatedPlace", "GU_UnincorporatedPlace")


@dataclass
class Towns:
    name: list
    state: list
    people: np.ndarray
    outline: np.ndarray
    city_people: int

    @property
    def kind(self):
        return np.where(self.people >= self.city_people, 2, 1)

    def crowd(self, lon, lat):
        """0 open country or a small place, 1 large town, 2 city, for each point."""
        out = np.zeros(len(lon), "i1")
        if len(self.name):
            i, t = shapely.STRtree(self.outline).query(shapely.points(lon, lat), predicate="within")
            np.maximum.at(out, i, self.kind[t].astype("i1"))
        return out

    def at(self, lon, lat):
        """The places a point is in."""
        p = shapely.Point(lon, lat)
        return {i for i, o in enumerate(self.outline) if o.covers(p)}

    def touched(self, route, ends=()):
        """[(name, state, population, miles of the route inside, whether an end of the route is in it)], in order."""
        line = shapely.LineString(route.xy)
        near = shapely.STRtree(self.outline).query(line, predicate="intersects") if len(self.name) else []
        xy = route.xy
        mid, length = (xy[1:] + xy[:-1]) / 2, np.diff(route.at) / MILE
        out = []
        for t in near:
            inside = shapely.contains_xy(self.outline[t], mid[:, 0], mid[:, 1])
            if inside.any() and length[inside].sum() >= 0.05:
                out.append((float(route.at[:-1][inside][0]), self.name[t], self.state[t], int(self.people[t]),
                            round(float(length[inside].sum()), 1), t in ends))
        return [x[1:] for x in sorted(out)]


def load(cache, states, town_people, city_people):
    """Every place in these states with at least town_people. Returns (Towns, states that could not be read)."""
    name, state, people, outline, missing = [], [], [], [], []
    for st in states:
        path = state_file(cache, "boundaries", st)
        if path is None:
            missing.append(st)
            continue
        db = library._open(path)
        try:
            for table in TABLES:
                for blob, n, pop in db.execute(f"SELECT SHAPE, PLACE_NAME, POPULATION FROM {table} WHERE POPULATION >= ?",
                                               (town_people,)):
                    name.append(n.removesuffix(" city (balance)"))
                    state.append(st)
                    people.append(pop)
                    outline.append(shapely.make_valid(library._gpkg_shape(blob)))
        finally:
            db.close()
    outline = np.array(outline, dtype=object)
    shapely.prepare(outline)
    return Towns(name, state, np.array(people, dtype="i8"), outline, city_people), missing


def place(cache, town, state):
    """The outline of a place of any size, or None if it has none of its own."""
    path = state_file(cache, "boundaries", state)
    if path is None:
        return None
    db = library._open(path)
    try:
        for table in TABLES:
            for (blob,) in db.execute(f"SELECT SHAPE FROM {table} WHERE PLACE_NAME = ? COLLATE NOCASE", (town,)):
                return shapely.make_valid(library._gpkg_shape(blob))
    finally:
        db.close()


def outline(cache, state):
    """A state's outline, or None."""
    path = state_file(cache, "boundaries", state)
    if path is None:
        return None
    db = library._open(path)
    try:
        return shapely.union_all([shapely.make_valid(library._gpkg_shape(r[0]))
                                  for r in db.execute("SELECT SHAPE FROM GU_StateOrTerritory")])
    finally:
        db.close()
