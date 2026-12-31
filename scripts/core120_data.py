"""Build observed aerial patches, a compact local replay and the 120.96 km² audit."""
import argparse
import gzip
import hashlib
from itertools import islice
import json
from pathlib import Path
import shutil
import struct
import urllib.request

from bake_buildings_real import _parse_height, _parse_levels
import house_styles as houses
import numpy as np
import pyproj
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.warp import calculate_default_transform, reproject
import shapely as shp

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache"
BASE = CACHE / "explorer"
OUT = CACHE / "core120"
VALLEY = ROOT / "unity/KTDT/Assets/StreamingAssets/Valley"
ORIGIN = np.array([334488.94, 3066643.29])
BOUNDS = (328665, 3059895, 340665, 3069975)
CRS = 32645
SOURCES = {
    "chakupat": ("6a4b7a536332d62593121542", "63ddba728c52467970388938a350e330b2f1a9698385f5ae24fd94a33f879788"),
    "dallu": ("5fbfc070d0c51c0005eb1e02", "f99e020bb33894c2db39906caefe6faca99d2f5194692463b6445a7b9709c20d"),
}


def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def crop(xy):
    west, south, east, north = BOUNDS
    x, y = xy.T
    return (west <= x) & (x < east) & (south <= y) & (y < north)


def aerial(name, folder):
    uid, expected = SOURCES[name]
    meta = OUT / (name + ".json")
    url = "https://api.openaerialmap.org/meta/" + uid
    if not meta.exists():
        with urllib.request.urlopen(url, timeout=90) as src:
            row = json.load(src)["results"]
        meta.write_text(json.dumps(row), encoding="utf8")
    row = json.loads(meta.read_text(encoding="utf-8-sig"))
    if row["_id"] != uid or row["properties"]["license"] != "CC-BY 4.0":
        raise ValueError("Recheck source and licence")
    file = OUT / (name + ".tif")
    if not file.exists():
        if not row["uuid"].startswith(("https://oin-hotosm-temp.s3.amazonaws.com/",
                                      "https://oin-hotosm-temp.s3.us-east-1.amazonaws.com/")):
            raise ValueError("Unrecognised origin")
        temp = file.with_suffix(".part")
        with urllib.request.urlopen(row["uuid"], timeout=160) as src, temp.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        if sha(temp) != expected:
            raise ValueError(name)
        temp.replace(file)
    if sha(file) != expected:
        raise ValueError("Source changed: " + name)
    if folder:
        dest = folder / file.name
        if dest.exists() and sha(dest) != expected:
            raise FileExistsError(dest)
        if not dest.exists():
            shutil.copyfile(file, dest)
    png = OUT / (name + ".png")
    with rio.open(file) as src:
        # Keep nodata transparent. Resample once in the SUMO grid, bounded to ~2k px.
        res = 0.05 if name == "chakupat" else 0.25
        transform, w, h = calculate_default_transform(src.crs, CRS, src.width, src.height,
                                                       *src.bounds, resolution=res)
        rgba = np.zeros((4, h, w), np.uint8)
        for i in range(4):
            band = rio.band(src, i+1) if i < 3 else src.dataset_mask()
            reproject(band, rgba[i], src_transform=src.transform, src_crs=src.crs,
                      dst_transform=transform, dst_crs=CRS, resampling=Resampling.average,
                      warp_mem_limit=32)
        rgba[3] = np.where(rgba[3] >= 250, 255, 0)
        with rio.open(png, "w", driver="PNG", width=w, height=h, count=4, dtype="uint8") as dst:
            dst.write(rgba)
        return dict(name=name, source=url, download=row["uuid"], provider=row["provider"],
                    title=row["title"], start=row["acquisition_start"], end=row["acquisition_end"],
                    retrieved="2026-12-31", license=row["properties"]["license"], sha256=expected,
                    gsd_m=row["gsd"], west=transform.c, north=transform.f, width=w*res,
                    height=h*res, valid_m2=round(np.count_nonzero(rgba[3])*res**2, 2),
                    render_spacing_m=res, epsg=CRS, render_sha256=sha(png))


def statistics(values):
    return dict(n=len(values), median_m=round(float(np.median(values)), 3),
                p95_m=round(float(np.percentile(values, 95)), 3),
                within_5m=round(float(np.mean(values <= 5)), 5))


