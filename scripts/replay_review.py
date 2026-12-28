"""Reproduce selected recorded pairs in temporary directories and retain detector warnings.

Requires the pinned local SUMO environment, base, R3k and R3m networks,
R1 prepared demands, and the low-tier R2 demand cache. Does not update runs.
"""
import argparse
import csv
import io
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import run_r3 as r3
from traffic_twin.robustness import batch, settings

DATA = r3.OUT.parent
OUTPUT = batch.ROOT / "research/paper/review/replays.csv"


def replay():
    study = batch.load_study("r1")
    selection = json.loads((DATA / "r1/selection.json").read_text(encoding="utf8"))
    imagery = json.loads((r3.OUT / "imagery_settings.json").read_text(encoding="utf8"))
    code = batch.harness_sha(), batch.runner_sha()
    if code[1] != selection["runner_sha256"]:
        raise ValueError("runner changed")
    networks = {"mapped": batch.sha(batch.NET), "imagery": r3.checked_copy(r3.IMAGERY_COPY),
                "apart": r3.checked_copy(r3.APART_COPY)}
    for source, geometry, miss, seed, level in (
        ("mix_confirmation/runs", "mapped", 0, 92101, 2000),
        ("mix_confirmation/runs", "apart", 0, 92101, 2000),
        ("r3/runs_imagery", "imagery", 0, 511, 1500),
        ("r2/runs_low", "mapped", 0, 601, 1500),
        ("r2_missed/runs_10_low", "mapped", 10, 601, 1500),
        ("r2_missed/runs_20_low", "mapped", 20, 601, 1500),
        ("r3_regret/runs_low", "imagery", 0, 601, 1500),
    ):
        with (DATA / (source + ".csv")).open(encoding="utf8", newline="") as f:
            records = list(csv.DictReader(f))
        for arm in ("actuated", "max_pressure"):
            scenario = "geometry" if geometry == "apart" else "primary"
            row, = [r for r in records if r.get("arm", r.get("family")) == arm
                    and r.get("mix", "45") == "45" and r.get("scenario", scenario) == scenario
                    and r["pattern"] == "balanced" and int(r["seed"]) == seed
                    and int(r["level_veh_h"]) == level]
            if seed == 601:
                path = batch.CACHE / "r2/low/balanced_01500/d00/seed_601.rou.xml"
            else:
                path = batch.CACHE / "r1/demand" / row["demand"] / "routes.rou.xml"
            if batch.sha(path) != row["routes_sha256"]:
                raise ValueError("route mismatch")
            pick = imagery[arm] if geometry == "imagery" else selection["families"][arm]["global"]
            job = batch.make_job(study, settings.make(arm, pick["values"]),
                                 ("balanced", level, seed), dict(path=path, sha256=batch.sha(path)),
                                 batch.design_shares(study), code)
            with TemporaryDirectory() as folder:
                job.update(condition=geometry, folder=folder)
                if miss:
                    job["parameters"].update(miss=miss / 100, seed=seed)
                    if arm == "actuated":
                        masked = Path(folder) / "masked.rou.xml"
                        masked.write_text(r3.with_unseen(path.read_text(encoding="utf8"), miss/100, seed),
                                          encoding="utf8", newline="\n")
                        job["routes"] = str(masked)
                actual = r3.altered_execute(job)
                log = (Path(folder) / "sumo.log").read_text(encoding="utf8")
            for key in actual.keys() & row.keys():
                if str(actual[key]) != row[key]:
                    raise ValueError(f"{source}, {arm}, {seed}: {key} mismatch")
            warnings = re.findall(r"tlLogic '([^']+)', actuated phase (\d+) has no controlling detector", log)
            if len(warnings) != log.count("no controlling detector"):
                raise ValueError("unparsed detector warning")
            yield dict(source=source, geometry=geometry, network_sha256=networks[geometry],
                       setting=actual["setting"], seed=seed, loss_pct=miss,
                       cohort=row["cohort"], delay_s=row["mean_delay_s"],
                       detector_warnings="|".join(sorted(f"{i}/{p}" for i,p in warnings)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args()
    rows = list(replay())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if options.write:
        OUTPUT.write_text(buf.getvalue(), encoding="utf8", newline="\n")
    elif OUTPUT.read_text(encoding="utf8") != buf.getvalue():
        raise ValueError("replay evidence differs")
    print(len(rows), "matched runs,", sum(bool(r["detector_warnings"]) for r in rows),
          "runs with detector warnings")
