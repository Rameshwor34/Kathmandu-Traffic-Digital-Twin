"""Verify the routing file as read by the city guide, without a running simulator."""
from array import array
import hashlib
import json
from pathlib import Path
import struct

import pytest

ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / ".ktdt_cache/core120/navigation.bin"
REPORT = ROOT / "research/results/explorer/routes.json"


def reaches_every_lane(offsets, targets):
    """Depth-first search of a compressed adjacency list from node zero."""
    seen = bytearray(len(offsets) - 1)
    seen[0] = 1
    pending = [0]
    while pending:
        node = pending.pop()
        for j in range(offsets[node], offsets[node+1]):
            other = targets[j]
            if not seen[other]:
                seen[other] = 1
                pending.append(other)
    return all(seen)


@pytest.mark.requires_external_data
@pytest.mark.skipif(not GRAPH.exists(), reason="Local navigation graph unavailable")
def test_connected_lanes_and_exact_joins():
    report = json.loads(REPORT.read_text())
    data = GRAPH.read_bytes()
    assert len(data) == report["size"]
    assert hashlib.sha256(data).hexdigest() == report["sha256"]
    magic, n = struct.unpack_from("<4si", data)
    assert magic == b"KTR2" and n == report["lanes"]
    offset, vertices, internal = 8, 0, 0
    starts, ends = array("Q"), array("Q")
    edges, first = array("I"), array("I", [0])
    incoming = array("I", [0])*n
    for _ in range(n):
        junction, count, exits = struct.unpack_from("<BHH", data, offset)
        assert junction in (0, 1) and count >= 2 and exits > 0
        internal += junction
        vertices += count
        offset += 5
        # Retain the eight bytes of each endpoint to check exact joins after encoding.
        starts.append(struct.unpack_from("<Q", data, offset)[0])
        ends.append(struct.unpack_from("<Q", data, offset + 8*(count-1))[0])
        before = None
        for point in struct.iter_unpack("<ff", data[offset:offset+8*count]):
            x, z = point
            assert -5823.941 <= x <= 6176.061 and -6748.291 <= z <= 3331.711
            assert point != before
            before = point
        offset += 8*count
        to = struct.unpack_from(f"<{exits}i", data, offset)
        assert len(set(to)) == exits
        for other in to:
            assert 0 <= other < n
            incoming[other] += 1
        edges.extend(to)
        first.append(len(edges))
        offset += 4*exits
    assert offset == len(data)
    assert (internal, vertices, len(edges)) == (report["internal"], report["vertices"], report["links"])
    assert report["max_join_m"] == 0 and all(incoming)
    # A path out of node zero and a path back from every other node prove
    # strong connectivity for all start/end pairs without a quadratic sweep.
    rev_first = array("I", [0])
    for count in incoming:
        rev_first.append(rev_first[-1]+count)
    reverse = array("I", [0])*len(edges)
    for i in range(n):
        for j in range(first[i], first[i+1]):
            dest = edges[j]
            assert ends[i] == starts[dest]
            incoming[dest] -= 1
            reverse[rev_first[dest]+incoming[dest]] = i
    assert reaches_every_lane(first, edges)
    assert reaches_every_lane(rev_first, reverse)
