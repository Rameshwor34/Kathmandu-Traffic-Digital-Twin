from pathlib import Path

import pytest


@pytest.fixture
def analysis(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import analyse_s9
    return analyse_s9


def test_step_boundary_repeat_and_end_warning(analysis):
    lines = [f"Warning: Teleporting vehicle 'a'; waited too long (wrong lane), "
             f"lane=':j_0_1', time={t}.00." for t in [599, 600, 1200, 2399, 2400]]
    lines.append("Warning: Vehicle 'a' ends teleporting on edge 'a', time=888.00.")
    assert list(analysis.starts("\n".join(lines), (600, 2400))) == [
        ("wrong lane", ":j_0_1", i, "a") for i in range(3)]
    with pytest.raises(ValueError, match="unrecognized"):
        list(analysis.starts("Teleporting vehicle 'a'; unknown", (600, 2400)))


def test_leave_one_out_reranks_and_paired_interval(analysis):
    rows = []
    for seed in analysis.SEEDS:
        for name in ["a", "b"]:
            base = 10 if name == "b" else (30 if seed == 201 else 9)
            row = dict(pattern="balanced", level_veh_h=3000, controller=name, seed=seed, teleports=0)
            for field in analysis.OUTCOMES:
                row["base_" + field] = base
                row["off_" + field] = base + (2 if name == "a" else 0)
            rows.append(row)
    first, second = analysis.summarize(rows[::-1])
    assert first["delta_low"] == first["delta_high"] == 2
    assert first["base_loo_first"] == 1 and first["off_loo_first"] == 0
    assert second["base_rank"] == 1 and second["off_loo_first"] == 12
    with pytest.raises(ValueError, match="incomplete"):
        analysis.summarize(rows[:-1])
