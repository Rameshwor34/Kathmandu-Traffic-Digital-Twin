"""Prepare and audit the two-peak Narayanhiti pilot independently of the full S6 day."""

import argparse
import csv
import hashlib
import itertools
import json
from collections import Counter
from datetime import time
from pathlib import Path
from shutil import copyfile

import corridor_counts as cc
import field_follow

SITE = "31151322"
LEGS = ("E", "S", "W")
# Preselect a complete inbound leg for a blind repeat before the first count.
PLAN = {"morning": ("08:30", "E", "09:30"), "evening": ("16:30", "S", "17:00")}
ABSENT = {"E": "right", "S": "through", "W": "left"}
SIGNAL = cc.ROOT / "research/data_collection_protocol/templates/signal_observations.csv"
COVERAGE = ("bin_start", "E", "S", "W", "conditions")


def create(root, day):
    cc.schedule(cc.session_notes(day, SITE, "morning", "08:30", list(LEGS)))
    root.mkdir(parents=True, exist_ok=False)
    for period, (start, arm, repeat) in PLAN.items():
        folder = root / period
        cc.create(folder, day, SITE, period, start, list(LEGS))
        copyfile(SIGNAL, folder / SIGNAL.name)
        with (folder / "recount.csv").open("x", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(cc.HEADER)
            for turn in cc.MOVES:
                for cls in cc.CLASSES:
                    w.writerow([day, SITE, arm, turn, cls, repeat, "", ""])
        with (folder / "coverage.csv").open("x", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(COVERAGE)
            w.writerows([t, "", "", "", ""] for t in cc.bins(period, start))
    field_follow.create(root / "observations")


def read(path, header):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, []) != list(header):
            raise ValueError(f"{path.name}: unexpected header")
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"{path.name}: wrong width on line {reader.line_num}")
            yield row


def recount(path, expected):
    pending = dict(expected)
    issues, differences = [], []
    total, second_total = 0, 0
    observers = set()
    for *key, count, observer in read(path, cc.HEADER):
        if tuple(key) not in pending:
            raise ValueError("unexpected or duplicate recount cell")
        original, _first = pending.pop(tuple(key))
        observer = observer.strip().casefold()
        if not count.strip() or not observer or not original:
            issues.append("incomplete repeat pair")
            continue
        if not count.isascii() or not count.isdecimal():
            raise ValueError("invalid repeat count")
        observers.add(observer)
        a, b = int(original), int(count)
        total += a
        second_total += b
        if a != b:
            flag = not a or not b or 10 * abs(a - b) > b
            differences.append(
                {
                    "turn": key[3],
                    "vehicle_class": key[4],
                    "primary": a,
                    "repeat": b,
                    "absolute_difference": abs(a - b),
                    "review": bool(flag),
                }
            )
            if flag:
                issues.append("review repeat differences")
    if pending:
        raise ValueError("missing recount rows")
    primary = {o.casefold() for _, o in expected.values() if o}
    if observers & primary or len(observers) != 1:
        issues.append("one independent repeat observer required")
    if "incomplete repeat pair" in issues:
        return sorted(set(issues)), None
    return sorted(set(issues)), {
        "primary": total,
        "repeat": second_total,
        "absolute_difference": abs(total - second_total),
        "differences": differences,
    }


def shares(counts):
    total = sum(counts.values())
    return {k: v / total if total else None for k, v in counts.items()}


