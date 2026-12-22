"""Offline checks for the preregistered fallback matrix and its seed-level uncertainty."""
import csv
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def report(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import report_replication
    return report_replication


def test_tables_rebuild_and_are_independent_of_file_order(report):
    rows, events = report.read("runs.csv"), report.read("events.csv")
    assert len(rows) == 72
    summaries, contrasts = report.summarize(rows[::-1], events[::-1])
    for name, table in (("summary.csv", summaries), ("contrasts.csv", contrasts)):
        assert report.csv_text(table) == (report.OUT / name).read_text(encoding="utf-8")
    assert len(contrasts) == 8
    assert sum(bool(c["reduction_supported"]) for c in contrasts) == 1
    for c in contrasts:
        assert c["lower"] + c["tied"] + c["higher"] == (36 if c["group"] == "all" else 12)


def test_replication_has_no_overlap_with_development_routes(report):
    with (report.OUT.parent / "overload_runs.csv").open(encoding="utf-8", newline="") as stream:
        previous = {r["routes_sha256"] for r in csv.DictReader(stream)}
    current = {r["routes_sha256"] for r in report.read("runs.csv")}
    assert len(previous) == 48 and len(current) == 36
    assert current.isdisjoint(previous)


def test_primary_recomputed_independently_from_warning_times(report):
    # Derive paired seed effects directly from warnings, without using the run totals.
    effects = np.zeros(12)
    for event in report.read("events.csv"):
        if 600 <= float(event["time_s"]) < 2400:
            effects[int(event["demand"][-4:]) - 401] += 1 if event["policy"] == "fallback" else -1
    indices = np.random.default_rng(1821).integers(0, 12, size=(10000, 12))
    low, high = np.percentile(effects[indices].sum(axis=1) / 36, [2.5, 97.5])
    primary = next(c for c in report.read("contrasts.csv")
                   if c["group"] == "all" and c["metric"] == "teleports")
    assert float(primary["fallback_minus_bounded"]) == pytest.approx(effects.sum() / 36, abs=1e-6)
    assert float(primary["low"]) == pytest.approx(low, abs=1e-6)
    assert float(primary["high"]) == pytest.approx(high, abs=1e-6)
    assert primary["reduction_supported"] == ("yes" if high < 0 else "no")


def test_pattern_cancellation_is_preserved_in_every_resample(report):
    assert report.paired_interval(np.tile([-2, 0, 2], (12, 1))) == (0, 0, 0)


def test_incomplete_or_unpaired_data_are_rejected(report):
    rows, events = report.read("runs.csv"), report.read("events.csv")
    for wrong in (rows[1:], rows + rows[:1], [rows[0], *rows[:-1]]):
        with pytest.raises(ValueError, match="one run"):
            report.validate(wrong, events)
    for key, value in (("routes_sha256", "0" * 64), ("cohort", "0"), ("mean_delay_s", "nan")):
        with pytest.raises(ValueError):
            report.validate([{**rows[0], key: value}, *rows[1:]], events)


def test_warning_corruption_is_rejected(report):
    rows, events = report.read("runs.csv"), report.read("events.csv")
    first = events[0]
    with pytest.raises(ValueError, match="unreconciled"):
        report.validate(rows, events[1:])
    with pytest.raises(ValueError, match="duplicate"):
        report.validate(rows, events + [first])
    with pytest.raises(ValueError, match="measurement flag"):
        report.validate(rows, [{**first, "measured": 1 - int(first["measured"])}, *events[1:]])


def test_raw_trip_audit_rejects_changed_settings_and_delays(report, tmp_path, monkeypatch):
    import hashlib

    monkeypatch.setattr(report, "ROOT", tmp_path)
    case = "balanced_03000/seed_0401"
    cache = tmp_path / ".ktdt_cache/movement"
    dest = cache / "replication_bounded" / case
    dest.mkdir(parents=True)
    route = cache / "demand" / case / "routes.rou.xml"
    route.parent.mkdir(parents=True)
    route.write_bytes(b'<routes><vehicle id="a" depart="600"/><vehicle id="b" depart="2300"/>'
                      b'<vehicle id="c" depart="2400"/></routes>')
    trip = dest / "tripinfo.xml"
    xml = """<!-- libsumo 1.29.0
    <seed value="401"/><end value="3600"/><time-to-teleport value="300"/>
    <tripinfo-output.write-unfinished value="true"/> -->
    <tripinfos><tripinfo id="a" arrival="670" timeLoss="7" departDelay="3"/></tripinfos>"""
    trip.write_text(xml)
    (dest / "sumo.log").write_text("")
    rows = [dict(policy="bounded", demand=case, routes_sha256=hashlib.sha256(route.read_bytes()).hexdigest(),
                 finished=1, unfinished=0, never_inserted=1, mean_delay_s=655)]
    report.audit_cache(rows, [])
    trip.write_text(xml.replace('"401"', '"402"'))
    with pytest.raises(ValueError, match="settings"):
        report.audit_cache(rows, [])
    trip.write_text(xml.replace('timeLoss="7"', 'timeLoss="9"'))
    with pytest.raises(ValueError, match="metrics"):
        report.audit_cache(rows, [])
