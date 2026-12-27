"""Local-only Figshare integrity audit and causal source-departure forecast screen."""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from statistics import fmean


def file_hash(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def histogram(path):
    """Count one departure per validated CityFlow trip, streaming without storing routes."""
    counts = [0] * 1440
    midnight = 0
    # The source is a JSON array. Decode whole objects across arbitrary buffer boundaries.
    decoder = json.JSONDecoder()
    buffer = ""
    with path.open(encoding="utf8") as f:
        first = True
        done = False
        while True:
            chunk = f.read(1024 * 1024)
            buffer += chunk
            pos = 0
            while pos < len(buffer):
                if buffer[pos].isspace() or buffer[pos] in ",[":
                    pos += 1
                    continue
                if buffer[pos] == "]":
                    done = True
                    pos += 1
                    continue
                if done:
                    raise ValueError("trailing data")
                try:
                    row, pos = decoder.raw_decode(buffer, pos)
                except json.JSONDecodeError:
                    if not chunk:
                        raise
                    break
                t = row["startTime"]
                if (
                    t != row["endTime"]
                    or not row["route"]
                    or not isinstance(t, (float, int))
                ):
                    raise ValueError(f"unexpected trip in {path.name}")
                if not 0 <= t < 86400:
                    midnight += 1
                else:
                    counts[int(t // 60)] += 1
                first = False
            buffer = buffer[pos:]
            if not chunk:
                break
    if first or not done or buffer.strip():
        raise ValueError("truncated or empty file")
    return counts, midnight


def errors(history, day):
    """At the start of minute m only m-1 or earlier may be consulted."""
    if (
        len(history) != 13
        or len(day) != 1440
        or any(len(x) != len(day) for x in history)
    ):
        raise ValueError("incomplete daily series")
    profile = list(map(fmean, zip(*history)))
    baseline, adjusted = [], []
    for origin in range(60, 1426, 15):
        actual = sum(day[origin : origin + 15])
        predicted = sum(profile[origin : origin + 15])
        offset = sum(day[origin - 60 : origin]) - sum(profile[origin - 60 : origin])
        baseline.append(abs(actual - predicted))
        adjusted.append(abs(actual - max(0, predicted + offset / 4)))
    return fmean(baseline), fmean(adjusted)


def audit(folder):
    meta = json.loads((folder / "figshare.json").read_bytes())
    if meta["id"] != 29925824:
        raise ValueError("unexpected Figshare source")
    out = folder / "audit"
    out.mkdir(exist_ok=True)
    days, hashes, rows = {}, {}, []
    for f in sorted(meta["files"], key=lambda x: x["name"]):
        match = re.fullmatch(r"data_2023_04_([0-3][0-9])_type_filtered.json", f["name"])
        if not match:
            continue
        d = int(match[1])
        source = folder / "Xuancheng" / f["name"]
        if not source.is_file():
            continue
        if (
            source.stat().st_size != f["size"]
            or file_hash(source, "md5") != f["computed_md5"]
        ):
            raise ValueError(f"publisher hash mismatch {source.name}")
        sha = file_hash(source)
        duplicate = hashes.get(sha)
        hashes.setdefault(sha, d)
        cache = out / (sha + ".json")
        if not cache.exists():
            bins = histogram(source)
            cache.write_text(json.dumps(bins))
        bins, midnight = json.loads(cache.read_text())
        if duplicate is None:
            days[d] = bins
        rows.append(
            {
                "day": d,
                "sha256": sha,
                "duplicate_of": duplicate,
                "departures": sum(bins),
                "excluded_outside_day": midnight,
                "am_0830_1000": sum(bins[510:600]),
                "pm_1630_1800": sum(bins[990:1080]),
            }
        )
    if rows:
        with (out / "daily.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(len(rows), "verified days,", len(days), "unique", flush=True)
    if len(rows) != 30:
        return False
    if sorted(set(range(1, 31)) - set(days)) != [9]:
        raise ValueError("unexpected duplicates")
    history = [days[d] for d in range(1, 15) if d != 9]
    test = {d: errors(history, days[d]) for d in range(24, 31)}
    report = {
        "source": "Xuancheng source departures only, not signal arrivals",
        "metric": "MAE in trips per 15 minutes, historical then trailing-hour adjustment",
        "daily": test,
        "mean": list(map(fmean, zip(*test.values()))),
    }
    (out / "forecast.json").write_text(json.dumps(report, indent=2))
    return True


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    audit(p.parse_args().folder)