def footprint_audit():
    """Spatial folds withhold tagged floors, while all outlines remain available."""
    proj = pyproj.Transformer.from_crs(4326, CRS, always_xy=True)
    arrays, kinds, ids = [], [], []
    with (BASE / "areas.jsonl").open(encoding="utf8") as fh:
        while rows := list(map(json.loads, islice(fh, 12000))):
            geo = shp.transform(shp.from_wkb([r[4] for r in rows]), proj.transform, interleaved=False)
            xy = shp.get_coordinates(shp.centroid(geo))
            area = shp.area(geo)
            tagged = np.array([(_parse_height(r[2]) or 0, _parse_levels(r[3]) or 0) for r in rows])
            arrays.append(np.column_stack((xy, area, tagged)))
            ids.extend(r[0] for r in rows)
            kinds.extend(r[1] for r in rows)
    data = np.vstack(arrays)
    xy, area, height, levels = data[:, :2], *data[:, 2:].T
    valid = crop(xy) & (area >= 1)
    measured = valid & (height > 0)
    floors = valid & (levels > 0)
    both = measured & floors
    result = dict(centroids=int(valid.sum()), height_tag=int(measured.sum()),
                  level_tag=int(floors.sum()), both=int(both.sum()),
                  neither=int((valid & ~measured & ~floors).sum()))
    if both.any():
        result["height_vs_3m_levels_mae_m"] = round(float(np.mean(abs(height[both]-levels[both]*3))), 3)
    eligible = valid & np.isin(kinds, list(houses.HOUSES)) & (levels >= 1) & (levels < 20)
    cells = np.floor((xy - BOUNDS[:2])/1000).astype(int)
    fold = (cells[:, 0] + 2*cells[:, 1]) % 5
    losses = []
    for k in range(5):
        test = (fold == k) & eligible
        train = np.where(fold == k, 0, levels)
        table = houses.Storeys(xy-ORIGIN, area, kinds, train)
        density = table.density(xy[test]-ORIGIN)
        pred = table.pick(np.asarray(ids)[test], area[test], density)
        median = np.array([np.median(table.pools[i]) for i in table.group(area[test], density)])
        losses.append(abs(np.column_stack((pred, median))-levels[test, None]))
    errors = np.vstack(losses)
    result.update(heldout_houses=len(errors), donor_mae_floors=round(float(errors[:, 0].mean()), 3),
                  group_median_mae_floors=round(float(errors[:, 1].mean()), 3))
    return result


def traffic():
    data = json.loads(gzip.decompress((BASE / "regional.json.gz").read_bytes()))
    frames = data["runs"]["regional"]["frames"]
    signal = json.loads((VALLEY / "heads.json").read_text())["heads"]
    offset = np.array(data["offset"])
    paths, sampled = [], []
    for frame in frames:
        records = frame["vehicles"]
        xy = np.array([v[1:3] for v in records]) - offset
        keep = np.flatnonzero(crop(xy))
        if (frame["time"]-frames[0]["time"]) % 10 == 0:
            sampled.extend(xy[keep]-ORIGIN)
        vehicles = []
        for i in keep:
            vid, _, _, angle, speed, kind = records[i]
            vehicles.append(dict(id=int(vid), x=round(xy[i, 0]-ORIGIN[0], 3),
                                 z=round(xy[i, 1]-ORIGIN[1], 3), angle=round(angle, 3),
                                 speed=round(speed, 3), kind=kind))
        paths.append(dict(time=frame["time"], vehicles=vehicles, states=frame["states"],
                          queues=frame["queues"]))
    (OUT/"traffic.json").write_text(json.dumps(dict(frames=paths, heads=signal),
                                                separators=(",", ":")), encoding="utf8")
    # Centreline proxy from exactly those asphalt quads rendered in Unity.
    points = np.asarray(sampled)
    groups = []
    with (VALLEY / "streets.bin").open("rb") as fh:
        magic, count = struct.unpack("<4si", fh.read(8))
        if magic != b"KTR1":
            raise ValueError("streets format")
        for _ in range(count):
            code, kind, n = struct.unpack("<3i", fh.read(12))
            if kind or not (8 <= code % 42 <= 22 and 11 <= code // 42 <= 23):
                fh.seek(n*32, 1)
                continue
            q = np.fromfile(fh, "<f4", n*8).reshape(n, 4, 2)
            groups.append((q[:, :2]+q[:, 2:])/2)
    lines = shp.linestrings(np.vstack(groups))
    tree = shp.STRtree(lines)
    probes = shp.points(points)
    distances = shp.distance(probes, lines[tree.nearest(probes)])
    return dict(frames=len(paths), samples=sum(len(s["vehicles"]) for s in paths),
                signals=len(data["signals"]), heads=len(signal), offset=offset.tolist(),
                sampled_centreline_separation=statistics(distances),
                network_sha256=json.loads((BASE/"regional.json").read_text())["network_sha256"],
                replay_sha256=sha(BASE/"regional.json.gz"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--copy-to", type=Path)
    args = p.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.copy_to:
        args.copy_to.mkdir(exist_ok=True, parents=True)
    report = dict(epsg=CRS, bounds=BOUNDS, origin=ORIGIN.tolist(), area_km2=120.96,
                  patches=[aerial(n, args.copy_to) for n in SOURCES])
    (OUT/"patches.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    report["traffic"] = traffic()
    report["buildings"] = footprint_audit()
    report["inputs"] = {f: sha(BASE/f) for f in ["areas.jsonl", "roads.jsonl", "dem.tif"]}
    target = OUT/"audit.json"
    target.write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
    if args.copy_to:
        shutil.copyfile(target, args.copy_to/target.name)
    print(report["buildings"], report["traffic"]["sampled_centreline_separation"])


if __name__ == "__main__":
    main()
