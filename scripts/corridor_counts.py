"""Create, check and review S6 turning counts. Times are local to Kathmandu."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from datetime import date, time
from html import escape
from itertools import product
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
STATIONS = {
    str(item["id"]): item["name"]
    for item in yaml.safe_load((ROOT / "configs/experiments/s6_corridor.yaml").read_text(
        encoding="utf-8"))["junctions"]
}
MOVES = ("left", "through", "right", "u-turn")
CLASSES = ("motorcycle", "car/taxi", "microbus/van", "bus", "truck", "other")
HEADER = ("date", "junction_id", "approach", "movement", "class", "bin_start", "count", "observer")
PEAKS = {"morning": 510, "evening": 990}


def bins(period: str, start: str) -> list[str]:
    clock = time.fromisoformat(start)
    minutes = clock.hour * 60 + clock.minute
    if start != clock.strftime("%H:%M") or minutes % 15:
        raise ValueError("use HH:MM on a quarter hour")
    if period == "offpeak":
        if minutes + 60 > 1440 or any(minutes < p + 90 and minutes + 60 > p for p in PEAKS.values()):
            raise ValueError("off-peak hour overlaps a peak or extends past midnight")
        size = 4
    elif period in PEAKS and PEAKS[period] == minutes:
        size = 6
    else:
        raise ValueError("expected morning 08:30, evening 16:30 or offpeak")
    return [f"{m // 60:02}:{m % 60:02}" for m in range(minutes, minutes + size * 15, 15)]


def schedule(notes: dict) -> list[tuple[str, ...]]:
    day = date.fromisoformat(notes["date"])
    if day.isoformat() != notes["date"] or notes["junction_id"] not in STATIONS:
        raise ValueError("invalid date or junction")
    approaches = notes["approaches"]
    if not isinstance(approaches, list) or not approaches or any(
        not isinstance(a, str) or not a.strip() or a.strip() != a for a in approaches
    ) or len({a.casefold() for a in approaches}) != len(approaches):
        raise ValueError("use distinct nonempty approach names")
    times = bins(notes["period"], notes["start"])
    return [(notes["date"], notes["junction_id"], a, m, c, t)
            for t, a, m, c in product(times, approaches, MOVES, CLASSES)]


def tally(notes: dict) -> str:
    """Print one page per approach. Each movement has one row per interval."""
    title = escape(STATIONS[notes["junction_id"]]) + " / " + escape(notes["date"])
    html = [f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>{title}</title>
<style>
@page {{size:A4 portrait;margin:12mm}}
body {{font:10pt Arial,sans-serif;color:#142c36;margin:0}}
section {{break-after:page;max-width:186mm;margin:auto}}
section:last-child {{break-after:auto}}
h1 {{font-size:15pt}} h2 {{font-size:13pt}}
table {{border-collapse:collapse;width:100%;table-layout:fixed}}
th,td {{border:1px solid #64818b;height:7mm;text-align:center;padding:0}}
th {{font-size:9pt}} tbody tr:nth-child(4n+1) {{border-top:2px solid #142c36}}
</style><body>"""]
    for approach in notes["approaches"]:
        html.append(f"<section><h1>{title}</h1><h2>{escape(approach)} / {notes['period']}</h2>")
        html.append("<p>Observer code ____________________ &nbsp; Kathmandu local time</p>"
                    "<p>Enter each 15-minute total. Write 0 only for an observed zero. Leave gaps blank.</p>"
                    "<table><thead><tr><th>Start</th><th>Turn</th>")
        html.extend(f"<th>{name.replace('/', '/<wbr>')}</th>" for name in CLASSES)
        html.append("</tr></thead><tbody>")
        for start in bins(notes["period"], notes["start"]):
            for move in MOVES:
                html.append(f"<tr><td>{start}</td><td>{move}</td>" + "<td></td>" * len(CLASSES) + "</tr>")
        html.append("</tbody></table><p>Signal cycling? ______ Police override? ______</p>"
                    "<p>Cycle / green (seconds) ____ / ____ &nbsp; ____ / ____ &nbsp; ____ / ____ "
                    "&nbsp; ____ / ____ &nbsp; ____ / ____</p></section>")
    return "".join(html) + "</body></html>"


