"""Tests for the stable-ID scheme and idmap."""

from __future__ import annotations

import pytest

from traffic_twin.stable_ids import (
    IdMap,
    IdMapRow,
    StableId,
    StableIdError,
    _PREFIX,
    _VALID_KINDS,
    _VALID_SOURCES,
)


def test_valid_kinds_and_sources() -> None:
    assert _VALID_KINDS == ("edge", "junction", "lane", "tls", "vehicle", "detector")
    assert _VALID_SOURCES == ("osm", "sumo", "unity")
    assert _PREFIX == "f8"


def test_stable_id_to_string() -> None:
    assert StableId("edge", "osm", "123456").to_string() == "f8:edge:osm:123456"
    assert StableId("junction", "osm", "987").to_string() == "f8:junction:osm:987"
    assert StableId("tls", "sumo", "J42").to_string() == "f8:tls:sumo:J42"
    assert StableId("edge", "sumo", "-123456:0").to_string() == "f8:edge:sumo:-123456:0"
    assert StableId("vehicle", "sumo", "veh1").to_string() == "f8:vehicle:sumo:veh1"
    assert StableId("detector", "sumo", "e1").to_string() == "f8:detector:sumo:e1"


def test_stable_id_from_string_round_trip() -> None:
    for kind, source, native in [
        ("edge", "osm", "123456"),
        ("junction", "osm", "987"),
        ("tls", "sumo", "J42"),
        ("edge", "sumo", "-123456:0"),
        ("vehicle", "sumo", "veh1"),
        ("detector", "sumo", "e1"),
    ]:
        original = StableId(kind=kind, source=source, native=native)
        parsed = StableId.from_string(original.to_string())
        assert parsed == original


def test_stable_id_from_string_rejects_malformed() -> None:
    with pytest.raises(StableIdError):
        StableId.from_string("not-a-stable-id")
    with pytest.raises(StableIdError):
        StableId.from_string("f8:edge:osm")  # missing native
    with pytest.raises(StableIdError):
        StableId.from_string("f9:edge:osm:1")  # wrong prefix
    with pytest.raises(StableIdError):
        StableId.from_string("f8:bogus:osm:1")  # unknown kind
    with pytest.raises(StableIdError):
        StableId.from_string("f8:edge:bogus:1")  # unknown source
    with pytest.raises(StableIdError):
        StableId(kind="edge", source="osm", native="")  # empty native


def test_stable_id_str_matches_to_string() -> None:
    assert str(StableId("edge", "osm", "123")) == "f8:edge:osm:123"


def test_idmap_row_validates_fields() -> None:
    row = IdMapRow(
        f8_id="f8:edge:osm:123",
        osm_id="123",
        osm_kind="way",
        sumo_id="edge1",
        unity_key="unity1",
    )
    assert row.f8_id == "f8:edge:osm:123"
    assert row.osm_id == "123"
    assert row.osm_kind == "way"
    assert row.sumo_id == "edge1"
    assert row.unity_key == "unity1"


def test_idmap_row_rejects_bad_osm_kind() -> None:
    with pytest.raises(StableIdError):
        IdMapRow(f8_id="f8:edge:osm:1", osm_id="1", osm_kind="bogus")


def test_idmap_row_rejects_bad_f8_id() -> None:
    with pytest.raises(StableIdError):
        IdMapRow(f8_id="bogus", osm_id="1", osm_kind="way")


def test_idmap_add_and_lookup() -> None:
    idmap = IdMap()
    idmap.add(osm_id="way1", osm_kind="way", sumo_id="edge:1", unity_key="u1")
    idmap.add(osm_id="way2", osm_kind="way", sumo_id="edge:2")
    idmap.add(osm_id="node9", osm_kind="node", sumo_id="j:9")

    assert idmap.lookup_by_sumo("edge:1") is not None
    assert idmap.lookup_by_sumo("edge:1").osm_id == "way1"
    assert idmap.lookup_by_sumo("edge:1").unity_key == "u1"
    assert idmap.lookup_by_sumo("edge:2").osm_id == "way2"
    assert idmap.lookup_by_sumo("edge:2").unity_key is None
    assert idmap.lookup_by_sumo("edge:999") is None
    assert idmap.lookup_by_unity("u1").osm_id == "way1"
    assert idmap.lookup_by_unity("missing") is None


def test_idmap_len_and_iter() -> None:
    idmap = IdMap()
    idmap.add(osm_id="way1", osm_kind="way", sumo_id="edge:1")
    idmap.add(osm_id="way2", osm_kind="way", sumo_id="edge:2")
    assert len(idmap) == 2
    assert [row.osm_id for row in idmap] == ["way1", "way2"]


def test_idmap_validate_bijective_on_sumo_passes() -> None:
    idmap = IdMap()
    idmap.add(osm_id="way1", osm_kind="way", sumo_id="edge:1")
    idmap.add(osm_id="way2", osm_kind="way", sumo_id="edge:2")
    idmap.validate_bijective_on_sumo()


def test_idmap_validate_bijective_on_sumo_rejects_duplicates() -> None:
    idmap = IdMap()
    idmap.add(osm_id="way1", osm_kind="way", sumo_id="edge:1")
    idmap.add(osm_id="way2", osm_kind="way", sumo_id="edge:1")
    with pytest.raises(StableIdError):
        idmap.validate_bijective_on_sumo()


def test_idmap_validate_every_edge_covered() -> None:
    idmap = IdMap()
    idmap.add(osm_id="way1", osm_kind="way", sumo_id="edge:1")
    idmap.add(osm_id="way2", osm_kind="way", sumo_id="edge:2")
    idmap.validate_every_edge_covered(["edge:1", "edge:2"])


def test_idmap_validate_every_edge_covered_reports_missing() -> None:
    idmap = IdMap()
    idmap.add(osm_id="way1", osm_kind="way", sumo_id="edge:1")
    with pytest.raises(StableIdError):
        idmap.validate_every_edge_covered(["edge:1", "edge:2"])


def test_idmap_csv_round_trip() -> None:
    original = IdMap()
    original.add(osm_id="way1", osm_kind="way", sumo_id="edge:1", unity_key="u1")
    original.add(osm_id="way2", osm_kind="way", sumo_id="edge:2")
    original.add(osm_id="node9", osm_kind="node", sumo_id="j:9")

    restored = IdMap.from_csv(original.to_csv())
    assert len(restored) == 3
    assert restored.lookup_by_sumo("edge:1").osm_id == "way1"
    assert restored.lookup_by_sumo("edge:1").unity_key == "u1"
    assert restored.lookup_by_sumo("edge:2").unity_key is None
    assert restored.lookup_by_sumo("j:9").osm_id == "node9"


def test_idmap_from_csv_rejects_missing_columns() -> None:
    with pytest.raises(StableIdError):
        IdMap.from_csv("f8_id,osm_id\nf8:edge:osm:1,1\n")


def test_write_csv_refuses_to_overwrite(tmp_path) -> None:
    target = tmp_path / "idmap.csv"
    target.write_text("stale\n", encoding="utf-8")
    idmap = IdMap()
    idmap.add(osm_id="way1", osm_kind="way", sumo_id="edge:1")
    with pytest.raises(StableIdError):
        idmap.write_csv(str(target))
