"""Make the website's animated people (viewer/street) from the city kit's people.bin.

    python scripts/pack_street_people.py <kit folder> <site/street> [name of the file, such as children]

Each figure keeps its full mesh. Joint movement becomes one 3x4 matrix per joint and frame in half floats,
which the browser reads as a picture, so one draw call animates every copy of a figure.
The figures are Microsoft Rocketbox avatars (MIT): illustrative people, not observed pedestrians.
"""

import gzip
import json
import struct
import sys
from pathlib import Path

import numpy as np

KEEP = {0: 1, 1: 2, 2: 2, 3: 2, 4: 2}  # clip number -> use every nth frame; clips 1-4 move slowly


def read(path):
    data, at = path.read_bytes(), 4
    if data[:4] != b"KPL1":
        raise ValueError(f"Not a people file: {path}")

    def take(kind, count):
        nonlocal at
        out = np.frombuffer(data, kind, count, at)
        at += out.nbytes
        return out

    people, joints = take("<i4", 2)
    for _ in range(people):
        name = bytes(take("u1", take("<i4", 1)[0])).decode()
        levels = []
        for _ in range(2):
            n, t = take("<i4", 2)
            levels.append(
                {"p": take("<f4", 3 * n).reshape(-1, 3), "n": take("<f4", 3 * n).reshape(-1, 3), "uv": take("<f4", 2 * n),
                     "bone": take("u1", 4 * n), "weight": take("<f4", 4 * n), "tri": take("<i4", 3 * t).reshape(-1, 3)}
            )  # fmt: skip
        rest = take("<f4", 3 * joints).reshape(-1, 3)
        clips = []
        for _ in range(5):
            frames = int(take("<i4", 1)[0])
            rate, stride = (float(v) for v in take("<f4", 2))
            clips.append((rate, stride, take("<f4", 7 * frames * joints).reshape(frames, joints, 7)))
        yield name, levels, rest, clips


def matrices(rest, pose):
    """Skinning matrices of a clip in the browser's right-handed axes (z turned round)."""
    x, y, z, w = np.moveaxis(pose[..., 3:] / np.linalg.norm(pose[..., 3:], axis=-1, keepdims=True), -1, 0)
    turn = np.stack(
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
         2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
         2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1,
    ).reshape(*x.shape, 3, 3)  # fmt: skip
    move = pose[..., :3] - np.einsum("fjab,jb->fja", turn, rest)
    out = np.concatenate([turn, move[..., None]], -1)
    flip = np.array([1, 1, -1, 1])
    return out * flip[:3, None] * flip


def main(kit, site, called="people"):
    blob, people = bytearray(), []

    def add(array):
        while len(blob) % 4:
            blob.append(0)
        at = len(blob)
        blob.extend(array.tobytes())
        return [at, int(array.size)]

    for name, levels, rest, clips in read(kit / "people.bin"):
        mesh = levels[0]
        axis = np.array([1, 1, -1], np.float32)
        normal = np.zeros((len(mesh["n"]), 4), np.int8)
        normal[:, :3] = np.round(mesh["n"] * axis * 127)
        weight = np.round(mesh["weight"].reshape(-1, 4) * 255).astype(np.uint8)
        rows, parts = 0, []
        moves = []
        for k, (rate, stride, pose) in enumerate(clips):
            pose = pose[:: KEEP[k]]
            parts.append([rows, len(pose), rate / KEEP[k], stride])
            rows += len(pose)
            moves.append(matrices(rest, pose))
        joint = np.concatenate(moves).astype(np.float16)
        people.append(
            {"name": name, "p": add((mesh["p"] * axis).astype("<f4")), "n": add(normal), "uv": add(mesh["uv"]), "bone": add(mesh["bone"]),
                 "weight": add(weight), "i": add(mesh["tri"][:, [0, 2, 1]].astype("<u2")), "rows": rows, "joints": joint.shape[1], "move": add(joint), "clips": parts}
        )  # fmt: skip
    head = json.dumps({"people": people}, separators=(",", ":")).encode()
    data = b"KTP1" + struct.pack("<i", len(head)) + head
    data += bytes(-len(data) % 4) + bytes(blob)
    out = site / f"{called}.ktp.gz"
    out.write_bytes(gzip.compress(data, 9, mtime=0))
    print(len(people), "people,", out.stat().st_size >> 10, "KB in", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
