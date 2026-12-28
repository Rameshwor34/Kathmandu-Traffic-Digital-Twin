"""Independently reconstruct cohort accounting and mean delay from retained SUMO XML."""

import csv
import gzip
import hashlib
import math
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research/results/robustness/mix_confirmation"
CACHE = ROOT / ".ktdt_cache/robustness/mix_confirmation"


@lru_cache(maxsize=24)
def cohort(routes, digest):
    if hashlib.sha256(routes.read_bytes()).hexdigest() != digest:
        raise ValueError(f"changed routes {routes}")
    ids = {}
    for v in ET.parse(routes).findall("vehicle"):
        d = float(v.attrib["depart"])
        if 600 <= d < 2400:
            k = v.attrib["id"]
            if k in ids:
                raise ValueError(f"repeated vehicle {k}")
            ids[k] = d
    return ids


def reconstruct(scheduled, stream):
    seen = set()
    incomplete = 0
    delays = []
    for t in ET.parse(stream).findall("tripinfo"):
        ident = t.attrib["id"]
        if ident not in scheduled:
            continue
        if ident in seen:
            raise ValueError(f"repeated trip record {ident}")
        seen.add(ident)
        incomplete += float(t.attrib["arrival"]) < 0
        delays.append(float(t.attrib["timeLoss"]) + float(t.attrib["departDelay"]))
    missing = scheduled.keys() - seen
    delays.extend(3600 - scheduled[k] for k in missing)
    return (
        len(seen) - incomplete,
        incomplete,
        len(missing),
        math.fsum(delays) / len(scheduled),
    )


def inspect(job):
    label, r = job
    mix, f = r["mix"], r["family"]
    if label == "runs":
        s, d = r["scenario"], r["demand"]
        folder = CACHE / "runs" / s / mix / f / d
        if s in {"loss", "joint"}:
            routes = CACHE / "routes" / d / f"{mix}_loss.rou.xml"
        elif mix == "69":
            routes = CACHE / "routes" / d / "69.rou.xml"
        else:
            routes = CACHE.parent / "r1/demand" / d / "routes.rou.xml"
    else:
        base = CACHE / "external" / r["city"] / r["seed"]
        folder = base / mix / f
        if label == "external_no_timeout":
            folder = folder / "no_timeout"
        routes = base / f"{mix}.rou.xml"
    scheduled = cohort(routes, r["routes_sha256"])
    with gzip.open(folder / "tripinfo.xml.gz") as stream:
        done, unfinished, missing, mean = reconstruct(scheduled, stream)
    expected = tuple(
        int(r[k]) for k in ("cohort", "finished", "unfinished", "never_inserted")
    )
    if expected != (len(scheduled), done, unfinished, missing) or not math.isclose(
        mean, float(r["mean_delay_s"]), rel_tol=0, abs_tol=0.000500001
    ):
        raise ValueError(f"trip accounting or delay mismatch {folder}")
    return len(scheduled)


if __name__ == "__main__":
    jobs = []
    for label, n in [("runs", 704), ("external", 160), ("external_no_timeout", 160)]:
        with (OUT / f"{label}.csv").open(encoding="utf8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != n:
            raise ValueError(f"missing rows in {label}")
        jobs.extend((label, r) for r in rows)
    with ProcessPoolExecutor(4) as pool:
        total = sum(pool.map(inspect, jobs, chunksize=8))
    print(f"Verified {total:,} scheduled cohort records across {len(jobs):,} runs")
