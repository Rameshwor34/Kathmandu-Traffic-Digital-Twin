"""Summarize the regional Unity replay's per-controller halting counts."""
import csv
import hashlib
import io
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT/"research/results/explorer"


def report(data):
    if hashlib.sha256(data[:-32]).digest() != data[-32:]:
        raise ValueError("Replay checksum")
    f = io.BytesIO(data[:-32])

    def block():
        size, = struct.unpack("<I", f.read(4))
        return json.loads(f.read(size))

    if f.read(8) != struct.pack("<4sI", b"KTDT", 1):
        raise ValueError("Replay version")
    meta = block()
    if meta["controller"] != "regional" or not meta["frames"]:
        raise ValueError("Expected regional frames")
    times, rows = [], []
    for _ in range(meta["frames"]):
        t, count = struct.unpack("<dI", f.read(12))
        queues = block()["queues"]
        if len(queues) != len(meta["signals"]) or any(type(v) is not int or v < 0 for v in queues):
            raise ValueError("Invalid queues")
        times.append(t)
        rows.append(queues)
        f.seek(count*21, 1)
    if f.tell() != len(data)-32:
        raise ValueError("Replay length")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["signal","mean_halted","peak_halted","first_peak_s","nonzero_frames","frames"])
    series = list(zip(meta["signals"], zip(*rows), strict=True))
    for signal, values in sorted(series, key=lambda item: -sum(item[1])):
        peak = max(values)
        writer.writerow([signal, f"{sum(values)/len(values):.3f}", peak,
                         times[values.index(peak)] if peak else "", sum(v>0 for v in values), len(values)])
    return out.getvalue()


if __name__ == "__main__":
    data = (ROOT/"unity/KTDT/Assets/StreamingAssets/regional.ktdt").read_bytes()
    if hashlib.sha256(data).hexdigest() != json.loads((RESULTS/"regional.json").read_text())["replay_sha256"]:
        raise ValueError("Replay differs from published run")
    (RESULTS/"queues.csv").write_text(report(data), encoding="utf8", newline="")
