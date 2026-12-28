"""Every source's data must fit floodrisk/schema.py, and changes in it must be noticed."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd
import shapely

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "tests" / "samples"
sys.path.insert(0, str(ROOT))
from floodrisk import bridges, curve_numbers, library, schema


def sample(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def pipes(n=30):
    one = sample("penndot_pipes.json")["features"][0]["properties"]
    return [dict(one, PIPE_ID=i) for i in range(n)]


class StateFiles(unittest.TestCase):
    """Streams and lakes from each state's file, whatever it calls its columns."""

    def setUp(self):
        self.saved = library.DIR, dict(library._outlines)
        self.tmp = tempfile.TemporaryDirectory()
        library.DIR = Path(self.tmp.name)
        (library.DIR / "streams").mkdir()
        library._outlines.clear()

    def tearDown(self):
        library.DIR = self.saved[0]
        library._outlines.clear()
        library._outlines.update(self.saved[1])
        self.tmp.cleanup()

    def use(self, state, sql=()):
        import sqlite3
        path = library.DIR / "streams" / f"{state}.gpkg"
        path.write_bytes((SAMPLES / f"streams_{state}.gpkg").read_bytes())
        db = sqlite3.connect(path)
        for q in sql:
            db.execute(q)
        db.commit()
        db.close()
        library._outlines[state] = shapely.box(-81, 38, -71, 46)

    def test_every_state(self):
        for state in ("PA", "NY", "NJ", "CT"):
            library._outlines.clear()                    # only this state's file is in use
            for old in library.nhd_files():
                old.unlink()
            self.use(state)
            for kind, source in (("NHDFlowline", "streams"), ("NHDWaterbody", "lakes")):
                with self.subTest(state=state, kind=kind):
                    got = library.nhd(kind, (-80, 39, -72, 45))
                    self.assertGreaterEqual(len(got["features"]), 5)
                    self.assertEqual(list(got["features"][0]["properties"]), [f.name for f in schema.SOURCES[source]])
                    self.assertEqual(schema.conform_features(source, got)[1], [])

    def test_needed_column_gone(self):
        self.use("CT", ["ALTER TABLE NHDWaterbody RENAME COLUMN gnis_name TO title"])
        with self.assertRaisesRegex(schema.SchemaError, "GNIS_NAME"):
            library.nhd("NHDWaterbody", (-80, 39, -72, 45))

    def test_optional_column_gone(self):
        self.use("CT", ["ALTER TABLE NHDWaterbody RENAME COLUMN elevation TO height"])
        got = library.nhd("NHDWaterbody", (-80, 39, -72, 45))
        self.assertIsNone(got["features"][0]["properties"]["ELEVATION"])


class Samples(unittest.TestCase):
    """Today's real data passes with nothing to remark on, and is not altered."""

    def test_penndot(self):
        for name in ("penndot_pipes", "penndot_state_bridges", "penndot_local_bridges"):
            with self.subTest(name):
                before = sample(f"{name}.json")
                after, notes = schema.conform_features(name, copy.deepcopy(before))
                self.assertEqual((after, notes), (before, []))

    def test_by_state(self):
        for name in ("watersheds", "flood_zones"):
            for state, records in sample(f"{name}.json").items():
                with self.subTest(name, state=state):
                    self.assertTrue(records)
                    self.assertEqual(schema.conform(name, records), [])

    def test_bridges(self):
        for state, records in sample("nbi.json").items():
            with self.subTest(state=state):
                raw = pd.DataFrame(records).rename(columns=bridges.NTAD_FIELDS)
                self.assertEqual(schema.conform_table("nbi", raw)[1], [])
                new = bridges.normalise_nbi(raw)
                self.assertEqual(len(new), len(records))
                self.assertTrue(new.lat.between(38, 46).all() and new.lon.between(-81, -71).all())
                self.assertTrue((new.length_ft > 15).all())
                # the older copy's shortened names lead to the same table
                old = raw.rename(columns={v: k for k, v in bridges.NTAD_OLD_FIELDS.items()})[list(bridges.NTAD_OLD_FIELDS)]
                pd.testing.assert_frame_equal(bridges.normalise_nbi(old.rename(columns=bridges.NTAD_OLD_FIELDS)), new)

    def test_bridge_field_lists_agree(self):
        ours = {f.name for f in schema.SOURCES["nbi"]}
        self.assertEqual(set(bridges.NTAD_FIELDS.values()), ours)
        self.assertEqual(set(bridges.NTAD_OLD_FIELDS.values()), ours)

    def test_penndot_bridges_in_common_form(self):
        got = bridges.normalise_penndot(sample("penndot_state_bridges.json")["features"])
        self.assertEqual(list(got.columns), list(bridges.normalise_nbi(pd.DataFrame(sample("nbi.json")["CT"]).rename(
            columns=bridges.NTAD_FIELDS)).columns))


