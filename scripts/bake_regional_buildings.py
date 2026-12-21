"""Triangulate the regional OSM inventory in bounded batches for streaming in Unity."""
from collections import Counter, defaultdict
from itertools import islice
from gabled_roofs import Gables
from greenhouses import Greenhouses
import json
import struct

from bake_buildings_real import _parse_height, _parse_levels, _estimate_height
from bake_explorer import CACHE, OUT, WEST, NORTH, NX, NZ, ORIGIN, PROJ, X0, Z0, np, shp, digest


def elevation(xy, dem):
    u, v = (xy[:, 0]-X0)/30, (Z0-xy[:, 1])/30
    i = np.clip(np.floor(u).astype(int), 0, NX-1)
    j = np.clip(np.floor(v).astype(int), 0, NZ-1)
    a, b = u-i, v-j
    return np.where(a+b <= 1, dem[j,i]*(1-a-b)+dem[j,i+1]*a+dem[j+1,i]*b,
                    dem[j+1,i+1]*(a+b-1)+dem[j+1,i]*(1-a)+dem[j,i+1]*(1-b))


def height(row):
    value = _parse_height(row[2])
    if value is not None:
        return value, "osm_height"
    return _estimate_height(row[1], _parse_levels(row[3]))


# Roof finish IDs match ValleyBuildings.MakeAtlas. Explicit colour takes priority.
ROOF_COLOURS = {"red": 4, "brick red": 4, "brown": 5, "maroon": 6, "white": 7,
                "grey": 8, "gray": 8, "blue": 9, "black": 10, "golden": 11}
ROOF_MATERIALS = {"concrete": 1, "concerte": 1, "tin": 2, "metal": 2, "cgi": 2,
                  "roof_tiles": 3, "clay_tiles": 3, "slate": 8}
WALL_MATERIALS = {"brick": 0, "clay": 5, "concrete": 4, "cement_block": 4,
                  "tin": 2, "metal": 2, "cgi sheet": 2, "plaster": 6}


def finishes(tags, fallback):
    colour = ROOF_COLOURS.get(tags.get("roof:colour", "").strip().lower())
    roof = colour or ROOF_MATERIALS.get(tags.get("roof:material", "").strip().lower(), 0)
    wall = WALL_MATERIALS.get(tags.get("building:material", "").strip().lower())
    return (fallback if wall is None else wall, roof, wall is not None, bool(colour))


