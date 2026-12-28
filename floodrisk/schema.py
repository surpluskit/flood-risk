"""The project's own data format: which fields each source must give, and what they are called here.

Agencies rename columns, change types and add categories. Every source is checked against this file as its
data arrives, and renamed to the names below. The model steps only ever see these names. The rules:

  - a needed column that is missing, or mostly blank or unreadable, stops the run and says so
  - an optional column that is missing, or a category not listed here, is noted and the run carries on
  - names are never guessed. Upper and lower case count as the same; any other new name is added by hand to
    `also` below, once someone has checked that it means the same thing

To follow a renamed column: add its new name to that field's `also`. Keep the old names: saved data has them.
What was found is saved with each area's results, in data_format.json.

FORMAT is the version of the saved data's layout. Data with no version on it is version 1, the layout in use
before versions were recorded. Raise it only when a field below changes its own name, unit or meaning, and
then say in OLDER what to do with data saved before.
"""
import json
from dataclasses import dataclass
from pathlib import Path

FORMAT = 1
OLDER = {}                                               # version: what a user with data that old should do
ENOUGH = 20                                              # judge the share of blanks only from this many records


class SchemaError(Exception):
    """A source's data does not have what the model needs."""


@dataclass(frozen=True)
class Field:
    name: str                                            # our name
    needed: bool = True
    number: bool = False
    unit: str = ""
    also: tuple = ()                                     # other names sources have used for the same thing
    known: frozenset = None                              # every category the model understands
    max_blank: float = None                              # more than this share blank or unreadable: stop


def F(name, known=None, **kw):
    return Field(name, known=frozenset(map(str, known)) if known is not None else None, **kw)


RATING = ["N", *range(10)]                               # the bridge inspectors' 0-9, N = not applicable
_PENNDOT_BRIDGE = [
    F("BRKEY"), F("FACILITY", needed=False), F("FEATINT", needed=False), F("MAINT_RESP_DESC", needed=False),
    F("YEARBUILT", needed=False, number=True), F("LENGTH", number=True, unit="ft"),
    F("MAXSPAN", number=True, unit="ft"), F("SERVTYPUND", known=range(10), max_blank=0.5),
    F("WATERADEQ", known=RATING, max_blank=0.5), F("SCOURCRIT", known=[*RATING, "T", "U"]),
    F("CHANRATING", known=RATING), F("CULVRATING", known=RATING, max_blank=0.5)]

