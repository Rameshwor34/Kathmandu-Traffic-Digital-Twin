import pytest
import yaml

from traffic_twin.experiments.plan import load_plan
from traffic_twin.study import METRICS, SEEDS, TUNING, select, validate_rows


@pytest.fixture
def batch():
    plan = load_plan(TUNING)
    rows = [dict(controller=r.controller.name, pattern=r.pattern.name, level_veh_h=r.level,
                 seed=r.seed, routes_sha256=r.demand_id, signal_violations=0, short_all_red=0,
                 load_growth=1, teleports=0, collisions=0, unfinished=0, never_inserted=0,
                 **{key: "1.000" for key in METRICS}) for r in plan.runs]
    return plan, rows


def test_frozen_selection_and_ties(batch, tmp_path):
    plan, rows = batch
    assert len(rows) == 180
    rows[0]["mean_delay_s"] = "1.001"
    validate_rows(plan, rows)
    config = yaml.safe_load(TUNING.read_text(encoding="utf-8"))
    sweep = select(config, rows[::-1])
    assert [c["selected_candidate"] for c in sweep["controllers"]] == [
        "fixed_short", "wave_70", "webster_1800", "gap_3", "mp_5"]
    path = tmp_path / "plan.yaml"
    path.write_text(yaml.safe_dump(sweep), encoding="utf-8")
    assert len(load_plan(path).runs) == 900
    with pytest.raises(ValueError, match="overlap"):
        select({**config, "seeds": SEEDS}, rows)
    with pytest.raises(ValueError, match="three distinct"):
        select({**config, "controllers": config["controllers"][1:]}, rows)


def test_incomplete_and_duplicate(batch):
    plan, rows = batch
    with pytest.raises(ValueError, match="missing"):
        validate_rows(plan, rows[:-1])
    with pytest.raises(ValueError, match="duplicate"):
        validate_rows(plan, rows + rows[:1])


@pytest.mark.parametrize("key,value", [
    ("routes_sha256", "different"), ("level_veh_h", 999), ("mean_delay_s", "nan"),
    ("signal_violations", 1), ("short_all_red", 1), ("mean_queue_veh", "-1"),
])
def test_bad_pair(batch, key, value):
    plan, rows = batch
    rows[1][key] = value
    with pytest.raises(ValueError):
        validate_rows(plan, rows)