def session_notes(day: str, junction: str, period: str, start: str, approaches: list[str]) -> dict:
    notes = {
        "date": day, "junction_id": junction, "period": period, "start": start,
        "approaches": approaches, "signal_cycling": None, "police_override": None,
        "cycles": [{"length_s": None, "green_s": dict.fromkeys(approaches)} for _ in range(5)],
        "notes": "",
    }
    return notes


def create(folder: Path, day: str, junction: str, period: str, start: str, approaches: list[str]):
    notes = session_notes(day, junction, period, start, approaches)
    keys = schedule(notes)
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "counts.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows((*key, "", "") for key in keys)
    (folder / "notes.json").write_text(json.dumps(notes, indent=2) + "\n", encoding="utf-8")
    (folder / "tally.html").write_text(tally(notes), encoding="utf-8")
    return len(keys)


def create_day(folder: Path, day: str, junction: str, offpeak: str, approaches: list[str]) -> int:
    # Validate every user-supplied value before reserving a new directory.
    schedule(session_notes(day, junction, "offpeak", offpeak, approaches))
    folder.mkdir(parents=True, exist_ok=False)
    starts = {"morning": "08:30", "offpeak": offpeak, "evening": "16:30"}
    return sum(create(folder / period, day, junction, period, start, approaches)
               for period, start in starts.items())


def timing_issues(notes: dict) -> list[str]:
    issues = []
    for key, required in (("signal_cycling", True), ("police_override", False)):
        value = notes[key]
        if value is not None and type(value) is not bool:
            raise ValueError(f"{key} must be true, false or null")
        if value is not required:
            issues.append(f"{key} requires {str(required).lower()}")
    cycles = notes["cycles"]
    if not isinstance(cycles, list) or len(cycles) != 5:
        raise ValueError("expected five cycle records")
    for i, cycle in enumerate(cycles, 1):
        length, green = cycle["length_s"], cycle["green_s"]
        if not isinstance(green, dict) or set(green) != set(notes["approaches"]):
            raise ValueError(f"cycle {i} has incorrect approaches")
        for seconds in (length, *green.values()):
            if seconds is not None and (
                type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0
            ):
                raise ValueError(f"invalid seconds in cycle {i}")
        if length == 0 or (length is not None and any(
            g is not None and g > length for g in green.values()
        )):
            raise ValueError(f"invalid cycle or green length in cycle {i}")
        if length is None or None in green.values():
            issues.append(f"cycle {i} incomplete")
    return issues


