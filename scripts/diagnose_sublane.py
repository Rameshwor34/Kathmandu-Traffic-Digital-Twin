"""Find what gridlocks the corridor under the R3c configuration. Diagnosis, not a result.

One case (balanced, 1,500 veh/h, actuated) and three seeds. Each variant adds one change. The copy_*
variants use the lane-width copy, so run scripts/build_width_copy.py first.
"""
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
import run_r3  # noqa: E402
from analyse_robustness import text  # noqa: E402
from traffic_twin.robustness import batch, settings as st  # noqa: E402

RES = ["--lateral-resolution", "0.8"]
MOTO = r'(<vType id="motorcycle"[^>]*?)/>'
HEAVY = r'(<vType id="(?:bus|truck)"[^>]*?)/>'
ALL = r"(<vType [^>]*?)/>"
VARIANTS = {
    "lane_based": ([], None, ""),
    "resolution_only": (RES, None, ""),
    "gap": (RES, ALL, 'laneChangeModel="SL2015" minGapLat="0.5"'),
    "alignment": (RES, ALL, 'laneChangeModel="SL2015" latAlignment="arbitrary"'),
    "full_r3c": (RES, ALL, run_r3.LATERAL),
    "motorcycles_only": (RES, MOTO, run_r3.LATERAL),
    "narrow_bus_truck": (RES, HEAVY, 'width="2.2"'),  # default widths are 2.5 and 2.4 m
    "copy_resolution_only": (RES, None, ""),
    "copy_full_r3c": (RES, ALL, run_r3.LATERAL),
}


def one(job):
    run_r3.EXTRA[job["condition"]] = job.pop("options")
    return run_r3.altered_execute(job)


def main():
    run_r3.checked_copy()
    study = batch.load_study("r1")
    chosen = json.loads((run_r3.OUT.parent / "r1/selection.json").read_text(encoding="utf-8"))["families"]
    setting = st.make("actuated", chosen["actuated"]["global"]["values"])
    cells = [("balanced", 1500, s) for s in (511, 512, 513)]
    source, shares, jobs = batch.prepare(study, cells, 1), batch.design_shares(study), []
    for name, (options, pattern, attributes) in VARIANTS.items():
        for c in cells:
            item = source[batch.demand_id(*c)]
            path = run_r3.CACHE / "diagnosis" / name / f"{c[2]}.rou.xml"
            path.parent.mkdir(parents=True, exist_ok=True)
            body = item["path"].read_text(encoding="utf-8")
            path.write_text(re.sub(pattern, rf"\1 {attributes}/>", body) if pattern else body,
                            encoding="utf-8", newline="\n")
            job = batch.make_job(study, setting, c, {"path": path, "sha256": batch.sha(path)}, shares, ("d", "d"))
            job.update(condition="choose" if name.startswith("copy_") else f"diagnosis_{name}", options=options, folder=str(path.parent / str(c[2])))
            jobs.append((name, job))
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool:
        rows = list(pool.map(one, [j for _, j in jobs]))
    keys = ("seed", "mean_delay_s", "finished", "unfinished", "never_inserted", "teleports", "collisions")
    out = text([dict(variant=n, **{k: r[k] for k in keys}) for (n, _), r in zip(jobs, rows)])
    (run_r3.OUT / "sublane_diagnosis.csv").write_text(out, encoding="utf-8", newline="\n")
    print(out)


if __name__ == "__main__":
    main()
