"""R1 analysis on small synthetic fixtures with hand-worked answers."""
import pytest

from traffic_twin.robustness.analysis_r1 import confirm, reversals

FAMILIES = ("fixed_time", "coordinated", "webster", "actuated", "max_pressure")
SEEDS = list(range(1, 9))


def run(family, setting, pattern, level, seed, delay, rules="s8+global+per_cell"):
    return dict(family=family, setting=setting, pattern=pattern, level_veh_h=level, seed=seed,
                demand=f"{pattern}_{level}_{seed}", mean_delay_s=delay, load_growth=1.0, teleports=0,
                collisions=0, unfinished=0, never_inserted=0, cohort=10, rules=rules)


def fixture(actuated=30.0):
    base = dict(fixed_time=90, coordinated=80, webster=50, actuated=actuated, max_pressure=40)
    return [run(f, f, "balanced", level, s, base[f] + s) for level in (2500, 3000)
            for f in FAMILIES for s in SEEDS]


def s8(sign):
    return [dict(pattern="balanced", level_veh_h=level, metric="mean_delay_s", first="actuated",
                 second="max_pressure", mean=sign) for level in (2500, 3000)]


def test_consistent_difference_is_significant_and_keeps_the_s8_sign():
    out = confirm(fixture(), s8(-1), SEEDS)
    for test in out["primary"]:
        assert (test["mean"], test["low"], test["high"]) == (-10, -10, -10)
        assert test["first_lower_seeds"] == 8
        assert test["p"] == pytest.approx(2 / 2 ** 8)      # every one of 8 signs agrees
        assert test["p_holm"] == pytest.approx(4 / 2 ** 8)  # two tests in this fixture
        assert test["outcome"] == "H1a order survives"
    assert {t["outcome"] for t in confirm(fixture(), s8(1), SEEDS)["primary"]} == {"H1b order reversed"}


def test_s8_sign_respects_the_column_order():
    flipped = [dict(c, first="max_pressure", second="actuated", mean=1) for c in s8(-1)]
    assert all(t["s8_sign"] == -1 for t in confirm(fixture(), flipped, SEEDS)["primary"])


def test_equal_controllers_are_unresolved():
    out = confirm(fixture(actuated=40), s8(-1), SEEDS)
    assert all(t["p"] == 1 and t["outcome"] == "unresolved" for t in out["primary"])


def test_gain_and_rank_of_a_retuned_family():
    rows = [dict(r, rules="global+per_cell") if r["family"] == "webster" else r for r in fixture()]
    rows += [run("webster", "old", "balanced", level, s, 60 + s, "s8")
             for level in (2500, 3000) for s in SEEDS]
    out = confirm(rows, s8(-1), SEEDS)
    gain = {g["family"]: g for g in out["gains"] if g["level_veh_h"] == 2500}
    assert gain["webster"]["gain_mean"] == 10 and gain["actuated"]["gain_mean"] == 0
    assert gain["webster"]["best_to_second_gap"] == 10
    ranks = {r["family"]: r["rank"] for r in out["summary"]
             if (r["rule"], r["level_veh_h"]) == ("global", 2500)}
    assert ranks == dict(actuated=1, max_pressure=2, webster=3, coordinated=4, fixed_time=5)
    assert all(t["tau_b"] == 1 for t in out["stability"])


def test_missing_or_repeated_seeds_are_rejected():
    with pytest.raises(ValueError, match="incomplete"):
        confirm(fixture()[1:], s8(-1), SEEDS)
    with pytest.raises(ValueError, match="two runs"):
        confirm(fixture() + fixture()[:1], s8(-1), SEEDS)


def test_reversal_share_counts_setting_pairs_from_the_initial_grid_only():
    rows = [run(f, name, "balanced", 1500, 1, d) for f, name, d in (
        ("actuated", "a1", 10), ("actuated", "a2", 30), ("actuated", "extra", 1),
        ("webster", "w1", 20), ("webster", "w2", 30))]
    out = reversals(rows, {"actuated": {"a1", "a2"}, "webster": {"w1", "w2"}})
    # a1 beats both, a2 loses to w1 and ties w2: (2 + 0 + 0.5) / 4.
    assert out == [dict(pattern="balanced", level_veh_h=1500, first="actuated", second="webster",
                        setting_pairs=4, first_lower_share=0.625, reversal_share=0.375)]


def test_published_tables_rebuild_and_keep_every_planned_run(monkeypatch):
    import json
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    monkeypatch.setattr(sys, "path", [str(root / "scripts"), *sys.path])
    import analyse_robustness as script

    for name, content in script.tables().items():
        assert (script.OUT / name).read_text(encoding="utf-8") == content
    rows = script.read(script.OUT / "confirmation.csv")
    assert len(rows) == 3540
    counts = {rule: sum(rule in r["rules"].split("+") for r in rows)
              for rule in ("s8", "global", "per_cell")}
    assert counts == dict(s8=1500, per_cell=900, **{"global": 1500})
    assert not any(int(r["signal_violations"]) or int(r["short_all_red"]) for r in rows)
    # Values beyond the accepted edges were disclosed and never selected.
    chosen = json.loads((script.OUT / "selection.json").read_text(encoding="utf-8"))["families"]
    beyond = {r["setting"] for r in script.read(script.OUT / "plateau.csv")}
    assert len(beyond) == 4 and not beyond & {x["global"]["setting"] for x in chosen.values()}
