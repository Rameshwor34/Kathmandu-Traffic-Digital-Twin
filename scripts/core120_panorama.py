"""Fetch public, ready, attributed 360 photographs. Never alter the source JPEG."""
import argparse
import base64
import csv
from math import atan2, degrees, hypot, isfinite
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from uuid import UUID

from PIL import Image
from pyproj import Transformer
import requests
from core120_mcp import BOUNDS, DIR, lookup

CATALOG = "https://api.panoramax.xyz/api/search?bbox=85.263,27.657,85.383,27.747&limit=100"
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
HERE = Path(__file__).resolve().parent
CACHE = DIR/"panoramax"
RESULTS = HERE.parent/"research/results/explorer/arcs"
PROJ = Transformer.from_crs(4326, 32645, always_xy=True)


def record(f):
    p = f["properties"]
    if (p.get("license") != "CC-BY-SA-4.0" or p.get("geovisio:visibility") != "anyone"
            or p.get("geovisio:status") != "ready" or p.get("pers:interior_orientation", {}).get("field_of_view") != 360):
        raise ValueError("Expected public, ready CC BY-SA spherical imagery")
    key = str(UUID(f["id"]))
    asset = f["assets"]["hd"]["href"]
    prefix = "/".join(key[i:i+2] for i in range(0, 8, 2))
    if asset != "https://panoramax.openstreetmap.fr/images/"+prefix+"/"+key[9:]+".jpg":
        raise ValueError("Unexpected source")
    lon, lat = f["geometry"]["coordinates"][:2]
    east, north = PROJ.transform(lon, lat)
    if not (BOUNDS[0] <= east < BOUNDS[2] and BOUNDS[1] < north <= BOUNDS[3]):
        raise ValueError("Outside the study area")
    author = p["geovisio:producer"]
    if not author or not isinstance(author, str):
        raise ValueError("Missing attribution")
    if not isfinite(float(p["view:azimuth"])):
        raise ValueError("Invalid heading")
    url = "https://api.panoramax.xyz/api/collections/"+str(UUID(f["collection"]))+"/items/"+key
    return dict(id=key, author=author, license=LICENSE, url=url, asset=asset,
                date=datetime.fromisoformat(p["datetime"]).date().isoformat(),
                east=round(east, 3), north=round(north, 3), lat=lat, lon=lon,
                heading=float(p["view:azimuth"]) % 360)


def validate(raw):
    with Image.open(BytesIO(raw)) as image:
        if image.format != "JPEG" or image.width != image.height*2 or image.width > 8192:
            raise ValueError("Invalid panorama")
        image.load()
        return image.size


# Approximate centre of the bridge fascia on the full 3072 px photo, measured
# from the left. The third view straddles the panorama seam. No GPS corrections.
DECK_COLUMNS = {"e436b72d": 1055, "245dd56c": 1196, "3a7969d3": 0}


def bridge_heading(item, deck):
    col = DECK_COLUMNS.get(item["id"][:8])
    if col is None:
        return item["heading"]
    e, n = (sum(p[k] for p in deck)/2 for k in ("east", "north"))
    angle = degrees(atan2(e-item["east"], n-item["north"]))
    return round((angle-360*(col/item["width"]-.5)) % 360, 2)


