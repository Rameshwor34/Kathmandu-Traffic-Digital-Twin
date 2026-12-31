"""Read-only MCP stdio server. Only local KTDT manifests and indexed tile summaries."""
import csv
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import sys

BASE = Path(__file__).resolve().parents[1] / ".ktdt_cache"
DIR = BASE / "core120"
BOUNDS = (328665, 3059895, 340665, 3069975)
DB = DIR / "lookup.sqlite3"
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
SCHEMAS = {
    "core120_audit": ("Show geographic provenance, coverage and error diagnostics.", {}),
    "core120_render_inventory": ("List actual local KTDT outputs and renderer type.", {}),
    "core120_nearest": ("Find at most 10 footprint representative points within 150 metres in EPSG:32645.",
                        {name: {"type": "number", "minimum": low, "exclusiveMaximum": high}
                         for name, low, high in zip(("east", "north"), BOUNDS[:2], BOUNDS[2:])}),
}


def make_index():
    source = DIR / "features.csv"
    with source.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != json.loads((DIR/"tiles.json").read_text())["features_sha256"]:
        raise ValueError("Rebuild source feature manifest")
    tmp = DB.with_suffix(".new")
    if tmp.exists():
        raise FileExistsError(tmp)
    db = sqlite3.connect(tmp)
    with db, source.open(encoding="utf8", newline="") as f:
        db.execute("CREATE TABLE features(id INTEGER,x REAL,y REAL,tile INTEGER,h REAL,source TEXT)")
        db.executemany("INSERT INTO features VALUES(?,?,?,?,?,?)",
                       ((int(r["area_id"]), float(r["east"]), float(r["north"]), int(r["tile"]),
                         float(r["height_m"]), r["source"]) for r in csv.DictReader(f)))
        db.execute("CREATE INDEX local ON features(tile,x,y)")
        db.execute("CREATE TABLE stamp(digest TEXT)")
        db.execute("INSERT INTO stamp VALUES(?)", (digest,))
    db.close()
    tmp.replace(DB)


def lookup(east, north):
    if not all(type(x) in (int, float) and math.isfinite(x) and a <= x < b
               for x, a, b in zip((east, north), BOUNDS[:2], BOUNDS[2:])):
        raise ValueError("Use coordinates inside the projected core")
    x, y = int((east-BOUNDS[0])//480), int((BOUNDS[3]-north)//480)
    nearby = [(x+i)+25*(y+j) for i in range(-1, 2) for j in range(-1, 2)]
    db = sqlite3.connect(DB.as_uri()+"?mode=ro", uri=True)
    try:
        if db.execute("SELECT digest FROM stamp").fetchone()[0] != json.loads(
                (DIR/"tiles.json").read_text())["features_sha256"]:
            raise ValueError("Reindex the latest bake")
        rows = db.execute("""SELECT id,x,y,tile,h,source,(x-?)*(x-?)+(y-?)*(y-?) AS d2
            FROM features WHERE tile IN (?,?,?,?,?,?,?,?,?) AND d2<=22500
            ORDER BY d2,id LIMIT 10""", (east, east, north, north, *nearby))
        return [dict(area_id=i, east=x, north=y, tile=t, height_m=h, source=s,
                     distance_m=round(math.sqrt(d2), 3)) for i, x, y, t, h, s, d2 in rows]
    finally:
        db.close()


def invoke(name, args):
    if name not in SCHEMAS or not isinstance(args, dict) or set(args) != set(SCHEMAS[name][1]):
        raise ValueError("Unexpected tool or parameters")
    if name == "core120_nearest":
        return lookup(**args)
    if name == "core120_audit":
        return json.loads((DIR/"audit.json").read_text(encoding="utf8"))
    return {label: [{"file": f.name, "bytes": f.stat().st_size} for f in sorted(folder.glob("*"))
                    if f.suffix.lower() in (".png", ".mp4") and f.is_file() and not f.is_symlink()]
            for label, folder in (("URP", BASE/"Valley4K"), ("HDRP", DIR/"renders"))}


def dispatch(msg):
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        raise ValueError("Invalid JSON-RPC")
    if "id" not in msg:
        return None
    method, p = msg.get("method"), msg.get("params", {})
    reply = {"jsonrpc": "2.0", "id": msg["id"]}
    if method == "initialize":
        version = p.get("protocolVersion")
        res = {"protocolVersion": version if version in PROTOCOLS else PROTOCOLS[0],
               "capabilities": {"tools": {"listChanged": False}},
               "serverInfo": {"name": "ktdt-core120", "version": "1.0.0"}}
    elif method == "ping":
        res = {}
    elif method == "tools/list":
        res = {"tools": [dict(name=name, description=desc, annotations={"readOnlyHint": True,
                          "openWorldHint": False}, inputSchema=dict(type="object", properties=schema,
                          required=list(schema), additionalProperties=False))
                         for name, (desc, schema) in SCHEMAS.items()]}
    elif method == "tools/call":
        try:
            data = invoke(p["name"], p.get("arguments", {}))
            res = {"content": [{"type": "text", "text": json.dumps(data, allow_nan=False)}]}
        except (KeyError, ValueError, TypeError, OSError, sqlite3.Error):
            res = {"isError": True, "content": [{"type": "text", "text": "Check the local bake, index and projected coordinates."}]}
    else:
        reply["error"] = {"code": -32601, "message": "Method not found"}
        return reply
    return {**reply, "result": res}


if __name__ == "__main__":
    if sys.argv[1:] == ["--index"]:
        make_index()
    elif not sys.argv[1:]:
        for line in sys.stdin.buffer:
            try:
                response = dispatch(json.loads(line))
            except (ValueError, TypeError, AttributeError):
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
            if response is not None:
                print(json.dumps(response), flush=True)
