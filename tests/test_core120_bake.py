"""Small synthetic streams exercise the same checks as a full local HDRP bake."""
import hashlib
import json
from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import bake_core120 as geometry


CHUNK = struct.pack("<ii", 3, 1) + bytes(4 * 32)


def make_cache(path, tile="20", data=CHUNK * 2, row=None):
    (path/"tiles").mkdir(parents=True)
    (path/"tiles"/f"{tile}.bin").write_bytes(data)
    (path/"finishes.json").write_bytes(b"{}")
    features = b"tile,source\n" + (row or f"{tile},osm_height\n").encode()
    (path/"features.csv").write_bytes(features)
    manifest = dict(tiles={tile: hashlib.sha256(data).hexdigest()}, parts={"osm_height": 1},
                    features_sha256=hashlib.sha256(features).hexdigest(),
                    finishes_sha256=hashlib.sha256(b"{}").hexdigest())
    (path/"tiles.json").write_text(json.dumps(manifest))


def check(path):
    return geometry.verify(path, path/"finishes.json")


def test_complete_stream(tmp_path):
    make_cache(tmp_path)
    assert check(tmp_path) == dict(tiles=1, parts=1, chunks=2, walls=6, roofs=2)


@pytest.mark.parametrize("data", [b"", CHUNK + b"x", CHUNK[:-1], struct.pack("<ii", -1, 3),
                                  struct.pack("<ii", 3, 0) + bytes(3 * 32)])
def test_bad_stream_even_with_matching_digest(tmp_path, data):
    make_cache(tmp_path, data=data)
    with pytest.raises(ValueError, match="Empty|Short|length"):
        check(tmp_path)


@pytest.mark.parametrize("name", ["tiles/20.bin", "features.csv", "finishes.json"])
def test_content_hash(tmp_path, name):
    make_cache(tmp_path)
    original = (tmp_path/name).read_bytes()
    (tmp_path/name).write_bytes(original[:-1] + b"x")
    with pytest.raises(ValueError, match="SHA-256|Features"):
        check(tmp_path)


@pytest.mark.parametrize("tile,row", [("525", None), ("20", "21,osm_height\n"), ("20", "20,other\n")])
def test_feature_coverage(tmp_path, tile, row):
    make_cache(tmp_path, tile, row=row)
    with pytest.raises(ValueError, match="grid|coverage"):
        check(tmp_path)


def test_publish_retains_old_tiles_outside_active_directory(tmp_path):
    old, new = tmp_path/"current", tmp_path/"candidate"
    make_cache(old)
    make_cache(new, "524")
    (old/"tiles/199.bin").write_bytes(b"stale")
    with pytest.raises(ValueError, match="stale"):
        check(old)
    previous = geometry.publish(new, old)
    assert (previous/"tiles/199.bin").read_bytes() == b"stale"
    assert (previous/"tiles/20.bin").read_bytes() == CHUNK * 2
    assert check(old)["tiles"] == 1
    assert (old/"tiles/524.bin").exists()
    (old/"tiles/524.bin").rename(tmp_path/"outside.bin")
    with pytest.raises(ValueError, match="Missing"):
        check(old)


def test_failed_publish_restores_prior_bake(tmp_path, monkeypatch):
    old, new = tmp_path/"current", tmp_path/"candidate"
    make_cache(old)
    make_cache(new, "524")
    rename = Path.rename

    def fail_manifest(source, target):
        if source == new/"tiles.json":
            raise PermissionError(source)
        return rename(source, target)

    monkeypatch.setattr(Path, "rename", fail_manifest)
    with pytest.raises(PermissionError):
        geometry.publish(new, old)
    assert check(old) == check(new)
    assert (old/"tiles/20.bin").exists()
    assert (new/"tiles/524.bin").exists()
