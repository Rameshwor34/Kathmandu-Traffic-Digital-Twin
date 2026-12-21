"""Bake illustrative street details against the explorer's rendered geometry."""
from collections import Counter, defaultdict
import json
import struct

from bake_explorer import CACHE, OUT, X0, Z0, digest, np, shp

NAMES = ("tree", "lamp", "bench", "frontage", "tank", "crossing")
SIZE = 960


def read_tiles():
    roads, walls, roofs = {}, defaultdict(list), defaultdict(list)
    with (OUT/"streets.bin").open("rb") as f:
        magic, n = struct.unpack("<4si", f.read(8))
        if magic != b"KTR1":
            raise ValueError("road version")
        for _ in range(n):
            key, kind, count = struct.unpack("<3i", f.read(12))
            if kind:
                f.seek(count*32, 1)
            else:
                roads[key] = np.fromfile(f, "<f4", count*8).reshape(-1,4,2)
    with (OUT/"buildings.bin").open("rb") as f:
        magic, n = struct.unpack("<4si", f.read(8))
        if magic != b"KTB1":
            raise ValueError("building version")
        for _ in range(n):
            cell, a, b = struct.unpack("<3i", f.read(12))
            k = cell%84//2 + cell//168*42
            walls[k].append(np.fromfile(f, "<f4", a*8).reshape(-1,8))
            roofs[k].append(np.fromfile(f, "<f4", b*8).reshape(-1,8))
    return roads, {k: np.concatenate(v) for k,v in walls.items()}, {k: np.concatenate(v) for k,v in roofs.items()}


def neighbours(tiles, key, depth):
    x, z = X0+key%42*SIZE, Z0-key//42*SIZE
    result = []
    for j in range(-1,2):
        for i in range(-1,2):
            cell = key+j*42+i
            if cell in tiles:
                data = tiles[cell].reshape(-1,depth,2)
                anchor = data[:,0]
                result.append(data[(anchor[:,0] >= x-80) & (anchor[:,0] <= x+SIZE+80) &
                                   (anchor[:,1] >= z-SIZE-80) & (anchor[:,1] <= z+80)])
    return np.concatenate(result) if result else np.empty((0,depth,2))


def clear(tree, points, radius):
    ok = np.ones(len(points),bool)
    ok[tree.query(shp.points(points),predicate="dwithin",distance=radius)[0]] = False
    return ok


def traffic_bars(heads, asphalt):
    # Only draw across continuous pavement. Skip short, broken or ambiguous approaches.
    for h in heads:
        p = np.array([h["x"],h["z"]])
        f = np.array([h["dx"],h["dz"]])
        right = np.array([f[1],-f[0]])
        steps = np.arange(.25,16,.25)
        points = p+steps[:,None]*right
        paved = np.ones(len(points),bool)
        for d in (-2.5,-1.5,-.5):
            paved &= ~clear(asphalt, points+f*d, 0)
        runs = np.split(np.flatnonzero(paved), np.where(np.diff(np.flatnonzero(paved))>1)[0]+1)
        if len(runs[0])>=13 and runs[0][0]<12:
            run = runs[0]
            yield points[run].mean(axis=0)-f*1.5, f, (len(run)-1)*.25


def mapped_nearby(point, direction, crossings):
    for x, z, half, dx, dz in crossings:
        delta = point - [x, z]
        axis = np.array([dx, dz])/np.hypot(dx, dz)
        if (abs(axis @ direction) > .85 and abs(delta @ axis) < 12
                and abs(delta @ [axis[1], -axis[0]]) < half):
            return True
    return False


