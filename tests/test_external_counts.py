"""Isolated checks for the external analyses, independent of any downloaded data."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import clip_check
import historical_mix as mix


def test_promotions_change_only_class_and_type_order(tmp_path):
    original = tmp_path / "base.xml"
    target = tmp_path / "stress.xml"
    r = ET.Element("routes")
    ET.SubElement(r, "vType", id="car")
    for i in range(500):
        ET.SubElement(
            ET.SubElement(r, "vehicle", id=str(i), type="car", depart=str(i)),
            "route",
            edges="a b",
        )
    ET.SubElement(r, "vType", id="motorcycle")
    ET.SubElement(r, "vehicle", id="last", type="motorcycle", depart="500")
    ET.ElementTree(r).write(original)
    n, b, a = mix.promote(original, target, "test")
    assert (n, b) == (501, 1) and 1 < a < n and mix.TARGET == 0.69
    data = target.read_bytes()
    result = ET.parse(target).getroot()
    assert result[0].attrib["id"] == "motorcycle"
    for old, new in zip(r.findall("vehicle"), result.findall("vehicle"), strict=True):
        assert new.attrib["type"] in {old.attrib["type"], "motorcycle"}
        new.attrib["type"] = old.attrib["type"]
        assert ET.tostring(old) == ET.tostring(new)
    mix.promote(original, target, "test")
    assert data == target.read_bytes()


def test_clip_orientation_and_audio():
    v = {
        "codec_type": "video",
        "width": 1920,
        "height": 1080,
        "avg_frame_rate": "30/1",
        "side_data_list": [{"rotation": 90}],
    }
    meta = {"streams": [v, {"codec_type": "audio"}], "format": {"duration": "120"}}
    result = clip_check.summarize(meta, 120000000)
    assert (result["width"], result["height"]) == (1080, 1920)
    assert (
        result["estimated_GB_190_min_with_25pct_margin"] == 14.25
        and len(result["flags"]) == 2
    )
    with pytest.raises(ValueError):
        clip_check.summarize({"streams": [dict(v, duration="0")]}, 100)


def test_toronto_coverage_and_zero_denominator():
    pd = pytest.importorskip("pandas")
    import external_counts as e

    rows = []
    for i in range(12):
        start = pd.Timestamp("2024-01-02") + pd.Timedelta(
            minutes=(510 if i < 6 else 990) + 15 * (i % 6)
        )
        counts = {
            f"{a}_appr_{kind}_{m}": 0
            for a in "nsew"
            for kind in ("cars", "bus", "truck")
            for m in "rtl"
        }
        counts["n_appr_cars_l" if i < 6 else "n_appr_truck_r"] = 5
        rows.append(
            dict(
                count_id=1,
                count_date="2024-01-02",
                start_time=start,
                end_time=start + pd.Timedelta(minutes=15),
                **counts,
            )
        )
    incomplete = [dict(r, count_id=2) for r in rows[:-1]]
    repeated = [dict(r, count_id=3) for r in rows[:-1] + [rows[0]]]
    pairs = e.toronto(pd.DataFrame(rows + incomplete + repeated))
    assert len(pairs) == 4 and set(pairs.count_id) == {1}
    assert pairs.tv.isna().sum() == 3 and pairs.tv.max() == 1


def test_pune_repeat_detection(tmp_path):
    pytest.importorskip("pandas")
    import external_counts as e

    with ZipFile(tmp_path / "example.zip", "w") as z:
        z.writestr(
            "part.csv", "Time,Direction\n09:01:01,UP\n09:01:01,UP\n09:01:01,DOWN\n"
        )
    with ZipFile(tmp_path / "example.zip") as z:
        assert next(e.pune(z))["repeated_keys"] == 1


def test_paired_single_influential_seed():
    rows = [
        {
            "seed": s,
            "family": f,
            "mean_delay_s": (10 if f == "actuated" else (0 if s == 511 else 11)),
            "unfinished": 0,
            "never_inserted": 0,
            "teleports": int(s == 511),
        }
        for s in range(511, 521)
        for f in ("actuated", "max_pressure")
    ]
    summary = mix.paired(rows)
    assert summary["pressure_wins"] == 1
    assert summary["actuated_minus_pressure_s"] == 0.1
    assert summary["loo_min_s"] == summary["no_teleport_difference_s"] == -1
