"""R1 grids, extension rule, selection and frozen inputs."""
import json
from pathlib import Path

import pytest
import yaml

from traffic_twin.robustness import settings as st

ROOT = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((ROOT / "configs/robustness/r1.yaml").read_text(encoding="utf-8"))
EXT = CONFIG["extensions"]


def rows(settings, delays):
    return [dict(setting=s.id, demand=f"d{i}", mean_delay_s=v)
            for s, series in zip(settings, delays) for i, v in enumerate(series)]


def test_grid_sizes_match_the_protocol():
    sizes = {f: len(st.expand(f, CONFIG["grids"][f])) for f in st.FAMILIES}
    assert sizes == dict(fixed_time=7, coordinated=7, webster=15, actuated=18, max_pressure=6)
    ids = [s.id for f in st.FAMILIES for s in st.expand(f, CONFIG["grids"][f])]
    assert len(set(ids)) == 53
    # First axis varies slowest.
    assert [s["gap_s"] for s in st.expand("actuated", CONFIG["grids"]["actuated"])[:4]] == [2, 3, 4, 2]


def test_seeds_are_fresh_and_disjoint():
    used = {42, 43, 44, *range(101, 106), *range(201, 213), *range(301, 305), *range(401, 413)}
    dev, conf = set(CONFIG["development"]["seeds"]), set(CONFIG["confirmation"]["seeds"])
    assert dev == set(range(501, 507)) and conf == set(range(511, 531))
    assert not (dev & conf or dev & used or conf & used)


def test_s8_settings_reproduce_the_frozen_parameters():
    sweep = yaml.safe_load((ROOT / CONFIG["base"]).read_text(encoding="utf-8"))
    for item in sweep["controllers"]:
        parameters, green = st.s8_setting(item["kind"]).controller(item["parameters"], 6, 60)
        assert parameters == item["parameters"] and green == 60


def test_only_the_tuned_values_change():
    frozen = {"max_gap_s": 3, "detector_gap_s": 2}
    parameters, green = st.make("actuated", {"max_green_s": 15, "gap_s": 4}).controller(frozen, 6, 60)
    assert parameters == {"max_gap_s": 4, "detector_gap_s": 2} and green == 15
    assert frozen == {"max_gap_s": 3, "detector_gap_s": 2}
    with pytest.raises(ValueError, match="below the minimum"):
        st.make("actuated", {"max_green_s": 5, "gap_s": 3}).controller(frozen, 6, 60)


def test_selection_uses_totals_and_breaks_ties_by_order():
    a, b, c = st.expand("max_pressure", {"interval_s": [5, 10, 15]})
    assert st.best([a, b, c], rows([a, b, c], [[10, 30], [20, 10], [5, 25]])) == b
    assert st.best([a, b, c], rows([c, b, a], [[5, 25], [20, 10], [10, 20]])) == a
    with pytest.raises(ValueError, match="same demands"):
        st.best([a, b], rows([a, b], [[1, 2], [1]]))


def test_extension_walks_outwards_and_stops():
    axes, rounds = {"interval_s": [5, 10, 40]}, {}
    top = st.make("max_pressure", {"interval_s": 40})
    wider, status = st.next_axes(top, axes, EXT, rounds)
    assert wider["interval_s"] == [5, 10, 40, 60] and status == {"interval_s": "extend"}
    # The old edge is interior once a worse value lies beyond it.
    assert st.next_axes(top, wider, EXT, {"interval_s": 1})[1] == {"interval_s": "interior"}
    last = st.make("max_pressure", {"interval_s": 90})
    assert st.next_axes(last, {"interval_s": [5, 60, 90]}, EXT, {"interval_s": 2})[1] == {
        "interval_s": "unresolved"}


@pytest.mark.parametrize("family,axis,value,axes", [
    ("fixed_time", "cycle_s", 44, [44, 60]), ("max_pressure", "interval_s", 1, [1, 3, 5]),
    ("actuated", "gap_s", 1, [1, 2, 3])])
def test_physical_limits_are_accepted(family, axis, value, axes):
    _, status = st.next_axes(st.make(family, {axis: value}), {axis: axes}, EXT, {axis: 2})
    assert status == {axis: "limit"}


def test_frozen_code_and_equivalence_record():
    pytest.importorskip("networkx")
    from traffic_twin.robustness import batch
    # The S9 harness must stay byte-identical, or S8 and S9 lose their provenance.
    s9 = json.loads((ROOT / "research/results/s9/manifest.json").read_text(encoding="utf-8"))
    assert batch.harness_sha() == CONFIG["harness_sha256"] == s9["harness_sha256"]
    record = json.loads((ROOT / "research/results/robustness/r1/equivalence.json").read_text())
    assert record["mismatches"] == 0 and record["compared_runs"] == 75
    assert record["runner_sha256"] == batch.runner_sha()


def test_pairing_check_rejects_bad_batches():
    pytest.importorskip("networkx")
    from traffic_twin.robustness.batch import check_pairing
    good = dict(setting="a", demand="d1", routes_sha256="x", signal_violations=0, short_all_red=0,
                finished=8, unfinished=1, never_inserted=1, cohort=10)
    check_pairing([good, {**good, "setting": "b"}])
    for change, message in ((dict(routes_sha256="y"), "unpaired"), (dict(short_all_red=1), "unsafe"),
                            (dict(finished=7), "lost"), (dict(demand="d2"), "share")):
        with pytest.raises(ValueError, match=message):
            check_pairing([good, {**good, "setting": "b", **change}])
