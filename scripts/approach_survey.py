"""Blank sheet, check and network copy for surveyed lane counts and widths at the corridor's stop lines.

--create SHEET             write a blank sheet, one row per approach, refusing to overwrite
--check SHEET              validate a filled sheet and print each approach against the model
--build SHEET TARGET.net.xml  rebuild the corridor with the surveyed approaches (published network only read)

Only the last road before each stop line changes. Lanes are the queues that actually form, or the marked lanes
with --lanes marked. Turns keep to their own side of a widened road (research/methodology/realism.md R3k).
"""
import argparse
import csv
import math
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
import build_capacity_copy as copies  # noqa: E402

JUNCTIONS = {"313286659": "Keshar Mahal", "durbar_marg": "Durbar Marg", "31151322": "Narayanhiti Path / Hattisar",
             "296319783": "Sama Marg"}
COMPASS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")
MODEL = ("junction", "road", "traffic_comes_from", "stop_line_lat", "stop_line_lon", "model_lanes", "model_width_m")
FIELDS = ("start_local", "observer", "marked_lanes", "queues_formed", "width_m", "median", "notes")


def reference(root):
    from traffic_twin.proj_env import isolate_proj_environment

    isolate_proj_environment(verbose=False)
    from traffic_twin.coords import sumo_to_lonlat

    dx, dy = map(float, root.find("location").get("netOffset").split(","))
    edges, rows = {e.get("id"): e for e in root.findall("edge")}, []
    for signal, name in JUNCTIONS.items():
        roads = sorted({c.get("from") for c in root.findall("connection") if c.get("tl") == signal})
        for road in roads:
            lanes = edges[road].findall("lane")
            if float(lanes[0].get("length")) < 5:  # connector inside a joined junction, not an approach
                continue
            points = [tuple(map(float, p.split(","))) for p in lanes[0].get("shape").split()]
            (x0, y0), (x, y) = points[0], points[-1]
            bearing = math.degrees(math.atan2(x0 - x, y0 - y)) % 360
            lon, lat = sumo_to_lonlat(x - dx, y - dy)
            width = sum(float(lane.get("width", copies.DEFAULT)) for lane in lanes)
            rows.append(dict(zip(MODEL, (name, road, COMPASS[round(bearing / 45) % 8], f"{lat:.6f}", f"{lon:.6f}",
                                         str(len(lanes)), f"{width:.2f}"))))
    return rows


def number(row, key, kind, low, high):
    if not row[key]:
        return None
    value = kind(row[key])
    if not low <= value <= high:
        raise ValueError(f"{row['road']}: {key} must be between {low} and {high}")
    return value


def surveyed(path, rows):
    """{road: observation} for the rows that were filled in."""
    model, out = {r["road"]: r for r in rows}, {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != MODEL + FIELDS:
            raise ValueError("unexpected survey columns")
        for row in reader:
            if None in row or None in row.values() or row["road"] not in model:
                raise ValueError(f"unknown road or malformed row {reader.line_num}")
            row = {k: v.strip() for k, v in row.items()}
            if row["road"] in out:
                raise ValueError(f"{row['road']}: repeated row")
            if not any(row[k] for k in FIELDS):
                continue
            if not row["observer"] or not row["start_local"]:
                raise ValueError(f"{row['road']}: needs start_local and observer")
            datetime.strptime(row["start_local"], "%Y-%m-%d %H:%M")
            if row["median"] not in ("", "yes", "no"):
                raise ValueError(f"{row['road']}: median must be yes or no")
            out[row["road"]] = {"marked": number(row, "marked_lanes", int, 0, 8),
                                "queues": number(row, "queues_formed", int, 1, 10),
                                "width": number(row, "width_m", float, 2, 40), "model": model[row["road"]]}
    return out


def plan(root, seen, basis):
    """Published lanes everywhere except the approaches with both a lane count and a width."""
    out = {}
    for edge in root.findall("edge"):
        if edge.get("function") != "internal":
            old, item = len(edge.findall("lane")), seen.get(edge.get("id"), {})
            new, width = item.get(basis), item.get("width")
            out[edge.get("id")] = (old, new, width / new) if new and width else (old, old, None)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--create", type=Path)
    action.add_argument("--check", type=Path)
    action.add_argument("--build", type=Path, nargs=2, metavar=("SHEET", "TARGET"))
    parser.add_argument("--lanes", choices=("queues", "marked"), default="queues")
    args = parser.parse_args()
    root = ET.parse(copies.NET).getroot()
    rows = reference(root)
    if args.create:
        with args.create.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, MODEL + FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} approaches in {args.create}")
        return
    seen = surveyed(args.check or args.build[0], rows)
    for road, item in seen.items():
        m = item["model"]
        print(f"{m['junction']}, from {m['traffic_comes_from']} ({road}): model {m['model_lanes']} lanes in "
              f"{m['model_width_m']} m, seen {item['marked']} marked, {item['queues']} queues, {item['width']} m")
    print(f"{len(seen)}/{len(rows)} approaches observed")
    if args.build:
        lanes, target = plan(root, seen, args.lanes), args.build[1]
        changed = {k: v for k, v in lanes.items() if v[2]}
        if not changed:
            raise SystemExit("no approach has both a lane count and a width, so nothing was built")
        if target.resolve() == copies.NET.resolve():
            raise SystemExit("the published network is never overwritten")
        target.parent.mkdir(parents=True, exist_ok=True)
        after = copies.build(root, lanes, target.parent / "plain", target, apart=True)
        before, new = copies.summary(root), copies.summary(after)
        counts = {e.get("id"): len(e.findall("lane")) for e in after.findall("edge") if e.get("function") != "internal"}
        wrong = [k for k in before if before[k] != new[k]]
        if wrong or counts != {k: v[1] for k, v in lanes.items()} or copies.crossings(after):
            raise SystemExit(f"rebuild failed its checks: {wrong or 'lane counts or crossing paths'}")
        print(f"{target}: {len(changed)} approaches rebuilt from the survey")


if __name__ == "__main__":
    main()
