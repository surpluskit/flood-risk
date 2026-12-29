"""Routes must obey one-way streets and turn bans, differ by direction where the roads do, and keep off interstates
when asked to; the flood screen must flag the right places. A made-up grid of roads near Ithaca, NY: no internet."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from floodrisk import corridor, roadnet, routing, towns

LON, LAT = -76.5, 42.4
ONEWAY = [{"access_type": "denied", "when": {"heading": "backward"}, "between": None}]
WHERE = {}                                               # junction -> (east, north) in km


def at(name, east, north):
    WHERE[name] = (LON + east / 82.2, LAT + north / 111.13)
    return name


def road(rid, stops, cls="secondary", **kw):
    """One road through these junctions, in the form Overture gives it."""
    xy = np.array([WHERE[s] for s in stops])
    cum = roadnet.metres(xy)
    return {"id": rid, "class": cls, "subclass": kw.pop("subclass", None), "names": {"primary": kw.pop("name", rid)},
            "connectors": [{"connector_id": s, "at": float(c / cum[-1])} for s, c in zip(stops, cum)],
            "geometry": shapely.LineString(xy), **kw}


def ban(frm, node, to):
    return {"prohibited_transitions": [{"sequence": [{"connector_id": n, "segment_id": t} for n, t in zip(node, to)],
                                        "final_heading": None, "when": {"heading": "forward"}, "between": None}]}


def router(*rows):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "x.npz"
        roadnet.pack([roadnet.parse_rows(rows)], out)
        net = roadnet.join([out])
    return routing.Router(net)


def go(R, a, b, **kw):
    r = R.route(R.snap(*a), R.snap(*b), **kw)
    return (None, None) if r is None else ([R.net.name[s] for s in dict.fromkeys(R.net.piece["seg"][r.p].tolist())], r)


def between(a, b):
    return tuple(np.mean([WHERE[a], WHERE[b]], axis=0))


class Rules(unittest.TestCase):
    def test_access(self):
        a = roadnet.access
        self.assertEqual((a(ONEWAY, "forward"), a(ONEWAY, "backward")), (roadnet.OPEN, roadnet.CLOSED))
        self.assertEqual(a([{"access_type": "denied", "when": {"mode": ["hgv"]}}], "forward"), roadnet.OPEN)
        self.assertEqual(a([{"access_type": "allowed", "when": {"recognized": ["as_private"]}}], "forward"), roadnet.PRIVATE)
        self.assertEqual(a([{"access_type": "denied", "when": {"during": "Nov-Apr"}}], "forward"), roadnet.CLOSED)
        self.assertEqual(a([{"access_type": "denied", "when": None}, {"access_type": "allowed", "when": {"mode": ["bus"]}}], "forward"),
                         roadnet.CLOSED)
        half = [{"access_type": "denied", "when": None, "between": [0.5, 1.0]}]
        self.assertEqual((a(half, "forward", 0.2), a(half, "forward", 0.8)), (roadnet.OPEN, roadnet.CLOSED))

    def test_a_rule_on_part_of_a_piece_counts_for_all_of_it(self):
        short = [{"access_type": "denied", "when": None, "between": [0.7, 0.72]}]
        self.assertEqual(roadnet.strictest(short, "forward", 0.0, 1.0), roadnet.CLOSED)
        self.assertEqual(roadnet.strictest(short, "forward", 0.0, 0.6), roadnet.OPEN)
        two = [{"max_speed": {"value": v, "unit": "mph"}, "between": b} for v, b in ((60, [0, 0.5]), (30, [0.5, 1]))]
        self.assertAlmostEqual(roadnet.mean_limit(two, "forward", 0, 1), 40)

    def test_size_limits_are_for_lorries(self):
        rule = lambda v, unit: [{"access_type": "denied", "when": {"vehicle": [
            {"dimension": "weight", "comparison": "greater_than", "value": v, "unit": unit}]}}]
        self.assertEqual(roadnet.access(rule(10, "st"), "forward"), roadnet.OPEN)
        self.assertEqual(roadnet.access(rule(1, "t"), "forward"), roadnet.CLOSED)

    def test_road_numbers(self):
        r = [{"network": "US:NY", "ref": "79"}, {"network": "US:I", "ref": "81"}, {"network": "US:PA:former", "ref": "9"}]
        self.assertEqual(roadnet.shields(r), ["I-81", "NY 79"])
        self.assertTrue(roadnet.is_interstate(roadnet.shields([{"network": "US:I:Express", "ref": "95"}]), ""))
        self.assertFalse(roadnet.is_interstate(roadnet.shields([{"network": "US:I:Future", "ref": "86"}]), "Southern Tier Expressway"))

    def test_works(self):
        for n, e in (("a", 0), ("b", 1)):
            at(n, e, 0)
        works = [{"values": ["is_under_construction"], "between": None}]
        planned = roadnet.parse_rows([road("r", "ab", road_flags=works)])["piece"][0]
        in_use = roadnet.parse_rows([road("r", "ab", road_flags=works, speed_limits=[{"max_speed": {"value": 50, "unit": "mph"}}])])["piece"][0]
        self.assertEqual((planned[8], in_use[8]), (roadnet.CLOSED, roadnet.OPEN))


class Ways(unittest.TestCase):
    """a--b--c--d along Main Street, with a loop b-e-f-c to its north."""

    def setUp(self):
        for n, e, k in (("a", 0, 0), ("b", 1, 0), ("c", 2, 0), ("d", 3, 0), ("e", 1, 0.5), ("f", 2, 0.5)):
            at(n, e, k)
        self.west, self.east = between("a", "b"), between("c", "d")

    def test_one_way_sends_each_direction_its_own_way(self):
        R = router(road("West", "ab"), road("Middle", "bc", access_restrictions=ONEWAY), road("East", "cd"),
                   road("Loop", "befc"))
        self.assertEqual(go(R, self.west, self.east)[0], ["West", "Middle", "East"])
        names, back = go(R, self.east, self.west)
        self.assertEqual(names, ["East", "Loop", "West"])
        self.assertEqual(back.breaks_rules(), [])

    def test_banned_turn(self):
        R = router(road("West", "ab", **ban("West", ["b"], ["Middle"])), road("Middle", "bc"), road("East", "cd"), road("Loop", "befc"))
        self.assertEqual(go(R, self.west, self.east)[0], ["West", "Loop", "East"])
        self.assertEqual(go(R, self.east, self.west)[0], ["East", "Middle", "West"])

    def test_ban_over_three_roads(self):
        R = router(road("West", "ab", **ban("West", ["b", "c"], ["Middle", "East"])), road("Middle", "bc"), road("East", "cd"),
                   road("Loop", "befc"))
        self.assertEqual(go(R, self.west, self.east)[0], ["West", "Loop", "East"])

    def test_no_way_is_none_not_a_guess(self):
        R = router(road("West", "ab"), road("Middle", "bc", access_restrictions=ONEWAY), road("East", "cd"))
        self.assertEqual(go(R, self.east, self.west), (None, None))

    def test_private_road_only_at_the_ends(self):
        far = [at("g", -9, 0), "a"], ["d", at("h", 12, 0)]
        private = [{"access_type": "allowed", "when": {"recognized": ["as_private"]}}]
        R = router(road("Out", far[0]), road("West", "ab"), road("Middle", "bc", access_restrictions=private), road("East", "cd"),
                   road("Loop", "befc"), road("On", far[1]))
        self.assertIn("Loop", go(R, between("g", "a"), between("d", "h"))[0])
        self.assertIn("Middle", go(R, self.west, self.east)[0])

    def test_bug_out_keeps_off_interstates_and_towns(self):
        I = [{"network": "US:I", "ref": "81"}]
        R = router(road("West", "ab"), road("Fast", "bc", "motorway", routes=I), road("East", "cd"), road("Loop", "befc"))
        rules = {"interstate_factor": 20, "city_factor": 6, "town_factor": 3, "unpaved_factor": 2}
        P = R.net.piece
        f = routing.reluctance(R.net, rules, np.zeros(len(P)))
        self.assertIn("Fast", go(R, self.west, self.east)[0])
        names, r = go(R, self.west, self.east, factor=f)
        self.assertIn("Loop", names)
        self.assertEqual(r.miles_where(P["interstate"]), 0)
        # A large town on the only other way does not push the route back on to the interstate
        crowd = np.where([R.net.name[s] == "Loop" for s in P["seg"]], 1, 0)
        self.assertIn("Loop", go(R, self.west, self.east, factor=routing.reluctance(R.net, rules, crowd))[0])

    def test_distance_time_and_words(self):
        limit = [{"max_speed": {"value": 40, "unit": "mph"}}]
        at("n", 1, 2)
        R = router(road("Main Street", "abc", speed_limits=limit), road("North Road", "bn", speed_limits=limit))
        r = go(R, WHERE["a"], WHERE["n"])[1]
        self.assertAlmostEqual(r.miles, 3 / 1.609344, delta=0.02)
        self.assertAlmostEqual(r.minutes, 60 * r.miles / (40 * 0.9), delta=0.5)
        self.assertEqual([t["text"] for t in r.turns()],
                         ["Start east on Main Street", "Turn left onto North Road", "Arrive"])
        back = go(R, WHERE["n"], WHERE["a"])[1]
        self.assertIn("Turn right onto Main Street", [t["text"] for t in back.turns()])

    def test_ramp_signs(self):
        sign = [{"labels": [{"value": "Cortland", "type": "unknown"}], "from_connector_id": "b", "to_segment_id": "Ramp",
                 "to_connector_id": "b", "when": {"heading": "forward"}, "final_heading": "forward"}]
        R = router(road("Fast", "abc", "motorway", routes=[{"network": "US:I", "ref": "81"}], destinations=sign), road("West", ["g", "a"]) if "g" in WHERE else
                   road("West", [at("g", -1, 0), "a"]), road("Ramp", "be", "motorway", subclass="link", access_restrictions=ONEWAY, name=None),
                   road("Loop", "ef"))
        words = [t["text"] for t in go(R, between("g", "a"), between("e", "f"))[1].turns()]
        self.assertTrue(any(w.startswith("Take the exit (signed Cortland)") and w.endswith("onto Loop") for w in words), words)

    def test_street_in_the_right_town(self):
        """Two streets share a name: the one inside the town is used, though the other is nearer the point given."""
        R = router(road("1", "ab", "residential", name="Elm Street"), road("2", "ef", "residential", name="Elm Street"))
        town = shapely.box(LON - 0.01, LAT - 0.001, LON + 0.05, LAT + 0.001)
        stop, count, _, inside = R.street_middle("elm street", *between("e", "f"), 5000, town)
        self.assertEqual((count, inside), (2, True))
        self.assertAlmostEqual(stop.lat, LAT, places=4)
        self.assertAlmostEqual(R.street_middle("Elm Street", *between("e", "f"), 5000)[0].lat, WHERE["e"][1], places=4)


class Cells(unittest.TestCase):
    def test_cells_cover_both_ends_and_no_ocean_of_extra(self):
        c = routing.cells_for([((-76.5, 42.44), (-73.76, 42.65))])
        self.assertTrue({"n43w077", "n43w076", "n43w075", "n43w074"} <= set(c))
        self.assertLess(len(c), 13)


class Screen(unittest.TestCase):
    def setUp(self):
        for n, e, k in (("a", 0, 0), ("b", 4, 0), ("c", 8, 0)):
            at(n, e, k)
        deck = [{"values": ["is_bridge"], "between": [0.49, 0.51]}]
        R = router(road("Creek Road", "abc", routes=[{"network": "US:NY", "ref": "13"}], road_flags=deck))
        self.route = go(R, WHERE["a"], WHERE["c"])[1]
        self.line = corridor.Line(self.route)

    def stream(self, east, name, near=0.0):
        g = shapely.LineString([(LON + east / 82.2, LAT - 0.01), (LON + east / 82.2, LAT + 0.01)]) if not near else \
            shapely.LineString([(LON, LAT + near / 111.13), (LON + 8 / 82.2, LAT + near / 111.13)])
        return corridor.shape_m([g])[0], name

    def test_crossings_and_waterways_within_a_mile(self):
        water = {"1": self.stream(2, "Fall Creek"), "2": self.stream(2.03, "Fall Creek"), "3": self.stream(6, ""),
                 "4": self.stream(0, "Near River", 1.5), "5": self.stream(0, "Far River", 1.8)}
        self.assertEqual([(round(a / 1000), n) for a, n, _ in corridor.crossings(self.line, water)], [(2, "Fall Creek"), (6, "")])
        names, _ = corridor.within(self.line, water, 1609.344)
        self.assertEqual({n for n, _, _ in names}, {"Near River", "Fall Creek"})

    def test_bridges_are_found_within_a_piece(self):
        R = self.route
        on = R.bridge
        self.assertAlmostEqual(np.diff(R.at)[on].sum(), 0.02 * R.at[-1], delta=1)
        middle = np.interp(R.at[-1] / 2, R.at[1:][on], R.at[1:][on])
        self.assertAlmostEqual(middle, R.at[-1] / 2, delta=0.011 * R.at[-1])
        water = {"1": self.stream(4, "On The Bridge"), "2": self.stream(5, "Not")}
        self.assertEqual([(n, b) for _, n, b in corridor.crossings(self.line, water)], [("On The Bridge", True), ("Not", False)])

    def test_everything_together(self):
        """A flood zone, a scour-critical bridge and a missing source, without the internet."""
        me = self

        class Water:
            prepare = lambda s, line: None
            near = lambda s, line: {"1": me.stream(2, "Fall Creek")}
            covered = lambda s, line: np.ones(len(line.at) - 1, bool)

        fema = corridor.Fema(Path("nowhere"))
        zone = shapely.box(LON + 1.8 / 82.2, LAT - 0.01, LON + 2.3 / 82.2, LAT + 0.01)
        fema.zones["n43w077"], fema.maps["n43w077"] = (shapely.STRtree([zone]), [False]), np.array([zone.buffer(0.01)])
        nbi = corridor.Bridges(Path("nowhere"))
        B = pd.DataFrame({"brkey": ["X1", "X2"], "road": ["NY 13", "SR 0099"], "crosses": ["SIX MILE CREEK", "SIX MILE CREEK"], "scourcrit": ["3", "2"],
                          "wateradeq": ["8", "8"], "year_built": [1950, 1950], "lon": [LON + 4 / 82.2, LON + 7 / 82.2], "lat": [LAT, LAT + 0.0004]})
        B[["x", "y"]] = corridor.to_m(B[["lon", "lat"]].to_numpy())
        nbi.cells["n43w077"] = B
        got = corridor.screen(self.route, Water(), fema, nbi, [])
        self.assertEqual([(f["mile"], f["level"], f["water"], f["sources"]) for f in got["flags"]],
                         [(1.1, 2, "Fall Creek", ["FEMA"]), (2.5, 2, "Six Mile Creek", ["Bridge record"])])
        self.assertGreater(got["not_checked"]["fema"], 1)
        nbi.cells["n43w077"] = None                      # the bridge records could not be had
        self.assertAlmostEqual(corridor.screen(self.route, Water(), fema, nbi, [])["not_checked"]["bridges"], 5.0, delta=0.1)
        fema.zones["n43w077"] = None                     # nor FEMA's maps: no flags, and it says why
        got = corridor.screen(self.route, Water(), fema, nbi, [])
        self.assertEqual((got["flags"], got["fema_gaps"]), ([], [[0.0, 5.0]]))

    def test_road_names(self):
        same = corridor.same_road
        self.assertTrue(same("SR 0081", "I-81"))
        self.assertTrue(same("ELMWOOD AVENUE", "Elmwood Avenue"))
        self.assertFalse(same("SMITH ROAD", "Jones Road"))
        self.assertFalse(same("NY 13", "NY 130"))


class Towns(unittest.TestCase):
    def test_crowd(self):
        box = lambda e: shapely.box(LON + e, LAT, LON + e + 0.1, LAT + 0.1)
        t = towns.Towns(["Big", "Small"], ["NY", "NY"], np.array([90000, 12000]), np.array([box(0), box(0.2)], dtype=object), 50000)
        self.assertEqual(t.crowd(np.array([LON + 0.05, LON + 0.15, LON + 0.25]), np.full(3, LAT + 0.05)).tolist(), [2, 0, 1])


class Script(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import routes
        self.routes = routes

    def test_example_settings(self):
        S = self.routes.read_settings(ROOT / "routes" / "example.toml")
        self.assertTrue(all(e in S["places"] for p in S["pairs"] for e in p["ends"]))
        self.assertEqual(S["flood"]["waterways_within_miles"], 1.0)
        self.assertEqual(set(S["bug_out"]), set(self.routes.RULES))

    def test_gpx(self):
        import xml.etree.ElementTree as ET
        leg = {"offset": 10.0, "line": [[42.4, -76.5], [42.41, -76.5]], "turns": [{"lat": 42.4, "lon": -76.5, "mile": 0.0, "text": "Start on A & B"}],
               "flood": {"flags": [{"level": 2, "mile": 0.3, "water": "Fall Creek", "road": "NY 13", "why": ["a < b"], "lat": 42.4, "lon": -76.5}]}}
        root = ET.fromstring(self.routes.gpx("A to B", [leg]).encode())
        ns = {"g": "http://www.topografix.com/GPX/1/1"}
        self.assertEqual(len(root.findall(".//g:trkpt", ns)), 2)
        self.assertEqual(root.find("g:wpt/g:name", ns).text, "High: mile 10.3 Fall Creek")

    def test_page_asks_nothing_online_until_told_to(self):
        page = (ROOT / "floodrisk" / "routes_template.html").read_text(encoding="utf-8")
        self.assertIn('<input type="checkbox" id="online">', page)
        self.assertEqual(page.count("tiles.addTo(map)"), 1)      # only in the checkbox's own handler
        self.assertNotIn("<script src", page)


class Private(unittest.TestCase):
    """The repository is public: real destinations and results must never get into it."""

    def test_ignored(self):
        if not (ROOT / ".git").exists():
            self.skipTest("not a git checkout")
        for path in ("routes/my_routes.toml", "routes/results/index.html", "data/routes_cache/roads/x.parquet"):
            r = subprocess.run(["git", "-c", "safe.directory=*", "check-ignore", "-q", path], cwd=ROOT)
            if r.returncode == 128:                      # a worktree's .git points outside the container
                self.assertTrue(any(path.startswith(l.strip().lstrip("/")) for l in (ROOT / ".gitignore").read_text().splitlines()
                                    if l.strip() and not l.startswith("#")), path)
            else:
                self.assertEqual(r.returncode, 0, path)


if __name__ == "__main__":
    unittest.main()
