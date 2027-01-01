"""Question N: a third attempt at lane sharing by motorcycles. See open/plan.md.

Tries the settings in order on development seeds and stops at the first that passes the same
validity check as before. Only then run the nine cases. Build the width copy first.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import run_r3 as r3
from run_r2 import batch, st, text

OUT = r3.OUT.parent / "open"
CACHE = batch.CACHE / "sharing"
SUB = ["--lateral-resolution", "0.8"]
CONTACT = ["--collision.mingap-factor", "0"]  # count a collision only when bodies touch
OPTIONS = {"half_step": ("step05", SUB), "half_step_contact": ("step05", [*SUB, *CONTACT]),
           "contact": ("open_contact", [*SUB, *CONTACT])}
FAMILIES = ("actuated", "max_pressure", "webster")
KEEP = ("cohort", "finished", "unfinished", "never_inserted", "teleports", "collisions", "signal_violations",
        "short_all_red", "mean_delay_s")


def execute(job):
    """altered_execute with extra options on the width copy."""
    options, load = job["options"], r3.backend.load_libsumo

    class Proxy:
        def __init__(self, sim):
            self._sim = sim

        def __getattr__(self, name):
            return getattr(self._sim, name)

        def start(self, command):
            return self._sim.start([*command, *options])
    net = batch.NET
    batch.NET = r3.COPY
    batch.network.cache_clear()
    r3.backend.load_libsumo = lambda: Proxy(load())
    try:
        return batch.stored(job) or r3.altered_execute(job)
    finally:
        batch.NET, r3.backend.load_libsumo = net, load
        batch.network.cache_clear()


def jobs(name, cells, study, copy, sources):
    condition, options = OPTIONS[name]
    shares, code = batch.design_shares(study), (batch.harness_sha(), batch.runner_sha())
    picks = json.loads((OUT.parent / "r1/selection.json").read_text())["families"]
    made = []
    for c in cells:
        demand = batch.demand_id(*c)
        path = CACHE / "routes" / demand / "routes.rou.xml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(r3.with_types(sources[demand]["path"].read_text(encoding="utf8"),
                                      r3.SHARING["motorcycles_free"]), encoding="utf8", newline="\n")
        for f in FAMILIES:
            setting = st.make(f, picks[f]["global"]["values"])
            job = batch.make_job(study, setting, c, dict(path=path, sha256=batch.sha(path)), shares, code)
            job.update(condition=condition, options=options, folder=str(CACHE / name / setting.id / demand),
                       fingerprint=f"{job['fingerprint']}|{name}|{copy}")
            made.append(job)
    return made


def main():
    study, copy = batch.load_study("r1"), r3.checked_copy()
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    cells = [(p, 1500, s) for p in study.patterns for s in range(541, 547)]
    sources, out, pick = batch.prepare(study, cells, workers), [], None
    with ProcessPoolExecutor(workers) as pool:
        for name in OPTIONS:
            rows = list(pool.map(execute, jobs(name, cells, study, copy, sources)))
            out += [dict(stage="development", option=name, family=r["family"], pattern=r["pattern"],
                         level_veh_h=r["level_veh_h"], seed=r["seed"], **{k: r[k] for k in KEEP}) for r in rows]
            print(name, {k: sum(int(r[k]) for r in rows) for k in KEEP[2:8]}, flush=True)
            if r3.valid(rows):
                pick = name
                break
        if pick:
            cells = [(p, v, s) for p in study.patterns for v in r3.LEVELS for s in r3.SEEDS]
            rows = list(pool.map(execute, jobs(pick, cells, study, copy, batch.prepare(study, cells, workers))))
            out += [dict(stage="nine_cases", option=pick, family=r["family"], pattern=r["pattern"],
                         level_veh_h=r["level_veh_h"], seed=r["seed"], **{k: r[k] for k in KEEP}) for r in rows]
    (OUT / "sharing.csv").write_text(text(out), encoding="utf8", newline="\n")
    print("complete", pick, flush=True)


if __name__ == "__main__":
    main()
