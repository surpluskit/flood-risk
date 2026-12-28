"""The before-and-after check must catch real changes and ignore rounding."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.compare_results import compare


class Compare(unittest.TestCase):
    def check(self, name, old, new, *expected):
        got = compare({name: old}, {name: new})
        self.assertEqual(bool(got), bool(expected), got)
        for text in expected:
            self.assertIn(text, "; ".join(got[name]))

    def test_same(self):
        self.check("a.csv", b"x,y\r\n1,2\r\n", b"x,y\n1,2\n")
        self.check("a.csv", b"x\n1.00000000\n", b"x\n1.00000001\n")
        self.check("a.json", b'{"a": 1, "b": [2]}', b'{"b": [2.0], "a": 1}')

    def test_values(self):
        self.check("a.csv", b"x,n\n1,a\n2,b\n", b"x,n\n1,a\n4,c\n", "x: 1 of 2 values differ, by up to 50%", "n: 1 of 2")
        self.check("a.csv", b"x\n1\n", b"x\n\n", "1 rows before, 0 now")
        self.check("a.csv", b"x,y\n1,5\n", b"x,y\n,5\n", "x: 1 of 1 values differ")

    def test_layout(self):
        self.check("a.csv", b"x,y\n1,2\n", b"x,z\n1,2\n", "column y is gone", "column z is new")
        self.check("a.json", b'{"a": {"b": 1}}', b'{"a": {"b": 2}}', "a.b: 1 -> 2")

    def test_files(self):
        self.assertEqual(compare({"a.csv": b"x\n"}, {"b.csv": b"x\n"}), {"a.csv": ["is gone"], "b.csv": ["is new"]})


if __name__ == "__main__":
    unittest.main()
