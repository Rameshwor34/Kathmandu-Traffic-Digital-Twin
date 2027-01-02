"""Make the download files of the website's 3D squares (viewer/street) from Core120Export.cs output.

    python scripts/pack_street_web.py <exported .kts folder> <site/street> <kit texture folder> [more folders]
"""

import gzip
import json
import struct
import sys
from pathlib import Path

from PIL import Image

FACES = ("dog", "cow", "pigeon")


def header(path):
    data = path.read_bytes()
    if data[:4] != b"KTS1":
        raise ValueError(f"Not an exported place: {path}")
    return json.loads(data[8 : 8 + struct.unpack_from("<i", data, 4)[0]]), data


def main(raw, site, *art):
    (site / "art").mkdir(parents=True, exist_ok=True)
    names = set()
    for place in sorted(raw.glob("*.kts")):
        head, data = header(place)
        (site / (place.name + ".gz")).write_bytes(gzip.compress(data, 9, mtime=0))
        names |= {m["map"] for m in head["materials"] if m["map"]}
    names |= {f"{n}_e" for n in names if n.startswith("front")}
    for name in sorted(names):
        source = next((p for folder in (raw, *art) for end in (".png", ".jpg") if (p := folder / (name + end)).exists()), None)
        if source is None:
            raise FileNotFoundError(name)
        image = Image.open(source)
        image = image.convert("RGBA" if image.mode in ("RGBA", "P", "LA") else "RGB")
        if image.mode == "RGBA" and image.getextrema()[3][0] > 250:
            image = image.convert("RGB")
        most = 2048 if name in ("trees", "shops") else 512 if "Adult" in name or name.endswith("_e") or name in FACES else 1024
        if max(image.size) > most:
            image = image.resize([max(4, round(s * most / max(image.size))) for s in image.size], Image.LANCZOS)
        image.save(site / "art" / (name + ".webp"), quality=82, method=6, lossless=max(image.size) < 300)
    size = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
    print(len(names), "pictures,", size >> 20, "MB in", site)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
