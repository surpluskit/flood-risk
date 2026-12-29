"""Streams must end at the sea, and inland areas must not change."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import hydro, sea


def coast(rows=60, cols=120, shore=60):
    """Land falling eastward to a flat sea, with a valley down the middle."""
    r, c = np.mgrid[0:rows, 0:cols]
    dem = np.where(c < shore, (shore - c) * 0.5 + np.abs(r - rows // 2) * 0.2 + 1.5, 0.0).astype("float32")
    return dem, c >= shore


class Find(unittest.TestCase):
    def test_sea_and_not_a_pond(self):
        dem, wet = coast()
        dem[2:5, 2:5], wet[2:5, 2:5] = 0, True           # a small low pond
        got = sea.find(dem, 100, lambda: np.where(wet, 80, 10))         # 100 m cells: the sea is 36 sq km
        self.assertTrue(got[:, 60:].all())
        self.assertFalse(got[:, :60].any())

    def test_high_lake_is_not_sea(self):
        dem, wet = coast()
        self.assertFalse(sea.find(dem + 300, 100, lambda: self.fail("inland areas should not need the land cover")).any())
        self.assertFalse(sea.find(np.where(wet, 5, dem), 100, lambda: np.where(wet, 80, 10)).any())

    def test_low_dry_land_is_not_sea(self):
        dem, _ = coast()
        self.assertFalse(sea.find(dem, 100, lambda: np.full(dem.shape, 30)).any())


class Routing(unittest.TestCase):
    def test_streams_end_at_the_shore(self):
        dem, wet = coast()
        _, down, step, order = hydro.route(dem, 100, wet)
        acc = hydro.cells_upstream(down, order, wet).reshape(dem.shape)
        self.assertEqual(acc[:, 60:].max(), 0)
        self.assertGreater(acc[:, 59].max(), 50)         # the valley's stream reaches the shore
        self.assertLessEqual(acc.max(), 60 * 60)         # and no cell drains more than the land there is
        cells = np.flatnonzero(wet)
        self.assertTrue((down[cells] == cells).all() and (step[cells] == 0).all())
        for branch in hydro.trace_branches(down, acc.ravel() >= 20, dem.shape[1]):
            self.assertFalse(wet.ravel()[branch].any())

    def test_no_sea_is_unchanged(self):
        dem, wet = coast()
        old, new = hydro.route(dem, 100), hydro.route(dem, 100, np.zeros_like(wet))
        for a, b in zip(old, new):
            np.testing.assert_array_equal(a, b)
        np.testing.assert_array_equal(hydro.accumulate(old[1], old[3], np.ones(dem.size)),
                                      hydro.cells_upstream(new[1], new[3], np.zeros_like(wet)))


if __name__ == "__main__":
    unittest.main()
