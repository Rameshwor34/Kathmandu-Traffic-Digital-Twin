"""Run the R1 retuning study in resumable steps (research/methodology/robustness.md).

check         repeat published S8 runs with the in-process runner and require equal metrics
pilot         time 20 development runs and print the projected total
development   run the grids, extend range edges and write the selection
plateau       run values beyond two accepted range edges, for disclosure only
confirmation  run the selected settings on the fresh seeds

Repeat a command until it prints "complete". Finished runs are reused.
"""
import argparse
import csv
import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from traffic_twin.robustness import settings as st  # noqa: E402
from traffic_twin.robustness.batch import (  # noqa: E402
    CACHE, ROOT, check_pairing, design_shares, harness_sha, load_study, make_job, prepare,
    run_batch, runner_sha, sha)

OUT = ROOT / "research/results/robustness/r1"
S8_RUNS = ROOT / "data/sim_out/s8_sweep/runs.csv"
COMPARED = ("cohort", "finished", "unfinished", "never_inserted", "mean_delay_s", "p95_delay_s",
            "mean_travel_time_finished_s", "throughput_veh_h", "mean_queue_veh", "load_growth",
            "teleports", "collisions", "signal_violations", "short_all_red", "routes_sha256")


def text(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def write(name, content):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(content, encoding="utf-8", newline="\n")


def cells(study, stage):
    part = study.config[stage]
    return [(p, level, seed) for p in study.patterns for level in part["levels_veh_h"]
            for seed in part["seeds"]]


def jobs_for(study, pairs, workers):
    """Jobs for (setting, cell) pairs, with all routes and design flows in place."""
    routes = prepare(study, list(dict.fromkeys(c for _, c in pairs)), workers)
    shares, code = design_shares(study), (harness_sha(), runner_sha())
    return [make_job(study, s, c, routes["{}_{:05d}/seed_{:04d}".format(*c)], shares, code)
            for s, c in pairs]


def finish(rows, errors, label):
    for error in errors:
        print("FAILED", error, file=sys.stderr)
    done = sum(r is not None for r in rows)
    print(f"{label}: {done}/{len(rows)} runs, {len(errors)} failed", flush=True)
    return done == len(rows)


def check(study, args):
    with S8_RUNS.open(encoding="utf-8", newline="") as stream:
        published = {(r["controller"], r["pattern"], int(r["level_veh_h"]), int(r["seed"])): r
                     for r in csv.DictReader(stream)}
    manifest = json.loads((ROOT / "research/results/s8/manifest.json").read_text(encoding="utf-8"))
    if sha(S8_RUNS) != manifest["runs_csv_sha256"]:
        raise ValueError("local S8 runs differ from the published hash")
    grid = [(p, level, 201) for p in study.patterns for level in (1000, 1500, 2000, 2500, 3000)]
    pairs = [(st.s8_setting(f), c) for f in st.FAMILIES for c in grid]
    rows, errors = run_batch(jobs_for(study, pairs, args.workers), args.workers, args.budget_s)
    if not finish(rows, errors, "check"):
        return
    bad = [(r["setting"], r["demand"], k) for r, (s, c) in zip(rows, pairs) for k in COMPARED
           if str(r[k]) != published[(s.family, *c)][k]]
    if bad:
        raise ValueError(f"in-process runner differs from S8: {bad[:5]}")
    write("equivalence.json", json.dumps({
        "compared_runs": len(rows), "metrics": list(COMPARED), "mismatches": 0, "seed": 201,
        "harness_sha256": harness_sha(), "runner_sha256": runner_sha(),
        "s8_runs_sha256": manifest["runs_csv_sha256"]}, indent=2) + "\n")
    print(f"complete: all {len(rows)} runs equal the published S8 metrics")


def require_equivalence():
    path = OUT / "equivalence.json"
    if not path.is_file() or json.loads(path.read_text(encoding="utf-8"))["runner_sha256"] != runner_sha():
        raise ValueError("run the check step first: the runner changed or was never checked")


def pilot(study, args):
    require_equivalence()
    grid = [s for f in st.FAMILIES for s in st.expand(f, study.config["grids"][f])]
    everything = [(s, c) for s in grid for c in cells(study, "development")]
    pairs = everything[:: len(everything) // 20][:20]
    jobs = jobs_for(study, pairs, args.workers)
    started = time.monotonic()
    rows, errors = run_batch(jobs, args.workers)
    spent = time.monotonic() - started
    if finish(rows, errors, "pilot"):
        print(f"complete: {spent:.0f} s for 20 runs with {args.workers} workers. Projected "
              f"{len(everything)} runs: {spent * len(everything) / 20 / 3600:.2f} h")


def development(study, args):
    require_equivalence()
    grid_cells, deadline = cells(study, "development"), time.monotonic() + args.budget_s
    selection, every = {}, []
    for family in st.FAMILIES:
        axes = {a: list(v) for a, v in study.config["grids"][family].items()}
        rounds, history = {}, []
        while True:
            options = st.expand(family, axes)
            pairs = [(s, c) for s in options for c in grid_cells]
            left = max(0.0, deadline - time.monotonic())
            rows, errors = run_batch(jobs_for(study, pairs, args.workers), args.workers, left)
            if not finish(rows, errors, f"{family} {axes}"):
                return
            check_pairing(rows)
            chosen = st.best(options, rows)
            wider, status = st.next_axes(chosen, axes, study.config["extensions"], rounds)
            history.append({"axes": {a: list(v) for a, v in axes.items()}, "selected": chosen.id,
                            "status": status})
            if "extend" not in status.values():
                break
            for axis, value in status.items():
                rounds[axis] = rounds.get(axis, 0) + (value == "extend")
            axes = wider
        cell_best = {}
        for pattern in study.patterns:
            for level in study.config["development"]["levels_veh_h"]:
                subset = [r for r in rows if (r["pattern"], r["level_veh_h"]) == (pattern, level)]
                winner = st.best(options, subset)
                cell_best[f"{pattern}_{level:05d}"] = {
                    "setting": winner.id, "values": dict(winner.values),
                    "edges": st.edges(winner, axes)}
        selection[family] = {"global": {"setting": chosen.id, "values": dict(chosen.values)},
                             "status": status, "per_cell": cell_best, "history": history}
        every.extend(rows)
    write("development.csv", text(every))
    write("selection.json", json.dumps({
        "label": "simulated; SYNTHETIC uncalibrated demand; development seeds only",
        "development_sha256": sha(OUT / "development.csv"), "runs": len(every),
        "harness_sha256": harness_sha(), "runner_sha256": runner_sha(),
        "families": selection}, indent=2) + "\n")
    print("complete: development and selection written")
    for family, item in selection.items():
        print(family, item["global"]["setting"], item["status"])


def plateau(study, args):
    """Development delay beyond the accepted edges. Nothing is selected from it."""
    require_equivalence()
    pairs = [(st.make(f, v), c) for f, values in study.config["plateau"].items() for v in values
             for c in cells(study, "development")]
    rows, errors = run_batch(jobs_for(study, pairs, args.workers), args.workers, args.budget_s)
    if finish(rows, errors, "plateau"):
        check_pairing(rows)
        write("plateau.csv", text(rows))
        print("complete: plateau written")


def confirmation_pairs(study, selection):
    """Unique (setting, cell) pairs over the three rules, and which rules use each."""
    levels = study.config["development"]["levels_veh_h"]
    uses = {}
    for family in st.FAMILIES:
        item = selection["families"][family]
        for cell in cells(study, "confirmation"):
            rules = {"s8": st.s8_setting(family), "global": st.make(family, item["global"]["values"])}
            if cell[1] in levels:
                rules["per_cell"] = st.make(
                    family, item["per_cell"][f"{cell[0]}_{cell[1]:05d}"]["values"])
            for rule, setting in rules.items():
                uses.setdefault((setting, cell), []).append(rule)
    return uses


def confirmation(study, args):
    require_equivalence()
    selection = json.loads((OUT / "selection.json").read_text(encoding="utf-8"))
    if selection["development_sha256"] != sha(OUT / "development.csv"):
        raise ValueError("the selection does not belong to the development table")
    accepted = study.config["accepted_edges"]
    stuck = {f: x["status"] for f, x in selection["families"].items()
             if {a for a, v in x["status"].items() if v == "unresolved"} - set(accepted.get(f, []))}
    if stuck:
        raise ValueError(f"stop: best value still on a range edge after two extensions: {stuck}")
    uses = confirmation_pairs(study, selection)
    rows, errors = run_batch(jobs_for(study, list(uses), args.workers), args.workers, args.budget_s)
    if not finish(rows, errors, "confirmation"):
        return
    check_pairing(rows)
    write("confirmation.csv", text([dict(r, rules="+".join(u)) for r, u in zip(rows, uses.values())]))
    print("complete: confirmation written")


def main():
    steps = dict(check=check, pilot=pilot, development=development, plateau=plateau,
                 confirmation=confirmation)
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=steps)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget-s", type=float, default=1e9,
                        help="start no new run after this many seconds")
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    steps[args.step](load_study("r1"), args)


if __name__ == "__main__":
    main()
