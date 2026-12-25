"""The browser pack (scripts/bake_web_city.py) and the project copy (scripts/make_web_project.py)."""
import gzip
import io
import struct
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bake_web_city as city  # noqa: E402
import make_web_project as project  # noqa: E402


def unshuffle(data, stride):
    if stride < 2:
        return data
    rows = len(data) // stride
    out, k = bytearray(len(data)), 0
    for column in range(stride):
        out[column:rows * stride:stride] = data[k:k + rows]
        k += rows
    out[rows * stride:] = data[k:]
    return bytes(out)


def unpack(base, blocks):
    """Follow Vault.cs: rebuild every published byte of every file."""
    f = io.BytesIO(gzip.decompress(base))
    read = lambda form: struct.unpack("<" + form, f.read(struct.calcsize("<" + form)))  # noqa: E731
    assert f.read(4) == b"KTC1"
    names, files = [], {}
    for _ in range(read("i")[0]):
        names.append(f.read(f.read(1)[0]).decode())
        files[names[-1]] = bytearray(b"?" * read("q")[0])
    fixed = [read("iqii") for _ in range(read("i")[0])]
    table = {}
    for _ in range(read("i")[0]):
        block, n, total = read("iiq")
        table[block] = [read("iqii") for _ in range(n)]
        assert total == sum(p[2] for p in table[block])
    for name, offset, size, stride in fixed:
        files[names[name]][offset:offset + size] = unshuffle(f.read(size), stride)
    assert not f.read()
    for block, parts in table.items():
        data, at = gzip.decompress(blocks[block]), 0
        for name, offset, size, stride in parts:
            files[names[name]][offset:offset + size] = unshuffle(data[at:at + size], stride)
            at += size
        assert at == len(data)
    return {k: bytes(v) for k, v in files.items()}


def indexed(ids):
    rows = b"".join(struct.pack("<3i", i, 2, 1) + bytes((i * 7 + k) % 251 for k in range(96)) for i in ids)
    return b"KTB1" + struct.pack("<i", len(ids)) + rows


def test_cells_fall_in_the_same_block_on_every_grid():
    assert city.block_of(0, 84) == city.block_of(85, 84) == city.block_of(3 * 168 + 3, 168) == 0
    assert city.block_of(2, 84) == city.block_of(4, 168) == 1
    assert city.block_of(2 * 84, 84) == city.block_of(4 * 168, 168) == 42


def test_pack_keeps_published_bytes_and_all_headers():
    data = indexed([0, 1, 2, 500])
    heads, parts = city.cells(data, b"KTB1", lambda d: 0, (3, (1, 2)), 32, 84)
    small = bytes(range(256)) * 3 + b"tail"
    base, blocks = city.pack({"names.bin": (small, 4)}, {"buildings.bin": (data, heads, parts, 32)}, {0})
    out = unpack(base, blocks)
    assert out["Valley/names.bin"] == small
    got = out["Valley/buildings.bin"]
    first = 8 + 2 * (12 + 96)
    assert got[:first] == data[:first]                       # cells 0 and 1 are in block 0
    assert got[first:first + 12] == data[first:first + 12]    # the header of a cell that is not published
    assert set(got[first + 12:first + 108]) == {ord("?")}


def test_prune_keeps_whole_tiles():
    roof = struct.pack("<4i", 3, 1, 1, 9) + bytes(3 * 8 + 8 + 36)
    tile = lambda cell: struct.pack("<2i", cell, 2) + roof * 2  # noqa: E731
    data = b"KTG1" + struct.pack("<i", 2) + tile(0) + tile(500)
    assert city.prune(data, 4, (8, 8, 36, 0), {0}) == b"KTG1" + struct.pack("<i", 1) + tile(0)
    with pytest.raises((ValueError, struct.error)):
        city.prune(data + b"x", 4, (8, 8, 36, 0), {0})


def test_damaged_index_is_refused():
    with pytest.raises(ValueError):
        city.cells(indexed([1]) + b"x", b"KTB1", lambda d: 0, (3, (1, 2)), 32, 84)


def test_renamed_physics_calls_only():
    text = "PhysicMaterial a; body.velocity=x; body.body.drag=0; body.angularDrag=1; mybody.velocity=y;"
    assert project.modern(text) == ("PhysicsMaterial a; body.linearVelocity=x; body.body.linearDamping=0; "
                                    "body.angularDamping=1; mybody.velocity=y;")


@pytest.mark.requires_external_data
def test_real_pack_matches_the_desktop_files():
    folder, valley = ROOT / "unity/KTDT-Web/Pack", city.SOURCE / "Valley"
    if not (folder / "base.ktc").exists() or not (valley / "buildings.bin").exists():
        pytest.skip("web pack not baked here")
    blocks = {int(p.stem): p.read_bytes() for p in folder.glob("*.ktc") if p.stem != "base"}
    out = unpack((folder / "base.ktc").read_bytes(), blocks)
    keep = set(blocks)
    data = (valley / "buildings.bin").read_bytes()
    _, parts = city.cells(data, b"KTB1", lambda d: 0, (3, (1, 2)), 32, 84)
    shown = [(a, n) for block, a, n in parts if block in keep]
    assert len(shown) > 500
    assert all(out["Valley/buildings.bin"][a:a + n] == data[a:a + n] for a, n in shown)
