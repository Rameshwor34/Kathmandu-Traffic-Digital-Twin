"""Build a separate regional Unity terrain and draped OSM road tiles."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
import struct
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
    rgb = np.empty((NZ*3, NX*3, 3), dtype=np.uint8)
    west_pixels = 0
    for channel, band in enumerate(("B04", "B03", "B02")):
        with rasterio.open(CACHE/f"{band}.tif") as src:
            if src.crs.to_epsg() != 32645 or src.res != (10, 10):
                raise ValueError("wrong Sentinel grid")
            window = rasterio.windows.from_bounds(WEST, NORTH-NZ*30, WEST+NX*30, NORTH, src.transform)
            data = src.read(1, window=window, out_shape=rgb.shape[:2], resampling=Resampling.bilinear)
            missing = data == 0
            # Use a second orbit for the western swath gap. Only read affected columns.
            if missing.any():
                cols = int(np.where(missing.any(axis=0))[0][-1])+1
                with rasterio.open(CACHE/f"west-{band}.tif") as other:
                    if other.crs != src.crs or other.transform != src.transform:
                        raise ValueError("Sentinel grid mismatch")
                    patch = other.read(1, window=rasterio.windows.Window(
                        window.col_off, window.row_off, cols, window.height),
                        out_shape=(len(data), cols), resampling=Resampling.bilinear)
                    np.copyto(data[:, :cols], patch, where=missing[:, :cols])
                west_pixels = max(west_pixels, int(missing.sum()))
            if (data == 0).mean() > .001:
                raise ValueError("missing imagery")
            rgb[:, :, channel] = 255*np.clip((data.astype("float32")*.0001-.015)/.28, 0, 1)**.75
    Image.fromarray(rgb).save(OUT/"satellite.jpg", quality=93, subsampling=0)
    return west_pixels


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    dem = json.loads((S4/"dem/dem_manifest.json").read_text())
    urls = {"dem.tif": dem["sources"][0].removeprefix("/vsicurl/")}
    for entry in json.loads((S4/"sentinel/sentinel_manifest.json").read_text())["bands"]:
        if entry["band"] in ("B02", "B03", "B04"):
            name = entry["band"]+".tif"
            urls[name] = entry["href"]
            urls["west-"+name] = entry["href"].replace("S2A_45RUL_20241227", "S2B_45RUL_20241215")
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


def roads():
    tiles = defaultdict(list)
    counts = Counter()
    length = 0.
    junctions = {}
    degree = Counter()
    span = shp.box(X0+20, Z0-NZ*30+20, X0+NX*30-20, Z0-20)

    def emit(kind, quads):
        quads = quads.astype("<f4")
        origin = np.array([X0, Z0], dtype="<f4")
        cells = np.floor((quads[:, 0]-origin)/np.array([960, -960], dtype="<f4")).astype(int)
        codes = cells[:, 0]+cells[:, 1]*42
        for code in np.unique(codes):
            tiles[int(code), kind].append(quads[codes == code])

    with (CACHE/"roads.jsonl").open() as stream:
        for line in stream:
            _, tags, coords = json.loads(line)
            kind = tags["highway"].removesuffix("_link")
            if kind not in WIDTHS:
                continue
            xy = np.column_stack(PROJ.transform(*np.asarray(coords).T))-ORIGIN
            shape = shp.intersection(shp.LineString(xy), span)
            for part in shp.get_parts(shape):
                if part.length < .5:
                    continue
                counts[kind] += 1
                length += part.length
                half = width(tags)*.5
                for index, (x, z) in enumerate(part.coords):
                    key = (round(x, 2), round(z, 2))
                    degree[key] += 1 if index in (0, len(part.coords)-1) else 2
                    old = junctions.get(key)
                    junctions[key] = (1, half) if old is None else (old[0]+1, max(old[1], half))
                pts = np.asarray(shp.segmentize(part, 4).coords)
                emit(0, ribbon(pts, -half, half))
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
    for (x, z), (n, radius) in junctions.items():
        if n < 2:
            continue
        ring = circle*radius+[x, z]
        centre = np.tile([x, z], (6, 1))
        emit(0, np.stack([centre, ring[0:-1:2], ring[2::2], ring[1::2]], axis=1))
        counts["shared_nodes"] += 1
    # Keep sidewalks and paint out of the junction opening, including T junctions
    # where one road continues through the shared node.
    nodes = [p for p, n in degree.items() if n >= 3]
    openings = shp.STRtree(shp.buffer(shp.points(nodes), [junctions[p][1]+1.0 for p in nodes]))
    totals = Counter()
    with (OUT/"streets.bin").open("wb") as f:
        f.write(struct.pack("<4si", b"KTR1", 0))
        batches = 0
        for (code, kind), chunks in sorted(tiles.items()):
            quads = np.concatenate(chunks)
            if not np.isfinite(quads).all():
                raise ValueError("nonfinite coordinates")
            if kind:
                occupied = openings.query(shp.points(quads.mean(axis=1)), predicate="intersects")[0]
                quads = np.delete(quads, np.unique(occupied), axis=0)
                if not len(quads):
                    continue
            batches += 1
            f.write(struct.pack("<3i", code, kind, len(quads)))
            f.write(quads.tobytes())
            totals[("asphalt", "sidewalk", "marking")[kind]] += len(quads)
        f.seek(4)
        f.write(struct.pack("<i", batches))
    return dict(parts=counts, kilometres=round(length/1000, 2), quads=totals, batches=batches)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geometry-only", action="store_true")
    parser.add_argument("--fetch", action="store_true", help="download the DEM and both Sentinel scenes")
    args = parser.parse_args()
    if args.fetch:
        fetch()
    OUT.mkdir(parents=True, exist_ok=True)
    result = dict(bounds_utm=[WEST, NORTH-30*NZ, WEST+30*NX, NORTH],
                  elevations=terrain(), roads=roads())
    if not args.geometry_only:
        result["western_pixels"] = imagery()
    result["sha256"] = {p.name: digest(p) for p in OUT.iterdir() if p.suffix in (".bin", ".jpg")}
    (CACHE/"manifest.json").write_text(json.dumps(result, indent=2))
    print(result)