def check(folder: Path) -> dict:
    notes = json.loads((folder / "notes.json").read_text(encoding="utf-8-sig"))
    keys = schedule(notes)
    pending = set(keys)
    issues = timing_issues(notes)
    totals = Counter()
    by_class = Counter()
    by_turn = {a: Counter() for a in notes["approaches"]}
    missing = 0
    with (folder / "counts.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, []) != list(HEADER):
            raise ValueError("unexpected counts.csv header")
        for row in reader:
            key = tuple(row[:6])
            if len(row) != len(HEADER) or key not in pending:
                raise ValueError(f"row {reader.line_num}: unexpected or repeated count cell")
            pending.remove(key)
            count, observer = row[-2].strip(), row[-1].strip()
            if not count:
                missing += 1
                continue
            if not count.isascii() or not count.isdecimal() or not observer:
                raise ValueError(f"row {reader.line_num}: supply a nonnegative integer and observer")
            totals[key[5]] += int(count)
            by_class[key[4]] += int(count)
            by_turn[key[2]][key[3]] += int(count)
    if pending:
        raise ValueError(f"{len(pending)} missing CSV rows")
    if missing:
        issues.append(f"{missing} blank counts")
    result = {"date": notes["date"], "junction_id": notes["junction_id"],
              "approaches": sorted(notes["approaches"]),
              "period": notes["period"], "filled": len(keys) - missing,
              "expected": len(keys), "issues": issues}
    if not issues:
        result["vehicles_by_bin"] = dict(sorted(totals.items()))
        result["vehicles"] = sum(totals.values())
        result["vehicles_by_class"] = dict(by_class)
        result["turns_by_approach"] = {a: dict(turns) for a, turns in by_turn.items()}
        cycles = notes["cycles"]
        result["mean_cycle_s"] = round(sum(c["length_s"] for c in cycles) / len(cycles), 2)
        result["mean_green_s"] = {
            a: round(sum(c["green_s"][a] for c in cycles) / len(cycles), 2)
            for a in result["approaches"]
        }
    return result


def review(folders: list[Path]) -> dict:
    """Combine three complete visits without extrapolating to unobserved hours."""
    sessions = {}
    issues = []
    identity = None
    for folder in folders:
        session = check(folder)
        period = session["period"]
        if period in sessions:
            raise ValueError(f"repeated {period} session")
        key = (session["date"], session["junction_id"], session["approaches"])
        if identity is not None and identity != key:
            raise ValueError("sessions must share a date, junction and approach names")
        identity = key
        sessions[period] = session
        issues.extend(f"{period}: {issue}" for issue in session["issues"])
    periods = ("morning", "offpeak", "evening")
    issues.extend(f"missing {period} session" for period in periods if period not in sessions)
    if issues:
        return {"issues": issues}

    day, station, approaches = identity
    report = {
        "issues": [], "date": day, "junction_id": station, "junction": STATIONS[station],
        "approaches": approaches, "timezone": "Asia/Kathmandu", "sessions": {},
        "surveyed_minutes": 0, "vehicles_in_surveyed_windows": 0,
    }
    for period in periods:
        session = sessions[period]
        intervals = session["vehicles_by_bin"]
        times = list(intervals)
        # Consider only consecutive bins within this visit. A tie goes to the earliest hour.
        hours = {
            start: sum(intervals[t] for t in times[i:i + 4])
            for i, start in enumerate(times[:-3])
        }
        peak = max(hours, key=hours.get)
        minutes = 15 * len(times)
        report["sessions"][period] = {
            "minutes": minutes,
            "mean_vehicles_per_hour": round(session["vehicles"] * 60 / minutes, 2),
            "busiest_hour_start": peak,
            "busiest_hour_vehicles": hours[peak],
            **{k: session[k] for k in (
                "vehicles", "vehicles_by_bin", "vehicles_by_class", "turns_by_approach",
                "mean_cycle_s", "mean_green_s",
            )},
        }
        report["surveyed_minutes"] += minutes
        report["vehicles_in_surveyed_windows"] += session["vehicles"]
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    new = commands.add_parser("create")
    bundle = commands.add_parser("create-day", help="prepare both peaks and one off-peak hour")
    bundle.add_argument("--offpeak", required=True, help="start of the off-peak hour, HH:MM")
    for command in (new, bundle):
        command.add_argument("--date", required=True)
        command.add_argument("--junction", required=True, choices=STATIONS)
        command.add_argument("--approaches", nargs="+", required=True)
    new.add_argument("--period", required=True, choices=(*PEAKS, "offpeak"))
    new.add_argument("--start", help="offpeak only, HH:MM")
    verify = commands.add_parser("check")
    day = commands.add_parser("review", help="compare three sessions at one junction on one date")
    day.add_argument("folders", nargs="+", type=Path)
    day.add_argument("--output", type=Path, help="save a complete review as a new JSON file")
    for command in (new, bundle, verify):
        command.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "create-day":
            size = create_day(args.folder, args.date, args.junction, args.offpeak, args.approaches)
            print(f"{STATIONS[args.junction]}: {size} blank cells across three visits in {args.folder}")
            return 0
        if args.action == "create":
            if (args.period == "offpeak") != bool(args.start):
                raise ValueError("supply --start only for an offpeak session")
            start = args.start or ("08:30" if args.period == "morning" else "16:30")
            size = create(args.folder, args.date, args.junction, args.period, start, args.approaches)
            print(f"{STATIONS[args.junction]}: {size} blank cells in {args.folder}")
            return 0
        result = review(args.folders) if args.action == "review" else check(args.folder)
        text = json.dumps(result, indent=2, sort_keys=True)
        if args.action == "review" and args.output and not result["issues"]:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(text + "\n")
        print(text)
        return int(bool(result["issues"]))
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
