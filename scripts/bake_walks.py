"""Continuous pedestrian paths on rendered sidewalk ribbons, clipped at obstacles."""
from collections import defaultdict
import json
import struct

from bake_street_details import OUT, read_tiles, neighbours, np, shp, digest
from bake_explorer import ROOT, X0, Z0


def paths(q, blocked):
    start = q[:, [0, 2]].mean(axis=1)
    end = q[:, [1, 3]].mean(axis=1)
    valid = np.linalg.norm(start-end, axis=1) > .1
    valid[blocked.query(shp.linestrings(np.stack([start, end], axis=1)),
                        predicate="dwithin", distance=.38)[0]] = False
    run = []
    for a, b, ok in zip(start, end, valid):
        if run and (not ok or np.linalg.norm(run[-1]-a) > .01):
            yield np.asarray(run)
            run = []
        if ok:
            if not run:
                run.append(a)
            run.append(b)
    if run:
        yield np.asarray(run)


def main():
    roads, _, roofs = read_tiles()
    footprints = {k:v[:, :6].copy() for k,v in roofs.items()}
    props = defaultdict(list)
    with (OUT/"details.bin").open("rb") as f:
        for _ in range(struct.unpack("<4si", f.read(8))[1]):
            _, count = struct.unpack("<2i", f.read(8))
            a = np.fromfile(f, "<f4", count*8).reshape(-1,8)
            for kind,x,z,*rest in a[a[:,0]<3]:
                props[int((x-X0)//960)+42*int((Z0-z)//960)].append((x,z))
    walks = []
    with (OUT/"streets.bin").open("rb") as f:
        for _ in range(struct.unpack("<4si", f.read(8))[1]):
            key, kind, count = struct.unpack("<3i", f.read(12))
            if kind != 1:
                f.seek(count*32, 1)
                continue
            q = np.fromfile(f, "<f4", count*8).reshape(-1,4,2)
            pavement = neighbours(roads,key,4)
            lots = neighbours(footprints,key,3)
            nearby = [p for i in (-1,0,1) for j in (-42,0,42) for p in props[key+i+j]]
            obstacles = [shp.polygons(pavement[:,[0,1,2,2,1,3]].reshape(-1,3,2)), shp.polygons(lots)]
            if nearby:
                obstacles.append(shp.buffer(shp.points(nearby), .3))
            tree = shp.STRtree(np.concatenate(obstacles))
            for path in paths(q,tree):
                length = float(shp.LineString(path).length)
                if length >= 12:
                    walks.append((path,length))
    if not walks:
        raise ValueError("No usable sidewalk paths")
    with (OUT/"walks.bin").open("wb") as f:
        f.write(struct.pack("<4si",b"KTW2",len(walks)))
        for path,_ in walks:
            f.write(struct.pack("<i",len(path)))
            f.write(path.astype("<f4").tobytes())
    stats = dict(paths=len(walks),metres=round(sum(d for _,d in walks),2),
                 sha256={k:digest(OUT/k) for k in ("walks.bin","details.bin","streets.bin","buildings.bin")})
    (ROOT/"research/results/explorer/walks.json").write_text(json.dumps(stats,indent=2)+"\n")
    print(stats)


if __name__=="__main__":
    main()
