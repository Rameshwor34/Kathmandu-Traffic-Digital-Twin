"""Create a compact author-review package from a fixed allowlist. No private files."""

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PAPER = "research/paper"
STUDY = "research/results/robustness/mix_confirmation"
PLOT_INPUTS = [
    "scripts/plot_robustness.py",
    "research/results/s8/summary.csv",
    *(
        f"research/results/robustness/{name}.csv"
        for name in ("r1/confirmation", "r2/leaders", "r2/arms", "r3/arms")
    ),
]
FILES = [
    *(
        f"{PAPER}/{name}"
        for name in (
            "draft.tex",
            "draft.pdf",
            "claims.csv",
            "information.tex",
            "information.pdf",
            "information_claims.csv",
            "highlights.txt",
            "author_review.md",
        )
    ),
    *PLOT_INPUTS,
    *(
        "research/results/robustness/clearance/" + name
        for name in (
            "plan.md", "README.md", "preflight.csv", "template.json", "inputs.json", "cologne.csv",
            "cologne_trips.csv", "development.csv", "stage_audit.csv", "kathmandu.csv",
            "kathmandu_trips.csv", "interventions.csv", "events.csv", "tuning.csv",
            "decisions.csv", "held.csv", "thresholds.csv", "bounds.csv", "residuals.csv",
            "quality.csv", "curve.csv", "uncapped.csv", "claims.csv",
        )
    ),
    "scripts/margin_model.py", "scripts/analyse_margin.py", "scripts/plot_margin.py",
    "scripts/forecast_errors.py",
    "tests/test_robustness/test_analyse_margin.py",
    "tests/test_robustness/test_forecast_errors.py",
    *("research/results/robustness/margin/" + name for name in (
        "README.md", "plan.md", "NOTICE.md", "count_errors.csv", "development.csv", "choice.json",
        "confirmation.csv", "summary.json", "margin.png")),
    "scripts/analyse_open.py", "scripts/plot_open.py",
    "research/results/robustness/r2/draws_medium.csv", "research/results/robustness/r2/draws_high.csv",
    *("research/results/robustness/open/" + name for name in (
        "README.md", "plan.md", "development.csv", "choice.json", "evaluation.csv", "mix.csv", "officer.csv",
        "second_tune.csv", "second_choice.json", "second_confirm.csv", "second_lower.csv", "sharing.csv",
        "second_pressure_check.json", "summary.json", "open.png")),
    "scripts/analyse_prospective.py",
    "scripts/referee_bounds.py",
    "scripts/review_disclosure.py",
    "scripts/review_horizon.py",
    "scripts/review_classes.py",
    "scripts/review_timing.py",
    "scripts/review_signed_volume.py",
    "tests/test_robustness/test_signed_volume.py",
    "tests/test_robustness/test_review_horizon.py",
    "tests/test_robustness/test_review_classes.py",
    "tests/test_robustness/test_review_timing.py",
    "tests/test_robustness/test_referee_bounds.py",
    "tests/test_robustness/test_disclosure.py",
    "tests/test_robustness/test_prospective.py",
    *("research/results/robustness/prospective/" + name for name in (
        "README.md", "plan.md", "inputs.csv", "runs.csv", "trace.csv",
        "allocation.csv", "scores.csv", "quality.csv", "sensitivity.csv")),
    "scripts/analyse_challenge.py",
    "tests/test_robustness/test_challenge.py",
    *("research/results/robustness/challenge/" + name for name in (
        "README.md", "plan.md", "stopping.md", "inputs.json", "runs.csv", "cologne_exposure.csv",
        "col_diagnostics.csv", "development.csv", "allocation.csv", "choices.csv", "scores.csv",
        "influence.csv", "quality.csv", "references.csv",
    )),
    "scripts/analyse_clearance.py",
    "scripts/plot_clearance.py",
    "tests/test_robustness/test_clearance.py",
    "scripts/review_selection.py",
    "scripts/replay_review.py",
    "scripts/review_decisions.py",
    "scripts/joint_information.py",
    "scripts/analyse_information.py",
    "scripts/partial_repair.py",
    "scripts/review_information.py",
    "scripts/check_information.py",
    "scripts/analyse_follow.py",
    "tests/test_robustness/test_partial_repair.py",
    *("research/results/robustness/information/" + name for name in
      ("partial.md", "partial.csv", "timing.md", "timing.csv", "surface_32.csv", "resco.csv",
       "signed_plan.md", "signed_sample.md", "signed.md", "signed_replay.csv",
       "signed_runs.csv", "signed_summary.csv",
       "information.csv", "sensitivity.csv", "joint.csv", "follow.csv", "follow_summary.csv",
       "service.csv", "gate_options.csv", "limited_gate.csv", "resco_coverage.csv",
       "utd19.md", "utd19.csv", "utd19_zero.csv", "forecast.json")),
    "scripts/review_robustness.py",
    "tests/test_robustness/test_review_selection.py",
    "research/methodology/robustness.md",
    "research/methodology/realism.md",
    "research/evidence/capacity_check.csv",
    "research/evidence/kathmandu_saturation_flow.csv",
    *(
        f"{PAPER}/review/{name}"
        for name in (
            "README.md", "critical_review.md", "sources.json", "selection_inputs.json",
            "referee_report.md", "disclosure.md", "disclosure.csv", "mean_control.csv",
            "signs.csv", "separation.csv",
            "classes.md", "classes.csv", "class_summary.csv",
            "horizon.md", "horizon_runs.csv", "horizon_pairs.csv", "horizon_scores.csv",
            "horizon_conflicts.csv",
            "block_value.csv", "capacity.csv", "completion.csv", "confirmation.csv",
            "gaps.csv", "leaders.csv", "quality.csv", "risk.csv", "weighting.csv",
            "held_out.csv", "intervals.csv", "pooled.csv", "replays.csv", "residual.csv", "tuning.csv",
        )
    ),
    *(
        f"research/results/robustness/{name}"
        for name in (
            "r1/development.csv", "r1/selection.json", "r1/plateau.csv", "r1/primary.csv",
            "r3/discharge.csv", "r3/sublane_diagnosis.csv", "information/gate_confirm.csv",
            "r3/imagery_copy.json", "r3/imagery_settings.json",
        )
    ),
    *(
        f"research/results/robustness/r3/runs_{name}.csv"
        for name in (
            "detect10", "detect20", "detect40", "actuated10", "actuated20", "actuated40",
            "step05", "widths", "choose", "retuned", "apart", "wide", "imagery",
        )
    ),
    *(
        f"research/results/robustness/{name}.csv"
        for tier in ("low", "medium", "high")
        for name in (
            f"r2/runs_{tier}", f"r2/draws_{tier}", f"r2_missed/runs_10_{tier}",
            f"r2_missed/runs_20_{tier}", f"r3_regret/runs_{tier}", f"information/runs_{tier}_32",
        )
    ),
    *(
        f"{STUDY}/{name}"
        for name in (
            "plan.md",
            "README.md",
            "runs.csv",
            "routes.csv",
            "external.csv",
            "external_no_timeout.csv",
            "inputs.json",
            "contrasts.csv",
            "blocks.csv",
            "screens.csv",
            "claims.csv",
        )
    ),
    "scripts/analyse_mix_confirmation.py",
    "research/results/robustness/information/surface_32.png",
]


