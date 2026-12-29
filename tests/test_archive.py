"""Archiving a town must never lose, overwrite or half-move anything."""
import contextlib
import io
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import archive_town as at
from scripts import run_locale


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("oldtown_ny", "oldtown_ny_2", "wallenpaupack"):
            self.town(name)

    def town(self, name, results=True):
        files = {f"locales/{name}.toml": f'name = "{name}"\nplace = "Place of {name}"\n'}
        if results:
            files |= {f"data/locales/{name}/raw/progress.json": '{"done": 1, "of": 2, "step": 0}',
                      f"data/locales/{name}/processed/a.csv": "1\n", f"docs/locales/{name}/REPORT.md": "report\n"}
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)

    def files(self):
        return {p.relative_to(self.root).as_posix(): p.read_text() for p in self.root.rglob("*") if p.is_file()}

    def refused(self, words, call, *args):
        """The call is refused with these words, and no file has moved or changed."""
        before = self.files()
        with self.assertRaisesRegex(at.Refused, words):
            call(self.root, *args)
        self.assertEqual(self.files(), before)

    def test_there_and_back(self):
        before = self.files()
        at.archive(self.root, "oldtown_ny")
        for part in at.parts("oldtown_ny"):
            self.assertFalse((self.root / part).exists())
            self.assertTrue((self.root / "archive" / "oldtown_ny" / part).exists())
        self.assertEqual(at.archived(self.root), [("oldtown_ny", "Place of oldtown_ny")])
        self.assertEqual(len(self.files()), len(before))
        at.restore(self.root, "oldtown_ny")
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / "archive" / "oldtown_ny").exists())

    def test_town_never_run(self):
        self.town("new_ny", results=False)
        before = self.files()
        at.archive(self.root, "new_ny")
        at.restore(self.root, "new_ny")
        self.assertEqual(self.files(), before)

    def test_refuses(self):
        self.refused("pilot", at.archive, "wallenpaupack")
        self.refused("no area called", at.archive, "nowhere")
        self.refused("short name", at.archive, "../oldtown_ny")
        self.refused("short name", at.restore, "../oldtown_ny")
        self.refused("no archived town", at.restore, "oldtown_ny")

    def test_refuses_own_folders(self):
        (self.root / "locales/oldtown_ny.toml").write_text('name = "oldtown_ny"\n[outputs]\nmap = "docs/map"\n')
        self.refused("own choosing", at.archive, "oldtown_ny")

    def test_never_overwrites(self):
        at.archive(self.root, "oldtown_ny")
        self.town("oldtown_ny")
        self.refused("already an archive", at.archive, "oldtown_ny")
        self.refused("overwrite", at.restore, "oldtown_ny")

    def test_refuses_running_container(self):
        for command in ("python scripts/run_locale.py oldtown_ny --resume", "python scripts/run_locale.py locales/oldtown_ny.toml",
                        "python scripts/20_structures.py FLOODRISK_LOCALE oldtown_ny"):
            self.refused("running now", at.archive, "oldtown_ny", ["postgres -c a", command])
        at.archive(self.root, "oldtown_ny", ["python scripts/run_locale.py oldtown_ny_2"])   # another town

    def test_refuses_open_log(self):
        log = self.root / "logs" / "2026-01-01_000000_run_locale_oldtown_ny.log"
        log.parent.mkdir()
        log.write_text("Command:  python scripts/run_locale.py oldtown_ny\n\n00:00:00  working\n")
        self.refused("still being written", at.archive, "oldtown_ny")
        long_ago = time.time() - 3600
        os.utime(log, (long_ago, long_ago))              # cut off an hour ago
        at.archive(self.root, "oldtown_ny")
        at.restore(self.root, "oldtown_ny")
        log.write_text(log.read_text() + "\nResult:   FAILED (exit code 1)\n")
        at.archive(self.root, "oldtown_ny")              # just ended

    def fail_on(self, *numbers):
        """Make the nth renames fail, as when a file is open in Windows."""
        real, calls = Path.rename, []

        def rename(path, target):
            calls.append(path)
            if len(calls) in numbers:
                raise PermissionError(13, "Permission denied")
            return real(path, target)
        return mock.patch.object(Path, "rename", rename)

    def test_undoes_a_half_move(self):
        for n in (1, 2, 3):
            with self.subTest(archive=n), self.fail_on(n):
                self.refused("back where it was", at.archive, "oldtown_ny")
                self.assertFalse((self.root / "archive" / "oldtown_ny").exists())
        at.archive(self.root, "oldtown_ny")
        for n in (1, 2, 3):
            with self.subTest(restore=n), self.fail_on(n):
                self.refused("back where it was", at.restore, "oldtown_ny")

    def test_says_where_files_are_if_undo_fails(self):
        with self.fail_on(2, 3), self.assertRaisesRegex(at.Refused, "archive/oldtown_ny/locales/oldtown_ny.toml belongs at"):
            at.archive(self.root, "oldtown_ny")
        at.restore(self.root, "oldtown_ny")              # it can still be brought back

    def test_lists(self):
        at.archive(self.root, "oldtown_ny")
        out = io.StringIO()
        with (mock.patch.object(run_locale, "ROOT", self.root), mock.patch.object(at, "ROOT", self.root),
              mock.patch.object(sys, "argv", ["archive_town.py", "--list"]), contextlib.redirect_stdout(out)):
            run_locale.list_areas()
            self.assertNotIn("oldtown_ny|", out.getvalue())
            at.main()
        self.assertIn("oldtown_ny|Place of oldtown_ny|archived", out.getvalue().splitlines())


if __name__ == "__main__":
    unittest.main()
