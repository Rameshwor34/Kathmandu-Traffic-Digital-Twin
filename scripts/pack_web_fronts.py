"""Make the sheet of house fronts for the browser valley from the city kit's own painted fronts.

    python scripts/pack_web_fronts.py <folder with front0.png ... front15_e.png> unity/KTDT-Web/Assets/Made/fronts.png

Four by four pictures of four bays and four storeys each. Alpha marks windows that are lit in the evening.
scripts/core120_kit_surfaces.py paints the sources; they are illustrative finishes.
"""

import sys
from pathlib import Path

from PIL import Image

SIDE = 512


def main(source, out):
    sheet = Image.new("RGBA", (4 * SIDE, 4 * SIDE))
    for i in range(16):
        front = Image.open(source / f"front{i}.png").convert("RGB").resize((SIDE, SIDE), Image.LANCZOS)
        glow = Image.open(source / f"front{i}_e.png").convert("L").resize((SIDE, SIDE), Image.LANCZOS)
        front.putalpha(glow)
        sheet.paste(front, (i % 4 * SIDE, i // 4 * SIDE))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(out, sheet.size, out.stat().st_size >> 20, "MB")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