class Changes(unittest.TestCase):
    """What happens when a source changes."""

    def test_needed_column_renamed_stops(self):
        rows = [{("PIPE_HEIGHT" if k == "HEIGHT_INCHES" else k): v for k, v in r.items()} for r in pipes()]
        with self.assertRaisesRegex(schema.SchemaError, "HEIGHT_INCHES.*PIPE_HEIGHT"):
            schema.conform("penndot_pipes", rows)

    def test_missing_scour_rating_stops(self):
        raw = pd.DataFrame(sample("nbi.json")["CT"]).rename(columns=bridges.NTAD_FIELDS).drop(columns="SCOUR_CRITICAL_113")
        with self.assertRaisesRegex(schema.SchemaError, "SCOUR_CRITICAL_113"):
            bridges.normalise_nbi(raw)

    def test_bridge_notes_reach_the_area(self):
        raw = pd.DataFrame(sample("nbi.json")["CT"]).rename(columns=bridges.NTAD_FIELDS).drop(columns="YEAR_BUILT_027")
        self.assertIn("YEAR_BUILT_027", bridges.normalise_nbi(raw).attrs["notes"][0])

    def test_listed_new_name_and_case(self):
        rows = [{"LATDD": 41.0, **{f.name: "1" for f in schema.SOURCES["nbi"] if f.name not in ("lat", "OWNER_022")}, "owner_022": "01"}]
        notes = schema.conform("nbi", rows)
        self.assertEqual((rows[0]["lat"], rows[0]["OWNER_022"]), (41.0, "01"))
        self.assertEqual(notes, ["lat is read from the column LATDD"])

    def test_two_candidates_stop(self):
        with self.assertRaisesRegex(schema.SchemaError, "both"):
            schema.conform("nbi", [{"LATDD": 1, "latdd": 2}])

    def test_optional_column_gone_is_noted(self):
        rows = pipes()
        for r in rows:
            del r["EROSION_SEVERITY"]
        self.assertIn("EROSION_SEVERITY", schema.conform("penndot_pipes", rows)[0])
        self.assertIsNone(rows[0]["EROSION_SEVERITY"])

    def test_blank_or_unreadable_stops(self):
        for value in (None, "", "24 in"):
            with self.subTest(value):
                with self.assertRaisesRegex(schema.SchemaError, "blank or unreadable"):
                    schema.conform("penndot_pipes", [dict(r, HEIGHT_INCHES=value) for r in pipes()])

    def test_numbers_as_text(self):
        rows = [dict(r, HEIGHT_INCHES="24") for r in pipes()]
        schema.conform("penndot_pipes", rows)
        self.assertEqual(rows[0]["HEIGHT_INCHES"], 24.0)

    def test_new_category_is_noted(self):
        rows = pipes()
        rows[0]["DRAIN_FLOW_COND"] = "Z"
        self.assertEqual(schema.conform("penndot_pipes", rows), ["DRAIN_FLOW_COND: categories the model does not know: 'Z' (1)"])
        self.assertEqual(curve_numbers.soil_code("Z"), curve_numbers.UNKNOWN_SOIL)

    def test_other_columns_are_kept(self):
        rows = [dict(r, BRAND_NEW=1) for r in pipes()]
        self.assertEqual(schema.conform("penndot_pipes", rows), [])
        self.assertEqual(rows[0]["BRAND_NEW"], 1)

    def test_no_records(self):
        self.assertEqual(schema.conform("penndot_pipes", []), [])
        empty = pd.DataFrame(columns=list(bridges.NTAD_FIELDS)).rename(columns=bridges.NTAD_FIELDS)
        self.assertEqual(len(bridges.normalise_nbi(empty)), 0)


class Versions(unittest.TestCase):
    def test_versions(self):
        schema.check_version(None, "old data")           # from before versions: version 1
        schema.check_version(schema.FORMAT, "this data")
        with self.assertRaisesRegex(schema.SchemaError, "newer version"):
            schema.check_version(schema.FORMAT + 1, "this data")

    def test_record(self):
        with tempfile.TemporaryDirectory() as d:
            schema.check_area(d)                         # nothing saved: fine
            schema.record(d, "lakes", ["a note"], 5)
            schema.record(d, "streams", [], 7)
            saved = json.loads((Path(d) / "data_format.json").read_text())
            self.assertEqual(saved, {"format": 1, "sources": {"lakes": {"records": 5, "notes": ["a note"]},
                                                              "streams": {"records": 7, "notes": []}}})


class FinishedAreas(unittest.TestCase):
    """The areas already in the project must stay readable, as they are."""

    def test_saved_layers(self):
        layers = {"streams.geojson": "streams", "waterbodies.geojson": "lakes",
                  "bridges_state.geojson": "penndot_state_bridges", "bridges_local.geojson": "penndot_local_bridges"}
        folders = [ROOT / "data" / "processed", *(ROOT / "data" / "locales" / a / "processed" for a in ("ludlow", "meadowbrook"))]
        for folder in folders:
            schema.check_area(folder)
            penndot = {"culverts.geojson": "penndot_pipes"} if (folder / "bridges_state.geojson").exists() else {}
            for file, source in (layers | penndot).items():
                if (folder / file).exists():
                    with self.subTest(folder.parent.name, file=file):
                        saved = json.loads((folder / file).read_text())
                        self.assertEqual(schema.missing(source, saved["features"][0]["properties"])[0], [])
                        schema.conform_features(source, saved)


if __name__ == "__main__":
    unittest.main()
