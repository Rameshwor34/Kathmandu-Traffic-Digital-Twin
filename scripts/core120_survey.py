"""Offline footprint overlays and registration sensitivity on the aerial PNG grids."""
import argparse
import gzip
import json
from pathlib import Path
import warnings

from core120_compare import FILES, RELEASE, agreement, shapes
from core120_data import BASE, CRS, OUT, ROOT, np, rio, sha, shp
from rasterio.features import rasterize, shapes as polygonize
from rasterio.transform import Affine
from shapely.geometry import shape

SHIFTS = (0.5, 1.0, 2.0)
DIRECTIONS = {"north": (0, -1), "east": (1, 0), "south": (0, 1), "west": (-1, 0)}
SUMMARY = ROOT / "research/results/explorer/survey.json"


def read_mask(site):
    path = OUT / (site["name"] + ".png")
    if sha(path) != site["render_sha256"] or site["epsg"] != CRS:
        raise ValueError(f"Check PNG digest and projection for {path}")
    # Georeferencing lives in patches.json, not in the PNG.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", rio.errors.NotGeoreferencedWarning)
        with rio.open(path) as src:
            valid = src.read(4) == 255
    s = site["render_spacing_m"]
    if (not np.allclose(np.array(valid.shape)*s, [site["height"], site["width"]])
            or round(np.count_nonzero(valid)*s*s, 2) != site["valid_m2"]):
        raise ValueError(f"Inconsistent aerial grid for {path}")
    return valid


def local_polygons(sites, folder):
    # Retain shapes that could enter the mask in any displacement scenario.
    boxes, layers = {}, {}
    for name, site in sites.items():
        x, y = site["west"], site["north"]
        d = max(SHIFTS)
        boxes[name] = shp.box(x-d, y-site["height"]-d, x+site["width"]+d, y+d)
        layers[name] = {"osm": [], "microsoft": []}
    digest = json.loads((OUT / "audit.json").read_text())["inputs"]["areas.jsonl"]
    inputs = [(BASE / "areas.jsonl", digest, "osm")]
    inputs.extend((folder / f"ms-{key}.geojsonl.gz", h, "microsoft")
                  for key, (_, h) in FILES.items())
    for path, expected, source in inputs:
        if sha(path) != expected:
            raise ValueError(f"Unexpected input digest for {path}")
        opener = gzip.open if source == "microsoft" else open
        with opener(path, "rt", encoding="utf8") as stream:
            stats = {"intersecting": 0, "positive_height": 0}
            for batch in shapes(stream, source == "microsoft", stats):
                for name, bounds in boxes.items():
                    layers[name][source].extend(batch[shp.intersects(batch, bounds)])
    return layers, {path.name: h for path, h, _ in inputs}


def parts(geometry, kind):
    if geometry.geom_type == kind and not geometry.is_empty:
        yield geometry
    for part in getattr(geometry, "geoms", ()):
        yield from parts(part, kind)


def svg_path(polygons, mask):
    # Clipping the boundary avoids inventing outlines across holes or crop edges.
    commands = []
    for poly in polygons:
        for line in parts(poly.boundary.intersection(mask), "LineString"):
            commands.append("M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in line.coords))
    return "".join(commands)


def coverage(polygons, h, w, pad=0):
    size = (h+2*pad, w+2*pad)
    if not polygons:
        return np.zeros(size, dtype="uint8")
    return rasterize(polygons, out_shape=size, transform=Affine.translation(-pad, -pad),
                     dtype="uint8", all_touched=False)


def survey(site, valid, osm, microsoft):
    h, w = valid.shape
    s = site["render_spacing_m"]
    origin = np.array([site["west"], site["north"]])
    shifts = [round(d/s) for d in SHIFTS]
    if not np.allclose(np.array(shifts)*s, SHIFTS):
        raise ValueError("Displacements must be whole pixels")
    pad = max(shifts)
    mask = shp.union_all([shp.make_valid(shape(g)) for g, _ in
                          polygonize(valid.astype("uint8"), mask=valid)])

    def pixels(layer):
        return [part for geom in shp.transform(np.asarray(layer, dtype=object),
                                               lambda p: (p-origin)/[s, -s])
                for part in parts(geom, "Polygon")]

    a, b = pixels(osm), pixels(microsoft)
    first = coverage(a, h, w) & valid
    second = coverage(b, h, w, pad)

    def compare(dx, dy):
        # Sample from the opposite side of the padded source, then apply the fixed mask.
        x, y = pad-dx, pad-dy
        sums = agreement(first, second[y:y+h, x:x+w] & valid)
        iou = round(int(sums[2])/int(sums[3]), 6) if sums[3] else None
        return sums, iou

    counts, baseline = compare(0, 0)
    fields = ["osm_m2", "microsoft_m2", "intersection_m2", "union_m2"]
    stats = {k: round(int(v)*s*s, 4) for k, v in zip(fields, counts, strict=True)}
    stats.update(valid_m2=round(int(np.count_nonzero(valid))*s*s, 4), iou=baseline)
    sensitivity = []
    for d, n in zip(SHIFTS, shifts, strict=True):
        by_direction = {key: compare(dx*n, dy*n)[1]
                        for key, (dx, dy) in DIRECTIONS.items()}
        values = [v for v in by_direction.values() if v is not None]
        sensitivity.append(dict(shift_m=d, min_iou=min(values, default=None),
                                max_iou=max(values, default=None), by_direction=by_direction))
    return dict(width=w, height=h, spacing_m=s, west=site["west"], north=site["north"],
                render_sha256=site.get("render_sha256"), stats=stats, sensitivity=sensitivity,
                osm_path=svg_path(a, mask), microsoft_path=svg_path(b, mask))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ROOT.parent/"KTDT Research Data"/"Core120")
    parser.add_argument("--write", action="store_true", help="Update tracked numerical summary")
    args = parser.parse_args()
    sites = {p["name"]: p for p in json.loads((OUT/"patches.json").read_text())["patches"]}
    reference = json.loads((SUMMARY.parent/"core120.json").read_text(encoding="utf8"))["audit"]
    if sites != {p["name"]: p for p in reference["patches"]}:
        raise ValueError("Check aerial georeferencing against the published manifest.")
    masks = {name: read_mask(site) for name, site in sites.items()}
    layers, hashes = local_polygons(sites, args.folder)
    if hashes["areas.jsonl"] != reference["inputs"]["areas.jsonl"]:
        raise ValueError("Unexpected OSM extract. Check the published manifest.")
    result = dict(epsg=CRS, inputs=hashes, microsoft_release=RELEASE, sites={})
    for name, site in sites.items():
        result["sites"][name] = survey(site, masks[name], **layers[name])
    overlay = json.dumps(result, separators=(",", ":"), allow_nan=False)
    for item in result["sites"].values():
        del item["osm_path"], item["microsoft_path"]
    if args.write:
        SUMMARY.parent.mkdir(parents=True, exist_ok=True)
        SUMMARY.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")
    elif result != json.loads(SUMMARY.read_text(encoding="utf8")):
        raise ValueError("Local summary differs from tracked survey. Review inputs and settings.")
    (OUT/"survey.json").write_text(overlay, encoding="utf8")
    print({name: item["stats"] for name, item in result["sites"].items()})


if __name__ == "__main__":
    main()
