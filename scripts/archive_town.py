"""Put a finished-with town away, so it no longer shows in the lists, or bring it back.

    python scripts/archive_town.py --list               # every area, and the archived ones
    python scripts/archive_town.py archive ludlow
    python scripts/archive_town.py restore ludlow

A town is its settings file and two folders: locales/<name>.toml, data/locales/<name> and
docs/locales/<name>. They move to the same places under archive/<name>/. Nothing is deleted, copied or
overwritten, and Git is not touched: it sees moved files, and the user decides whether to commit that.

Refused for the pilot (its results are not in folders of its own, and the code falls back on it) and for
a town that is running. A container cannot see the others, so the menu passes the command of each running
one with --running; a log that is still being written counts too, for runs started without Docker.
"""
import argparse
import re
import sys
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import run_locale

ROOT = Path(__file__).resolve().parents[1]
PILOT = "wallenpaupack"
LOG_QUIET_MIN = 15                                       # a log untouched for this long was cut off


class Refused(Exception):
    """Nothing was changed (or everything was put back); the message says why."""


def parts(name):
    """What belongs to a town. The settings file is first: it decides which list the town is in."""
    return [Path("locales") / f"{name}.toml", Path("data") / "locales" / name, Path("docs") / "locales" / name]


def mentions(name, text):
    """Is this town's whole name in the text? (springfield_pa is not in springfield_pa_2)"""
    return re.search(rf"(?<![a-z0-9_]){re.escape(name)}(?![a-z0-9_])", text, re.IGNORECASE) is not None


def being_logged(root, name):
    """Is a run of this town writing a log now? A finished one ends with a 'Result:' line."""
    for p in (root / "logs").glob("*run_locale*.log"):
        try:
            if time.time() - p.stat().st_mtime > LOG_QUIET_MIN * 60:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if mentions(name, text.partition("\n")[0]) and not re.search(r"^Result: ", text, re.MULTILINE):
            return True
    return False


def move(root, pairs):
    """Rename each (from, to). If one fails, the ones already moved go back, and Refused is raised."""
    done = []
    try:
        for old, new in pairs:
            (root / new).parent.mkdir(parents=True, exist_ok=True)
            (root / old).rename(root / new)
            done.append((old, new))
    except OSError as err:
        stuck = []
        for old, new in reversed(done):
            try:
                (root / new).rename(root / old)
            except OSError:
                stuck.append(f"{new.as_posix()} belongs at {old.as_posix()}")
        failed = pairs[len(done)][0].as_posix()
        why = f"{failed} could not be moved ({err.strerror or err}). Close anything that has it open."
        if stuck:
            raise Refused(f"{why} Some files could not be put back either. Move them by hand: {'; '.join(stuck)}.") from err
        raise Refused(f"{why} Everything is back where it was.") from err


def tidy(root, name):
    """Remove the folders under archive/<name> that are now empty (rmdir refuses any other)."""
    base = root / "archive" / name
    for folder in ("data/locales", "docs/locales", "data", "docs", "locales", "."):
        try:
            (base / folder).rmdir()
        except OSError:
            pass


def check_name(name):
    if not re.fullmatch(r"[a-z0-9_]+", name):
        raise Refused("A town's short name is lower-case letters, digits and _ only. --list shows them.")


def archive(root, name, running=()):
    check_name(name)
    settings = root / parts(name)[0]
    if name == PILOT:
        raise Refused("Lake Wallenpaupack is the pilot, which the rest of the project relies on. It cannot be archived.")
    if (root / "archive" / name).exists():
        raise Refused(f"There is already an archive of '{name}', in archive/{name}. It was left alone, and so was the town.")
    if not settings.exists():
        raise Refused(f"There is no area called '{name}'.")
    d = tomllib.loads(settings.read_text(encoding="utf-8"))
    if d.get("name") != name or "outputs" in d:
        raise Refused(f"'{name}' keeps its results in folders of its own choosing (see {parts(name)[0].as_posix()}), "
                      "so it cannot be archived here.")
    if any(mentions(name, r) for r in running):
        raise Refused(f"'{name}' is running now. Wait for it to finish, or stop it, then archive it.")
    if being_logged(root, name):
        raise Refused(f"'{name}' seems to be running: its log is still being written. If that run was cut off, "
                      f"try again in {LOG_QUIET_MIN} minutes.")
    away = Path("archive") / name
    try:
        move(root, [(p, away / p) for p in parts(name) if (root / p).exists()])
    except Refused:
        tidy(root, name)
        raise
    return d.get("place", name)


def restore(root, name):
    check_name(name)
    away = Path("archive") / name
    here = [p for p in parts(name) if (root / away / p).exists()]
    if not here:
        raise Refused(f"There is no archived town called '{name}'.")
    taken = [p.as_posix() for p in here if (root / p).exists()]
    if taken:
        raise Refused(f"Not brought back, because it would overwrite {' and '.join(taken)}. Nothing was changed.")
    # The settings file goes last, so a town cut off halfway is still in the archive's list, to try again.
    move(root, [(away / p, p) for p in reversed(here)])
    tidy(root, name)


def archived(root):
    """(name, place) of every archived town."""
    out = []
    for p in sorted((root / "archive").glob("*/locales/*.toml")):
        if p.stem == p.parents[1].name:
            try:
                out.append((p.stem, tomllib.loads(p.read_text(encoding="utf-8")).get("place", p.stem)))
            except (OSError, ValueError):
                out.append((p.stem, p.stem))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=["archive", "restore"])
    ap.add_argument("name", nargs="?", help="the town's short name")
    ap.add_argument("--running", action="append", default=[], metavar="COMMAND", help="the command of a running container")
    ap.add_argument("--list", action="store_true", help="name|place|state of every area, archived ones last")
    args = ap.parse_args()
    if args.list:
        run_locale.list_areas()
        for name, place in archived(ROOT):
            print(f"{name}|{place}|archived")
        return
    if not (args.action and args.name):
        ap.error("say archive or restore, and a town (--list shows them)")
    try:
        if args.action == "archive":
            place = archive(ROOT, args.name, args.running)
            print(f"{place} is archived, in archive/{args.name}. It can be brought back at any time.")
        else:
            restore(ROOT, args.name)
            print(f"'{args.name}' is back in the lists, as it was.")
    except Refused as err:
        sys.exit(str(err))


if __name__ == "__main__":
    main()
