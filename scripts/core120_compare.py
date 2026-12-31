"""OSM vs Microsoft footprint agreement. Area comparisons use 1 m pixel centres."""
import argparse
import csv
import gzip
from itertools import islice
import json
from pathlib import Path
import urllib.request
import shutil
from core120_data import BASE, OUT, BOUNDS, sha, pyproj, np, shp
from rasterio.features import rasterize
from rasterio.transform import from_origin

RELEASE = "2026-11-12"
PREFIX = f"https://bfppub.z5.web.core.windows.net/{RELEASE}/global-buildings.geojsonl/RegionName=Nepal"
FILES = {
    "123131221": ("00012", "ecd8cef8486f1f202e0262d32f8d0745da4aadc2f27714ea6437afe51e27b803"),
    "123131223": ("00064", "e223e8c31eab51646f68fa1bc45dcf0977e8f4b97e18aa2c2d7cabca762b1892"),
}
PROJECT = pyproj.Transformer.from_crs(4326, 32645, always_xy=True)
AREA = shp.box(*BOUNDS)


def get_files(folder):
    folder.mkdir(exist_ok=True, parents=True)
    for key, (part, digest) in FILES.items():
        url = f"{PREFIX}/quadkey={key}/part-{part}-4b4e6876-7466-49a9-940f-834dab87ccde.c000.csv.gz"
        path = folder / f"ms-{key}.geojsonl.gz"
        if not path.exists():
            tmp = path.with_suffix(".part")
            with urllib.request.urlopen(url, timeout=180) as src, tmp.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            if sha(tmp) != digest:
                raise ValueError("Unexpected Microsoft dataset")
            tmp.replace(path)
        if sha(path) != digest:
            raise ValueError("Digest changed")
        yield path, url, digest


def shapes(f, microsoft, stats):
    while lines := list(islice(f, 8000)):
        if microsoft:
            geo = shp.from_geojson(lines)
        else:
            geo = shp.from_wkb([json.loads(r)[4] for r in lines])
        poly = shp.transform(geo, PROJECT.transform, interleaved=False)
        chosen = np.flatnonzero(shp.intersects(poly, AREA) & (shp.area(poly) >= 1))
        if len(chosen):
            if microsoft:
                for i in chosen:
                    height = json.loads(lines[i])["properties"].get("height")
                    stats["positive_height"] += int(bool(height and float(height) > 0))
            stats["intersecting"] += len(chosen)
            yield shp.make_valid(poly[chosen])


def agreement(a, b):
    return np.array([np.count_nonzero(a), np.count_nonzero(b),
                     np.count_nonzero(a & b), np.count_nonzero(a | b)])


def compare(datasets):
    # Limit the raster working set to one tile at a time.
    indexes = [shp.STRtree(g) for g in datasets]
    rows = []
    for j in range(21):
        for i in range(25):
            left, top = BOUNDS[0]+i*480, BOUNDS[3]-j*480
            region = shp.box(left, top-480, left+480, top)
            masks = []
            for g, tree in zip(datasets, indexes, strict=True):
                subset = g[tree.query(region)]
                mask = rasterize(subset, out_shape=(480, 480), transform=from_origin(
                    left, top, 1, 1), dtype="uint8") if len(subset) else np.zeros((480, 480), "uint8")
                masks.append(mask)
            rows.append([j*25+i, left, top, *agreement(*masks)])
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder
    stats = {"osm": {"intersecting": 0}, "microsoft": {"intersecting": 0, "positive_height": 0},
             "inputs": [], "license": "CDLA-Permissive-2.0 (Microsoft), ODbL (OSM)",
             "retrieved": "2026-12-31", "release": RELEASE}
    with (BASE/"areas.jsonl").open(encoding="utf8") as f:
        a = np.concatenate(list(shapes(f, False, stats["osm"])))
    parts = []
    for path, url, digest in get_files(folder):
        stats["inputs"].append({"url": url, "sha256": digest})
        with gzip.open(path, "rt", encoding="utf8") as f:
            parts.extend(shapes(f, True, stats["microsoft"]))
    rows = compare([a, np.concatenate(parts)])
    fields = ["osm_m2", "microsoft_m2", "intersection_m2", "union_m2"]
    sums = np.asarray(rows, dtype=np.int64)[:, 3:].sum(axis=0)
    stats.update(dict(zip(fields, map(int, sums))))
    stats.update(iou=round(sums[2]/sums[3], 5),
                 microsoft_in_osm=round(sums[2]/sums[1], 5), osm_in_microsoft=round(sums[2]/sums[0], 5))
    with (OUT/"agreement.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["tile", "west", "north", *fields])
        writer.writerows(rows)
    (OUT/"agreement.json").write_text(json.dumps(stats, indent=2)+"\n", encoding="utf8")
    print(stats)


if __name__ == "__main__":
    main()
