"""Regression checks for the v2 valley pipeline using small local fixtures."""

import json
import shutil

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ktdt import audit, build_all
from traffic_twin.sumo.demand_m12 import DEFAULT_INTERVAL_COUNTS, generate_24h_scenario_set


def test_interval_replay_respects_class_permissions_and_preserves_seeds(tmp_path):
    net = tmp_path / "test.net.xml"
    # Two disjoint loops. Each vehicle class has exactly one legal loop.
    parts = ["<net>"]
    for edge in "abcd":
        rule = 'allow="truck"' if edge in "ab" else 'disallow="truck"'
        parts.append(f'<edge id="{edge}"><lane id="{edge}_0" index="0" {rule}/></edge>')
    for source, target in ("ab", "ba", "cd", "dc", "ac", "db"):
        parts.append(f'<connection from="{source}" to="{target}" fromLane="0" toLane="0"/>')
    net.write_text("".join(parts) + "</net>", encoding="utf-8")
    counts = {"00:00-06:00": 2, "06:00-07:00": 100}
    full = generate_24h_scenario_set(net, vehicles_per_interval=counts)
    replay, = generate_24h_scenario_set(net, vehicles_per_interval=counts, intervals=["06:00-07:00"])
    assert replay.routes == full[1].routes
    assert replay.seed == 43
    assert any(route.vehicle_type == "truck" for route in replay.routes)
    for route in replay.routes:
        assert set(route.edges) == (set("ab") if route.vehicle_type == "truck" else set("cd"))


def test_day_cache_requires_all_intervals_and_both_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(build_all, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(build_all, "stage_valley_network", lambda: None)
    net = tmp_path / "network"
    net.write_bytes(b"test net")
    monkeypatch.setattr(build_all, "VALLEY_NET_PATH", net)
    digest = build_all._sha256_file(net)
    manifest = tmp_path / "m12_manifest.json"
    scenarios = {}
    for interval, count in DEFAULT_INTERVAL_COUNTS.items():
        label = interval.replace(":", "").replace("-", "to")
        folder = tmp_path / label
        folder.mkdir()
        entry = {"status": "COMPLETED", "n_vehicles": count}
        entry.update(seed=42 + len(scenarios), tripinfo_metrics={"vehicle_count": 1}, fcd_rows=1)
        for kind in ("tripinfo", "fcd"):
            output = folder / f"{kind}.parquet"
            pq.write_table(pa.table({"id": [1]}), output)
            entry[f"{kind}_parquet"] = str(output.relative_to(tmp_path))
        scenarios[label] = entry
    record = {"seed": 42, "valley_net_sha256": digest, "scenarios": scenarios}
    manifest.write_text(json.dumps(record), encoding="utf-8")
    stage = ("demand_and_sims", lambda: manifest, [net])
    assert build_all.run_stage(*stage, force=False) == "ran"
    assert build_all.run_stage(*stage, force=False) == "cached"
    assert build_all.run_stage(*stage, force=True) == "ran"
    assert not build_all._complete_day(manifest, "old network")
    output.write_bytes(b"truncated")
    assert not build_all._complete_day(manifest, digest)
    output.unlink()
    assert build_all.run_stage(*stage, force=False) == "ran"
    pq.write_table(pa.table({"id": [1]}), output)
    scenarios.pop(label)
    manifest.write_text(json.dumps(record), encoding="utf-8")
    assert not build_all._complete_day(manifest, digest)


def test_network_rejects_stale_manifest_even_with_cached_marker(tmp_path, monkeypatch):
    monkeypatch.setattr(build_all, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(build_all, "VALLEY_EXTRACTION_DIR", tmp_path)
    monkeypatch.setattr(build_all, "VALLEY_SUMONET_DIR", tmp_path)
    monkeypatch.setattr(build_all, "VALLEY_NET_PATH", tmp_path / "net.xml")
    monkeypatch.setattr(build_all, "VALLEY_POLICY_OSM_XML", tmp_path / "policy.xml")
    (tmp_path / "metadata.json").write_text('{"aoi":"valley","scope_is_full_valley":true}')
    for name in ("turn_restrictions.json", "build_manifest.json", "policy.xml", "net.xml"):
        (tmp_path / name).write_text("{}")
    build_all.run_stage("valley_network", lambda: None, [], False)
    with pytest.raises(RuntimeError, match="manifest mismatch"):
        build_all.run_stage("valley_network", build_all.stage_valley_network, [], False)


def test_audit_requires_nonempty_documented_corpus_without_size_quota(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "_check_git_clean_and_pushed", lambda repo: (False, "fixture"))
    (tmp_path / "scripts").mkdir()
    shutil.copy(audit.ROOT / "scripts/storage_report.py", tmp_path / "scripts")
    assert not audit.audit(tmp_path)[0][1]
    data = tmp_path / "data"
    (data / "derived").mkdir(parents=True)
    (data / "derived/sample").write_bytes(b"small")
    (data / "provenance.json").write_text(json.dumps({
        "defaults_by_root": {"data/derived": {"source": "fixture", "licence": "test"}}
    }))
    assert audit.audit(tmp_path)[0][1]
    (data / "derived/copy").write_bytes(b"small")
    assert not audit.audit(tmp_path)[0][1]
