"""Checks of the illustrative Unity kit that need neither Blender nor the downloaded avatars."""

import math
import re
import struct
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")
Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "unity/KTDT-HDRP/Assets"
sys.path.insert(0, str(ROOT / "scripts"))

import core120_kit_skyline as skyline
import core120_kit_surfaces as surfaces
import core120_temples as temples


@pytest.mark.parametrize(
    ("name", "mode", "kind", "block"), [("wall", "RGB", 1, 8), ("wall_m", "RGBA", 3, 16), ("wall_n", "RGB", 5, 16)]
)
def test_packed_textures_hold_every_mip(tmp_path, name, mode, kind, block):
    try:
        Image.new("RGB", (8, 8)).save(tmp_path / "probe.dds", pixel_format="DXT1")
    except (OSError, TypeError):
        pytest.skip("this Pillow cannot write block-compressed DDS")
    Image.new(mode, (64, 32), (90, 120, 200, 255)[: len(mode)]).save(tmp_path / f"{name}.png")
    size = surfaces.pack(tmp_path / f"{name}.png", tmp_path)
    head = struct.unpack("<4s4i", (tmp_path / f"{name}.ktt").read_bytes()[:20])
    assert head[:4] == (b"KTT1", kind, 64, 32)
    assert size == sum(max(1, (64 >> i) // 4) * max(1, (32 >> i) // 4) * block for i in range(head[4]))


def test_wall_textures_repeat_without_a_seam():
    gap, tone = surfaces.bricks(256, 4.0, np.random.default_rng(1))
    assert gap.shape == tone.shape == (256, 256)
    smooth = surfaces.noise(256, 20, np.random.default_rng(1))
    step = np.abs(np.diff(smooth, axis=1)).max()
    assert np.abs(smooth[:, 0] - smooth[:, -1]).max() <= step * 1.5


def test_peaks_keep_their_bearing_and_height():
    bearing, angle, distance = skyline.sight(28.26, 85.52, 7227)  # Langtang Lirung
    assert bearing == pytest.approx(16.6, abs=0.5)
    assert distance == pytest.approx(65_000, rel=0.03)
    flat = math.degrees(math.atan2(7227 - skyline.EYE[2], distance))
    assert flat - 0.4 < angle < flat


def test_temple_rectangle_recovers_a_turned_footprint():
    turn = math.radians(25)
    ring = [(-6, -4), (6, -4), (6, 4), (-6, 4), (-6, -4)]
    points = [(100 + x * math.cos(turn) - y * math.sin(turn), 50 + x * math.sin(turn) + y * math.cos(turn)) for x, y in ring]
    size, x, z, w, d, yaw = temples.box(points)
    assert (x, z) == (pytest.approx(100), pytest.approx(50))
    assert sorted((w, d)) == [pytest.approx(8), pytest.approx(12)]
    assert size == pytest.approx(temples.area(points))
    assert (yaw + 25) % 90 == pytest.approx(0, abs=1e-6) or (yaw + 25) % 90 == pytest.approx(90, abs=1e-6)
    assert temples.metres("8,2") == 8.2 and temples.metres("yes") == 0


def test_object_numbers_match_the_loading_order():
    code = (ASSETS / "Core120Kit.cs").read_text(encoding="utf8")
    numbers = {n: int(v) for n, v in re.findall(r"(\w+)=(\d+)", re.search(r"const int (Trees=[^;]+);", code)[1])}
    body = code[code.index("var leaves=") : code.index("ReadTemples();OldSquares()")]
    order, seen = [], re.findall(r'AddKind\((?:ReadShape\("(\w+)"|new Shape3)', body)
    for name in seen:
        order += {"tree": ["tree"] * 6, "parked": ["parked"] * 3}.get(name, [name or "car"])
    for key, name in {"Trees": "tree", "Tank": "tank", "Stall": "stall", "Cart": "cart", "Tea": "tea", "Goods": "goods",
                      "Parked": "parked", "ParkedCar": "car", "Dog": "dog", "Cow": "cow", "Pigeon": "pigeon"}.items():  # fmt: skip
        assert order.index(name) == numbers[key], key


def test_kit_pictures_and_models_stay_out_of_git():
    assert ".ktdt_cache/" in (ROOT / ".gitignore").read_text()
    for script in (ROOT / "scripts").glob("core120_kit_*.py"):
        assert script.stem == "core120_kit_shapes" or "--out" in script.read_text(encoding="utf8")
