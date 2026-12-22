"""R2 sampling and nested analysis, with hand-worked cases."""
import numpy as np
import pytest

pytest.importorskip("networkx")
from traffic_twin.robustness import analysis_r2 as an  # noqa: E402
from traffic_twin.robustness import draws as dr  # noqa: E402

MIX = {"a": 0.45, "b": 0.25, "c": 0.10, "d": 0.10, "e": 0.10}


@pytest.mark.parametrize("p,shape,expected", [
    # Closed forms: exponential for shape 1, half chi-square quantiles for 0.5 and 5.
    (0.5, 1, 0.6931471805599453), (0.95, 0.5, 1.9207294103470306), (0.05, 5, 1.9701495680595373),
    (0.975, 5, 10.241588675354015)])
def test_gamma_quantiles(p, shape, expected):
    assert dr.gamma_quantile(p, shape) == pytest.approx(expected, rel=1e-9)


def test_each_half_is_a_latin_hypercube_and_repeatable():
    cube = dr.latin_hypercube(602, 18)
    assert cube.shape == (32, 18) and np.array_equal(cube, dr.latin_hypercube(602, 18))
    for half in (cube[:16], cube[16:]):
        assert (np.sort((half * 16).astype(int), axis=0) == np.arange(16)[:, None]).all()


@pytest.mark.parametrize("cv,concentration", [(0.1, 899), (0.2, 224), (0.3, 99)])
def test_draws_have_the_intended_moments(cv, concentration):
    u = dr.latin_hypercube(1, 6, blocks=1, size=600)
    volume = np.array([dr.lognormal(x, cv) for x in u[:, 0]])
    shares = np.array([dr.dirichlet(x, list(MIX.values()), concentration) for x in u[:, 1:]])
    assert volume.mean() == pytest.approx(1, abs=4e-3)
    assert volume.std() == pytest.approx(cv, rel=0.08)
    assert np.allclose(shares.sum(axis=1), 1)
    assert shares.mean(axis=0) == pytest.approx(list(MIX.values()), abs=4e-3)
    assert shares[:, 2].std() / 0.10 == pytest.approx(cv, rel=0.08)


def test_tiny_shares_and_pattern_multipliers():
    u = [0.01, 0.5, 0.99]
    assert sum(dr.dirichlet(u, [0.002, 0.498, 0.5], 24)) == pytest.approx(1)
    pattern = dr.OdPattern("x", {"n-s": 3.0})
    out = dr.drawn_pattern("y", pattern, {"n-s": 0.5, "s-n": 0.5}, {"n-s": 0.25, "s-n": 0.75})
    assert out.multipliers == {"n-s": 1.5, "s-n": 1.5}


def test_divergence_bounds():
    assert dr.jensen_shannon([0.5, 0.5], [0.5, 0.5]) == 0
    assert dr.jensen_shannon([1, 0], [0, 1]) == pytest.approx(1)


def test_wilson_rule_needs_31_of_32():
    assert an.wilson_low(30 / 32, 32) < 0.80 <= an.wilson_low(31 / 32, 32)


def test_regret_and_ties():
    delay = np.array([[1.0, 3.0, 1.0], [5.0, 2.0, 4.0]])
    assert an.best_share(delay).tolist() == [[0.5, 0, 0.5], [0, 1, 0]]
    assert an.regret(delay).tolist() == [[0, 2, 0], [3, 0, 2]]


def test_split_seed_regret_by_hand():
    # Seed 0 picks arm 0, scored 4 on seed 1. Seed 1 picks arm 1, scored 3 on seed 0.
    cube = np.array([[[1.0, 4.0], [3.0, 2.0]]])
    assert an.split_regret(cube).tolist() == [[(0 - 2) / 2, (-2 + 0) / 2]]


def test_nested_variance_by_hand():
    # Draw means 1, 3, 5 have variance 4. Within variance is 2. Between = 4 - 2 / 2.
    assert an.components(np.array([[0, 2], [2, 4], [4, 6]], dtype=float)) == (3, 2)


