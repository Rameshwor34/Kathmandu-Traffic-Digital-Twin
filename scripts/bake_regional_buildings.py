"""Triangulate the regional OSM inventory in bounded batches for streaming in Unity."""
from collections import Counter, defaultdict
from itertools import islice
from gabled_roofs import Gables
from greenhouses import Greenhouses
import json
import struct

import house_styles as houses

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


def survey():
    """Centres, areas, kinds and mapped storeys of every candidate, then the donor table."""
    centres, areas, kinds, levels = [], [], [], []
    with (CACHE/"areas.jsonl").open(encoding="utf8") as f:
        while rows := list(map(json.loads, islice(f, 20000))):
            geo = shp.transform(shp.from_wkb([r[4] for r in rows]), PROJ.transform, interleaved=False)
            centres.append(shp.get_coordinates(shp.centroid(geo))-ORIGIN)
            areas.append(shp.area(geo))
            kinds += [r[1] for r in rows]
            levels += [_parse_levels(r[3]) or 0 for r in rows]
    return houses.Storeys(np.concatenate(centres), np.concatenate(areas), kinds, np.array(levels, float))


def carriageways():
    """Points every few metres along the drawn carriageways."""
    points = []
    with (OUT/"streets.bin").open("rb") as f:
        for _ in range(struct.unpack("<4si", f.read(8))[1]):
            _, kind, n = struct.unpack("<3i", f.read(12))
            if kind:
                f.seek(n*32, 1)
                continue
            q = np.fromfile(f, "<f4", n*8).reshape(-1, 4, 2)
            a, b = (q[:, 0]+q[:, 2])/2, (q[:, 1]+q[:, 3])/2
            steps = np.maximum(1, np.ceil(np.linalg.norm(b-a, axis=1)/6)).astype(int)
            part = np.repeat(np.arange(n), steps)
            t = (np.arange(len(part))-np.repeat(np.cumsum(steps)-steps, steps)+.5)/steps[part]
            points.append(a[part]+(b-a)[part]*t[:, None])
    return shp.STRtree(shp.points(np.concatenate(points)))


def edges(poly):
    """Wall segments of polygons and the polygon each belongs to."""
    rings, parent = shp.get_rings(poly, return_index=True)
    xy, ring = shp.get_coordinates(rings, return_index=True)
    k = np.flatnonzero(ring[:-1] == ring[1:])
    return xy[k], xy[k+1], parent[ring[k]]


