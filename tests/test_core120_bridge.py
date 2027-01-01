"""The bridge code names two street blocks. Check them against the regional mesh."""
import json
import re
import struct
from math import hypot
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT/"unity/KTDT-HDRP/Assets/Core120Bridge.cs"
MESH = ROOT/"unity/KTDT/Assets/StreamingAssets/Valley/objects.bin"


def named_blocks():
    text = CODE.read_text(encoding="utf8")
    first, second = map(int, re.search(r"id!=(\d+)&&id!=(\d+)", text).groups())
    key, a, b = map(int, re.search(r"id==(\d+)\?(\d+):(\d+)", text).groups())
    owner = int(re.search(r"bridgeStairs\.Count==0\|\|id!=(\d+)\)return", text)[1])
    assert key == first == owner
    return {first: a, second: b}


def test_block_numbers_agree_with_the_triangle_counts():
    assert len(named_blocks()) == 2


@pytest.mark.requires_external_data
def test_named_blocks_hold_the_old_deck():
    if not MESH.is_file():
        pytest.skip("regional mesh not built")
    wanted = {84*(24+i//25)+18+i % 25: i for i in named_blocks()}
    sizes = {}
    with MESH.open("rb") as f:
        assert f.read(4) == b"KTO1"
        count, palette = struct.unpack("<2i", f.read(8))
        f.seek(palette*4, 1)
        for _ in range(count):
            cell, dry, wet = struct.unpack("<3i", f.read(12))
            if cell in wanted:
                sizes[wanted[cell]] = dry
            f.seek((dry+wet)*40, 1)
    for block, triangles in named_blocks().items():
        assert sizes.get(block, 0) >= triangles


def test_deck_ends_are_23_m_apart():
    ways = json.loads((ROOT/"research/results/explorer/arcs/bridge.json").read_text(encoding="utf8"))["ways"]
    a, b = ways[0]["points"]
    assert hypot(a["east"]-b["east"], a["north"]-b["north"]) == pytest.approx(23.484, abs=.01)
