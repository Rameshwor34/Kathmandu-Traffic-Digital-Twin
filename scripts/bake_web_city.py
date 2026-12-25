"""Cut the baked valley into a base pack and 960 m blocks for the browser version of the Unity explorer.

    python scripts/bake_web_city.py [--margin 500] [--out unity/KTDT-Web/Pack]

Reads the desktop StreamingAssets, which this script never changes. Every cell header stays in the base pack, so the readers in
Unity work as on the desktop; the contents of a cell come with the block that holds it (Vault.cs). Only blocks that touch the five
municipalities plus the margin are published. Beyond them the browser shows terrain and satellite image without streets or houses.

Lossless: buildings, streets, street details, mapped objects, gables, greenhouses, names, walks, bridges, trees, signals.
Reduced: terrain heights rounded to 1/64 m, channels averaged to 10 m, land cover sampled at 10 m, satellite image re-encoded.
"""
import argparse
import gzip
import hashlib
import io
import json
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "unity/KTDT/Assets/StreamingAssets"
WEST, NORTH = 320025 - 334488.94, 3081495 - 3066643.29
BLOCK, COLUMNS, ROWS = 960, 42, 38
WHOLE = ("heads.json", "stops.json", "signs.png", "bus-panels.png", "walks.bin", "woods.bin", "ridges.bin", "bridges.bin",
         "surfaces.bin", "education.bin", "street-names.bin")


def shuffle(data, stride):
    """Column-wise bytes of fixed-size records, which gzip packs better. Vault.Order undoes it."""
    a = np.frombuffer(data, np.uint8)
    n = len(a) // stride * stride
    return a[:n].reshape(-1, stride).T.tobytes() + a[n:].tobytes()


def smallest(data, stride):
    """The layout, 1 or the record size, that packs smaller."""
    if stride < 2 or len(data) < 4 * stride:
        return data, 1
    other = shuffle(data, stride)
    return (other, stride) if len(gzip.compress(other, 6)) < len(gzip.compress(data, 6)) else (data, 1)


def block_of(cell, columns):
    """The 960 m block of a cell in a north-first grid that is `columns` wide."""
    per = columns // COLUMNS
    return cell // columns // per * COLUMNS + cell % columns // per


def cells(data, magic, extra, counts, stride, columns):
    """Yield (block, offset, size) of each cell of an indexed file, and the ranges of its headers."""
    if data[:4] != magic:
        raise ValueError(f"expected {magic}")
    n = struct.unpack_from("<i", data, 4)[0]
    at = 8 + extra(data)
    heads, parts, start = [], [], 0
    for _ in range(n):
        head = struct.unpack_from(f"<{counts[0]}i", data, at)
        at += 4 * counts[0]
        size = stride * sum(head[i] for i in counts[1])
        heads.append((start, at - start))
        parts.append((block_of(head[0], columns), at, size))
        at += size
        start = at
    if at != len(data):
        raise ValueError(f"{magic} ends at {at}, not {len(data)}")
    return heads, parts


def prune(data, fields, sizes, keep):
    """Drop whole tiles of gables.bin or greenhouses.bin that are outside the published blocks."""
    n, at, kept = struct.unpack_from("<i", data, 4)[0], 8, []
    for _ in range(n):
        start = at
        cell, roofs = struct.unpack_from("<2i", data, at)
        at += 8
        for _ in range(roofs):
            values = struct.unpack_from(f"<{fields}i", data, at)
            at += 4 * fields + sum(v * s for v, s in zip(values, sizes))
        if block_of(cell, 84) in keep:
            kept.append(data[start:at])
    if at != len(data):
        raise ValueError("tile file length")
    return data[:4] + struct.pack("<i", len(kept)) + b"".join(kept)


def published(margin):
    """Blocks that touch the study area plus the margin."""
    from pyproj import Transformer
    from shapely import box
    from shapely.geometry import shape
    from shapely.ops import transform
    area = json.loads((ROOT / "configs/boundaries/kathmandu_valley_5mun.geojson").read_text(encoding="utf-8"))
    project = Transformer.from_crs(4326, 32645, always_xy=True).transform
    zone = transform(lambda x, y: (np.asarray(project(x, y)[0]) - 334488.94, np.asarray(project(x, y)[1]) - 3066643.29),
                     shape(area["features"][0]["geometry"])).buffer(margin)
    return {r * COLUMNS + c for r in range(ROWS) for c in range(COLUMNS)
            if zone.intersects(box(WEST + c * BLOCK, NORTH - (r + 1) * BLOCK, WEST + (c + 1) * BLOCK, NORTH - r * BLOCK))}