def session(folder):
    period = folder.name
    start, arm, repeat = PLAN[period]
    base = cc.check(folder)
    if (base["junction_id"], base["period"], base["approaches"]) != (
        SITE,
        period,
        list(LEGS),
    ):
        raise ValueError("wrong junction, session or approach set")
    issues = []
    times = cc.bins(period, start)
    remaining = set(times)
    for t, *status, note in read(folder / "coverage.csv", COVERAGE):
        if t not in remaining:
            raise ValueError("unexpected or duplicate coverage interval")
        remaining.remove(t)
        if any(s not in ("", "full", "partial", "missed") for s in status):
            raise ValueError("coverage must be full, partial, missed or blank")
        if status != ["full"] * 3:
            issues.append(f"{t} coverage incomplete")
        if not note.strip():
            issues.append(f"{t} record conditions or normal")
    if remaining:
        raise ValueError("missing coverage interval")
    turns = {leg: Counter(dict.fromkeys(cc.MOVES, 0)) for leg in LEGS}
    classes = Counter(dict.fromkeys(cc.CLASSES, 0))
    volumes = {t: Counter() for t in times}
    observers = {t: {leg: set() for leg in LEGS} for t in times}
    pairs = {}
    for *key, n, obs in read(folder / "counts.csv", cc.HEADER):
        _, _, leg, move, cls, t = key
        n, obs = n.strip(), obs.strip().casefold()
        if (leg, t) == (arm, repeat):
            pairs[tuple(key)] = (n, obs)
        if n:
            turns[leg][move] += int(n)
            classes[cls] += int(n)
            volumes[t][leg] += int(n)
            observers[t][leg].add(obs)
    full = base["filled"] == base["expected"]
    if not full:
        issues.append(f"{base['expected'] - base['filled']} unobserved count cells")
    else:
        for t, assignments in observers.items():
            assigned = [o for group in assignments.values() for o in group]
            if len(assigned) != len(set(assigned)):
                issues.append(f"{t} same observer on simultaneous legs")
        for leg, move in ABSENT.items():
            if turns[leg][move]:
                issues.append(f"recheck site geometry: {leg} {move} recorded")
    problems, qa = recount(folder / "recount.csv", pairs)
    issues.extend(problems)
    if qa and any(
        qa_code.strip().casefold() in set.union(*observers[repeat].values())
        for *_, qa_code in read(folder / "recount.csv", cc.HEADER)
    ):
        issues.append("repeat observer also counting a primary leg")
    timing = [i for i in base["issues"] if not i.endswith("blank counts")]
    notes = json.loads((folder / "notes.json").read_text(encoding="utf-8-sig"))
    if not notes["notes"].strip():
        issues.append(
            "record site, observer assignments, weather and interruptions in notes"
        )
    if not timing:
        lengths = [c["length_s"] for c in notes["cycles"]]
        if max(lengths) - min(lengths) > 0.10 * (sum(lengths) / len(lengths)):
            timing.append("cycle range exceeds 10% of mean")
    with SIGNAL.open(encoding="utf8") as f:
        header = next(csv.reader(f))
    rows = list(read(folder / SIGNAL.name, header))
    if not rows:
        timing.append("missing signal log")
    for day, site, label, *rest in rows:
        if (day, site, label) != (
            base["date"],
            SITE,
            {"morning": "am", "evening": "pm"}[period],
        ):
            raise ValueError("signal log belongs to a different visit")
    if not timing:
        if {row[7] for row in rows} != set("12345"):
            timing.append("signal log needs cycles 1-5")
        greens = {i: Counter() for i in "12345"}
        primary_codes = set().union(
            *(group for a in observers.values() for group in a.values())
        )
        for row in rows:
            if row[5:7] != ["cycling", "no"] or any(not v.strip() for v in row[3:13]):
                timing.append("review signal status, police or incomplete phase log")
                break
            clock = time.fromisoformat(row[4])
            if (
                clock.strftime("%H:%M") != row[4]
                or not start
                <= row[4]
                < {"morning": "10:00", "evening": "18:00"}[period]
            ):
                timing.append("check signal time against visit")
                break
            if row[3].strip().casefold() in primary_codes:
                timing.append("signal observer also assigned to primary counts")
                break
            if row[7] in greens:
                length = lengths[int(row[7]) - 1]
                if float(row[12]) != length or not all(
                    0 <= float(v) <= length for v in row[9:12]
                ):
                    timing.append("check phase or cycle seconds against notes")
                    break
                legs = row[8].split("+")
                if not set(legs) <= set(LEGS) or len(set(legs)) != len(legs):
                    timing.append(
                        "review movement-specific or unknown green groups manually"
                    )
                    break
                for leg in legs:
                    greens[row[7]][leg] += float(row[9])
        if not timing:
            for index, green in greens.items():
                target = notes["cycles"][int(index) - 1]["green_s"]
                if set(green) != set(LEGS) or any(
                    abs(green[a] - target[a]) > 0.11 for a in LEGS
                ):
                    timing.append(
                        f"cycle {index}: check phase coverage and green sums against notes"
                    )
    result = {
        "date": base["date"],
        "filled": base["filled"],
        "count_issues": issues,
        "timing_flags": timing,
        "repeat": qa,
        "repeat_leg": arm,
        "repeat_start": repeat,
    }
    if not issues:
        warnings = []
        for leg in LEGS:
            if not sum(turns[leg].values()):
                warnings.append(
                    f"{leg} no crossings throughout session, verify coverage"
                )
            for t, u in itertools.pairwise(times):
                a, b = volumes[t][leg], volumes[u][leg]
                if a != b and max(a, b) >= 2 * min(a, b):
                    warnings.append(f"{leg} {t} to {u}: review {a} to {b}")
        result.update(
            vehicles_by_origin=volumes,
            turns=turns,
            turn_shares={leg: shares(v) for leg, v in turns.items()},
            vehicle_classes=classes,
            class_shares=shares(classes),
            review_flags=warnings,
        )
    return result


def review(root):
    visits = {p: session(root / p) for p in PLAN}
    am, pm = visits.values()
    if am["date"] != pm["date"]:
        raise ValueError("pilot dates differ")
    result = {
        "sessions": visits,
        "interpretation": "Observed crossings only. Review sketches, flags and original signal records before use.",
    }
    if not any(v["count_issues"] for v in visits.values()):
        # Total variation between two conditional distributions, no pooling or refitting.
        distances = {}
        for leg in LEGS:
            a, b = (v["turn_shares"][leg] for v in (am, pm))
            distances[leg] = (
                sum(abs(a[m] - b[m]) for m in cc.MOVES) / 2
                if None not in a.values() and None not in b.values()
                else None
            )
        result["am_pm_turn_total_variation"] = distances
    result["sha256"] = {
        f.relative_to(root).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
        for p in PLAN
        for name in (
            "counts.csv",
            "coverage.csv",
            "recount.csv",
            "notes.json",
            SIGNAL.name,
        )
        for f in [root / p / name]
    }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "review"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--date")
    args = parser.parse_args()
    try:
        if args.action == "create":
            if not args.date:
                parser.error("use --date YYYY-MM-DD")
            create(args.folder, args.date)
        else:
            report = review(args.folder)
            print(json.dumps(report, indent=2))
            raise SystemExit(
                int(
                    any(
                        v["count_issues"] or v["timing_flags"] or v.get("review_flags")
                        for v in report["sessions"].values()
                    )
                )
            )
    except (ValueError, KeyError, TypeError, csv.Error, OSError) as exc:
        parser.error(str(exc))
