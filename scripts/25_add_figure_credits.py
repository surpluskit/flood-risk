"""Step 25: make sure every figure carries its data credits.

The figure scripts add the credit strip themselves (floodrisk/credits.py). This step adds it to
any figure in docs/figures/ that lacks one, for example figures made before credits existed.
A figure that already has its strip is left alone, so this is safe to run at any time.

Run:  python scripts/25_add_figure_credits.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from floodrisk.config import FIGURES
from floodrisk.credits import FIGURE_SOURCES, stamp_png

FIGS = FIGURES

for png in sorted(FIGS.glob("*.png")):
    if png.name not in FIGURE_SOURCES:
        print(f"  {png.name}: not listed in floodrisk/credits.py, credited with every source")
    print(f"  {png.name}: {'credit added' if stamp_png(png) else 'already credited'}")
