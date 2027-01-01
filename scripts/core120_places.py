"""Build the local, north-up Kathmandu explorer map and gazetteer from pinned OSM data."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import struct

import numpy as np
from PIL import Image, ImageDraw
import pyproj
import shapely as shp

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/".ktdt_cache/core120"
SOURCE = ROOT/".ktdt_cache/explorer"
VALLEY = ROOT/"unity/KTDT/Assets/StreamingAssets/Valley"
WEST, SOUTH, EAST, NORTH = 328665, 3059895, 340665, 3069975
X0, Z0 = 334488.94, 3066643.29
PIXELS = (1500, 1260)
M_PER_PIXEL = 8
PROJ = pyproj.Transformer.from_crs(4326, 32645, always_xy=True)
AREA = shp.box(WEST, SOUTH, EAST, NORTH)
TAGS = ("name", "name:en", "name:ne", "place", "historic", "tourism", "building", "leisure",
        "amenity", "man_made", "religion", "railway", "aeroway", "highway", "natural",
        "heritage", "wikidata", "shop", "public_transport", "landuse", "waterway")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def collect():
    from extract_regional_buildings import source_pbf
    import osmium
    source = source_pbf()
    records = []
    processor = (osmium.FileProcessor(str(source)).with_locations("sparse_file_array")
                 .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY | osmium.osm.NODE))
                 .with_filter(osmium.filter.KeyFilter(*TAGS[:3])))
    for feature in processor:
        node = feature.is_node()
        if not node and len(feature.nodes) < 2:
            continue
        loc = feature.location if node else feature.nodes[0].location
        if not loc.valid() or not (85.23 < loc.lon < 85.41 and 27.63 < loc.lat < 27.77):
            continue
        tags = {k: v for k,v in feature.tags if k in TAGS}
        if not set(tags).difference(TAGS[:3]):
            continue
        if node:
            x,z = PROJ.transform(loc.lon, loc.lat)
            span = 0.
        else:
            coords = [(v.lon, v.lat) for v in feature.nodes if v.location.valid()]
            if len(coords) < 2:
                continue
            line = shp.LineString(np.column_stack(PROJ.transform(*zip(*coords))))
            if not line.intersects(AREA):
                continue
            section = line.intersection(AREA)
            span = section.length
            if line.is_ring and not tags.get("highway"):
                poly = shp.Polygon(line)
                spot = poly.representative_point()
                span = math.sqrt(poly.area)
            else:
                spot = section.interpolate(.5, normalized=True) if section.length else section.representative_point()
            x,z = spot.x,spot.y
        if WEST <= x < EAST and SOUTH <= z < NORTH:
            records.append(["node" if node else "way", feature.id, tags, round(x-X0,2), round(z-Z0,2), round(span,2)])
    temp = OUT/"map-candidates.tmp"
    temp.write_text(json.dumps(dict(sha256=digest(source), rows=records), ensure_ascii=False),encoding="utf8")
    temp.replace(OUT/"map-candidates.json")
    print(len(records), "named source objects")


# Map keys use the native OSM node/way IDs. Alternate transliterations are search aids.
FEATURED = [
    ("w56688295", "Stupa", 150, "Boudhanath", "Boudha Bauddha Boudhanath Stupa"),
    ("n11622074774", "Tower", 195, "Dharahara", "Bhimsen Tower"),
    ("w201223707", "Stupa", 146, "", "Swayambhu Swoyambhu"),
    ("n2230569085", "Square", 216, "", ""),
    ("w125634570", "Temple", 265, "", "Pashupati"),
    ("n13278125833", "Square", 220, "", "Kathmandu Durbar Square Basantapur Hanuman Dhoka"),
    ("w206868352", "Museum", 217, "", "Narayanhity Royal Palace"),
    ("n1349697740", "District", 185, "", ""),
    ("n31019262", "Market", 163, "", "Ason Asan"),
    ("w21565774", "Pond", 226, "", "Ranipokhari"),
    ("w85650618", "Garden", 155, "", ""),
    ("w120106732", "Junction", 123, "", ""),
]
GROUPS = [
    ("Square", "n7371674706 n7371671476"),
    ("Heritage", "n10034234966 w183558418 w247501389 n2659104413"),
    ("Museum", "w255881416"),
    ("Temple", "w196261745 w1414600808 w136446703 w136525992 w120443307 w341747782"),
    ("Museum", "n1904110313 w136488251 w208812198 w136488250 w166915129 w502031421 w905518415"),
    ("Market", "w84035029 n2313807880"),
    ("Park", "w28523872 w184884797 w208532790 w120392239 w120031045"),
    ("Pond", "w28598477"),
    ("Gorge", "n14185069556"),
    ("Zoo", "w52885782"),
    ("Sport", "w16232252 w200250964 w126174337 w184883280"),
    ("Transit", "w58754707 w120443290 w146296503 w118505122"),
    ("Campus", "w328701969 w84035026"),
    ("Civic", "n13277054059"),
    ("District", "n3347570023 n1145267936 n1772109891 n1772109895 n2207719953 n2230569077 "
                 "n2313807788 n2313807920 n6646454829 n1382903024 n1383284251 n2069377368 "
                 "n1393448749 n2207719950 n2207719951 n2313807700 n2313807942 n3432933474 "
                 "n3575941522 n4719615889 n5282973038 n5425160179 n6413913541 n6646454831 n10939303582"),
]

# Back-to-front order. Values are display pixels, deliberately wider than ground scale.
ROADS = [
    ({"service", "living_street", "road"}, .48, "#425767"),
    ({"unclassified", "residential"}, .63, "#536c7c"),
    ({"tertiary"}, 1.04, "#83a5b7"),
    ({"secondary"}, 1.30, "#aac6d0"),
    ({"primary"}, 1.75, "#cfdee0"),
    ({"trunk", "motorway"}, 2.12, "#f4cc8b"),
]
RANK = {name: i for i,(names,_,_) in enumerate(ROADS) for name in names}


def names(tags):
    raw = [tags.get(k, "") for k in ("name:en", "name", "name:ne")]
    clean = [" ".join(s.split()) for s in raw if s.isprintable() and not set("<>") & set(s)]
    english = next((s for s in clean if s.isascii() and re.search("[A-Za-z]", s) and 2 <= len(s) <= 70), "")
    nepali = next((s for s in reversed(clean) if re.search("[\u0900-\u097F]", s)), "")
    return english, nepali


def lookup(records, mapped_roads):
    by_id = {r[0][0]+str(r[1]): r for r in records}
    entries = []

    def add(r, category, distance, label="", aliases=""):
        kind, oid, tags, x, z, span = r
        source, ne = names(tags)
        if label and source.lower() != label.lower():
            aliases = (source+" "+aliases).strip()
        entries.append(dict(name=label or source, ne=ne, category=category, x=x, z=z,
                            distance=distance, osm=f"{kind}/{oid}", aliases=aliases))

    for key, category, distance, label, aliases in FEATURED:
        add(by_id[key], category, distance, label, aliases)
    # The neighbouring named area carries the Nepali spelling for this stupa.
    entries[0]["ne"] = names(by_id["w56688296"][2])[1]
    entries[0]["ne_source"] = "way/56688296"
    for category, keys in GROUPS:
        for key in keys.split():
            record = by_id[key]
            d = 254 if category == "District" else max(116, min(690, round(record[5]*1.85)))
            add(record, category, d)
    streets = {}
    for r in records:
        kind, oid, tags, x, z, span = r
        if kind != "way" or oid not in mapped_roads or span < 1:
            continue
        en, _ = names(tags)
        if not en:
            continue
        key = en.casefold()
        if key not in streets or span > streets[key][5]:
            streets[key] = r
    for key in sorted(streets):
        add(streets[key], "Street", 126)
    for item in entries:
        if not item["name"]:
            raise ValueError("Unusable place label " + item["osm"])
    return entries


def pixel(x, z):
    return ((x + X0 - WEST)/M_PER_PIXEL, (NORTH-z-Z0)/M_PER_PIXEL)


def region_crop(path):
    grid = np.memmap(path, dtype=np.uint8, mode="r", shape=(7296, 8064))
    # Source grids are 5 m pixels from 320025 E / 3081495 N, stored south-up.
    left, top = (WEST-320025)//5, (3081495-NORTH)//5
    return grid[::-1][top:top+(NORTH-SOUTH)//5, left:left+(EAST-WEST)//5]


def read_roads():
    with (SOURCE/"roads.jsonl").open(encoding="utf8") as f:
        for line in f:
            oid, tags, coords = json.loads(line)
            category = tags["highway"].removesuffix("_link")
            if category not in RANK or len(coords) < 2:
                continue
            xs, zs = PROJ.transform(*zip(*coords))
            if max(xs) < WEST or min(xs) >= EAST or max(zs) < SOUTH or min(zs) >= NORTH:
                continue
            xy = [pixel(x-X0, z-Z0) for x, z in zip(xs, zs)]
            yield oid, RANK[category], xy


def roofs(draw, aa, tiles):
    for key, expected in tiles.items():
        path = OUT/"tiles"/f"{key}.bin"
        if digest(path) != expected:
            raise ValueError(f"Roof tile {key} changed")
        with path.open("rb") as src:
            while header := src.read(8):
                walls, facets = struct.unpack("<2i", header)
                src.seek(walls*32, 1)
                xy = np.fromfile(src, "<f4", facets*8).reshape(-1, 8)[:, :6].reshape(-1, 3, 2)
                px = ((xy-[WEST-X0,NORTH-Z0])*[aa/8,-aa/8]).round().astype(np.int32).reshape(-1, 6)
                for polygon in px.tolist():
                    draw.polygon(polygon, fill="#2c4150")


def basemap(roads, tiles, aa=4):
    land, rivers = [region_crop(VALLEY/file) for file in ("landcover.bin", "channels.bin")]
    palette = np.zeros((256,3), dtype=np.uint8)
    palette[:] = (18, 31, 43)
    palette[1:129] = (26, 54, 54)
    palette[129] = (28, 85, 72)
    palette[130] = (26, 69, 61)
    palette[131:133] = (33, 45, 54)
    base = palette[land]
    base[rivers == 95] = (30, 82, 111)
    base[rivers == 255] = (44, 153, 186)
    canvas = Image.fromarray(base).resize(tuple(p*aa for p in PIXELS), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(canvas)
    with (SOURCE/"objects.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            if '"area"' not in line or '"water"' not in line:
                continue
            _, kind, tags, geometry = json.loads(line)
            if kind != "area" or tags.get("natural") != "water":
                continue
            for rings in geometry:
                for i, ring in enumerate(rings):
                    if len(ring) < 3:
                        continue
                    points = [((x-WEST)*aa/8, (NORTH-z)*aa/8) for x,z in zip(*PROJ.transform(*zip(*ring)))]
                    draw.polygon(points, fill="#142330" if i else "#2981a3")
    roofs(draw, aa, tiles)
    for i, (_, width, colour) in enumerate(ROADS):
        lines = [[(round(a*aa), round(b*aa)) for a,b in xy] for _,rank,xy in roads if rank==i]
        if i >= 2:
            for line in lines:
                draw.line(line, fill="#101e29", width=round((width+.88)*aa), joint="curve")
        for line in lines:
            draw.line(line, fill=colour, width=round(width*aa), joint="curve")
    return canvas.resize(PIXELS, Image.Resampling.LANCZOS)


def build():
    audit = json.loads((ROOT/"research/results/explorer/core120.json").read_text(encoding="utf8"))
    candidates = json.loads((OUT/"map-candidates.json").read_text(encoding="utf8"))
    pin = audit["input_sources"]["osm"]
    if candidates["sha256"] != pin["sha256"]:
        raise ValueError("Unexpected PBF")
    sources = [SOURCE/"roads.jsonl", SOURCE/"objects.jsonl", VALLEY/"landcover.bin", VALLEY/"channels.bin",
               OUT/"tiles.json"]
    hashes = {s.name: digest(s) for s in sources}
    expected = {
        "roads.jsonl": audit["audit"]["inputs"]["roads.jsonl"],
        "objects.jsonl": "ce4ee2d9c5c97b852c29e51a483eaacf21e7fa7f6a8babd7f044592569e83a9b",
        "landcover.bin": "0754fbf716e2923de8345ac98c8cbc6b37fd2fe21e2b8a89aa2db189126e3875",
        "channels.bin": "ad64a337f2d09e1ec6f0d8413ee93a7c3ea512c77b2f479ab3b71d2b06b6fea9",
        "tiles.json": audit["local_sha256"]["tiles.json"],
    }
    for name, value in expected.items():
        if hashes[name] != value:
            raise ValueError(f"Unexpected pinned input {name}")
    roads = list(read_roads())
    places = lookup(candidates["rows"], {oid for oid,_,_ in roads})
    texture = basemap(roads, json.loads((OUT/"tiles.json").read_text())["tiles"])
    texture.save(OUT/"map.tmp", "PNG")
    info = dict(places=places, epsg=32645, bounds=[WEST, SOUTH, EAST, NORTH], origin=[X0,Z0], pixel_m=8,
                credit="© OpenStreetMap contributors, ODbL 1.0", url="https://www.openstreetmap.org/copyright",
                snapshot_utc=pin["snapshot_utc"], pbf_sha256=pin["sha256"], source_sha256=hashes,
                map_sha256=digest(OUT/"map.tmp"))
    temp = OUT/"places.tmp"
    temp.write_text(json.dumps(info,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    (OUT/"map.tmp").replace(OUT/"map.png")
    temp.replace(OUT/"places.json")
    print(Counter(p["category"] for p in places), info["map_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-candidates", action="store_true", help="Reuse the local scan of the same pinned PBF")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.reuse_candidates:
        collect()
    build()
