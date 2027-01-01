"""Export a self-contained Kathmandu lane explorer, or a static site with --web."""
import argparse
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/".ktdt_cache/core120"
ROUTES = ROOT/"research/results/explorer/routes.json"
TEMPLATE = ROOT/"scripts/core120_atlas.html"


def render(template, locations, image, graph, reference, *, web_assets=None):
    """Fail closed if the map, graph or projected extent differ from the verified inputs."""
    if (locations["epsg"] != 32645 or locations["bounds"] != [328665,3059895,340665,3069975]
            or locations["origin"] != [334488.94,3066643.29] or locations["pixel_m"] != 8):
        raise ValueError("Unexpected projection")
    if (hashlib.sha256(image).hexdigest() != locations["map_sha256"] or image[:8] != b"\x89PNG\r\n\x1a\n"
            or struct.unpack_from(">II", image, 16) != (1500,1260)):
        raise ValueError("Unexpected map")
    if (len(graph) != reference["size"] or hashlib.sha256(graph).hexdigest() != reference["sha256"]
            or struct.unpack_from("<4sI", graph) != (b"KTR2",reference["lanes"])):
        raise ValueError("Unexpected lane graph")
    web = web_assets is not None
    places = json.dumps(locations["places"], separators=(",", ":"), ensure_ascii=False,
                        allow_nan=False).replace("<", "\\u003c")
    if web:
        from PIL import Image
        encoded = io.BytesIO()
        with Image.open(io.BytesIO(image)) as original:
            original.save(encoded, "WEBP", lossless=True)
        web_assets["map.webp"] = encoded.getvalue()
        config = {"map": "map.webp"}
        for name, filename, data in [("graph", "navigation.bin.gz", graph),
                                     ("places", "places.json.gz", places.encode("utf8"))]:
            web_assets[filename] = gzip.compress(data, compresslevel=9, mtime=0)
            config[name] = {"url": filename, "size": len(data),
                            "sha256": hashlib.sha256(data).hexdigest()}
    else:
        config = {"map": "data:image/png;base64," + base64.b64encode(image).decode("ascii"),
                  "inline": base64.b64encode(graph).decode("ascii")}
    for key, blob in [
        ("@@GUIDE@@", "../" if web else "index.html"),
        ("@@MODE@@", "MODEL" if web else "OFFLINE"),
        ("@@ASSETS@@", json.dumps(config, separators=(",", ":"))),
        ("@@PLACES@@", "null" if web else places),
    ]:
        if template.count(key) != 1:
            raise ValueError("Template marker missing or ambiguous")
        template = template.replace(key,blob)
    return template


def build(*, web=False):
    out = BASE/"web/map" if web else BASE/"guide"
    assets = {}
    html = render(TEMPLATE.read_text(encoding="utf8"),
                  json.loads((BASE/"places.json").read_text(encoding="utf8")),
                  (BASE/"map.png").read_bytes(), (BASE/"navigation.bin").read_bytes(),
                  json.loads(ROUTES.read_text(encoding="utf8")),
                  web_assets=assets if web else None)
    assets["index.html" if web else "map.html"] = html.encode("utf8")
    out.mkdir(parents=True,exist_ok=True)
    for name, data in assets.items():
        temp = out/(name + ".tmp")
        temp.write_bytes(data)
        temp.replace(out/name)
        print(out/name, len(data), "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", action="store_true", help="Write a site in .ktdt_cache/core120/web/map")
    build(**vars(parser.parse_args()))