def main():
    crossings = json.loads((CACHE/"crossings.json").read_text()).values()
    roads, walls, roofs = read_tiles()
    flat = {k:v[:,:6].copy() for k,v in roofs.items()}
    heads = defaultdict(list)
    for h in json.loads((OUT/"heads.json").read_text())["heads"]:
        heads[int((h["x"]-X0)//SIZE)+42*int((Z0-h["z"])//SIZE)].append(h)
    counts = Counter()
    cells = defaultdict(list)
    rng = np.random.default_rng(222)
    taken = set()
    props = defaultdict(list)
    for entries in heads.values():
        for h in entries:
            p = (h["x"],h["z"])
            props[int(p[0]//12),int(p[1]//12)].append((*p,3.0))

    def add(kind, p, direction, width, y=0):
        scale = (6,6,6,5,8,10)[kind]
        # Reserve small lots so nearby roads cannot place duplicate props.
        bucket = (max(0,kind-2),int(p[0]//scale),int(p[1]//scale))
        if bucket in taken:
            return
        if kind < 3:
            radius = (2.6, 2.0, 1.6)[kind]
            i,j = int(p[0]//12), int(p[1]//12)
            for x in range(i-1,i+2):
                for z in range(j-1,j+2):
                    if any((p[0]-u)**2+(p[1]-v)**2 < (radius+r)**2 for u,v,r in props.get((x,z),())):
                        return
            props[i,j].append((*p,radius))
        taken.add(bucket)
        cell = int((p[0]-X0)//240)+168*int((Z0-p[1])//240)
        # Preserve the seeded choices for all subsequent street furniture.
        variant = int(rng.integers(0,8))
        if kind == 5 and mapped_nearby(p, direction, crossings):
            return
        cells[cell].append((kind,*p,*direction,width,y,variant))
        counts[NAMES[kind]] += 1

    for key, q in sorted(roads.items()):
        if key%200==0:
            print(key,counts)
        region = neighbours(roads,key,4)
        asphalt = shp.STRtree(shp.polygons(region[:,[0,1,2,2,1,3]].reshape(-1,3,2)))
        buildings = shp.STRtree(shp.polygons(neighbours(flat,key,3)))
        direction = q[:,2]-q[:,0]
        widths = np.linalg.norm(direction,axis=1)
        # Ribbons only. Exclude the triangular fans at junctions.
        valid = (widths>=3) & (np.linalg.norm(q[:,1]-q[:,0],axis=1)>1.2)
        valid &= (np.sum((q[:,1]-q[:,0])*direction,axis=1)**2 < .3*widths**2)
        idx = np.flatnonzero(valid & (rng.random(len(q))<.19))
        side = rng.choice([-1,1],size=len(idx))
        outward = direction[idx]/widths[idx,None]*side[:,None]
        kinds = rng.choice(3,len(idx),p=[.65,.28,.07])
        pos = (q[idx,0]+q[idx,2])*.5+outward*(widths[idx,None]*.5+np.choose(kinds,[2.7,.85,1.8])[:,None])
        good = clear(asphalt,pos,np.choose(kinds,[1.65,.6,1.1])) & clear(buildings,pos,np.choose(kinds,[2.2,.6,1.1]))
        for i in np.flatnonzero(good):
            add(int(kinds[i]),pos[i],-outward[i],rng.uniform(.8,1.2))
        for p, f, w in traffic_bars(heads[key],asphalt):
            add(5,p,f,w)
        if key not in walls:
            continue
        a = walls[key]
        delta = a[:,2:4]-a[:,:2]
        lengths = np.linalg.norm(delta,axis=1)
        idx = np.flatnonzero((lengths>4.1) & (abs(a[:,4]-a[:,5])<.65) &
                             (rng.random(len(a))<.5))
        # Oriented exterior rings have their outside on the right.
        normal = delta[idx,::-1]*[1,-1]/lengths[idx,None]
        mid = (a[idx,:2]+a[idx,2:4])*.5
        probes = shp.linestrings(np.stack((mid+normal,mid+normal*11),axis=1))
        front = np.zeros(len(idx),bool)
        front[asphalt.query(probes,predicate="intersects")[0]]=True
        front &= clear(asphalt,mid,1.35) & clear(buildings,mid+normal*.95,.8)
        front[buildings.query(probes,predicate="intersects")[0]]=False
        # Require clear space across the entrance, not just the wall midpoint.
        tangent = normal[:,::-1]*[1,-1]
        for sign in (-1,1):
            edge = mid+normal*.8+sign*tangent*np.minimum(2.4,.38*lengths[idx,None])
            front &= clear(asphalt,edge,.6) & clear(buildings,edge,.48)
        for i in np.flatnonzero(front):
            j=idx[i]
            # Negative width marks residential timber entries. Direction length encodes upper-storey clearance.
            base = max(a[j,4:6])+.4
            if a[j,6]-base >= 2.95:
                scale = 2 if a[j,6]-base >= 5.8 else 1
                width = min(6,lengths[j]-.5)
                add(3,mid[i],normal[i]*scale,width if rng.random()<.46 else -width,base)
        # Keep each water tank within one triangle of a flat roof.
        tri = flat[key].reshape(-1,3,2)
        centre = tri.mean(axis=1)
        edges = np.roll(tri,-1,axis=1)-tri
        r = centre[:,None]-tri
        distances = abs(edges[:,:,0]*r[:,:,1]-edges[:,:,1]*r[:,:,0])/np.maximum(np.linalg.norm(edges,axis=2),.001)
        for i in np.flatnonzero((distances.min(axis=1)>.9) & (rng.random(len(tri))<.13)):
            add(4,centre[i],(0,1),1,roofs[key][i,6])
    tmp = CACHE/"details.tmp"
    with tmp.open("wb") as f:
        f.write(struct.pack("<4si", b"KTD1", len(cells)))
        for key, entries in sorted(cells.items()):
            values = np.asarray(entries,dtype="<f4")
            if not np.isfinite(values).all() or not 0 <= key < 168*152:
                raise ValueError("invalid detail cell")
            f.write(struct.pack("<2i",key,len(entries)))
            f.write(values.tobytes())
    tmp.replace(OUT/"details.bin")
    report = dict(counts=counts, cells=len(cells), seed=222,
                  sha256={name:digest(OUT/name) for name in ("details.bin","heads.json","streets.bin","buildings.bin")})
    (CACHE/"details.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)


if __name__=="__main__":
    main()
