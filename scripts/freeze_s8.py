"""Freeze S8 candidates from a complete tuning batch before evaluation."""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from traffic_twin.study import SWEEP, frozen_plan  # noqa: E402


def main():
    plan = frozen_plan()
    if SWEEP.exists() and yaml.safe_load(SWEEP.read_text(encoding="utf-8")) != plan:
        raise ValueError("existing frozen plan differs from tuning results")
    if not SWEEP.exists():
        SWEEP.write_text(yaml.safe_dump(plan, sort_keys=False), encoding="utf-8", newline="\n")
    print("Frozen:", ", ".join(c["selected_candidate"] for c in plan["controllers"]))


if __name__ == "__main__":
    main()