def reduced(valley, quality=80):
    """The grids that the browser gets smaller than the desktop."""
    from PIL import Image
    surface = (valley / "surface.bin").read_bytes()
    nx, nz = struct.unpack_from("<2i", surface, 4)
    heights = np.frombuffer(surface, "<f4", nx * nz, 20)
    out = {"surface.bin": surface[:20] + (np.round(heights * 64) / 64).astype("<f4").tobytes() + surface[20 + 4 * nx * nz:]}
    channels = np.fromfile(valley / "channels.bin", np.uint8).reshape(7296, 8064).astype(np.uint16)
    out["channels.bin"] = ((channels[::2, ::2] + channels[1::2, ::2] + channels[::2, 1::2] + channels[1::2, 1::2] + 2)
                           // 4).astype(np.uint8).tobytes()
    out["landcover.bin"] = np.fromfile(valley / "landcover.bin", np.uint8).reshape(7296, 8064)[::2, ::2].tobytes()
    picture = io.BytesIO()
    Image.open(valley / "satellite.jpg").convert("RGB").save(picture, "JPEG", quality=quality, optimize=True)
    out["satellite.jpg"] = picture.getvalue()
    return out


def pack(files, indexed, keep):
    """Return (base, {block: bytes}). files: {name: (data, stride)}; indexed: {name: (data, heads, parts, stride)}."""
    names = [*files, *indexed]
    fixed, blocks = [], {b: [] for b in sorted(keep)}
    for name, (data, stride) in files.items():
        packed, stride = smallest(data, stride)
        fixed.append((names.index(name), 0, len(data), stride, packed))
    for name, (data, heads, parts, stride) in indexed.items():
        at = names.index(name)
        fixed += [(at, offset, size, 1, data[offset:offset + size]) for offset, size in heads]
        for block, offset, size in parts:
            if block in blocks and size:
                packed, used = smallest(data[offset:offset + size], stride)
                blocks[block].append((at, offset, size, used, packed))
    blocks = {b: p for b, p in blocks.items() if p}
    head = io.BytesIO()
    head.write(b"KTC1" + struct.pack("<i", len(names)))
    for name in names:
        text = ("" if name.endswith(".ktdt") else "Valley/") + name
        raw = text.encode()
        assert len(raw) < 128
        data = files[name][0] if name in files else indexed[name][0]
        head.write(bytes([len(raw)]) + raw + struct.pack("<q", len(data)))
    head.write(struct.pack("<i", len(fixed)))
    for f, offset, size, stride, _ in fixed:
        head.write(struct.pack("<iqii", f, offset, size, stride))
    head.write(struct.pack("<i", len(blocks)))
    for b, parts in blocks.items():
        head.write(struct.pack("<iiq", b, len(parts), sum(p[2] for p in parts)))
        for f, offset, size, stride, _ in parts:
            head.write(struct.pack("<iqii", f, offset, size, stride))
    head.write(b"".join(p[4] for p in fixed))
    squeeze = lambda raw: gzip.compress(raw, 9, mtime=0)  # noqa: E731
    return squeeze(head.getvalue()), {b: squeeze(b"".join(p[4] for p in parts)) for b, parts in blocks.items()}


def main(margin=500., out=ROOT / "unity/KTDT-Web/Pack"):
    valley = SOURCE / "Valley"
    keep = published(margin)
    small = reduced(valley)
    files = {name: ((valley / name).read_bytes(), 1) for name in WHOLE}
    files["surfaces.bin"] = (files["surfaces.bin"][0], 1)
    files["surface.bin"] = (small["surface.bin"], 4)
    for name in ("channels.bin", "landcover.bin", "satellite.jpg"):
        files[name] = (small[name], 1)
    files["gables.bin"] = (prune((valley / "gables.bin").read_bytes(), 4, (8, 8, 36, 0), keep), 4)
    files["greenhouses.bin"] = (prune((valley / "greenhouses.bin").read_bytes(), 3, (16, 8, 60), keep), 4)
    files["regional.ktdt"] = ((SOURCE / "regional.ktdt").read_bytes(), 1)
    none = lambda data: 0  # noqa: E731
    indexed = {}
    for name, magic, extra, counts, stride, columns in (
            ("buildings.bin", b"KTB1", none, (3, (1, 2)), 32, 84), ("streets.bin", b"KTR1", none, (3, (2,)), 32, 42),
            ("details.bin", b"KTD1", none, (2, (1,)), 32, 168),
            ("objects.bin", b"KTO1", lambda d: 4 + 4 * struct.unpack_from("<i", d, 8)[0], (3, (1, 2)), 40, 84)):
        data = (valley / name).read_bytes()
        indexed[name] = (data, *cells(data, magic, extra, counts, stride, columns), stride)
    base, blocks = pack(files, indexed, keep)
    out.mkdir(parents=True, exist_ok=True)
    wanted = {"base.ktc": base, **{f"{b}.ktc": data for b, data in blocks.items()}}
    for name, data in wanted.items():
        (out / name).write_bytes(data)
    stale = sorted(p.name for p in out.glob("*.ktc") if p.name not in wanted)
    report = {"margin_m": margin, "blocks": len(blocks), "published": sorted(blocks), "base_bytes": len(base),
              "block_bytes": sum(map(len, blocks.values())), "largest_block_bytes": max(map(len, blocks.values())),
              "source_sha256": {n: hashlib.sha256((valley / n).read_bytes()).hexdigest()
                                for n in ("buildings.bin", "streets.bin", "details.bin", "objects.bin", "surface.bin")}}
    (out / "city.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in ("source_sha256", "published")}))
    if stale:
        print("left over from an earlier bake, do not publish:", stale)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--margin", type=float, default=500)
    parser.add_argument("--out", type=Path, default=ROOT / "unity/KTDT-Web/Pack")
    arguments = parser.parse_args()
    main(arguments.margin, arguments.out)