def package(target):
    if target.exists():
        raise FileExistsError(target)
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    data = {}
    for name in FILES:
        path = ROOT / name
        committed = subprocess.check_output(
            ["git", "show", revision + ":" + name], cwd=ROOT
        )
        current = path.read_bytes()
        if path.suffix not in (".pdf", ".png"):
            current = current.replace(b"\r\n", b"\n")
        if current != committed:
            raise ValueError("local changes in " + name)
        data[name] = committed
    # Generated figures are ignored by Git. Regenerate from the selected revision
    # in isolation so unrelated local outputs cannot enter the archive.
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for name in (*PLOT_INPUTS, "scripts/plot_clearance.py",
                     "research/results/robustness/clearance/curve.csv",
                     "research/results/robustness/clearance/residuals.csv"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data[name])
        subprocess.run([sys.executable, PLOT_INPUTS[0]], cwd=root, check=True)
        subprocess.run([sys.executable, "scripts/plot_clearance.py"], cwd=root, check=True)
        for i in (8, 14, 15, 16, 17):
            name = f"research/figures/out/F{i}.pdf"
            data[name] = (root / name).read_bytes()
    data["READ-ME.txt"] = (
        "KTDT | working papers for author review\n"
        f"Source https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/tree/{revision}\n"
        "Open research/paper/draft.pdf and research/paper/author_review.md.\n"
        "Start with research/paper/review/referee_report.md. Human review is outstanding.\n"
        "UTD19 derived tables and attribution: research/results/robustness/information/utd19.md.\n"
        "Offline checks from this directory (Python 3.11+ and NumPy):\n"
        "  python scripts/referee_bounds.py  (pairwise bounds, mean rule and sign tests)\n"
        "  python scripts/review_disclosure.py  (post hoc individual run replays)\n"
        "  python scripts/review_horizon.py  (elapsed time and paired outcomes)\n"
        "  python scripts/review_classes.py  (delay by vehicle type)\n"
        "  python scripts/review_timing.py  (green times and miss-rate labels)\n"
        "  python scripts/review_signed_volume.py  (216 fully matched schedules)\n"
        "  python scripts/review_information.py  (21 supplement records)\n"
        "  python scripts/partial_repair.py  (supplement page 6, including all external splits)\n"
        "  python scripts/analyse_prospective.py  (fresh-schedule stopping decision and audit)\n"
        "  python scripts/analyse_challenge.py  (timeout, pressure and stopping tests)\n"
        "  python scripts/analyse_clearance.py  (two horizons and eight-signal transfer)\n"
        "  python -m pytest -q tests/test_robustness/test_clearance.py   (also needs pytest)\n"
        "  python scripts/review_selection.py   (post hoc choices and incomplete-trip bounds)\n"
        "  python scripts/review_decisions.py   (prior review tables)\n"
        "  python scripts/review_robustness.py  (C036-C073)\n"
        "  python -m pytest -q tests/test_robustness/test_review_selection.py   (also needs pytest)\n"
        "From this folder run python scripts/analyse_mix_confirmation.py --check (Python 3.11+, NumPy).\n"
        "This verifies the fleet study from its 1,024 simulation records.\n"
        "Some document links refer to the full repository. Replaying SUMO (including replay_review.py),\n"
        "checking source XML and rebuilding controller plans require the repository and additional inputs.\n"
        "Regenerate the five charts with python scripts/plot_robustness.py and python scripts/plot_clearance.py (NumPy and Matplotlib).\n"
        "For the manuscripts, run pdflatex -halt-on-error draft.tex and pdflatex -halt-on-error information.tex from research/paper.\n"
    ).encode()
    data["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(blob).hexdigest()}  {name}\n"
        for name, blob in sorted(data.items())
    ).encode()
    with ZipFile(target, "x") as archive:
        for name, blob in sorted(data.items()):
            archive.writestr(ZipInfo(name), blob, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        if archive.testzip() or any(archive.read(n) != d for n, d in data.items()):
            raise ValueError("failed archive verification")
    print(len(data), "files verified", revision)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    package(p.parse_args().output)
