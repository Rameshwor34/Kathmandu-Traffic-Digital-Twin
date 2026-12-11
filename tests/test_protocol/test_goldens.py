"""Protocol golden fixtures decode identically (directive §8.7).

The .bin fixtures in tests/fixtures/protocol_v1/ are produced by
scripts/generate_protocol_goldens.py from the Python reference codec; the
pure-C# KtdtProtocol tests and later Unity EditMode tests must decode the
same bytes to the same JSON expectations.
"""

import json
from pathlib import Path

from traffic_twin.protocol.codec import MessageDecoder, encode_message
from traffic_twin.protocol.messages import validate_message

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "protocol_v1"
NAMES = ("hello", "frame", "snapshot", "ping")


def test_golden_fixtures_present_and_round_trip():
    for name in NAMES:
        blob = (FIXTURES / f"{name}.bin").read_bytes()
        expected = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
        validate_message(expected)
        assert encode_message(expected) == blob, name


def test_golden_fixtures_decode_byte_by_byte():
    for name in NAMES:
        blob = (FIXTURES / f"{name}.bin").read_bytes()
        expected = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
        decoder = MessageDecoder()
        decoded = []
        for i in range(len(blob)):
            decoded.extend(decoder.feed(blob[i:i + 1]))
        assert decoded == [expected], name
