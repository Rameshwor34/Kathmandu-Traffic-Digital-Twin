"""Write or verify the 480 m HDRP tiles. Close Unity before replacing a bake."""
import argparse
from collections import Counter
import csv
import hashlib
from pathlib import Path
import struct
import json
import tempfile
from itertools import islice


def _sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def verify(directory, finishes_file):
    """Check the cache without GIS dependencies, including Unity's repeated chunk layout."""
    manifest = json.loads((directory/"tiles.json").read_text())
    features = directory/"features.csv"
    if _sha(features) != manifest["features_sha256"] or _sha(finishes_file) != manifest["finishes_sha256"]:
        raise ValueError("Features or finishes do not match the tile manifest")
    expected = manifest["tiles"]
    if not expected or not set(expected) <= {str(i) for i in range(525)}:
        raise ValueError("Empty or out-of-grid tile manifest")
    folder = directory/"tiles"
    if {f.name for f in folder.glob("*.bin")} != {f"{k}.bin" for k in expected}:
        raise ValueError("Missing or stale geometry tile")
    sources, referenced = Counter(), set()
    with features.open(newline="", encoding="utf8") as src:
        for row in csv.DictReader(src):
            sources[row["source"]] += 1
            referenced.add(row["tile"])
    if referenced != set(expected) or sources != manifest["parts"]:
        raise ValueError("Features disagree with tile coverage or height-source counts")
    walls = roofs = chunks = 0
    for key, digest in expected.items():
        data = (folder/f"{key}.bin").read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch in tile {key}")
        if not data:
            raise ValueError(f"Empty tile {key}")
        pos = 0
        while pos < len(data):
            if pos + 8 > len(data):
                raise ValueError(f"Short chunk header in tile {key}")
            nw, nr = struct.unpack_from("<ii", data, pos)
            # Each wall and each roof triangle has eight little-endian floats.
            pos += 8 + (nw + nr) * 32
            if nw < 3 or nr < 1 or pos > len(data):
                raise ValueError(f"Invalid chunk length in tile {key}")
            chunks += 1
            walls += nw
            roofs += nr
    return dict(tiles=len(expected), parts=sum(sources.values()), chunks=chunks, walls=walls, roofs=roofs)


def publish(staging, destination):
    """Replace the tile directory as a unit. Keep previous files outside Unity's search path."""
    names = ("tiles", "features.csv", "tiles.json")
    old = [name for name in reversed(names) if (destination/name).exists()]
    backup = Path(tempfile.mkdtemp(dir=destination, prefix="previous-")) if old else None
    saved, installed = [], []
    try:
        for name in old:
            (destination/name).rename(backup/name)
            saved.append(name)
        for name in names:  # Publish the manifest last.
            (staging/name).rename(destination/name)
            installed.append(name)
    except BaseException:
        for name in reversed(installed):
            (destination/name).rename(staging/name)
        for name in reversed(saved):
            (backup/name).rename(destination/name)
        raise
    return backup


