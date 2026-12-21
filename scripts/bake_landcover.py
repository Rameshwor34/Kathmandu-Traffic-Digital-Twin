"""Burn OSM land use into the same five-metre grid as the valley river mask."""
from collections import Counter
import json
import math
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from rasterio.features import rasterize
from rasterio.transform import from_origin
from bake_explorer import CACHE, OUT, PROJ, WEST, NORTH, NX, NZ, X0, Z0, ROOT, digest, shp
from extract_landcover import CLASSES, source_pbf
import osmium


def code(kind, polygon, osm_id):
    group = CLASSES[kind]
    if group >= 3:
        return 126 + group
    # The long axis estimates cultivation direction, never an observed crop or ownership.
    rect = shp.get_coordinates(shp.oriented_envelope(polygon))
    axes = np.diff(rect[:3], axis=0)
    x, z = axes[np.argmax(np.linalg.norm(axes, axis=1))]
    direction = round(math.atan2(z, x) * 16 / math.pi) % 16
    variant = ((osm_id * 2654435761) >> 16) % 4
    return 1 + (group-1)*64 + variant*16 + direction


def clear_yards(grid):
    # Restrict the setback to cultivated pixels. Keep city, woodland and grass classes intact.
    footprints = Image.new("L", (NX*6, NZ*6))
    draw = ImageDraw.Draw(footprints)
    with (OUT/"buildings.bin").open("rb") as f:
        magic, count = struct.unpack("<4si", f.read(8))
        if magic != b"KTB1":
            raise ValueError("Building version")
        for _ in range(count):
            _, walls, roofs = struct.unpack("<3i", f.read(12))
            f.seek(32*walls, 1)
            xy = np.fromfile(f, "<f4", roofs*8).reshape(-1, 8)[:, :6].reshape(-1, 3, 2)
            px = np.floor((xy - [X0, Z0]) / [5, -5]).astype(int)
            for triangle in px.reshape(-1, 6).tolist():
                draw.polygon(triangle, fill=255)
    occupied = np.asarray(footprints.filter(ImageFilter.MaxFilter(3))) > 0
    mask = occupied & (grid > 0) & (grid <= 128)
    grid[mask] = 132
    return int(mask.sum())


def main():
    bounds = shp.box(WEST, NORTH-NZ*30, WEST+NX*30, NORTH)
    areas = []
    counts = Counter()
    with (CACHE/"landcover.jsonl").open() as f:
        for osm_id, kind, wkb in map(json.loads, f):
            geom = shp.transform(shp.from_wkb(wkb), PROJ.transform, interleaved=False)
            if not geom.intersects(bounds):
                continue
            if not geom.is_valid:
                geom = shp.make_valid(geom)
            for part in shp.get_parts(geom.intersection(bounds)):
                if part.geom_type != "Polygon" or part.area < 12.5:
                    continue
                areas.append((part, code(kind, part, osm_id)))
                counts[kind] += 1
    # Finer mapped areas override broader polygons. Rasterio respects inner rings.
    areas.sort(key=lambda pair: -pair[0].area)
    grid = rasterize(areas, out_shape=(NZ*6, NX*6), transform=from_origin(WEST,NORTH,5,5), dtype="uint8")
    yards = clear_yards(grid)
    name = OUT/"landcover.bin"
    np.flipud(grid).tofile(name)
    hist = np.bincount(grid.ravel(), minlength=133)
    groups = [hist[1:65].sum(), hist[65:129].sum(), *hist[129:132]]
    labels = ["fields", "orchard_or_nursery", "open_green", "wood_or_scrub", "yards_or_construction"]
    with osmium.io.Reader(str(source_pbf())) as reader:
        timestamp = reader.header().get("osmosis_replication_timestamp")
    report = dict(osm_timestamp=timestamp, polygon_parts=counts, pixel_metres=5,
                  estimated_yards_km2=yards*25/1e6, buildings_sha256=digest(OUT/"buildings.bin"),
                  raster_km2={k: int(n)*25/1e6 for k,n in zip(labels, groups)}, sha256=digest(name))
    (ROOT/"research/results/explorer/landcover.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report)


if __name__ == "__main__":
    main()
