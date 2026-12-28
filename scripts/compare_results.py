"""Did a change to the code change the results? Compares areas' result files, value by value.

    python scripts/compare_results.py meadowbrook ludlow       # files here, against the last commit
    python scripts/compare_results.py --all --against main     # every area, against a branch or tag
    python scripts/compare_results.py --folders OLD NEW        # any two folders of results

Run an area again after changing the code, then run this before saving the new results to Git. It lists
each table that differs, what moved and by how much. Exit code 0: the same. 1: something differs.
Differences smaller than --tolerance (a share, one part in a million unless given) are rounding, not change.
"""
import argparse
import io
import json
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
KINDS = (".csv", ".json", ".geojson")


def folder(name):
    d = tomllib.loads((ROOT / "locales" / f"{name}.toml").read_text(encoding="utf-8"))
    return d.get("outputs", {}).get("processed", f"data/locales/{name}/processed")


def on_disk(path):
    return {p.name: p.read_bytes() for p in Path(path).iterdir() if p.suffix in KINDS} if Path(path).is_dir() else {}


def in_git(ref, path):
    # safe.directory: in Docker the folder belongs to another user, which Git otherwise refuses
    r = subprocess.run(["git", "-c", f"safe.directory={ROOT.as_posix()}", "archive", ref, path], cwd=ROOT, capture_output=True)
    if r.returncode:
        sys.exit(f"Git could not read {path} at '{ref}': {r.stderr.decode(errors='replace').strip()}")
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        return {Path(m.name).name: t.extractfile(m).read() for m in t if m.isfile() and Path(m.name).suffix in KINDS}


def compare_tables(old, new, tolerance):
    """What differs between two CSV files, in words."""
    a, b = (pd.read_csv(io.BytesIO(x), dtype=str, keep_default_na=False) for x in (old, new))
    said = [f"column {c} is gone" for c in a.columns if c not in b] + [f"column {c} is new" for c in b.columns if c not in a]
    if len(a) != len(b):
        return said + [f"{len(a):,} rows before, {len(b):,} now"]
    for c in (c for c in a.columns if c in b):
        differs = (a[c] != b[c]).to_numpy()
        if not differs.any():
            continue
        x, y = (pd.to_numeric(t[c][differs], errors="coerce").to_numpy(float) for t in (a, b))
        numbers = np.isfinite(x) & np.isfinite(y)
        moved = np.abs(x - y) / np.maximum(np.maximum(np.abs(x), np.abs(y)), 1e-12)
        real = ~numbers | (moved > tolerance)
        if real.any():
            size = f", by up to {100 * moved[numbers].max():.2g}%" if numbers.any() else ""
            said.append(f"{c}: {int(real.sum()):,} of {len(a):,} values differ{size}")
    return said


def compare_json(old, new, tolerance):
    count, first = 0, None

    def walk(a, b, where):
        nonlocal count, first
        if isinstance(a, dict) and isinstance(b, dict):
            for k in {**a, **b}:
                walk(a.get(k, "(absent)"), b.get(k, "(absent)"), f"{where}.{k}" if where else str(k))
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, f"{where}[{i}]")
        elif a != b:
            number = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b))
            if not number or abs(a - b) > tolerance * max(abs(a), abs(b)):
                count += 1
                first = first or f"{where}: {str(a)[:60]} -> {str(b)[:60]}"
    walk(json.loads(old), json.loads(new), "")
    return [f"{count:,} values differ, the first at {first}"] if count else []


def compare(old, new, tolerance=1e-6):
    """{file name: [what differs]} for two sets of {file name: contents}. Empty if nothing does."""
    out = {}
    for name in sorted({*old, *new}):
        if name not in new:
            said = ["is gone"]
        elif name not in old:
            said = ["is new"]
        elif old[name].replace(b"\r\n", b"\n") == new[name].replace(b"\r\n", b"\n"):
            continue
        else:
            said = (compare_tables if name.endswith(".csv") else compare_json)(old[name], new[name], tolerance)
        if said:
            out[name] = said
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("areas", nargs="*", help="names in locales/")
    ap.add_argument("--all", action="store_true", help="every area")
    ap.add_argument("--against", default="HEAD", help="the commit, branch or tag to compare with (default: the last commit)")
    ap.add_argument("--folders", nargs=2, metavar=("OLD", "NEW"), help="compare two folders instead")
    ap.add_argument("--tolerance", type=float, default=1e-6)
    args = ap.parse_args()
    if args.folders:
        jobs = {f"{args.folders[0]} -> {args.folders[1]}": tuple(map(on_disk, args.folders))}
        if not all(all(pair) for pair in jobs.values()):
            sys.exit("One of those folders has no result files in it.")
    else:
        areas = sorted(p.stem for p in (ROOT / "locales").glob("*.toml")) if args.all else args.areas
        if not areas:
            ap.error("name an area, or --all")
        jobs = {a: (in_git(args.against, folder(a)), on_disk(ROOT / folder(a))) for a in areas}
    changed = False
    for name, (old, new) in jobs.items():
        found = compare(old, new, args.tolerance)
        changed |= bool(found)
        print(f"{name}: " + (f"{len(found)} of {len({*old, *new})} files differ" if found else f"the same ({len(new)} files)"))
        for file, said in found.items():
            print(f"  {file}: " + "; ".join(said[:6]) + (f"; and {len(said) - 6} more" if len(said) > 6 else ""))
    sys.exit(1 if changed else 0)


if __name__ == "__main__":
    main()