def stops():
    """Join model-only camera offsets without modifying source coordinates."""
    items = json.loads((RESULTS/"panoramas.json").read_text(encoding="utf8"))["items"]
    with (RESULTS/"alignment.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not items or len(rows) != len(items) or len({i["id"] for i in items}) != len(items):
        raise ValueError("Missing or duplicate camera")
    deck = json.loads((RESULTS/"bridge.json").read_text(encoding="utf8"))["ways"][0]["points"]
    for item, row in zip(items, rows):
        key = str(UUID(item["id"]))
        if (key != row["id"] or key != item["id"] or item["license"] != LICENSE
                or not item["author"].strip() or not item["url"].startswith("https://api.panoramax.xyz/api/collections/")
                or any(item[k] != float(row[k]) for k in ("east", "north"))):
            raise ValueError("Mismatched camera record")
        item.update({k: float(row[k]) for k in ("road_gap_m", "roof_depth_m", "model_east", "model_north")})
        shift = hypot(item["model_east"]-item["east"], item["model_north"]-item["north"])
        if not shift <= 5 or not 0 <= item["heading"] < 360 or not 0 <= item["road_gap_m"] < 100:
            raise ValueError("Invalid camera alignment")
        item["shift_m"] = round(shift, 3)
        item["model_heading"] = bridge_heading(item, deck)
        item["bridge_reference"] = item["id"][:8] in DECK_COLUMNS
        item["target_yaw"] = 360*(DECK_COLUMNS[item["id"][:8]]/item["width"]-.5) if item["bridge_reference"] else 0
    return items


def checked(item, raw):
    if len(raw) != item["size"] or sha256(raw).hexdigest() != item["sha256"]:
        raise ValueError("Changed JPEG "+item["id"])
    if validate(raw) != (item["width"], item["height"]):
        raise ValueError("Unexpected dimensions")


def prepare(download=False):
    CACHE.mkdir(parents=True, exist_ok=True)
    shots = stops()
    if download:
        response = requests.get(CATALOG, timeout=35)
        response.raise_for_status()
        features = {f["id"]: f for f in response.json()["features"]}
    for item in shots:
        file = CACHE/(item["id"]+".jpg")
        if download:
            if item["id"] not in features:
                raise ValueError("Photograph unavailable in current catalogue")
            current = record(features[item["id"]])
            if any(item[k] != v for k, v in current.items()):
                raise ValueError("Changed source metadata "+item["id"])
        if download and not file.exists():
            result = requests.get(current["asset"], timeout=40, allow_redirects=False)
            if result.status_code != 200:
                raise ValueError("Source returned "+str(result.status_code))
            checked(item, result.content)
            file.write_bytes(result.content)
        else:
            checked(item, file.read_bytes())
    tmp = CACHE/"manifest.tmp"
    tmp.write_text(json.dumps(dict(catalog=CATALOG, items=shots), indent=2, allow_nan=False)+"\n", encoding="utf8")
    tmp.replace(CACHE/"manifest.json")
    print(len(shots), "panoramas", sum(x["size"] for x in shots), "bytes")


def build(target, models=False):
    items = stops()
    sphere_dir = DIR/"comparison"
    if models:
        catalog = json.loads((sphere_dir/"models.json").read_text(encoding="utf8"))
        if (catalog["camera_sha256"] != sha256((CACHE/"manifest.json").read_bytes()).hexdigest()
                or items != json.loads((CACHE/"manifest.json").read_text(encoding="utf8"))["items"]
                or [i["id"] for i in catalog["items"]] != [i["id"] for i in items]):
            raise ValueError("Stale Unity comparisons")
        index = {s["id"]: s for s in catalog["items"]}
    for item in items:
        raw = (CACHE/(item["id"]+".jpg")).read_bytes()
        checked(item, raw)
        item["src"] = "data:image/jpeg;base64,"+base64.b64encode(raw).decode()
        if models:
            model = (sphere_dir/(item["id"]+".jpg")).read_bytes()
            checked(index[item["id"]], model)
            item["model"] = "data:image/jpeg;base64,"+base64.b64encode(model).decode()
        item["nearby"] = lookup(item["east"], item["north"])
    page = (HERE/"core120_panorama.html").read_text(encoding="utf8")
    if page.count("__PANORAMAS__") != 1:
        raise ValueError("Invalid template")
    data = json.dumps(items, separators=(",", ":")).replace("<", "\\u003c")
    target.write_text(page.replace("__PANORAMAS__", data), encoding="utf8")
    print(target, target.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--prepare", action="store_true", help="Verify local JPEGs and update Unity camera data")
    parser.add_argument("--models", action="store_true", help="Include the matched HDRP spheres")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.fetch or args.prepare:
        prepare(args.fetch)
    if args.output:
        build(args.output, args.models)
