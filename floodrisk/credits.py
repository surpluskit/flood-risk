"""Data credits printed under every figure.

Some sources require a credit wherever their data is shown: ESA WorldCover (CC BY 4.0),
HadISST1 (UK Crown copyright, Non-Commercial Government Licence), PennDOT (pilot only) and
OpenStreetMap via Overture Maps (ODbL). The others are
US government works in the public domain and are credited as good practice.
Full terms: docs/DATA_SOURCES.md.

Use save_figure(fig, path, **savefig_kwargs) in place of fig.savefig(path, ...). It saves the
figure, then adds a strip under it listing the sources that figure draws on.
"""
from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

from floodrisk.config import STATE_DATA

SOURCES = {
    "3dep": "Elevation: USGS 3DEP.",
    "nhd": "Streams and lakes: USGS National Hydrography Dataset.",
    "nwis": "Stream gauges and flows: USGS NWIS (recent values may be provisional).",
    "atlas14": "Design storms: NOAA Atlas 14.",
    "ghcn": "Rain gauges: NOAA NCEI GHCN-Daily.",
    "ssurgo": "Soils: USDA NRCS SSURGO.",
    "oni": "El Niño index 1950 onward: NOAA CPC Oceanic Niño Index.",
    "esa": ("Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel "
            "data (2021) processed by ESA WorldCover consortium. CC BY 4.0; reclassified for "
            "this project."),
    "hadisst": ("Niño 3.4 before 1950: HadISST1 © British Crown Copyright, Met Office, "
                "Non-Commercial Government Licence (metoffice.gov.uk/hadobs); index computed by "
                "NOAA PSL. Non-commercial use only."),
    "penndot": "Culverts and bridges: PennDOT open data.",
    "nbi": ("Bridges: FHWA National Bridge Inventory. Culverts: placed where roads cross streams, "
            "sizes assumed from a design rule (no national culvert records)."),
    "overture": ("Buildings and roads: © OpenStreetMap contributors (ODbL), Overture Maps "
                 "Foundation; some building outlines from Microsoft and Google."),
    "fema": "Flood zones: FEMA National Flood Hazard Layer.",
}

# Everything from Stage 3 on rests on runoff worked out from soils and land cover.
_RUNOFF = ["3dep", "nhd", "atlas14", "ssurgo", "esa"]
_ENSO = ["oni", "hadisst", "ghcn"]
# Road crossings: a state's own culvert and bridge records where the locale file names them,
# else the national bridge inventory and assumed culverts.
STRUCTURES = "penndot" if STATE_DATA == "penndot" else "nbi"

FIGURE_SOURCES = {
    "01_study_area.png": ["3dep", "nhd", "nwis"],
    "02_rain_history.png": ["ghcn", "atlas14"],
    "03_design_storms.png": ["atlas14"],
    "04_stream_energy_map.png": ["3dep", "nhd"],
    "05_slope_vs_catchment.png": ["3dep", "nhd"],
    "06_runoff_share_map.png": _RUNOFF,
    "07_peak_flows.png": _RUNOFF,
    "08_lake_inflow_and_rise.png": _RUNOFF,
    "09_flood_timing_map.png": _RUNOFF,
    "10_storm_types.png": _RUNOFF,
    "11_worst_placement_map.png": _RUNOFF,
    "12_erosion_class_map.png": _RUNOFF,
    "13_stream_power.png": _RUNOFF,
    "14_bank_material_map.png": _RUNOFF,
    "15_enso_timeline.png": ["oni", "hadisst", "nwis"],
    "16_enso_storm_multipliers.png": _ENSO + ["nwis"],
    "17_enso_odds_and_erosion.png": _ENSO + _RUNOFF,
    "18_enso_super_la_nina_map.png": _ENSO + _RUNOFF,
    "19_crossing_map.png": [STRUCTURES] + _RUNOFF,
    "20_culvert_capacity.png": [STRUCTURES] + _RUNOFF,
    "21_bridge_check.png": [STRUCTURES] + _RUNOFF,
    "22_building_risk_map.png": ["overture", STRUCTURES] + _RUNOFF,
    "23_exposure_counts.png": ["overture", STRUCTURES] + _RUNOFF,
    "24_road_closures.png": ["overture", STRUCTURES] + _RUNOFF,
    "25_flood_frequency_check.png": ["nwis"] + _RUNOFF,
    "26_historic_floods.png": ["nwis", "ghcn"] + _RUNOFF,
    "27_runoff_check.png": ["nwis", "ghcn"] + _RUNOFF,
    "28_flood_types.png": ["nwis", "ghcn"],
    "29_calibration.png": ["nwis", "ghcn"] + _RUNOFF,
    "30_fema_check.png": ["fema", "overture", STRUCTURES] + _RUNOFF,
}

_KEY = "Data-Credit"   # PNG text field marking a figure that already carries its credit strip


def credit_text(name):
    """The credit for a figure file name. Unknown figures get every source, to be safe."""
    keys = FIGURE_SOURCES.get(name, list(SOURCES))
    return "Data: " + " ".join(SOURCES[k] for k in keys)


def _wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and draw.textlength(trial, font=font) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def stamp_png(path, text=None):
    """Add a credit strip under a PNG. Returns False if the file already has one."""
    path = Path(path)
    img = Image.open(path)
    if _KEY in img.info:
        return False
    text = text or credit_text(path.name)
    w, h = img.size
    size = max(11, round(w / 150))
    font = ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts/ttf/DejaVuSans.ttf"), size)
    pad = size
    lines = _wrap(ImageDraw.Draw(img), text, font, w - 2 * pad)
    line_h = round(size * 1.35)
    strip = len(lines) * line_h + pad
    out = Image.new("RGB", (w, h + strip), "white")
    out.paste(img.convert("RGB"), (0, 0))
    draw = ImageDraw.Draw(out)
    draw.line([(pad, h + 2), (w - pad, h + 2)], fill="#cccccc", width=1)
    for i, line in enumerate(lines):
        draw.text((pad, h + pad // 2 + i * line_h), line, font=font, fill="#555555")
    meta = PngImagePlugin.PngInfo()
    meta.add_text(_KEY, text)
    out.save(path, pnginfo=meta, dpi=img.info.get("dpi", (72, 72)))
    return True


def save_figure(fig, path, **kwargs):
    """fig.savefig, then the credit strip for that figure."""
    fig.savefig(path, **kwargs)
    stamp_png(path)
