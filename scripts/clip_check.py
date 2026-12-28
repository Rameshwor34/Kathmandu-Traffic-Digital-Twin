"""Read only technical metadata from a local traffic test clip. No network or inference."""

import argparse
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path


def summarize(probe, size):
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    secs = float(
        v.get("duration", "N/A")
        if v.get("duration", "N/A") != "N/A"
        else probe["format"]["duration"]
    )
    if not math.isfinite(secs) or secs <= 0:
        raise ValueError("duration unavailable")
    fps = float(Fraction(v["avg_frame_rate"]))
    angle = int(
        next((d["rotation"] for d in v.get("side_data_list", []) if "rotation" in d), 0)
    )
    w, h = int(v["width"]), int(v["height"])
    if angle % 180:
        w, h = h, w
    flags = []
    if min(w, h) < 1080 or w < h:
        flags.append("check landscape framing and resolution")
    if fps < 24:
        flags.append("check fast motorcycles for motion blur and missed frames")
    if secs < 60:
        flags.append("record a longer test for the storage estimate")
    if any(s["codec_type"] == "audio" for s in probe["streams"]):
        flags.append("audio stream present, check privacy before use")
    return {
        "width": w,
        "height": h,
        "average_fps": round(fps, 2),
        "seconds": round(secs, 3),
        "estimated_GB_190_min_with_25pct_margin": round(
            size / secs * 11400 * 1.25 / 1e9, 2
        ),
        "flags": flags,
        "manual_checks": "Verify exits, time, signal visibility, occlusion and privacy by playback. No vehicles counted.",
    }


def inspect_clip(path):
    path = path.resolve(strict=True)
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-show_entries",
            "stream=codec_type,width,height,avg_frame_rate,duration:stream_side_data=rotation:format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return summarize(json.loads(proc.stdout), path.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    try:
        print(json.dumps(inspect_clip(parser.parse_args().clip), indent=2))
    except (
        OSError,
        ValueError,
        KeyError,
        StopIteration,
        ZeroDivisionError,
        subprocess.SubprocessError,
    ) as exc:
        parser.error(
            f"cannot verify a readable video stream with timing information: {exc}"
        )