def fixture(winner=20.0):
    base = dict(fixed_time=90, coordinated=80, actuated=winner, max_pressure=30, webster_nominal=60,
                webster_informed=50)
    rows = [dict(tier="medium", pattern="p", level_veh_h=1500, draw=d, replicate=s, arm=a,
                 mean_delay_s=v + d + s) for d in range(32) for s in (0, 1) for a, v in base.items()]
    draws = [dict(tier="medium", pattern="p", level_veh_h=1500, draw=d, js_divergence=d / 100,
                  volume_ratio=1 + d / 100, one_minus_ssim=d / 50) for d in range(32)]
    nominal = {("p", 1500): dict(fixed_time=9, coordinated=8, webster=6, actuated=2, max_pressure=3)}
    return rows, draws, nominal


def test_clear_leader_is_robust_and_misinformation_is_measured():
    out = an.analyse(*fixture(), 32)
    lead = out["leaders"][0]
    assert (lead["leader"], lead["p_best"], lead["robust"], lead["regret_mean_s"]) == ("actuated", 1, "yes", 0)
    assert lead["mean_tau_b_to_nominal"] == 1 and lead["draws_with_nominal_order"] == 32
    assert out["information"][0]["misinformation_cost_s"] == 10
    assert all(a["regret_s"] >= 0 for a in out["arms"])
    # Draw effects cancel in a paired difference.
    assert next(v for v in out["variance"] if " - " in v["quantity"])["draw_variance"] == 0


def test_missing_runs_are_rejected():
    rows, draws, nominal = fixture()
    with pytest.raises(ValueError, match="missing"):
        an.analyse(rows[1:], draws, nominal, 32)


@pytest.mark.requires_sumo
def test_informed_flows_equal_the_frozen_function_and_nominal_webster_is_blind(tmp_path):
    from pathlib import Path

    from traffic_twin.experiments.demand import expected_movement_flow
    from traffic_twin.experiments.subnet import find_gateways
    from traffic_twin.robustness import batch
    from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX
    from traffic_twin.sumo.net_audit import parse_sumo_net

    if not (batch.NET.is_file() and batch.PARENT.is_file()):
        pytest.skip("local networks not available")
    study = batch.load_study("r1")
    net, signals, _ = batch.network(study.plan.corridor)
    gates = find_gateways(parse_sumo_net(batch.PARENT), net, list(study.plan.gateway_weight))
    pattern, weight = study.patterns["to_centre"], study.plan.gateway_weight
    frozen = expected_movement_flow(batch.NET, net, gates, pattern, weight, signals, tmp_path / "a.rou.xml")
    ours = dr.design_flows(batch.NET, net, gates, pattern, weight, signals, tmp_path / "b.rou.xml", DEFAULT_MIX)
    assert ours == frozen
    # An unchanged draw reproduces the nominal side shares.
    nominal = dr.side_shares(net, gates, pattern, weight)
    same = dr.drawn_pattern("same", pattern, nominal, nominal)
    assert dr.side_shares(net, gates, same, weight) == pytest.approx(nominal)

    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import json

    import run_r2
    folder = tmp_path / "d00"
    folder.mkdir()
    flows = {s: [[a, b, 2 * v] for (a, b), v in m.items()] for s, m in frozen.items()}
    (folder / "ready.json").write_text(json.dumps({"routes": {"601": "x", "602": "y"}, "flows": flows}))
    item = dict(tier="t", pattern="to_centre", level=1500, draw=0, name="n", seeds=[601, 602],
                folder=str(folder), volume=1.5)
    from traffic_twin.robustness import settings as st
    jobs = run_r2.jobs_for(study, [item], {f: st.s8_setting(f) for f in st.FAMILIES},
                           {"to_centre": frozen}, ("h", "r"))
    assert len(jobs) == 12
    for job, head in jobs:
        if head["arm"].startswith("webster"):
            scale = 1500 * (3.0 if head["arm"] == "webster_informed" else 1.0)
            assert job["flow"] == {s: {m: pytest.approx(v * scale) for m, v in x.items()}
                                   for s, x in frozen.items()}


def test_published_r2_tables_rebuild(monkeypatch):
    import sys
    from pathlib import Path
    monkeypatch.setattr(sys, "path", [str(Path(__file__).resolve().parents[2] / "scripts"), *sys.path])
    import analyse_r2
    for name, content in analyse_r2.tables().items():
        assert (analyse_r2.OUT / name).read_text(encoding="utf-8") == content
