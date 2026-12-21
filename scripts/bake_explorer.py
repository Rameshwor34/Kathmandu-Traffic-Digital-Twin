"""Build a separate regional Unity terrain and draped OSM road tiles."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
import struct
import shutil
from urllib.request import urlretrieve

from bake_world import ROOT, S4, ORIGIN, DATUM, np, rasterio, Image, shp
from pyproj import Transformer
from rasterio.warp import reproject, Resampling

CACHE = ROOT / ".ktdt_cache/explorer"
OUT = ROOT / "unity/KTDT/Assets/StreamingAssets/Valley"
# 42 x 38 tiles of 960 metres, aligned with the original S4 30 m grid.
WEST, NORTH, NX, NZ = 320025, 3081495, 1344, 1216
X0, Z0 = WEST - ORIGIN[0], NORTH - ORIGIN[1]
WIDTHS = dict(motorway=10, trunk=9, primary=8, secondary=7, tertiary=6,
              residential=4.5, service=3.5, unclassified=4, living_street=4, road=4)
PROJ = Transformer.from_crs(4326, 32645, always_xy=True)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def terrain():
    if digest(CACHE/"dem.tif") != "5a0ec09cda62bcacfccacae0724e6493bee8f3f6fe11fb0ef47ccf3fa3716194":
        raise ValueError("unexpected GLO-30 input")
    heights = np.full((NZ+1, NX+1), np.nan, dtype="float32")
    with rasterio.open(CACHE/"dem.tif") as src:
        reproject(rasterio.band(src, 1), heights, dst_crs="EPSG:32645",
                  dst_transform=rasterio.transform.from_origin(WEST-15, NORTH+15, 30, 30),
                  resampling=Resampling.bilinear, dst_nodata=np.nan)
    if not np.isfinite(heights).all() or heights.min() < 500 or heights.max() > 4000:
        raise ValueError("invalid terrain coverage")
    with (OUT/"surface.bin").open("wb") as f:
        f.write(struct.pack("<4s2i2f", b"KTV1", NX, NZ, X0, Z0))
        f.write((heights-DATUM).astype("<f4").tobytes())
    return [float(heights.min()), float(heights.max())]


def imagery():
    source = ROOT/"assets/imagery/kathmandu-2026.jpg"
    info = json.loads(source.with_suffix(".json").read_text())
    if digest(source) != info["sha256"]:
        raise ValueError("Unexpected Sentinel composite")
    shutil.copyfile(source, OUT/"satellite.jpg")
    return info["replacement_pixels"]


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    dem = json.loads((S4/"dem/dem_manifest.json").read_text())
    urls = {"dem.tif": dem["sources"][0].removeprefix("/vsicurl/")}
    for name, url in urls.items():
        if not (CACHE/name).exists():
            print("Fetching", name, flush=True)
            tmp = CACHE/(name+".part")
            urlretrieve(url, tmp)
            tmp.replace(CACHE/name)


def width(tags):
    kind = tags["highway"].removesuffix("_link")
    raw = tags.get("width", "")
    if re.fullmatch(r"\d+(?:\.\d+)?\s*m?", raw):
        return np.clip(float(raw.rstrip("m ")), 2, 32)
    if tags.get("lanes", "").isdigit():
        return np.clip(int(tags["lanes"])*3.2, 2.8, 32)
    return WIDTHS[kind]


def ribbon(points, start, end):
    delta = np.diff(points, axis=0)
    unit = delta / np.maximum(.00001, np.linalg.norm(delta, axis=1)[:, None])
    normals = unit[:, ::-1]*[1, -1]
    joined = (normals[:-1]+normals[1:])*.5
    joined /= np.maximum(.5, (joined**2).sum(axis=1)[:, None])
    side = np.vstack((normals[0], joined, normals[-1]))
    a, b = points+start*side, points+end*side
    return np.stack((a[:-1], a[1:], b[:-1], b[1:]), axis=1)


def road_finish(surface):
    if surface in ("unpaved", "dirt", "earth", "ground", "mud", "sand"):
        return 1
    if surface in ("gravel", "fine_gravel", "compacted", "pebblestone"):
        return 2
    if surface in ("concrete", "concrete:plates", "concrete:lanes"):
        return 3
    if surface in ("paving_stones", "sett", "brick", "cobblestone"):
        return 4
    return 0


def marked_crossings():
    import osmium
    from extract_regional_buildings import source_pbf
    nodes = osmium.FileProcessor(str(source_pbf()), osmium.osm.NODE)
    for n in nodes.with_filter(osmium.filter.TagFilter(("highway", "crossing"))):
        if not n.location.valid():
            continue
        markings = n.tags.get("crossing:markings")
        if markings in ("zebra", "zebra:paired") or (
            markings in (None, "yes") and n.tags.get("crossing") in ("zebra", "marked")
        ):
            yield (n.lon, n.lat), n.id


def zebra(point, approaches, half):
    # Only through roads with enough space on both sides of the mapped node.
    if len(approaches) != 2 or half < 1.8:
        return None
    approach = np.asarray(approaches)
    if min(np.linalg.norm(approach, axis=1)) < 1.6:
        return None
    unit = approach / np.linalg.norm(approach, axis=1)[:, None]
    if unit[0] @ unit[1] > -.97:
        return None
    axis = unit[1]-unit[0]
    axis /= np.linalg.norm(axis)
    ends = point + np.array([[-1.35], [1.35]])*axis
    count = int((2*half-.6)/.9)
    offsets = (np.arange(count)-(count-1)*.5)*.9
    return np.concatenate([ribbon(ends, t-.225, t+.225) for t in offsets])


def roads():
    tiles = defaultdict(list)
    finishes = defaultdict(bytearray)
    lengths = Counter()
    counts = Counter()
    length = 0.
    junctions = {}
    degree = Counter()
    marked = dict(marked_crossings())
    approaches = defaultdict(list)
    widths = {}
    span = shp.box(X0+20, Z0-NZ*30+20, X0+NX*30-20, Z0-20)

    def emit(kind, quads, finish=0):
        quads = quads.astype("<f4")
        origin = np.array([X0, Z0], dtype="<f4")
        cells = np.floor((quads[:, 0]-origin)/np.array([960, -960], dtype="<f4")).astype(int)
        codes = cells[:, 0]+cells[:, 1]*42
        for code in np.unique(codes):
            subset = quads[codes == code]
            tiles[int(code), kind].append(subset)
            if kind == 0:
                finishes[int(code)].extend(bytes([finish])*len(subset))

    with (CACHE/"roads.jsonl").open() as stream:
        for line in stream:
            _, tags, coords = json.loads(line)
            kind = tags["highway"].removesuffix("_link")
            if kind not in WIDTHS:
                continue
            xy = np.column_stack(PROJ.transform(*np.asarray(coords).T))-ORIGIN
            for j, coord in enumerate(coords):
                key = tuple(coord)
                if key not in marked:
                    continue
                widths[key] = min(widths.get(key, 16), width(tags)*.5)
                for k in (j-1, j+1):
                    if 0 <= k < len(xy):
                        approaches[key].append(xy[k]-xy[j])
            shape = shp.intersection(shp.LineString(xy), span)
            for part in shp.get_parts(shape):
                if part.length < .5:
                    continue
                counts[kind] += 1
                length += part.length
                finish = road_finish(tags.get("surface"))
                lengths[finish] += part.length
                half = width(tags)*.5
                for index, (x, z) in enumerate(part.coords):
                    key = (round(x, 2), round(z, 2))
                    degree[key] += 1 if index in (0, len(part.coords)-1) else 2
                    old = junctions.get(key)
                    junctions[key] = (1, half, finish) if old is None else (
                        old[0]+1, max(old[1], half), finish if half > old[1] else old[2])
                pts = np.asarray(shp.segmentize(part, 4).coords)
                emit(0, ribbon(pts, -half, half), finish)
                # Narrow edge lines for mapped arterial classes. Clip at intersecting roads below.
                if kind in ("trunk", "primary", "secondary") and half >= 3:
                    for side in (-1, 1):
                        edge = side*(half-.26)
                        emit(2, ribbon(pts, edge-.075, edge+.075))
                sidewalk = tags.get("sidewalk")
                for name, sign in (("left", -1), ("right", 1)):
                    if sidewalk in (name, "both"):
                        emit(1, ribbon(pts, sign*half, sign*(half+1.4)))
                lanes = tags.get("lanes", "")
                if lanes.isdigit() and 2 <= int(lanes) <= 8 and part.length > 10:
                    # Approximate lane separators only where a lane count was mapped.
                    sample = shp.line_interpolate_point(part, np.arange(2, part.length-1, 3))
                    for offset in np.linspace(-half, half, int(lanes)+1)[1:-1]:
                        emit(2, ribbon(shp.get_coordinates(sample), offset-.08, offset+.08)[::2])
    # Fill the centres of shared road nodes with asphalt fans.
    angles = np.linspace(0, 2*np.pi, 13)
    circle = np.column_stack([np.cos(angles), np.sin(angles)])
    for (x, z), (n, radius, finish) in junctions.items():
        if n < 2:
            continue
        ring = circle*radius+[x, z]
        centre = np.tile([x, z], (6, 1))
        emit(0, np.stack([centre, ring[0:-1:2], ring[2::2], ring[1::2]], axis=1), finish)
        counts["shared_nodes"] += 1
    # Keep sidewalks and paint out of the junction opening, including T junctions
    # where one road continues through the shared node.
    nodes = [p for p, n in degree.items() if n >= 3]
    openings = shp.STRtree(shp.buffer(shp.points(nodes), [junctions[p][1]+1.0 for p in nodes]))
    crossings = {}
    painted = {}
    for key, arms in approaches.items():
        point = np.asarray(PROJ.transform(*key))-ORIGIN
        if not span.contains(shp.Point(point)):
            continue
        stripes = zebra(point, arms, widths[key])
        if stripes is None:
            continue
        cell = int((point[0]-X0)//960)+42*int((Z0-point[1])//960)
        tiles.setdefault((cell, 2), [])
        crossings.setdefault(cell, []).append(stripes)
        painted[marked[key]] = [*point, widths[key], *arms[0]]
    (CACHE/"crossings.json").write_text(json.dumps(painted))
    # Remove lane dashes through the stripes, including those from neighbouring tiles.
    zones = shp.STRtree([shp.MultiPoint(q.reshape(-1, 2)).convex_hull
                         for group in crossings.values() for q in group])
    totals = Counter()
    with (CACHE/"streets.tmp").open("wb") as f, (CACHE/"surfaces.tmp").open("wb") as s:
        f.write(struct.pack("<4si", b"KTR1", 0))
        batches = 0
        for (code, kind), chunks in sorted(tiles.items()):
            quads = np.concatenate(chunks) if chunks else np.empty((0, 4, 2), dtype="<f4")
            if not np.isfinite(quads).all():
                raise ValueError("nonfinite coordinates")
            if kind:
                occupied = openings.query(shp.points(quads.mean(axis=1)), predicate="intersects")[0]
                quads = np.delete(quads, np.unique(occupied), axis=0)
                if kind == 2:
                    paint = shp.polygons(quads[:, [0, 1, 3, 2]])
                    hits = zones.query(paint, predicate="intersects")[0]
                    quads = np.delete(quads, np.unique(hits), axis=0)
                    if code in crossings:
                        stripes = np.concatenate(crossings[code]).astype("<f4")
                        quads = np.concatenate([quads, stripes])
                if not len(quads):
                    continue
            batches += 1
            f.write(struct.pack("<3i", code, kind, len(quads)))
            f.write(quads.tobytes())
            if kind == 0:
                assert len(finishes[code]) == len(quads)
                s.write(finishes[code])
            totals[("asphalt", "sidewalk", "marking")[kind]] += len(quads)
        f.seek(4)
        f.write(struct.pack("<i", batches))
    (CACHE/"streets.tmp").replace(OUT/"streets.bin")
    (CACHE/"surfaces.tmp").replace(OUT/"surfaces.bin")
    names = ("asphalt_or_default", "earth", "gravel", "concrete", "blocks")
    report = dict(kilometres={name: round(lengths[i]/1000, 3) for i,name in enumerate(names)},
                  sha256=digest(OUT/"surfaces.bin"), streets_sha256=digest(OUT/"streets.bin"))
    (ROOT/"research/results/explorer/surfaces.json").write_text(json.dumps(report, indent=2)+"\n")
    return dict(parts=counts, kilometres=round(length/1000, 2), quads=totals, batches=batches,
                marked_crossings=len(painted))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geometry-only", action="store_true")
    parser.add_argument("--fetch", action="store_true", help="download the DEM")
    args = parser.parse_args()
    if args.fetch:
        fetch()
    OUT.mkdir(parents=True, exist_ok=True)
    result = dict(bounds_utm=[WEST, NORTH-30*NZ, WEST+30*NX, NORTH],
                  elevations=terrain(), roads=roads())
    if not args.geometry_only:
        result["replacement_pixels"] = imagery()
    result["sha256"] = {p.name: digest(p) for p in OUT.iterdir() if p.suffix in (".bin", ".jpg")}
    (CACHE/"manifest.json").write_text(json.dumps(result, indent=2))
    print(result)