def main():
    school_edges = []
    campuses = Counter()
    gables = Gables()
    greenhouses = Greenhouses()
    mapped = json.loads((CACHE / "finishes.json").read_text(encoding="utf8"))
    samples = Counter()
    dem = np.fromfile(OUT/"surface.bin", dtype="<f4", offset=20).reshape(NZ+1,NX+1)
    bounds = shp.box(WEST+1, NORTH-NZ*30+1, WEST+NX*30-1, NORTH-1)
    tiles = defaultdict(list)
    sources = Counter()
    stats = Counter()
    with (CACHE/"areas.jsonl").open(encoding="utf8") as f:
        while rows := list(map(json.loads, islice(f, 8000))):
            stats["candidates"] += len(rows)
            geo = shp.transform(shp.from_wkb([r[4] for r in rows]), PROJ.transform, interleaved=False)
            bad = ~shp.is_valid(geo)
            stats["repaired"] += int(bad.sum())
            geo[bad] = shp.make_valid(geo[bad])
            ids = np.flatnonzero(shp.intersects(geo, bounds))
            if not len(ids):
                continue
            shapes = geo[ids]
            clip = ~shp.contains(bounds, shapes)
            shapes[clip] = shp.intersection(shapes[clip], bounds)
            poly, owner = shp.get_parts(shapes, return_index=True)
            # Repairs can produce a geometry collection containing multipolygons.
            poly, nested = shp.get_parts(poly, return_index=True)
            valid = (shp.get_type_id(poly)==3) & (shp.area(poly) >= 1)
            poly = shp.orient_polygons(poly[valid])
            if not len(poly):
                continue
            orig = ids[owner[nested[valid]]]
            unique, inv = np.unique(orig, return_inverse=True)
            stats["features"] += len(unique)
            stats["polygon_parts"] += len(poly)
            h, source = zip(*(height(rows[i]) for i in unique))
            sources.update(source)
            stats["height_clamped"] += int(((np.array(h)<1) | (np.array(h)>120)).sum())
            heights = np.clip(h, 1, 120)[inv]
            attrs = np.array([finishes(mapped.get(str(rows[i][0]), {}),
                                      (rows[i][0]*2654435761 >> 15) % 8) for i in unique])
            stats["mapped_walls"] += int(attrs[:, 2].sum())
            stats["mapped_roofs"] += int(np.count_nonzero(attrs[:, 1]))
            stats["mapped_roof_colours"] += int(attrs[:, 3].sum())
            style, finish = attrs[inv, :2].T
            centres = shp.get_coordinates(shp.point_on_surface(poly))-ORIGIN
            samples.update(map(tuple, np.floor(centres[finish > 0] / 100).astype(int)))
            cells = np.floor((centres-[X0,Z0])/[480,-480]).astype(int)
            codes = cells[:,0]+84*cells[:,1]
            base = elevation(centres, dem)
            rings, parent = shp.get_rings(poly, return_index=True)
            xy, ring = shp.get_coordinates(rings, return_index=True)
            xy -= ORIGIN
            building = parent[ring]
            ground = elevation(xy,dem)
            high = base.copy()
            np.maximum.at(high,building,ground)
            top = high+heights
            bottom = np.minimum(ground,base[building])-.45
            k = np.flatnonzero(ring[:-1]==ring[1:])
            walls = np.column_stack((xy[k], xy[k+1], bottom[k], bottom[k+1],
                                     top[building[k]], style[building[k]])).astype("<f4")
            triangles, roof = shp.get_parts(shp.constrained_delaunay_triangles(poly), return_index=True)
            corners = shp.get_coordinates(triangles).reshape(-1,4,2)[:,:3]-ORIGIN
            reverse = shp.is_ccw(shp.get_exterior_ring(triangles))
            corners[reverse] = corners[reverse,::-1]
            roofs = np.column_stack((corners.reshape(-1,6),top[roof],style[roof]+8*finish[roof])).astype("<f4")
            for part, row in enumerate(orig):
                tags = mapped.get(str(rows[row][0]))
                if rows[row][1] in ("school", "college", "university", "educational", "kindergarten"):
                    school_edges.append(walls[building[k] == part, :4].copy())
                    campuses[tuple(np.floor(centres[part] / 80).astype(int))] += 1
                if rows[row][1] in ("greenhouse", "greenhouse_horticulture") and not (tags or {}).get("roof:shape"):
                    greenhouses.add(codes[part], roofs[roof == part], walls[building[k] == part])
                    continue
                if not tags or tags.get("roof:shape") not in ("gabled", "double_pitch"):
                    continue
                # Explicit total heights must not be exceeded by an estimated ridge.
                if source[inv[part]] == "osm_height":
                    continue
                gables.add(codes[part], roofs[roof == part], walls[building[k] == part], tags)
            if not np.isfinite(walls).all() or not np.isfinite(roofs).all():
                raise ValueError("nonfinite building")
            for values, keys, kind in ((walls,codes[building[k]],0), (roofs,codes[roof],1)):
                order = np.argsort(keys,kind="stable")
                keys = keys[order]
                values = values[order]
                starts = np.r_[0,np.flatnonzero(np.diff(keys))+1,len(keys)]
                for a,b in zip(starts,starts[1:]):
                    tiles[int(keys[a]),kind].append(values[a:b].tobytes())
            stats["walls"] += len(walls)
            stats["roof_triangles"] += len(roofs)
            if stats["candidates"] % 80000 == 0:
                print(stats)
    codes = sorted(set(code for code,_ in tiles))
    tmp = CACHE/"buildings.tmp"
    with tmp.open("wb") as output:
        output.write(struct.pack("<4si", b"KTB1", len(codes)))
        for code in codes:
            walls, roofs = (b"".join(tiles[code,i]) for i in (0,1))
            if not (0 <= code < 84*76 and walls and roofs):
                raise ValueError(code)
            output.write(struct.pack("<3i", code, len(walls)//32, len(roofs)//32))
            output.write(walls)
            output.write(roofs)
    tmp.replace(OUT/"buildings.bin")
    gables.write(CACHE/"gables.tmp")
    (CACHE/"gables.tmp").replace(OUT/"gables.bin")
    stats["gables"] = gables.count
    stats["gable_faces"] = gables.faces
    greenhouses.write(CACHE/"greenhouses.tmp")
    (CACHE/"greenhouses.tmp").replace(OUT/"greenhouses.bin")
    stats["greenhouses"] = greenhouses.count
    stats["greenhouse_faces"] = greenhouses.faces
    np.concatenate(school_edges).tofile(OUT/"education.bin")
    stats["education_parts"] = len(school_edges)
    stats["education_edges"] = sum(map(len, school_edges))
    print("Education clusters", campuses.most_common(5))
    print("Gable clusters", Counter(gables.locations).most_common(5))
    report = dict(stats, height_sources=sources, tiles=len(codes), tile_size_m=480,
                  gables_sha256=digest(OUT/"gables.bin"),
                  greenhouses_sha256=digest(OUT/"greenhouses.bin"),
                  education_sha256=digest(OUT/"education.bin"),
                  sha256=digest(OUT/"buildings.bin"), terrain_sha256=digest(OUT/"surface.bin"))
    (CACHE/"buildings.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report)
    print("Most mapped roofs by 100 m cell", samples.most_common(6))


if __name__ == "__main__":
    main()
