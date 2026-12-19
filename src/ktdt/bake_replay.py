"""Pack a verified controller recording for the Unity player."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile


def block(value):
    raw = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
    return struct.pack("<I", len(raw)) + raw


def bake(fcd_path: Path, signals_path: Path | None, out_path: Path, controller="actuated"):
    if signals_path is not None:
        raise ValueError("v1 requires the S10 recording with synchronized signals")
    source = fcd_path.read_bytes()
    data = json.loads(gzip.decompress(source))
    frames = data["runs"][controller]["frames"]
    if data["version"] != 1 or not frames:
        raise ValueError("expected S10 v1 frames")
    types = sorted({v[5] for f in frames for v in f["vehicles"]})
    origin = [334488.94, 3066643.29]
    dx, dy = [a+b for a, b in zip(data["offset"], origin, strict=True)]
    meta = dict(controller=controller, source=hashlib.sha256(source).hexdigest(),
                demand=data["demand"], signals=data["signals"], types=types,
                origin=origin, frames=len(frames))
    payload = bytearray(struct.pack("<4sI", b"KTDT", 1) + block(meta))
    previous = -1
    for frame in frames:
        t, vehicles = frame["time"], frame["vehicles"]
        if not math.isfinite(t) or t <= previous or len({v[0] for v in vehicles}) != len(vehicles):
            raise ValueError("invalid timestamp or repeated vehicle")
        previous = t
        if len(frame["states"]) != len(meta["signals"]) or len(frame["queues"]) != len(meta["signals"]):
            raise ValueError("missing junctions")
        payload.extend(struct.pack("<dI", t, len(vehicles)))
        payload.extend(block({k:frame[k] for k in ("states", "queues", "exits")}))
        for vehicle, x, y, heading, speed, kind in vehicles:
            if not all(map(math.isfinite, (x, y, heading, speed))) or speed < 0:
                raise ValueError("invalid vehicle")
            payload.extend(struct.pack("<IBffff", vehicle, types.index(kind), x-dx, y-dy, heading, speed))
    payload.extend(hashlib.sha256(payload).digest())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=out_path.parent, delete=False) as f:
        f.write(payload)
    Path(f.name).replace(out_path)
    print(controller, len(frames), len(payload), out_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fcd", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--signals", type=Path)
    parser.add_argument("--controller", default="actuated")
    args = parser.parse_args(argv)
    bake(args.fcd, args.signals, args.out, args.controller)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
