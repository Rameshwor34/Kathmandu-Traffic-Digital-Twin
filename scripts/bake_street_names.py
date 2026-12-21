"""Join named OSM highways to the same centreline vertices as the regional road bake."""
import json
import struct
import osmium

from bake_explorer import CACHE, OUT, WIDTHS, PROJ, ORIGIN, X0, Z0, NX, NZ, np
from extract_regional_buildings import source_pbf


def label(tags):
    for key in ("name:en", "name"):
        value = " ".join(tags.get(key, "").split())
        if (value.isascii() and value.isprintable() and 1 < len(value) <= 60
                and any(c.isalpha() for c in value) and not set("<>") & set(value)):
            return value
    return None


def main():
    roads = {}
    with (CACHE/"roads.jsonl").open() as stream:
        for line in stream:
            ident, tags, coords = json.loads(line)
            if tags["highway"].removesuffix("_link") in WIDTHS:
                roads[ident] = coords
    source = osmium.FileProcessor(str(source_pbf()), osmium.osm.WAY)
    names = {}
    segments = []
    for way in source.with_filter(osmium.filter.KeyFilter("highway")):
        if way.id not in roads:
            continue
        name = label(way.tags)
        if not name:
            continue
        points = np.column_stack(PROJ.transform(*np.asarray(roads[way.id]).T))-ORIGIN
        for a, b in zip(points, points[1:]):
            if (max(a[0], b[0]) < X0 or min(a[0], b[0]) > X0+30*NX
                    or min(a[1], b[1]) > Z0 or max(a[1], b[1]) < Z0-30*NZ
                    or np.linalg.norm(a-b) < .1):
                continue
            segments.append((names.setdefault(name, len(names)), *a, *b))
    if not names:
        raise ValueError("No named roads found")
    tmp = CACHE/"street-names.tmp"
    with tmp.open("wb") as stream:
        stream.write(struct.pack("<4sii", b"KTN1", len(names), len(segments)))
        for name in names:
            stream.write(bytes([len(name)])+name.encode("ascii"))
        for segment in segments:
            stream.write(struct.pack("<i4f", *segment))
    tmp.replace(OUT/"street-names.bin")
    print(len(names), "street labels,", len(segments), "segments")


if __name__ == "__main__":
    main()
