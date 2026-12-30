"""Audit prospective results against retained route, trip and warning files."""
import csv
import gzip
import hashlib
import math
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache/robustness/clearance/prospective"
DATA = ROOT / "research/results/robustness/prospective"


@lru_cache(maxsize=4)
def scheduled(seed, digest):
    path = CACHE / "routes" / f"{seed}.rou.xml"
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("route digest mismatch")
    return {v.get("id"): float(v.get("depart")) for v in ET.parse(path).iter("vehicle")
            if 600 <= float(v.get("depart")) < 2400}


def verify(row):
    trips = scheduled(row["seed"], row["routes_sha256"])
    folder = CACHE / row["seed"] / row["arm"]
    for prefix, horizon in [("", 3600), ("end_", 7200)]:
        if prefix and row["phase"] == "complete":
            return len(trips), 0
        costs = {v: int(row[prefix+"stop_s"]) - t for v, t in trips.items()}
        seen, finished = set(), {}
        with gzip.open(folder / f"{horizon}.xml.gz") as stream:
            for t in ET.parse(stream).iter("tripinfo"):
                key = t.get("id")
                if key not in trips:
                    continue
                if key in seen:
                    raise ValueError("duplicate ID")
                seen.add(key)
                costs[key] = float(t.get("timeLoss")) + float(t.get("departDelay"))
                if float(t.get("arrival")) >= 0:
                    finished[key] = float(t.get("arrival"))
        actual = len(trips), len(finished), len(seen)-len(finished), len(trips)-len(seen)
        expected = tuple(int(row[prefix+k]) for k in ("cohort", "finished", "unfinished", "never_inserted"))
        mean = math.fsum(costs.values()) / len(trips)
        if actual != expected or not math.isclose(mean, float(row[prefix+"mean_delay_s"]),
                                                  rel_tol=0, abs_tol=0.000500001):
            raise ValueError(f"counts or delay mismatch in {folder}")
        lines = (folder / f"{horizon}.log").read_text().lower().splitlines()
        for tag in ("unsafe", "detector"):
            if sum(tag in line for line in lines) != int(row[prefix+tag+"_warnings"]):
                raise ValueError(f"warning mismatch in {folder}")
        if not prefix:
            original, arrivals = costs, finished
            continue
        for k, when in arrivals.items():
            if finished.get(k) != when or abs(original[k]-costs[k]) > 0.020001:
                raise ValueError(f"changed completed trip in {folder}")
        delta = [costs[k]-original[k] for k in trips if k not in arrivals]
        if min(delta) < -0.020001 or abs(math.fsum(delta)-float(row["extra_s"])) > 0.000501:
            raise ValueError(f"residual mismatch in {folder}")
    return len(trips), 1


if __name__ == "__main__":
    with (DATA / "runs.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 720:
        raise ValueError("missing prefix rows")
    with ProcessPoolExecutor(4) as pool:
        totals = list(pool.map(verify, rows, chunksize=5))
    print("Verified", len(rows), "prefixes,", sum(x for x, _ in totals),
          "cohort records,", sum(y for _, y in totals), "extensions")
