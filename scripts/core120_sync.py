"""Refresh observation metadata and optionally stage a separate Nepal PBF."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import gzip
import hashlib
from http.client import HTTPException
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache/core120"
PBF = ROOT / "datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf"
PIN = "0e55f240fc4efb092639398af56930a077b4134d30e48967fc4376f8b3835fa1"
BASE = "https://download.geofabrik.de/asia/nepal-updates"
STATE = BASE + "/state.txt"
WEATHER = ("https://api.open-meteo.com/v1/forecast?latitude=27.713947&longitude=85.321202"
           "&current=temperature_2m,precipitation,rain,cloud_cover,is_day,visibility,weather_code"
           "&timezone=GMT&timeformat=unixtime")
# Outward-rounded envelope of the core's EPSG:32645 bounds in longitude, latitude.
BBOX = (85.26167, 27.65232, 85.38473, 27.74476)
STAC = ("https://stac.dataspace.copernicus.eu/v1/search?collections=sentinel-2-l2a&bbox="
        + ",".join(map(str, BBOX)) + "&limit=3")
MIB = 1024 * 1024


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url, limit=MIB):
    request = Request(url, headers={
        "User-Agent": "KTDT/1.0 (+https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin)"})
    with urlopen(request, timeout=20) as f:
        check(f.status == 200 and f.url.startswith("https://"), "unexpected HTTP response")
        payload = f.read(limit + 1)
    check(0 < len(payload) <= limit, "source exceeds byte budget or is empty")
    return payload


def save(path, payload):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(payload)
    os.replace(tmp.name, path)


def write(path, obj):
    save(path, (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def unix(value):
    dt = datetime.fromisoformat(value)
    check(dt.tzinfo is not None, "timezone required")
    return int(dt.timestamp())


def state(payload):
    data = dict(line.split("=", 1) for line in payload.decode().splitlines()
                if "=" in line and not line.startswith("#"))
    seq = int(data["sequenceNumber"])
    check(0 <= seq < 1_000_000_000, "bad sequence")
    stamp = data["timestamp"].replace("\\:", ":")
    return {"sequence": seq, "valid_unix": unix(stamp), "timestamp": stamp}


def diff_url(sequence):
    code = f"{sequence:09}"
    return f"{BASE}/{code[:3]}/{code[3:6]}/{code[6:]}"


def decode_diff(blob, limit):
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as gz:
        content = gz.read(limit + 1)
    check(len(content) <= limit and b"<osmChange" in content[:1024]
          and content.rstrip().endswith(b"</osmChange>"), "unexpected or oversized OSMChange")
    return content


def stage(cache, first, last):
    """Resume verified files, fetch each missing .osc.gz once, bound inflated input."""
    check(1 <= last-first <= 40, "must stage between one and forty diffs")
    remaining, inflated = 24*MIB, 160*MIB
    records = []
    for seq in range(first+1, last+1):
        url = diff_url(seq) + ".osc.gz"
        path = cache / f"{seq}.osc.gz"
        if path.exists():
            check(path.stat().st_size <= min(4*MIB, remaining), "cached diff exceeds budget")
            blob = path.read_bytes()
            known = path.with_suffix(".sha256").read_text().strip()
            check(hashlib.sha256(blob).hexdigest() == known, "cached diff changed")
        else:
            blob = fetch(url, min(4*MIB, remaining))
        digest = hashlib.sha256(blob).hexdigest()
        raw = decode_diff(blob, min(32*MIB, inflated))
        remaining -= len(blob)
        inflated -= len(raw)
        if not path.exists():
            save(path.with_suffix(".sha256"), (digest + "\n").encode())
            save(path, blob)
        records.append(dict(sequence=seq, sha256=digest, url=url, bytes=len(blob),
                            decoded_bytes=len(raw)))
    return records


def number(x, minimum, maximum):
    check(type(x) in (int, float) and math.isfinite(x) and minimum <= x <= maximum,
          "missing or invalid measurement")
    return x


def weather(payload):
    row = json.loads(payload)
    expected = dict(time="unixtime", interval="seconds", temperature_2m="°C", precipitation="mm",
                    rain="mm", visibility="m", is_day="", cloud_cover="%", weather_code="wmo code")
    check(row["utc_offset_seconds"] == 0 and row["current_units"] == expected, "weather units changed")
    values = row["current"]
    params = dict(
        valid_unix=number(values["time"], 1, 9999999999),
        interval_s=number(values["interval"], 1, 3600),
        grid_lat=number(row["latitude"], 27.5, 27.9),
        grid_lon=number(row["longitude"], 85.1, 85.55),
        temp_c=number(values["temperature_2m"], -90, 65),
        precipitation_mm=number(values["precipitation"], 0, 1000),
        rain_mm=number(values["rain"], 0, 1000),
        cloud_pct=number(values["cloud_cover"], 0, 100),
        is_day=number(values["is_day"], 0, 1),
        visibility_m=number(values["visibility"], 0, 1000000),
        weather_code=number(values["weather_code"], 0, 99),
        attribution="Weather data by Open-Meteo.com, CC BY 4.0. Free endpoint for non-commercial use.",
    )
    check(all(type(params[k]) is int for k in ("valid_unix", "interval_s", "is_day", "weather_code")),
          "invalid weather code or time")
    return params


def satellite(payload):
    scenes = []
    for item in json.loads(payload)["features"]:
        if item["collection"] != "sentinel-2-l2a":
            continue
        west, south, east, north = item["bbox"]
        if west > BBOX[2] or south > BBOX[3] or east < BBOX[0] or north < BBOX[1]:
            continue
        check(bool(re.fullmatch(r"S2[A-Z]_MSIL2A_[A-Z0-9_]{10,90}", item["id"])), "unexpected scene ID")
        props = item["properties"]
        scenes.append(dict(scene_id=item["id"], valid_unix=unix(props["datetime"]),
                           scene_cloud_pct=number(props["eo:cloud_cover"], 0, 100)))
    check(bool(scenes), "no matching acquisition")
    return max(scenes, key=lambda s: s["valid_unix"])


# Polling interval and maximum acceptable age are independent, in seconds.
FEEDS = {
    "weather": ("model", WEATHER, weather, 900, 3600),
    "osm": ("regional_extract", STATE, state, 6*3600, 2*86400),
    "satellite": ("acquisition_metadata", STAC, satellite, 12*3600, 14*86400),
}


def refresh(name, previous, now, *, offline=False, get=fetch):
    kind, url, parse, wait, ttl = FEEDS[name]
    old = previous if previous.get("source") == url and previous.get("kind") == kind else {}
    current = dict(old or {"source": url, "kind": kind})
    if not offline and not 0 <= now-old.get("attempt_unix", 0) < wait:
        try:
            payload = get(url)
            record = parse(payload)
            check(old.get("valid_unix", 0) <= record["valid_unix"] <= now, "stale or future source")
            if name == "osm":
                check(record["sequence"] >= old.get("sequence", 0), "replication rollback")
            current = dict(record, source=url, kind=kind, fetched_unix=now,
                           sha256=hashlib.sha256(payload).hexdigest())
        except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError, OverflowError) as exc:
            # Keep the last good data, never a URL, token or remote error body.
            current["error"] = type(exc).__name__
        current["attempt_unix"] = now
    if "valid_unix" in current:
        start = current["valid_unix"]
        current["expires_unix"] = start+ttl
        current["status"] = "fresh" if start <= now < start+ttl else "stale"
    else:
        current["status"] = "unavailable"
    return current


def update(cache, now, *, offline=False, use_weather=False):
    path = cache/"sync.json"
    old = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    check(old.get("schema", 1) == 1, "unrecognised cache")
    result = dict(schema=1, checked_unix=now)
    for name in FEEDS:
        result[name] = refresh(name, old.get(name, {}), now,
                               offline=offline or (name == "weather" and not use_weather))
    result["traffic"] = {"kind": "simulated", "status": "offline_replay"}
    for name in ("signals", "cameras", "closures", "measured_flow"):
        result[name] = {"kind": "authorised_observations", "status": "unavailable"}
    write(path, result)
    return result


def track_versions(raw, expected):
    """Update final object versions in regional sequence order, including deletions."""
    check(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, "DTD not allowed")
    for action in ET.fromstring(raw):
        check(action.tag in ("create", "modify", "delete"), "invalid change action")
        for item in action:
            check(item.tag in ("node", "way", "relation"), "invalid entity")
            key = item.tag[0], int(item.attrib["id"])
            expected[key] = None if action.tag == "delete" else int(item.attrib["version"])


def confirm_candidate(path, expected, target, pool):
    import osmium as osm
    pending = {key for key, version in expected.items() if version is not None}
    counts = Counter()

    class Verify(osm.SimpleHandler):
        def entity(self, obj):
            key = (obj.type_str(), obj.id)
            if key not in expected:
                return
            check(key in pending and expected[key] == obj.version, "unexpected replicated object")
            pending.remove(key)
            counts["verified_versions"] += 1
            if obj.tags.get("building") is not None:
                counts["with_building_tag"] += 1
            if obj.tags.get("highway") is not None:
                counts["with_highway_tag"] += 1
                if obj.tags.get("highway") == "construction" or "construction" in obj.tags:
                    counts["with_highway_and_construction"] += 1
            if key[0] == "n":
                x, y = obj.location.lon, obj.location.lat
                if BBOX[0] <= x <= BBOX[2] and BBOX[1] <= y <= BBOX[3]:
                    counts["nodes_in_core_envelope"] += 1

        node = way = relation = entity

    reader = osm.io.Reader(path, thread_pool=pool)
    try:
        h = reader.header()
        check(h.get("osmosis_replication_sequence_number") == str(target["sequence"])
              and h.get("osmosis_replication_timestamp") == target["timestamp"], "header mismatch")
        osm.apply(reader, osm.filter.IdFilter({key[1] for key in expected}), Verify())
    finally:
        reader.close()
    check(not pending, f"{len(pending)} updates absent from candidate")
    counts["verified_deletions"] = sum(v is None for v in expected.values())
    return dict(counts)


def replicate(cache, latest, *, offline=False):
    """Stage and verify a new immutable sidecar. Never advance the baseline in place."""
    import osmium as osm
    dest = cache/"replication"
    dest.mkdir(parents=True, exist_ok=True)
    previous_path = dest/"candidate.json"
    source, digest = PBF, PIN
    if previous_path.exists():
        prev = json.loads(previous_path.read_text())
        source = dest/f"nepal-{int(prev['target']['sequence'])}.osm.pbf"
        digest = prev["candidate_sha256"]
    check(sha(source) == digest, "source PBF changed")
    pool = osm.io.ThreadPool(2, 4)
    reader = osm.io.Reader(source, thread_pool=pool)
    try:
        base = reader.header()
        start = int(base.get("osmosis_replication_sequence_number"))
        stamp = base.get("osmosis_replication_timestamp")
    finally:
        reader.close()
    check(latest.get("status") == "fresh" and latest["sequence"] >= start, "no current newer head")
    if latest["sequence"] == start:
        check(stamp == latest["timestamp"], "state changed")
        return f"Already at verified regional sequence {start}"
    check(not offline, "offline mode cannot request missing regional changes")
    check(shutil.disk_usage(dest).free >= source.stat().st_size+2*1024*MIB, "insufficient staging disk")
    end = min(start+40, latest["sequence"])
    first = state(fetch(diff_url(start)+".state.txt", 2048))
    target = state(fetch(diff_url(end)+".state.txt", 2048))
    check(first["timestamp"] == stamp and first["sequence"] == start, "wrong regional baseline")
    check(end == target["sequence"] and first["valid_unix"] < target["valid_unix"] <= latest["valid_unix"],
          "unexpected end timestamp")
    if end == latest["sequence"]:
        check(target["timestamp"] == latest["timestamp"], "regional state changed")
    candidate = dest/f"nepal-{end}.osm.pbf"
    check(not candidate.exists(), "preserve previously staged candidate")
    records = stage(dest, start, end)
    changes = osm.MergeInputReader()
    expected = {}
    for r in records:
        blob = (dest/f"{r['sequence']}.osc.gz").read_bytes()
        check(hashlib.sha256(blob).hexdigest() == r["sha256"], "diff changed")
        raw = decode_diff(blob, r["decoded_bytes"])
        track_versions(raw, expected)
        changes.add_buffer(raw, "osc")
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        path = Path(tmp)/candidate.name
        h = osm.io.Header()
        if base.box().valid():
            h.add_box(base.box())
        h.set("osmosis_replication_base_url", BASE)
        h.set("osmosis_replication_sequence_number", str(end))
        h.set("osmosis_replication_timestamp", target["timestamp"])
        reader = osm.io.Reader(source, thread_pool=pool)
        try:
            writer = osm.io.Writer(path, h, thread_pool=pool)
            try:
                changes.apply_to_reader(reader, writer)
            finally:
                writer.close()
        finally:
            reader.close()
        verified = confirm_candidate(path, expected, target, pool)
        record = dict(first=first, target=target, source_sha256=digest, candidate_sha256=sha(path),
                      regional_counts=verified, diffs=records, created_unix=int(time.time()),
                      source="© OpenStreetMap contributors, ODbL 1.0, Geofabrik Nepal")
        path.rename(candidate)
    write(dest/f"manifest-{end}.json", record)
    write(previous_path, record)
    return f"Staged separate Nepal candidate {start} to {end}. {verified}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weather", action="store_true",
                        help="use Open-Meteo's free endpoint for non-commercial research")
    parser.add_argument("--offline", action="store_true", help="only reassess local freshness")
    parser.add_argument("--stage-osm", action="store_true", help="stage a new unpromoted PBF copy")
    args = parser.parse_args()
    result = update(CACHE, int(time.time()), offline=args.offline, use_weather=args.weather)
    for name in FEEDS:
        print(name, result[name]["status"], result[name].get("error", ""))
    if args.stage_osm:
        print(replicate(CACHE, result["osm"], offline=args.offline))


if __name__ == "__main__":
    main()
