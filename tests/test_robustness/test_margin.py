import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import margin_model as model  # noqa: E402
import run_margin as study  # noqa: E402

from traffic_twin.experiments.webster import Link, plan, stage_flow_ratios  # noqa: E402

LINKS = [Link("n", 0, "s"), Link("n", 0, "e"), Link("e", 0, "w"), Link("e", 1, "w")]
STAGES = ["GGrr", "rrGG"]
FLOW = [["j", "n", "s", 420.0], ["j", "n", "e", 90.0], ["j", "e", "w", 610.0]]


def ratios(factor, saturation=1200.0):
    return stage_flow_ratios(LINKS, STAGES, study.scaled(FLOW, factor)["j"],
                             saturation_flow=saturation, permitted_factor=0.5)


@pytest.mark.parametrize("k", study.GRID)
def test_more_planned_traffic_is_the_same_as_less_assumed_capacity(k):
    assert ratios(k) == pytest.approx(ratios(1.0, 1200.0 / k), rel=1e-12)


def test_ceiling_keeps_the_green_shares():
    timing = dict(clearance_s=5, min_green_s=6, max_cycle_s=90)
    top = plan(ratios(study.CEILING), **timing)
    assert top.cycle_s == 90 and top.oversaturated
    assert top.greens_s == plan(ratios(3.2), **timing).greens_s


def test_expected_delay_of_a_line_and_of_a_bend():
    line = [math.log(k) for k in study.GRID]
    assert model.expected(line, 1.0, 0.0) == pytest.approx(0.0)
    assert model.expected(line, 1.1, 0.05) == pytest.approx(math.log(1.1), abs=1e-3)
    bend = [max(0.0, -math.log(k)) for k in study.GRID]  # only too little traffic costs
    assert model.expected(bend, 1.0, 0.2) == pytest.approx(0.2 / math.sqrt(2 * math.pi), abs=2e-3)
    assert model.expected(bend, 1.5, 0.2) < model.expected(bend, 1.0, 0.2)


def test_count_errors_are_repeatable_and_have_the_asked_spread():
    model = dict(common_sd=0.1, own_sd=0.2)
    assert study.count_error(5, 4, model) == study.count_error(5, 4, model)
    shared = [math.log(study.count_error(s, 1, model)[0]) for s in range(4000)]
    own = [math.log(study.count_error(s, 1, model)[1][0]) for s in range(4000)]
    assert sum(shared) / 4000 == pytest.approx(0, abs=0.01)
    assert (sum(x * x for x in shared) / 4000) ** 0.5 == pytest.approx(0.1, abs=0.01)
    assert (sum(x * x for x in own) / 4000) ** 0.5 == pytest.approx(0.2, abs=0.01)