SOURCES = {
    "streams": [                                         # USGS NHD flow lines (this layer's names are lower case)
        F("permanent_identifier"), F("gnis_id", needed=False), F("gnis_name"), F("reachcode", needed=False),
        F("ftype", needed=False, number=True), F("fcode", needed=False, number=True),
        F("lengthkm", needed=False, number=True, unit="km"), F("flowdir", needed=False),
        F("wbarea_permanent_identifier", needed=False)],
    "lakes": [                                           # USGS NHD water bodies (and this one's upper case)
        F("PERMANENT_IDENTIFIER"), F("GNIS_ID", needed=False), F("GNIS_NAME"), F("REACHCODE", needed=False),
        F("FTYPE", number=True, max_blank=0.1, known=[361, 378, 390, 436, 466, 493]), F("FCODE", needed=False, number=True),
        F("AREASQKM", number=True, unit="sq km", max_blank=0.5), F("ELEVATION", needed=False, number=True, unit="m")],
    "watersheds": [F("huc12", max_blank=0.0), F("tohuc", max_blank=0.5), F("states", max_blank=0.5)],     # USGS WBD
    "penndot_pipes": [
        F("PIPE_ID", max_blank=0.0), F("ST_RT_NO", max_blank=0.5), F("CTY_CODE", max_blank=0.5),
        F("HEIGHT_INCHES", number=True, unit="in", max_blank=0.5), F("WIDTH_INCHES", number=True, unit="in"),
        F("LENGTH_FEET", needed=False, number=True, unit="ft"), F("INVERT_DEPTH_FEET", needed=False, number=True, unit="ft"),
        F("EROSION_SEVERITY", needed=False, known=range(10)), F("DRAIN_FLOW_COND", needed=False, known=range(10))],
    "penndot_state_bridges": _PENNDOT_BRIDGE,
    "penndot_local_bridges": _PENNDOT_BRIDGE,
    "nbi": [                                             # National Bridge Inventory, under FHWA's item names
        F("STRUCTURE_NUMBER_008", max_blank=0.0), F("FACILITY_CARRIED_007", needed=False), F("FEATURES_DESC_006A", needed=False),
        F("OWNER_022", needed=False), F("lat", also=("LATDD",), number=True, unit="degrees", max_blank=0.1),
        F("lon", also=("LONGDD",), number=True, unit="degrees", max_blank=0.1), F("YEAR_BUILT_027", needed=False, number=True),
        F("STRUCTURE_LEN_MT_049", number=True, unit="m", max_blank=0.5), F("MAX_SPAN_LEN_MT_048", number=True, unit="m", max_blank=0.5),
        F("SERVICE_UND_042B", known=range(10), max_blank=0.5), F("WATERWAY_EVAL_071", known=RATING, max_blank=0.5),
        F("SCOUR_CRITICAL_113", known=[*RATING, "T", "U"]), F("CHANNEL_COND_061", known=RATING),
        F("CULVERT_COND_062", known=RATING, max_blank=0.5)],
    "roads": [F("class", max_blank=0.5, known=[          # Overture
        "motorway", "trunk", "primary", "secondary", "tertiary", "residential", "living_street", "unclassified", "service",
        "pedestrian", "footway", "steps", "path", "track", "cycleway", "bridleway", "unknown"])],
    "soil_groups": [F("hydgrp", known=["A", "B", "C", "D", "A/D", "B/D", "C/D"])],                       # USDA
    "flood_zones": [                                     # FEMA
        F("FLD_ZONE", max_blank=0.5, known=["A", "A99", "AE", "AH", "AO", "AR", "V", "VE", "X", "D", "AREA NOT INCLUDED",
                                            "OPEN WATER"]),
        F("ZONE_SUBTY"), F("SFHA_TF", known=["T", "F"], max_blank=0.5), F("STATIC_BFE", needed=False, number=True, unit="ft"),
        F("V_DATUM", needed=False)],
}


def blank(v):
    return v is None or v != v or (isinstance(v, str) and not v.strip().strip("'").strip())


def find(field, columns):
    """The source's own name for a field, or None. An exact match wins; two other candidates are an error."""
    if field.name in columns:
        return field.name
    names = {field.name.lower(), *(a.lower() for a in field.also)}
    got = [c for c in columns if c.lower() in names]
    if len(got) > 1:
        raise SchemaError(f"both {' and '.join(sorted(got))} could be {field.name}. Say which in floodrisk/schema.py.")
    return got[0] if got else None


def missing(source, columns):
    """(needed, optional) fields of a source that are not among these column names."""
    gone = [f for f in SOURCES[source] if find(f, columns) is None]
    return [f.name for f in gone if f.needed], [f.name for f in gone if not f.needed]


def sql_columns(source, columns):
    """[(our name, the file's own name or None)] for reading a table straight from a database file."""
    pairs = [(f.name, find(f, columns)) for f in SOURCES[source]]
    _stop_if_missing(source, [f.name for f, (_, c) in zip(SOURCES[source], pairs) if c is None and f.needed], columns)
    return pairs


def _stop_if_missing(source, gone, columns):
    if gone:
        raise SchemaError(f"{source}: the source no longer gives {', '.join(gone)}, which the model needs. It gives: "
                          f"{', '.join(sorted(columns))[:600]}. If one of these is the same thing under a new name, "
                          "add it to that field's `also` in floodrisk/schema.py.")


