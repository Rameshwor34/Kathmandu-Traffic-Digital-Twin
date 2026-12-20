"""Extract mapped river ways from the pinned Nepal snapshot."""
import csv
import json
import osmium
from bake_explorer import CACHE, ROOT, digest


def main():
    with (ROOT/"assets/MANIFEST.csv").open(encoding="utf-8-sig") as src:
        row = next(r for r in csv.reader(src) if r[0] == "osm_nepal_pbf")
    pbf = ROOT/row[1]
    if digest(pbf) != row[3]:
        raise ValueError("unexpected Nepal PBF")
    source = (osmium.FileProcessor(pbf, osmium.osm.NODE | osmium.osm.WAY)
              .with_locations("sparse_file_array")
              .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
              .with_filter(osmium.filter.KeyFilter("waterway")))
    with (CACHE/"nature.jsonl").open("w") as out:
        for w in source:
            tag = w.tags
            if len(w.nodes)<2 or tag.get("waterway")!="river" or tag.get("tunnel"):
                continue
            pts = [(p.lon,p.lat) for p in w.nodes if p.location.valid()]
            if len(pts)>=2 and any(85.07<x<85.66 and 27.42<y<27.91 for x,y in pts):
                name = tag.get("name:en",tag.get("name",""))
                print(json.dumps([w.id,name,tag.get("width",""),pts]),file=out)


if __name__=="__main__":
    main()
