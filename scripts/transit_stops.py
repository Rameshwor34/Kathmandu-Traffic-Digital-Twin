"""Match OSM highway=bus_stop nodes to the left side of regional SUMO bus lanes."""
import csv
from collections import defaultdict
import osmium
from bake_explorer import ROOT, PROJ, digest, shp


def nodes():
    with (ROOT/"assets/MANIFEST.csv").open(encoding="utf-8-sig") as f:
        row = next(r for r in csv.reader(f) if r[0]=="osm_nepal_pbf")
    pbf = ROOT/row[1]
    if digest(pbf)!=row[3]:
        raise ValueError("unexpected Nepal PBF")
    source = (osmium.FileProcessor(pbf, osmium.osm.NODE)
              .with_filter(osmium.filter.TagFilter(("highway","bus_stop"))))
    for n in source:
        if n.location.valid() and 85.1<n.lon<85.65 and 27.45<n.lat<27.9:
            yield n.id, PROJ.transform(n.lon,n.lat)


def match(lines, offset, stops):
    edges = sorted(lines)
    shapes = [shp.LineString([tuple(map(float,p.split(",")[:2])) for p in lines[e][0].split()])
              for e in edges]
    tree = shp.STRtree(shapes)
    matched = defaultdict(list)
    for node,(x,y) in stops:
        pt = shp.Point(x+offset[0],y+offset[1])
        choices = []
        for i in tree.query(pt,predicate="dwithin",distance=10):
            line = shapes[i]
            edge = edges[i]
            length = lines[edge][1]
            if length<55 or line.length<55:
                continue
            along = line.project(pt)
            end = along*length/line.length+4.3
            if end<20 or end>length-16:
                continue
            a,b = line.interpolate(along-1),line.interpolate(along+1)
            distance = a.distance(b)
            if distance<1.8:
                continue
            dx,dz = (b.x-a.x)/distance,(b.y-a.y)/distance
            side = (pt.y-a.y)*dx-(pt.x-a.x)*dz
            if side>=1.5:
                choices.append((line.distance(pt),edge,end,dx,dz))
        if choices:
            _,edge,end,dx,dz = min(choices)
            matched[edge].append(dict(node=str(node),end=round(end,2),dx=dx,dz=dz,
                                      x=x-334488.94,z=y-3066643.29))
    return matched


def calls(path, matches, lengths):
    """Keep one call per edge and leave room to enter and exit the route."""
    distance = 0
    for edge in path[1:-1]:
        if distance>=250 and matches.get(edge):
            stop = min(matches[edge],key=lambda s:s["end"])
            yield edge,stop
            distance = -stop["end"]
        distance += lengths[edge]