def conform(source, records):
    """Check a list of records (dicts) and put them in our format, in place. Returns the notes to show and save.

    Columns not listed in SOURCES are left as they are."""
    if not records:
        return []
    columns, notes = list(dict.fromkeys(k for r in records for k in r)), []
    found = {f: find(f, columns) for f in SOURCES[source]}
    _stop_if_missing(source, [f.name for f, c in found.items() if c is None and f.needed], columns)
    for f, col in found.items():
        if col is None:
            for r in records:
                r[f.name] = None
            notes.append(f"{f.name} is no longer given; carrying on without it")
            continue
        if col != f.name:
            for r in records:
                r[f.name] = r.pop(col, None)
            if col.lower() != f.name.lower():
                notes.append(f"{f.name} is read from the column {col}")
        blanks, unread, strange = 0, [], {}
        for r in records:
            v = r.get(f.name)
            if blank(v):
                blanks += 1
                continue
            if f.number and isinstance(v, str):
                try:
                    r[f.name] = v = float(v.strip().strip("'"))
                except ValueError:
                    r[f.name] = None
                    unread.append(v)
                    continue
            if f.known is not None:
                text = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).strip().strip("'").strip()
                if text not in f.known:
                    strange[text] = strange.get(text, 0) + 1
        bad = blanks + len(unread)
        if f.max_blank is not None and len(records) >= ENOUGH and bad / len(records) > f.max_blank:
            raise SchemaError(f"{source}: {f.name} is blank or unreadable in {bad:,} of {len(records):,} records"
                              + (f" (for example '{unread[0]}')" if unread else "") + ". The model needs it, so the "
                              "source has probably changed. Compare its data with floodrisk/schema.py.")
        if unread:
            notes.append(f"{f.name}: {len(unread):,} of {len(records):,} values are not numbers (for example "
                         f"'{unread[0]}') and count as blank")
        if strange:
            notes.append(f"{f.name}: categories the model does not know: "
                         + ", ".join(f"'{k}' ({n:,})" for k, n in sorted(strange.items(), key=lambda kv: -kv[1])[:8]))
    return notes


def conform_features(source, collection):
    """conform() for a GeoJSON collection. Returns (the same collection, notes)."""
    return collection, conform(source, [f["properties"] for f in collection["features"]])


def conform_table(source, table):
    """conform() for a pandas table. Returns (a table in our format, notes)."""
    import pandas as pd
    columns = list(table.columns)
    if table.empty:
        _stop_if_missing(source, missing(source, columns)[0], columns)
        names = {find(f, columns): f.name for f in SOURCES[source]} | {None: None}
        table = table.rename(columns={k: v for k, v in names.items() if k})
        return table.reindex(columns=[*table.columns, *(f.name for f in SOURCES[source] if f.name not in table)]), []
    mine = [c for c in (find(f, columns) for f in SOURCES[source]) if c is not None]
    records = table[mine].to_dict("records")
    notes = conform(source, records)
    checked = pd.DataFrame(records, index=table.index)
    out = table.drop(columns=mine)
    return pd.concat([out, checked[[f.name for f in SOURCES[source]]]], axis=1), notes


# ------------------------------------------------------------------ what was found, and versions
def record(folder, source, notes, count, show=True):
    """Show the notes and save them with an area's results."""
    for n in notes if show else []:
        print(f"  NOTE ({source}): {n}")
    path = Path(folder) / "data_format.json"
    d = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    d["format"] = FORMAT
    d.setdefault("sources", {})[source] = {"records": count, "notes": notes}
    path.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")


def check_version(saved, what):
    """Stop if saved data has a layout this code does not read. saved: the version on it, or None."""
    v = 1 if saved is None else saved
    if v > FORMAT:
        raise SchemaError(f"{what} was saved by a newer version of this program (data format {v}; this one reads {FORMAT}). "
                          "Update the program first: git pull")
    if v < FORMAT:
        raise SchemaError(f"{what} is in an older data format ({v}; now {FORMAT}). {OLDER.get(v, 'Download it again.')}")


def check_area(folder):
    path = Path(folder) / "data_format.json"
    if path.exists():
        check_version(json.loads(path.read_text(encoding="utf-8")).get("format"), f"The data in {Path(folder).as_posix()}")