def main():
    table, roads = survey(), carriageways()
    imputed = []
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
            h = np.array(h, float)
            ids_ = np.array([rows[i][0] for i in unique])
            house = np.array([rows[i][1] in houses.HOUSES for i in unique])
            middle, size = shp.get_coordinates(shp.centroid(geo[unique]))-ORIGIN, shp.area(geo[unique])
            density = table.density(middle)
            blank = house & np.isin(source, ("class_default", "global_default"))
            storeys = np.minimum(6, table.pick(ids_, size, density))
            h[blank] = storeys[blank]*houses.STOREY
            source = np.where(blank, "levels_from_similar_houses", source)
            imputed.append(storeys[blank])
            sources.update(source.tolist())
            stats["height_clamped"] += int(((h<1) | (h>120)).sum())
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
            # Fronts, bare sides and rooftop rooms of houses with no mapped finish.
            tagged = np.array([str(i) in mapped for i in ids_])
            free = (house & (attrs[:, 2] == 0))[inv]
            flat = (house & ~tagged & (h >= 2*houses.STOREY))[inv]
            face, flank = houses.paint(ids_[inv], density[inv])
            step = walls[:, 2:4]-walls[:, :2]
            length = np.linalg.norm(step, axis=1)
            outward = step[:, ::-1]*[1, -1]/np.maximum(length, .01)[:, None]
            half = (walls[:, :2]+walls[:, 2:4])/2
            # Some old brick houses keep a tiled pitched roof.
            tiled = free & ~tagged[inv] & (face == houses.OLD) & (houses.draw(ids_[inv], 10) < .45)
            finish = np.where(tiled, 3, finish)
            flat &= ~tiled
            b_ = building[k]
            front = houses.fronts(half, outward, length, b_, roads)
            walls[:, 7] = np.where(free[b_], np.where(front, face[b_], flank[b_]), walls[:, 7])
            walls[front & house[inv][b_], 7] += houses.FRONT
            # Plain houses rarely have blue sheet roofs. Keep the grey and earthen finishes.
            style = np.where(free, np.array([4, 6, 1, 7, 3, 0, 4, 5])[(houses.draw(ids_[inv], 9)*8).astype(int)], style)
            extra = np.flatnonzero(flat)
            if len(extra):
                away = np.zeros((len(poly), 2))
                np.add.at(away, b_[front], -outward[front]*length[front, None])
                away[np.linalg.norm(away, axis=1) < .1] = (0, 1)
                near = shp.transform(poly[extra], lambda c: c-ORIGIN)
                owner, shape, tall, base_ = houses.on_top(near, ids_[inv][extra], away[extra])
                owner = extra[owner]
                stats["rooms_on_roofs"] += len(owner)
                shape = shp.orient_polygons(shape)
                p, q, part_ = edges(shape)
                floor = top[owner]+base_
                own = owner[part_]
                more = np.column_stack((p, q, floor[part_]-.45, floor[part_]-.45, (floor+tall)[part_],
                                        np.where(free[own], flank[own], attrs[inv, 0][own]))).astype("<f4")
                lids, whose = shp.get_parts(shp.constrained_delaunay_triangles(shape), return_index=True)
                spots = shp.get_coordinates(lids).reshape(-1, 4, 2)[:, :3].copy()
                turn = shp.is_ccw(shp.get_exterior_ring(lids))
                spots[turn] = spots[turn, ::-1]
                lid = np.column_stack((spots.reshape(-1, 6), (floor+tall)[whose], style[owner[whose]])).astype("<f4")
                for values, keys, kind in ((more, codes[own], 0), (lid, codes[owner[whose]], 1)):
                    for key in np.unique(keys):
                        tiles[int(key), kind].append(values[keys == key].tobytes())
                stats["walls"] += len(more)
                stats["roof_triangles"] += len(lid)
            roofs = np.column_stack((corners.reshape(-1,6),top[roof],style[roof]+8*finish[roof])).astype("<f4")
            for part, row in enumerate(orig):
                tags = mapped.get(str(rows[row][0]))
                if rows[row][1] in ("school", "college", "university", "educational", "kindergarten"):
                    school_edges.append(walls[building[k] == part, :4].copy())
                    campuses[tuple(np.floor(centres[part] / 80).astype(int))] += 1
                if rows[row][1] in ("greenhouse", "greenhouse_horticulture") and not (tags or {}).get("roof:shape"):
                    greenhouses.add(codes[part], roofs[roof == part], walls[building[k] == part])
                    continue
                if tiled[part]:
                    gables.add(codes[part], roofs[roof == part], walls[building[k] == part], {})
                    stats["tiled_old_houses"] += 1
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
    report = dict(stats, height_sources=sources, storey_donors=table.donors,
                  storeys_from_similar_houses=houses.summary(np.concatenate(imputed)), tiles=len(codes), tile_size_m=480,
                  gables_sha256=digest(OUT/"gables.bin"),
                  greenhouses_sha256=digest(OUT/"greenhouses.bin"),
                  education_sha256=digest(OUT/"education.bin"),
                  sha256=digest(OUT/"buildings.bin"), terrain_sha256=digest(OUT/"surface.bin"))
    (CACHE/"buildings.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report)
    print("Most mapped roofs by 100 m cell", samples.most_common(6))


if __name__ == "__main__":
    main()
