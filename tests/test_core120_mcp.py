"""Exercise MCP through the same stdio session as a local client."""
import json
from pathlib import Path
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]


def execute(*calls):
    requests = [("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "ktdt-test", "version": "1"}}),
                ("notifications/initialized", {}), ("tools/list", {})]
    requests.extend(("tools/call", {"name": n, "arguments": a}) for n, a in calls)
    messages = []
    for i, (name, params) in enumerate(requests):
        message = {"jsonrpc": "2.0", "method": name, "params": params}
        if i != 1:
            message["id"] = i
        messages.append(json.dumps(message))
    p = subprocess.run([sys.executable, "-I", "scripts/core120_mcp.py"], cwd=ROOT, text=True,
                       input="\n".join(messages)+"\n", capture_output=True, timeout=15, check=True)
    output = [json.loads(line) for line in p.stdout.splitlines()]
    assert [m["id"] for m in output] == [0, *range(2, len(requests))]
    assert output[0]["result"]["protocolVersion"] == "2025-06-18"
    assert len(output[1]["result"]["tools"]) == 3
    return [o["result"] for o in output[2:]]


def test_inputs_and_protocol():
    ok, *errors = execute(("core120_render_inventory", {}), ("unknown", {}),
                          ("core120_nearest", {"east": 0, "north": 0}),
                          ("core120_nearest", {"east": "0", "north": 3066600}),
                          ("core120_audit", {"path": "../private"}))
    assert set(json.loads(ok["content"][0]["text"])) == {"URP", "HDRP"}
    assert all(e["isError"] for e in errors)


@pytest.mark.skipif(not (ROOT/".ktdt_cache/core120/lookup.sqlite3").exists(), reason="Needs local GIS index")
def test_live_index():
    audit, near = execute(("core120_audit", {}), ("core120_nearest", {"east": 333913, "north": 3066603}))
    assert json.loads(audit["content"][0]["text"])["area_km2"] == 120.96
    points = json.loads(near["content"][0]["text"])
    assert 0 < len(points) <= 10
    assert all(0 <= p["distance_m"] <= 150 and 0 <= p["tile"] < 525 for p in points)