def bake(staging, pitched=None):
    from core120_data import VALLEY, BASE, BOUNDS, ORIGIN, houses, shp, np, pyproj
    from bake_regional_buildings import survey, height, finishes, elevation

    west = BOUNDS[0]-ORIGIN[0]
    north = BOUNDS[3]-ORIGIN[1]
    out = staging / "tiles"
    out.mkdir()
    table = survey()
    donors = {g: np.median(values) for g, values in table.pools.items()}
    dem = np.fromfile(VALLEY/"surface.bin", "<f4", offset=20).reshape(1217, 1345)
    proj = pyproj.Transformer.from_crs(4326, 32645, always_xy=True)
    tags = json.loads((BASE/"finishes.json").read_text())
    counts = Counter()
    files = {}
    bounds = shp.box(*BOUNDS)
    with (BASE/"areas.jsonl").open(encoding="utf8") as src, (staging/"features.csv").open(
            "w", newline="", encoding="utf8") as log:
        writer = csv.writer(log)
        writer.writerow(["area_id", "east", "north", "type", "tile", "height_m", "source", "roof_code", "wall_code"])
        while rows := list(map(json.loads, islice(src, 14000))):
            geo = shp.transform(shp.from_wkb([r[4] for r in rows]), proj.transform, interleaved=False)
            select = np.flatnonzero(shp.intersects(geo, bounds) & (shp.area(geo) >= 1))
            if not len(select):
                continue
            shapes = geo[select]
            mid = shp.get_coordinates(shp.centroid(shapes))
            groups = table.group(shp.area(shapes), table.density(mid-ORIGIN))
            params = []
            for idx, group in zip(select, groups, strict=True):
                row = rows[idx]
                h, source = height(row)
                if source.endswith("_default") and row[1] in houses.HOUSES:
                    h, source = 3*donors[group], "area_density_median"
                finish = finishes(tags.get(str(row[0]), {}), (row[0]*2654435761 >> 15) % 8)
                params.append((float(np.clip(h, 1, 120)), source, int(finish[0]), int(finish[1])))
            inside = shp.contains(bounds, shapes)
            shapes[~inside] = shp.intersection(shapes[~inside], bounds)
            poly, parent = shp.get_parts(shapes, return_index=True)
            valid = (shp.get_type_id(poly) == 3) & (shp.area(poly) >= 1)
            poly, parent = poly[valid], parent[valid]
            if not len(poly):
                continue
            centre = shp.get_coordinates(shp.point_on_surface(poly))-ORIGIN
            col = np.clip(((centre[:, 0]-west)/480).astype(int), 0, 24)
            row = np.clip(((north-centre[:, 1])/480).astype(int), 0, 20)
            key = col+25*row
            candidates = {}
            for part, (p, xy, code) in enumerate(zip(parent, centre, key, strict=True)):
                item = rows[select[p]]
                h, label, wall, roof = params[p]
                counts[label] += 1
                if pitched is not None and label != "osm_height":
                    meta = tags.get(str(item[0]), {})
                    if meta.get("roof:shape") in ("gabled", "double_pitch"):
                        candidates[part] = meta
                writer.writerow([item[0], *np.round(xy+ORIGIN, 3), item[1], code, h, label, roof, wall])
            h, wall, roof = np.array([(params[i][0], params[i][2], params[i][3]) for i in parent]).T
            base = elevation(centre, dem)
            rings, parent = shp.get_rings(poly, return_index=True)
            xy, ring = shp.get_coordinates(rings, return_index=True)
            xy -= ORIGIN
            building = parent[ring]
            ground = elevation(xy, dem)
            high = base.copy()
            np.maximum.at(high, building, ground)
            top = high+h
            bottom = np.minimum(ground, base[building])-.45
            k = np.flatnonzero(ring[:-1] == ring[1:])
            i = building[k]
            walls = np.column_stack((xy[k], xy[k+1], bottom[k], bottom[k+1], top[i], wall[i])).astype("<f4")
            triangles, j = shp.get_parts(shp.constrained_delaunay_triangles(poly), return_index=True)
            corners = shp.get_coordinates(triangles).reshape(-1, 4, 2)[:, :3]-ORIGIN
            reverse = shp.is_ccw(shp.get_exterior_ring(triangles))
            corners[reverse] = corners[reverse, ::-1]
            roofs = np.column_stack((corners.reshape(-1, 6), top[j], wall[j]+8*roof[j])).astype("<f4")
            if not np.isfinite(walls).all() or not np.isfinite(roofs).all():
                raise ValueError("invalid geometry")
            for part, meta in candidates.items():
                pitched.add(key[part], roofs[j == part], walls[i == part], meta)
            for tile in np.unique(key):
                a, b = walls[key[i] == tile], roofs[key[j] == tile]
                file = out/f"{tile}.bin"
                with file.open("ab" if tile in files else "wb") as f:
                    f.write(struct.pack("<2i", len(a), len(b)))
                    f.write(a.tobytes())
                    f.write(b.tobytes())
                files[tile] = file
    manifest = dict(parts=counts, tiles={str(k): _sha(f) for k, f in files.items()},
                    features_sha256=_sha(staging/"features.csv"), finishes_sha256=_sha(BASE/"finishes.json"))
    (staging/"tiles.json").write_text(json.dumps(manifest, indent=2, sort_keys=True)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="Read-only check of the active cache")
    parser.add_argument("--gables-only", action="store_true", help="Match a fresh bake to active tiles before adding ridges")
    args = parser.parse_args()
    cache = Path(__file__).resolve().parents[1]/".ktdt_cache"
    destination, finishes_file = cache/"core120", cache/"explorer/finishes.json"
    if args.verify_only:
        print("Verified", verify(destination, finishes_file))
        return
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination, prefix="baking-") as name:
        staging = Path(name)
        if args.gables_only:
            from gabled_roofs import Gables
            pitched = Gables()
            bake(staging, pitched)
            if _sha(staging/"tiles.json") != _sha(destination/"tiles.json"):
                raise ValueError("Regenerated building geometry differs from active tiles")
            tmp = staging/"ridges.bin"
            pitched.write(tmp)
            with tmp.open("ab") as f:
                f.write(bytes.fromhex(_sha(destination/"tiles.json")))
            tmp.replace(destination/"ridges.bin")
            print("Matched gabled parts", pitched.count, "faces", pitched.faces)
            return
        bake(staging)
        print("Verified", verify(staging, finishes_file))
        backup = publish(staging, destination)
        if backup:
            print("Previous bake retained in", backup)


if __name__ == "__main__":
    main()
