"""Check browser exports with an isolated tiny graph and no field or network files."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import struct
import sys

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from export_core120_atlas import TEMPLATE, render
from export_core120_web import GUIDE, browser_guide


@pytest.fixture
def inputs():
    stream = io.BytesIO()
    Image.new("RGB", (1500, 1260), "#182129").save(stream, "PNG")
    data = stream.getvalue()
    graph = struct.pack("<4sIBHHffffi", b"KTR2", 1, 0, 2, 1, 1, 1, 2, 2, 0)
    locations = dict(epsg=32645, bounds=[328665, 3059895, 340665, 3069975],
                     origin=[334488.94, 3066643.29], pixel_m=8,
                     map_sha256=hashlib.sha256(data).hexdigest(),
                     places=[{"name": "ठमेल</script><script>bad()"}])
    reference = dict(size=len(graph), sha256=hashlib.sha256(graph).hexdigest(), lanes=1)
    return TEMPLATE.read_text(encoding="utf8"), locations, data, graph, reference


def test_offline_and_web_data_agree(inputs):
    offline = render(*inputs)
    assert "data:image/png;base64," in offline and "ठमेल" in offline
    assert "</script><script>bad" not in offline and "@@" not in offline
    assets = {}
    online = render(*inputs, web_assets=assets)
    assert "data:image/png;base64," not in online and "@@" not in online
    assert json.loads(gzip.decompress(assets["places.json.gz"])) == inputs[1]["places"]
    assert gzip.decompress(assets["navigation.bin.gz"]) == inputs[3]
    with Image.open(io.BytesIO(assets["map.webp"])) as image:
        assert image.tobytes() == Image.open(io.BytesIO(inputs[2])).tobytes()


def test_detect_changed_route_map_or_projection(inputs):
    template, locations, image, graph, report = inputs
    with pytest.raises(ValueError, match="map"):
        render(template, locations, image + b"extra", graph, report)
    with pytest.raises(ValueError, match="graph"):
        render(template, locations, image, graph[:-1]+b"x", report)
    with pytest.raises(ValueError, match="projection"):
        render(template, dict(locations, epsg=4326), image, graph, report)


def test_browser_edition_has_correct_links():
    page = browser_guide(GUIDE.read_text(encoding="utf8"))
    assert 'href="../unity/"' in page and 'href="map/"' in page
    assert "Journey.mp4" in page and "1280 × 720" in page
    assert all(term not in page for term in ("map.html", "Launch Kathmandu", "4K.mp4", "SHA256SUMS"))
