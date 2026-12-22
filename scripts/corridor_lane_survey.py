"""Prepare and check lane observations for the S8 corridor overload investigation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import math
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
NET = ROOT / "data/derived/s6_subnet/corridor.net.xml"
SITES = {
    "171215516#0": "Upstream jam approach",
    "546736547": "Turn into short link",
    "1053862210": "Short receiving link",
    "224839048#0": "Through exit",
    "169442477": "Durbar Marg northbound",
    "165226102#1": "Durbar Marg right-turn exit",
}
TURNS = {"l": "left", "s": "through", "r": "right", "T": "u-turn", "t": "u-turn"}
FIELDS = ("start_local", "observer", "length_m", "turns_seen", "lane_change_blocked", "notes")


def reference(net: Path, expected_sha: str) -> list[dict[str, str]]:
    from traffic_twin.proj_env import isolate_proj_environment

    raw = net.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError("network differs from the frozen S8 subnet")
    isolate_proj_environment(verbose=False)
    from traffic_twin.coords import sumo_to_lonlat

    root = ET.fromstring(raw)
    dx, dy = map(float, root.find("location").attrib["netOffset"].split(","))
    links = defaultdict(list)
    for conn in root.findall("connection"):
        if conn.get("from") in SITES:
            key = (conn.attrib["from"], conn.attrib["fromLane"])
            links[key].append((TURNS[conn.attrib["dir"]], conn.attrib["to"] + "_" + conn.attrib["toLane"]))

    rows = []
    for edge, site in SITES.items():
        lanes = root.findall(f"edge[@id='{edge}']/lane")
        if not lanes:
            raise ValueError(f"missing approach {edge}")
        previous = None
        for lane in sorted(lanes, key=lambda item: int(item.attrib["index"])):
            # Check physical order using the signed cross product at the downstream end.
            points = [tuple(map(float, p.split(","))) for p in lane.attrib["shape"].split()]
            (x0, y0), (x, y) = points[-2:]
            if previous is not None:
                px, py = previous
                if (x - x0) * (y - py) - (y - y0) * (x - px) >= 0:
                    raise ValueError(f"cannot confirm left-to-right ordering at {edge}")
            previous = (x, y)
            start_lon, start_lat = sumo_to_lonlat(points[0][0] - dx, points[0][1] - dy)
            lon, lat = sumo_to_lonlat(x - dx, y - dy)
            movements = links[edge, lane.attrib["index"]]
            rows.append({
                "site": site,
                "model_lane": lane.attrib["id"],
                "start_lat": f"{start_lat:.6f}",
                "start_lon": f"{start_lon:.6f}",
                "end_lat": f"{lat:.6f}",
                "end_lon": f"{lon:.6f}",
                "model_length_m": lane.attrib["length"],
                "model_links": "|".join(f"{turn}>{dest}" for turn, dest in movements),
            })
    return rows


def create(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*rows[0], *FIELDS], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _same_model(original: dict[str, str], row: dict[str, str]) -> bool:
    # A spreadsheet may drop trailing zeros when exporting numeric cells.
    for key, value in original.items():
        if key in {"start_lat", "start_lon", "end_lat", "end_lon", "model_length_m"}:
            if float(row[key]) != float(value):
                return False
        elif row[key] != value:
            return False
    return True


def check(path: Path, rows: list[dict[str, str]]) -> list[str]:
    pending = {row["model_lane"]: row for row in rows}
    results = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != [*rows[0], *FIELDS]:
            raise ValueError("unexpected survey columns")
        for row in reader:
            lane = row["model_lane"]
            if None in row or None in row.values():
                raise ValueError(f"malformed CSV row {reader.line_num}")
            original = pending.pop(lane, None)
            if original is None or not _same_model(original, row):
                raise ValueError(f"{lane}: unknown, repeated or edited model row")
            values = {k: row[k].strip() for k in FIELDS}
            if not any(values.values()):
                continue
            if not values["observer"] or not values["start_local"]:
                raise ValueError(f"{lane}: observation needs start_local and observer")
            try:
                datetime.strptime(values["start_local"], "%Y-%m-%d %H:%M")
            except ValueError as exc:
                raise ValueError(f"{lane}: expected YYYY-MM-DD HH:MM") from exc
            details = []
            if values["length_m"]:
                length = float(values["length_m"])
                if not math.isfinite(length) or length <= 0:
                    raise ValueError(f"{lane}: length_m must be positive and finite")
                delta = length - float(original["model_length_m"])
                details.append(f"length difference {delta:+.2f} m")
            if values["turns_seen"]:
                turns = set(values["turns_seen"].split("|"))
                if not turns <= set(TURNS.values()):
                    raise ValueError(f"{lane}: invalid turns_seen")
                modeled = {link.partition(">")[0] for link in original["model_links"].split("|")}
                extra = sorted(turns - modeled)
                details.append("extra turns " + (", ".join(extra) if extra else "none seen"))
            blocked = values["lane_change_blocked"]
            if blocked:
                if blocked not in ("yes", "no"):
                    raise ValueError(f"{lane}: lane_change_blocked must be yes or no")
                details.append(f"lane change blocked {blocked}")
            if not details and not values["notes"]:
                raise ValueError(f"{lane}: no observation supplied")
            results.append(f"{lane}: " + ", ".join(details or ["notes only"]))
    if pending:
        raise ValueError("missing lanes: " + ", ".join(sorted(pending)))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--create", type=Path, help="write a new blank sheet, refusing overwrite")
    action.add_argument("--check", type=Path, help="validate a sheet and compare supplied observations")
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "configs/experiments/s8_sweep.yaml").read_text(encoding="utf-8"))
    try:
        rows = reference(NET, config["tuning"]["subnet_sha256"])
        if args.create:
            create(args.create, rows)
            print(f"Created {len(rows)} model rows with empty observation fields in {args.create}")
        else:
            results = check(args.check, rows)
            for result in results:
                print(result)
            print(f"{len(results)}/{len(rows)} lanes with field entries")
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
