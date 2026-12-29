"""Set up a new study area from a town name: writes locales/<name>.toml, ready for run_locale.py.

    python scripts/new_area.py "Margaretville" NY
    python scripts/new_area.py "Springfield" PA --county Delaware
    python scripts/new_area.py "Our road" PA --at 41.4147 -75.1772      # centred on a point
    python scripts/new_area.py "Margaretville" NY --name marg           # choose the short name

Places come from the USGS place names in the data library (scripts/download_library.py). The area is
a box of the pilot's size, about 28 km east-west and 24 km north-south, centred on the place.
"""
import argparse
import csv
import io
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk import runlog

if __name__ == "__main__":
    runlog.start(fine=(0, 3))  # before the other imports, so that a failure in them is logged too

import shapely

from floodrisk import library as lib

ROOT = Path(__file__).resolve().parents[1]
HALF_W, HALF_H = 0.17, 0.11                              # degrees: the pilot's size
STATES = {"PA": "Pennsylvania", "NY": "New York", "NJ": "New Jersey", "CT": "Connecticut"}
MAX_NUDGE = 0.08                                         # degrees a box may move to stay inside Pennsylvania
KINDS = ("Populated Place", "Civil")                     # towns and villages first, then townships


def find(place, state, county=None):
    """Every place of that name in the state: (name, kind, county, lat, lon), best match first."""
    path = lib.DIR / "names" / f"{state}.zip"
    if not path.exists():
        sys.exit("The place names are not downloaded yet. Run the data download first, or give --at LAT LON.")
    with zipfile.ZipFile(path) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".txt"))).decode("utf-8-sig")
    want = place.strip().lower()
    out = []
    for r in csv.DictReader(io.StringIO(text), delimiter="|", quoting=csv.QUOTE_NONE):
        if r["feature_class"] not in KINDS or r["state_name"] != STATES[state] or "(historical)" in r["feature_name"]:
            continue
        name = r["feature_name"]
        plain = re.sub(r"^(township|borough|city|town|village) of ", "", name.lower())
        if want not in (name.lower(), plain) or (county and county.lower() != r["county_name"].lower()):
            continue
        lat, lon = float(r["prim_lat_dec"] or 0), float(r["prim_long_dec"] or 0)
        if lat and lon:
            out.append((name, r["feature_class"], r["county_name"], lat, lon))
    out.sort(key=lambda p: KINDS.index(p[1]))
    kept = []                                            # a town and its own township are one choice
    for p in out:
        if not any(p[2] == k[2] and abs(p[3] - k[3]) < 0.15 and abs(p[4] - k[4]) < 0.15 for k in kept):
            kept.append(p)
    return kept


def nudged(box, outline):
    """The box moved as little as possible (up to MAX_NUDGE each way) to lie inside the state, or None."""
    steps = [i / 100 for i in range(-round(MAX_NUDGE * 100), round(MAX_NUDGE * 100) + 1)]
    for dx, dy in sorted(((x, y) for x in steps for y in steps), key=lambda d: d[0] ** 2 + d[1] ** 2):
        b = [round(box[0] + dx, 3), round(box[1] + dy, 3), round(box[2] + dx, 3), round(box[3] + dy, 3)]
        if outline.covers(shapely.box(*b)):
            return b
    return None


def quoted(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("place", help="a town, village or township (with --at: any label you like)")
    ap.add_argument("state", type=str.upper, choices=list(STATES))
    ap.add_argument("--county", help="needed when a state has several places of that name")
    ap.add_argument("--at", nargs=2, type=float, metavar=("LAT", "LON"), help="centre on this point instead")
    ap.add_argument("--name", help="short name for files and folders (default: from the place)")
    args = ap.parse_args()

    place, county = args.place.strip(), args.county
    if args.at:
        lat, lon = args.at
        if not (24 < lat < 50 and -125 < lon < -66):
            sys.exit("--at is latitude then longitude, e.g. --at 41.4147 -75.1772 (longitude is negative here)")
    else:
        found = find(place, args.state, county)
        if not found:
            sys.exit(f"No town, village or township called '{place}' in {STATES[args.state]}"
                     + (f", {county} County" if county else "") + ". Check the spelling, or give a point with --at.")
        if len(found) > 1:
            print(f"{STATES[args.state]} has {len(found)} places called {place}. Say which county:")
            for n, _, c, la, lo in found:
                print(f"  {c} County  ({n}, {la:.3f}, {lo:.3f})")
            sys.exit(3)
        place, _, found_county, lat, lon = found[0]
        place = re.sub(r"^(Township|Borough|City|Town|Village) of (.+)$", r"\2 \1", place)

    outline = lib.state_outline(args.state)
    if args.at and outline is not None and not shapely.contains_xy(outline.buffer(0.005), lon, lat):
        sys.exit(f"That point is not in {STATES[args.state]}. Check the numbers: latitude first, then longitude.")

    slug = args.name or re.sub(r"[^a-z0-9]+", "_", f"{place}_{county or ''}_{args.state}".lower()).strip("_")
    # (a county the user had to give is part of the short name: Pennsylvania has nine Springfields)
    county = county if args.at else found_county
    if not re.fullmatch(r"[a-z0-9_]+", slug):
        sys.exit("A short name is lower-case letters, digits and _ only.")
    path = ROOT / "locales" / f"{slug}.toml"
    if path.exists():
        print(f"AREA {slug}\nThe area '{slug}' is already set up ({path.relative_to(ROOT)}).")
        return

    if (ROOT / "archive" / slug).exists():
        sys.exit(f"'{slug}' is archived (in archive/{slug}). Bring it back from the menu instead of adding it again.")

    box = [round(lon - HALF_W, 3), round(lat - HALF_H, 3), round(lon + HALF_W, 3), round(lat + HALF_H, 3)]
    # PennDOT's records stop at the state line. A box that crosses it would show no culverts or
    # bridges on the far side, so such an area uses the national data throughout.
    # A small move is tried first, to keep PennDOT's real culvert sizes.
    inside = nudged(box, outline) if args.state == "PA" and outline is not None else None
    all_pa, moved = inside is not None, inside is not None and inside != box
    box = inside or box
    where = f"{county} County, " if county else ""
    text = f"""# Settings for one study area ("locale"), written by scripts/new_area.py. See locales/README.md.

name = {quoted(slug)}
place = {quoted(f"{place}, {STATES[args.state]}")}
place_long = {quoted(f"{place} ({where}{STATES[args.state]})")}
bbox = [{', '.join(map(str, box))}]           # west, south, east, north (degrees)
reference_point = {{ name = {quoted(place)}, state = "{args.state}", lon = {lon:.4f}, lat = {lat:.4f} }}
"""
    if all_pa:
        text += '\n# Pennsylvania publishes every state-road pipe (PennDOT)\n[state_data]\nsource = "penndot"\n'
    path.write_text(text, encoding="utf-8")
    print(f"AREA {slug}")
    print(f"Set up {place}, {where}{STATES[args.state]}: {path.relative_to(ROOT)}")
    if moved:
        print("(The box was moved slightly off centre to stay inside Pennsylvania, where culvert sizes are on record.)")
    print("Culverts and bridges: " + ("PennDOT's own records." if all_pa else
                                      "national bridge records; culvert sizes are ESTIMATED (no state records used here)."))


if __name__ == "__main__":
    main()
