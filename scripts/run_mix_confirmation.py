"""Fixed-sample motorcycle composition confirmation. See mix_confirmation/plan.md."""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import historical_mix as hm
import run_r3 as r3
from analyse_robustness import text

batch = hm.batch
OUT = hm.OUT.parent / "mix_confirmation"
CACHE = batch.CACHE / "mix_confirmation"
ARMS = ("actuated", "max_pressure")
PATTERNS = ("balanced", "to_centre")
SEEDS = range(92101, 92141)
# condition, R3 network selector, loss, gridlock timeout
SCENARIOS = (
    ("primary", "mapped", 0, 300),
    ("loss", "mapped", 20, 300),
    ("geometry", "apart", 0, 300),
    ("joint", "apart", 20, 300),
    ("no_timeout", "mapped", 0, -1),
)


def audit(path, seed, loss):
    tree = ET.parse(path)
    types = {t.attrib["id"] for t in tree.findall("vType")}
    rows = tree.findall("vehicle")
    paths = hashlib.sha256()
    n = 0
    for v in rows:
        ident, t = v.attrib["id"], v.attrib["type"]
        hidden = t.endswith("_unseen")
        if t not in types or hidden != r3.missed(ident, loss / 100, seed):
            raise ValueError(f"type or detector mismatch at {ident}")
        paths.update(
            json.dumps(
                [ident, v.attrib["depart"], v.find("route").attrib["edges"]]
            ).encode()
        )
        n += hidden
    return paths.hexdigest(), n


def prepare(workers):
    study = batch.load_study("r1")
    code = batch.harness_sha(), batch.runner_sha()
    selected = json.loads((hm.R1 / "selection.json").read_text())
    if selected["runner_sha256"] != code[1]:
        raise ValueError("R1 runner mismatch")
    cells = [(p, 2000, s) for p in PATTERNS for s in SEEDS]
    sources = batch.prepare(study, cells, workers)
    shares = batch.design_shares(study)
    maps = {"mapped": batch.sha(batch.NET), "apart": r3.checked_copy(r3.APART_COPY)}
    salt = [batch.sha(Path(m.__file__)) for m in (hm, r3)]
    jobs, manifest = [], []
    for cell in cells:
        name = batch.demand_id(*cell)
        seed = cell[2]
        files = {
            (45, 0): sources[name]["path"],
            (69, 0): CACHE / "routes" / name / "69.rou.xml",
        }
        total, original, stress = hm.promote(files[45, 0], files[69, 0], name)
        expected = None
        for mix in (45, 69):
            for loss in [0, 20] if seed < 92113 else [0]:
                if loss:
                    target = CACHE / "routes" / name / f"{mix}_loss.rou.xml"
                    target.write_text(
                        r3.with_unseen(files[mix, 0].read_text(), loss / 100, seed),
                        encoding="utf8",
                        newline="\n",
                    )
                    files[mix, loss] = target
                path = files[mix, loss]
                digest, n = audit(path, seed, loss)
                if expected is not None and expected != digest:
                    raise ValueError("vehicle id, departure or path mismatch")
                expected = digest
                manifest.append(
                    {
                        "demand": name,
                        "mix": mix,
                        "loss": loss,
                        "scheduled": total,
                        "motorcycles": original if mix == 45 else stress,
                        "hidden": n,
                        "itineraries": digest,
                        "sha256": batch.sha(path),
                    }
                )
        for scenario, geom, loss, timeout in (
            SCENARIOS if seed < 92113 else SCENARIOS[:1]
        ):
            for mix in (45, 69):
                path = files[mix, loss]
                for f in ARMS:
                    setting = hm.settings.make(
                        f, selected["families"][f]["global"]["values"]
                    )
                    item = {"path": path, "sha256": batch.sha(path)}
                    job = batch.make_job(study, setting, cell, item, shares, code)
                    if loss:
                        job["parameters"] = {
                            **job["parameters"],
                            "miss": loss / 100,
                            "seed": seed,
                        }
                    job.update(
                        condition=geom,
                        teleport=timeout,
                        folder=str(CACHE / "runs" / scenario / str(mix) / f / name),
                    )
                    job["fingerprint"] = hashlib.sha256(
                        json.dumps(
                            [job["fingerprint"], maps[geom], loss, timeout, salt]
                        ).encode()
                    ).hexdigest()
                    jobs.append((scenario, mix, job))
    if len(jobs) != 704:
        raise ValueError("unexpected job count")
    return jobs, manifest


def run(workers):
    jobs, manifest = prepare(workers)
    rows = [batch.stored(j) for _, _, j in jobs]
    todo = [i for i, r in enumerate(rows) if r is None]
    print(len(todo), "runs pending", flush=True)
    with ProcessPoolExecutor(workers) as pool:
        for n, (i, row) in enumerate(
            zip(
                todo,
                pool.map(r3.altered_execute, [jobs[i][2] for i in todo]),
                strict=True,
            ),
            1,
        ):
            rows[i] = row
            if n % 40 == 0:
                print(n, "complete", flush=True)
    results = []
    for (scenario, mix, j), r in zip(jobs, rows, strict=True):
        if any(j[k] != r[k] for k in batch.KEYS):
            raise ValueError("unexpected cache key")
        log = (Path(j["folder"]) / "sumo.log").read_text(encoding="utf8")
        results.append(
            {
                "scenario": scenario,
                "mix": mix,
                "uncontrolled_warning": int("no controlling detector" in log),
                **r,
            }
        )
    for scenario, *_ in SCENARIOS:
        for mix in (45, 69):
            batch.check_pairing(
                [r for r in results if r["scenario"] == scenario and r["mix"] == mix]
            )
    for label, records in [("runs", results), ("routes", manifest)]:
        (OUT / f"{label}.csv").write_text(text(records), encoding="utf8", newline="\n")
    print(len(results), "runs saved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    run(parser.parse_args().workers)
