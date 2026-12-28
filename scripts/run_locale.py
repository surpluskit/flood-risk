"""Stage 10: run the whole pipeline for one area, from its settings file.

    python scripts/run_locale.py ludlow              # locales/ludlow.toml
    python scripts/run_locale.py locales/ludlow.toml
    python scripts/run_locale.py ludlow --from 20    # pick up again at step 20 (same pass)
    python scripts/run_locale.py ludlow --resume     # carry on after the last step that finished
    python scripts/run_locale.py --list              # the areas, and how far each has got

What it does, in order:
  00          work out the area's settings from national data (saved to <processed>/locale_settings.json)
  01-29       every stage with the TEXTBOOK runoff settings (first pass). Roads and buildings (22)
              are fetched before step 05, which needs the roads to place culverts outside Pennsylvania.
  30          calibrate the runoff settings against the area's stream gauges
  08-29       again, with the calibrated settings (downloads are not repeated)
  31-35       calibration figures, the check against FEMA's flood maps (35, before the report), the
              planner's map, report and storm animation

The locale file can fix the calibration in a [calibration] table instead; then the first pass already
uses it and step 30 is only run as a check. Each step runs as its own process with FLOODRISK_LOCALE set,
so any one step can also be rerun by hand:  FLOODRISK_LOCALE=ludlow python scripts/20_structures.py
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import runlog

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = sorted(p for p in (ROOT / "scripts").glob("[0-9][0-9]_*.py"))
STEP = {int(p.name[:2]): p for p in SCRIPTS}

FETCH = {1, 2, 3, 7, 14, 17, 22, 26}                  # downloads: not repeated in the second pass
FIRST = [0, 1, 2, 3, 22, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 25,
         26, 27, 28, 29]
SECOND = [s for s in range(8, 30) if s not in FETCH]
LAST = [31, 35, 32, 33, 34]


def progress_file(name):
    return ROOT / "data" / "locales" / name / "raw" / "progress.json"


def done_so_far(name):
    p = progress_file(name)
    return json.loads(p.read_text()) if p.exists() else {}


def progress(d):
    """(steps done, steps in all, in words) for an area, given its settings file's contents."""
    report = ROOT / d.get("outputs", {}).get("report", f"docs/locales/{d['name']}/REPORT.md")
    got = done_so_far(d["name"])
    if got and got["done"] < got["of"]:
        return got["done"], got["of"], f"stopped after step {got['step']:02d}, {got['done']} of {got['of']} steps done"
    return (1, 1, "finished") if report.exists() else (0, 1, "not run yet")


def list_areas():
    import tomllib
    for p in sorted((ROOT / "locales").glob("*.toml")):
        d = tomllib.loads(p.read_text(encoding="utf-8"))
        print(f"{d['name']}|{d['place']}|{progress(d)[2]}")


def run(step, env):
    path = STEP[step]
    print(f"\n=== {path.name} " + "=" * max(0, 70 - len(path.name)), flush=True)
    t = time.time()
    r = subprocess.run([sys.executable, str(path)], cwd=ROOT, env=env)
    if r.returncode:
        sys.exit(f"{path.name} failed (exit {r.returncode}) after {time.time() - t:.0f} s. The message above says why. "
                 "Once that is sorted out, carry on from here with --resume.")
    print(f"=== {path.name} done in {time.time() - t:.0f} s", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("locale", nargs="?", help="a name in locales/ or a path to a .toml file")
    ap.add_argument("--from", dest="start", type=int, default=0, help="first step to run")
    ap.add_argument("--pass", dest="which", choices=["first", "second"], default="first",
                    help="which pass --from refers to (default: first)")
    ap.add_argument("--resume", action="store_true", help="carry on after the last step that finished")
    ap.add_argument("--list", action="store_true", help="list the areas and how far each has got")
    args = ap.parse_args()
    if args.list:
        return list_areas()
    if not args.locale:
        ap.error("name an area (--list shows them)")

    env = dict(os.environ, FLOODRISK_LOCALE=args.locale, MPLBACKEND="Agg")
    import tomllib
    path = Path(args.locale) if args.locale.endswith(".toml") else ROOT / "locales" / f"{args.locale}.toml"
    if not path.exists():
        sys.exit(f"There is no area called '{args.locale}'. --list shows the areas.")
    settings = tomllib.loads(path.read_text(encoding="utf-8"))
    fixed, name = "calibration" in settings, settings["name"]
    from floodrisk import library, schema                # here, so that the log catches a failed import
    try:
        library.check_versions()
        if args.resume or args.start:                    # a run from the beginning replaces the area's data
            schema.check_area(ROOT / settings.get("outputs", {}).get("processed", f"data/locales/{name}/processed"))
    except schema.SchemaError as e:
        sys.exit(str(e))

    plan = [("first", s) for s in FIRST] + [("calibrate", 30)]
    if not fixed:
        plan += [("second", s) for s in SECOND]
    plan += [("last", s) for s in LAST]
    total, skipped = len(plan), 0
    if args.resume:
        got = done_so_far(name)
        skipped = got.get("done", 0) if got.get("of") == total else 0
        if skipped >= total:
            print("This area is already finished. Run it without --resume to do it all again.")
            return
        plan = plan[skipped:]
        if skipped:
            print(f"Carrying on: {skipped} of {total} steps were already done.")
    elif args.start:
        names = {"first": ["first", "calibrate"], "second": ["second", "last"]}[args.which]
        begin = next((i for i, (p, s) in enumerate(plan) if p in names and s == args.start), None)
        if begin is None:
            sys.exit(f"step {args.start} is not in the {args.which} pass")
        plan, skipped = plan[begin:], begin

    for i, (phase, step) in enumerate(plan, start=skipped + 1):
        print(f"\n[{i} of {total}]", end="", flush=True)
        textbook = phase in ("first", "calibrate") and not fixed   # a pinned calibration is used throughout
        e = dict(env, FLOODRISK_TEXTBOOK="1") if textbook else env
        run(step, e)
        progress_file(name).parent.mkdir(parents=True, exist_ok=True)
        progress_file(name).write_text(json.dumps({"done": i, "of": total, "phase": phase, "step": step}))
    print("\nAll steps done.")


if __name__ == "__main__":
    runlog.start(skip=("--list",))                       # keeps a copy of everything shown, in logs/
    main()
