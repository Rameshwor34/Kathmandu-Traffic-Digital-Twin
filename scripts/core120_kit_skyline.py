"""Paint the Himalaya band seen from the city core: real bearings and heights, invented rock detail.

Peak positions and elevations are published coordinates rounded to 0.01 degree. The ridge between
them, gullies and snow cover are procedural and labelled as interpretation in the viewer.

    python scripts/core120_kit_skyline.py --out .ktdt_cache/core120/kit
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter, map_coordinates

# name, latitude, longitude, elevation (m)
PEAKS = [
    ("Annapurna II", 28.53, 84.12, 7937), ("Himalchuli", 28.43, 84.64, 7893), ("Manaslu", 28.55, 84.56, 8163),
    ("Ganesh I", 28.39, 85.13, 7422), ("Ganesh II", 28.38, 85.06, 7118), ("Langtang Lirung", 28.26, 85.52, 7227),
    ("Dorje Lakpa", 28.17, 85.78, 6966), ("Gaurishankar", 27.95, 86.34, 7134),
]  # fmt: skip
EYE = (27.70, 85.33, 1330.0)
WEST, EAST, LOW, HIGH = -70.0, 92.0, -0.5, 6.5


def sight(lat, lon, high):
    """Bearing, elevation angle (curvature and standard refraction included) and distance."""
    a, b = np.radians((EYE[0], lat))
    d = np.radians(lon - EYE[1])
    bearing = np.degrees(np.arctan2(np.sin(d) * np.cos(b), np.cos(a) * np.sin(b) - np.sin(a) * np.cos(b) * np.cos(d)))
    gone = 6371000 * np.arccos(np.sin(a) * np.sin(b) + np.cos(a) * np.cos(b) * np.cos(d))
    drop = gone**2 / (2 * 6371000) * (1 - 0.13)
    return bearing, np.degrees(np.arctan2(high - EYE[2] - drop, gone)), gone


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    w, h = 8192, 512
    rng = np.random.default_rng(6)
    seen = sorted((*sight(a, b, c)[:2], name) for name, a, b, c in PEAKS)
    for bearing, angle, name in seen:
        print(f"{name:16s} bearing {bearing:6.1f} elevation {angle:5.2f} deg")
    # A synthetic height field: each summit at its true place and height, ridged noise between them.
    angle = np.linspace(HIGH, LOW, h)
    az = np.linspace(WEST, EAST, w, dtype=np.float32)
    far = np.linspace(46, 125, 620, dtype=np.float32)
    east, north = far[:, None] * np.sin(np.radians(az)), far[:, None] * np.cos(np.radians(az))
    ridged = np.zeros_like(east)
    for size, weight in ((22, 0.42), (10, 0.26), (4.6, 0.16), (2.1, 0.10), (1.0, 0.06)):  # km
        grid = gaussian_filter(rng.normal(size=(1024, 1024)).astype(np.float32), 4, mode="wrap")
        grid = (1 - np.abs(grid) / (1.7 * grid.std())).clip(0, 1)
        at = [(north / size * 14) % 1024, (east / size * 14) % 1024]
        ridged += weight * map_coordinates(grid, at, order=1, mode="grid-wrap")
    line = PchipInterpolator(*np.array(sorted((b, d / 1000) for (b, _, d) in (sight(*p[1:]) for p in PEAKS))).T)
    crest = line(np.clip(az, -51, 74)).astype(np.float32)
    ahead = crest - far[:, None]
    field = 5250 + 2300 * (ridged - 0.5) - 150 * ahead.clip(0) - 60 * (-ahead).clip(0)
    for _, lat, lon, top in PEAKS:
        b, _, d = sight(lat, lon, top)
        x, y = d / 1000 * np.sin(np.radians(b)), d / 1000 * np.cos(np.radians(b))
        gap = np.hypot(east - x, north - y)
        field = np.maximum(field, top - 560 * (gap * (1.75 - 1.5 * ridged)) ** 0.82)
    field = np.minimum(field, 8163)
    metres = far[:, None] * 1000
    up = np.degrees(np.arctan2(field - EYE[2] - metres**2 / (2 * 6371000) * 0.87, metres))
    top = np.maximum.accumulate(up, axis=0)
    hit = np.stack([(top[:, i][None] >= angle[:, None]).argmax(1) for i in range(w)], 1)
    solid = np.clip((top[-1][None] - angle[:, None]) / ((HIGH - LOW) / h) + 0.5, 0, 1)
    across = np.gradient(field, axis=1) / (metres * np.radians((EAST - WEST) / w))
    deep = np.gradient(field, axis=0) / ((far[1] - far[0]) * 1000)
    sun = np.radians(150 - az)  # morning light from the south-east
    light = (0.55 - across * np.sin(sun) * 0.62 + deep * np.cos(sun) * 0.45) / np.sqrt(1 + across**2 + deep**2)
    take = np.arange(w)
    light, high, slope = light[hit, take], field[hit, take], np.hypot(across, deep)[hit, take]
    light = np.clip(light * 1.25, 0.1, 1)[..., None]
    white = np.clip((high - 4700) / 700, 0, 1) * np.clip((1.9 - slope) / 0.6, 0.25, 1)
    snow = light * np.array([1.0, 0.99, 0.97]) + (1 - light) * np.array([0.44, 0.55, 0.74])
    rock = np.array([0.36, 0.42, 0.53]) * (0.6 + 0.6 * light)
    rgb = rock * (1 - white[..., None]) + snow * white[..., None]
    veil = np.clip(1 - (angle[:, None] - LOW) / 3.6, 0, 1) ** 1.2 * np.ones((1, w))
    rgb = rgb * (1 - 0.7 * veil[..., None]) + np.array([0.74, 0.82, 0.91]) * 0.7 * veil[..., None]
    alpha = solid * (1 - 0.95 * veil)
    image = np.dstack([rgb, alpha]).clip(0, 1)
    Image.fromarray((image * 255).astype(np.uint8), "RGBA").save(args.out / "skyline.png")
    (args.out / "skyline.json").write_text(
        json.dumps({"west": WEST, "east": EAST, "low": LOW, "high": HIGH, "peaks": [s[2] for s in seen]})
    )


if __name__ == "__main__":
    main()
