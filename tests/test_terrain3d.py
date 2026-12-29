"""The 3D viewer's data must say what the model said: heights, sea and flows survive being packed into the page,
north stays north, and the page needs nothing from outside itself."""
import base64
import json
import re
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import sea, terrain3d

BOX = (-72.10, 41.30, -72.04, 41.34)                     # about 5 km by 4.5 km


def save(path, a, box, nodata=None, crs="EPSG:4269"):
    w, s, e, n = box
    tf = rasterio.transform.from_bounds(w, s, e, n, a.shape[1], a.shape[0])
    with rasterio.open(path, "w", driver="GTiff", height=a.shape[0], width=a.shape[1], count=1, dtype=a.dtype,
                       crs=crs, transform=tf, nodata=nodata) as f:
        f.write(a, 1)


def slope(rows=600, cols=800):
    """Ground on a box a little wider than BOX: 100 m, rising 40 m to the north and 80 m to the east."""
    r, c = np.mgrid[0:rows, 0:cols]
    return (100 + 40 * (1 - (r + .5) / rows) + 80 * (c + .5) / cols).astype("float32")


WIDE = (-72.11, 41.29, -72.03, 41.35)


class Heights(unittest.TestCase):
    def check(self, z):
        low, text = terrain3d.pack_heights(z)
        got = terrain3d.unpack_heights(low, text, z.shape)
        self.assertLessEqual(np.abs(got - z).max(), terrain3d.HEIGHT_UNIT_M / 2 + 1e-6)

    def test_come_back(self):
        rng = np.random.default_rng(1)
        self.check(rng.normal(200, 60, (40, 70)))
        self.check(np.zeros((3, 3)) - 4.3)                    # flat, below zero

    def test_cliffs(self):
        z = np.zeros((20, 20))
        z[::2, ::3] = 4300.0                             # the neighbours' guess is off by more than two bytes hold
        z[5, 5] = -80.0
        self.check(z)

    def test_smooth_ground_packs_small(self):
        _, text = terrain3d.pack_heights(slope())
        self.assertLess(len(text), slope().size / 4)


class Flows(unittest.TestCase):
    def test_come_back_within_4_percent(self):
        q = np.geomspace(0.1, 500_000, 97 * 4).reshape(2, 2, 97)
        got = terrain3d.unpack_flows(terrain3d.pack_flows(q), q.shape)
        self.assertLess(np.abs(got / q - 1).max(), 0.04)

    def test_no_flow_is_no_flow(self):
        self.assertEqual(terrain3d.flow_of(terrain3d.flow_code([0, 0.05])).tolist(), [0, 0])

    def test_up_and_down(self):
        q = np.array([[0, 5000, 0, 3, 90000, 0.2]])
        got = terrain3d.unpack_flows(terrain3d.pack_flows(q), q.shape)
        self.assertEqual((got > 0).tolist(), (q > 0).tolist())


class Terrain(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.raw = Path(self.dir.name)
        self.addCleanup(self.dir.cleanup)

    def test_spacing(self):
        rows, cols = terrain3d.grid_shape(BOX)
        self.assertAlmostEqual((BOX[3] - BOX[1]) * terrain3d.M_PER_DEG / (rows - 1), terrain3d.STEP_M, delta=1)
        rows, cols = terrain3d.grid_shape((-73, 41, -71, 43))
        self.assertLess(rows * cols, terrain3d.MAX_POINTS * 1.01)

    def test_none_without_terrain(self):
        self.assertIsNone(terrain3d.terrain(self.raw, BOX))

    def test_north_is_up_and_corners_are_on_the_box(self):
        save(self.raw / "dem.tif", slope(), WIDE)
        z, wet = terrain3d.terrain(self.raw, BOX)
        self.assertIsNone(wet)
        self.assertEqual(z.shape, terrain3d.grid_shape(BOX))
        at = lambda lon, lat: 100 + 40 * (lat - WIDE[1]) / (WIDE[3] - WIDE[1]) + 80 * (lon - WIDE[0]) / (WIDE[2] - WIDE[0])
        w, s, e, n = BOX
        for got, want in ((z[0, 0], at(w, n)), (z[0, -1], at(e, n)), (z[-1, 0], at(w, s)), (z[-1, -1], at(e, s))):
            self.assertAlmostEqual(float(got), want, delta=0.3)

    def test_gaps_take_the_nearest_height(self):
        a = slope()
        a[:, 700:] = -999999
        save(self.raw / "dem.tif", a, WIDE, nodata=-999999)
        z, _ = terrain3d.terrain(self.raw, BOX)
        self.assertFalse(np.isnan(z).any())
        self.assertGreater(z.min(), 90)

    def test_sea_is_flat_and_on_the_right_side(self):
        save(self.raw / "dem.tif", slope(), WIDE)
        wet = np.zeros((600, 800), "uint8")
        wet[300:] = 1                                    # the southern half
        save(self.raw / sea.FILE, wet, WIDE)
        z, got = terrain3d.terrain(self.raw, BOX)
        k = terrain3d.SEA_FINER
        self.assertEqual(got.shape, tuple((n - 1) * k + 1 for n in z.shape))
        self.assertTrue(got[-1].all())
        self.assertFalse(got[0].any())
        self.assertTrue((z[got[::k, ::k]] == 0).all())
        self.assertTrue((z[~got[::k, ::k]] > 90).all())


class Page(unittest.TestCase):
    def setUp(self):
        self.z = slope(9, 17)
        self.wet = np.zeros((17, 33), bool)
        self.wet[12:, 5:] = True
        self.q = np.full((2, 1, 97), 250.0)
        self.text = terrain3d.page("A <b>place</b>", {"reaches": [{"n": "Côte </script> Brook"}]}, self.q, (self.z, self.wet))

    def part(self, name):
        text = re.search(rf'id="d-{name}">([^<]*)<', self.text).group(1)
        return zlib.decompress(base64.b64decode(text))

    def test_holds_the_data(self):
        meta = json.loads(self.part("meta"))
        self.assertEqual(meta["reaches"][0]["n"], "Côte </script> Brook")
        self.assertEqual((meta["grid"]["rows"], meta["grid"]["cols"]), self.z.shape)
        self.assertEqual(len(self.part("heights")), 2 * self.z.size)
        self.assertEqual(len(self.part("flows")), self.q.size)
        bits = np.unpackbits(np.frombuffer(self.part("sea"), "uint8"))[:self.wet.size].reshape(self.wet.shape)
        self.assertTrue((bits == self.wet).all())

    def test_nothing_left_to_fill_in(self):
        self.assertNotRegex(self.text, r"\{\{|/\*[A-Z]+\*/")
        self.assertIn("<h1>Storm over A bplace/b</h1>", self.text)

    def test_needs_nothing_from_outside(self):
        code = terrain3d.TEMPLATE.read_text(encoding="utf-8")
        self.assertNotRegex(code, r"https?://|\bfetch\(|XMLHttpRequest|\bimport\b|type=\"module\"|<link|@import|src=")

    def test_no_sea_inland(self):
        self.assertIn('id="d-sea"></script>', terrain3d.page("Inland", {}, self.q, (self.z, None)))


if __name__ == "__main__":
    unittest.main()
