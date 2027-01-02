"""Generate the weathered facade, road, paving, ground and roof textures of the Unity city.

Everything is procedural and illustrative: no photograph, no surveyed facade. Then pack every kit
image into block-compressed files with mipmaps that Unity loads without decoding.

    python scripts/core120_kit_surfaces.py --out .ktdt_cache/core120/kit
"""

import argparse
import io
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates

# wall kind, wall colour, trim colour, second wall colour for bands or peeling
FRONTS = [
    ("brick", "9A4B36", "A79D8E", "8D8678"), ("plaster", "D9C8A6", "EFE8D8", "B9AD97"),
    ("plaster", "A9BFB4", "E6E4D8", "9AA39B"), ("plaster", "C07A55", "E8D9C4", "A89A8A"),
    ("cement", "A19C92", "B7B2A6", "8B867D"), ("newar", "85402E", "3A2418", "7A3A2A"),
    ("plaster", "E2D3A4", "F1EBDB", "B8AE93"), ("plaster", "CFA052", "EEE3C8", "B09A6C"),
    ("brick", "A85A3E", "D8D0C0", "9A9284"), ("plaster", "D3A39A", "F0E6DC", "B39C95"),
    ("plaster", "8FB0C4", "E9ECEA", "95A4AC"), ("plaster", "CC8A76", "EADFD2", "A8978C"),
    ("cement", "B9B6AE", "CFCBC0", "97938A"), ("newar", "93492F", "4A2E1C", "84412C"),
    ("plaster", "DDDAD0", "F2F0EA", "B2ADA1"), ("plaster", "B7C08A", "ECEBD8", "A3A68A"),
]  # fmt: skip
ROOFS = [
    ("slab", "968D84"), ("slab", "A9A299"), ("sheet", "8CA3A8"), ("tile", "B16348"), ("tile", "A54A38"),
    ("tile", "77493A"), ("tile", "78342D"), ("slab", "D6D3C6"), ("slab", "858580"), ("sheet", "527E9B"),
    ("slab", "6A645C"), ("slab", "A8946A"),
]  # fmt: skip


def colour(code):
    return np.array([int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def noise(size, sigma, rng):
    """Tileable smooth noise stretched to 0..1."""
    step = max(1, int(min(np.atleast_1d(sigma)) // 4))
    small = gaussian_filter(rng.random((size // step, size // step), np.float32), np.array(sigma) / step, mode="wrap")
    lo, hi = np.percentile(small, (1, 99))
    small = ((small - lo) / (hi - lo)).clip(0, 1)
    if step == 1:
        return small
    at = (np.arange(size, dtype=np.float32) + 0.5) / step - 0.5
    rows = map_coordinates(small, np.meshgrid(at, np.arange(small.shape[1]), indexing="ij"), order=1, mode="grid-wrap")
    return map_coordinates(rows, np.meshgrid(np.arange(size), at, indexing="ij"), order=1, mode="grid-wrap")


def bump(height, metres, size):
    """Normal map from a height map in metres, green up (image row 0 is the top)."""
    step = size / metres
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * step / 2
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * step / 2
    n = np.dstack([-gx, gy, np.ones_like(gx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n


def save(out, name, albedo, height, smooth, shade, metres, metal=None, small=2):
    size = albedo.shape[0]
    Image.fromarray((albedo.clip(0, 1) * 255).astype(np.uint8)).save(out / f"{name}.png", compress_level=1)
    n = bump(height, metres, size)
    Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).resize((size // small,) * 2, Image.BOX).save(
        out / f"{name}_n.png", compress_level=1
    )
    mask = np.dstack([np.zeros_like(shade) if metal is None else metal, shade, np.ones_like(shade), smooth])
    Image.fromarray((mask.clip(0, 1) * 255).astype(np.uint8), "RGBA").resize((size // small,) * 2, Image.BOX).save(
        out / f"{name}_m.png", compress_level=1
    )


def bricks(size, metres, rng, long=0.235, high=0.075, joint=0.010):
    """Running bond as (joint share, brick tone); courses and bricks are rounded to tile."""
    rows = round(metres / high / 2) * 2
    cols = round(metres / long)
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size
    v = y * rows
    row = np.floor(v).astype(int)
    u = x * cols + 0.5 * (row % 2)
    col = np.floor(u).astype(int) % cols
    du, dv = np.abs(u % 1 - 0.5) * metres / cols, np.abs(v % 1 - 0.5) * metres / rows
    gap = np.maximum(du - (metres / cols / 2 - joint), dv - (metres / rows / 2 - joint))
    tone = rng.random((rows, cols)).astype(np.float32)
    return (gap / joint * 1.3 + 0.1).clip(0, 1), tone[row % rows, col]


class Wall:
    """Four bays by four floors, 12 m by 12 m, painted in three layers."""

    def __init__(self, size, rng):
        self.size, self.rng, self.scale = size, rng, size / 12
        self.rgb = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        self.high = Image.new("F", (size, size), 0)
        self.gloss = Image.new("L", (size, size), 0)
        self.draw = [ImageDraw.Draw(i) for i in (self.rgb, self.high, self.gloss)]

    def rect(self, x, y, w, h, tone, high, gloss=40):
        """Metres from the top-left corner; high is relief in metres."""
        s = self.scale
        box = [x * s, y * s, (x + w) * s - 1, (y + h) * s - 1]
        if box[2] <= box[0] or box[3] <= box[1]:
            return
        c = tuple(int(255 * min(1, max(0, v))) for v in tone)
        self.draw[0].rectangle(box, fill=(*c, 255))
        self.draw[1].rectangle(box, fill=float(high))
        self.draw[2].rectangle(box, fill=gloss)

    def window(self, x, y, w, h, kind, frame, trim):
        rng = self.rng
        depth = -0.13
        self.rect(x - 0.09, y - 0.09, w + 0.18, h + 0.18, trim, 0.035, 50)
        self.rect(x, y, w, h, frame * 0.45, depth, 30)
        panes = {"slide": 2, "timber": 3, "door": 2, "small": 1, "grille": 3, "shutter": 2, "lattice": 1}[kind]
        rail = 0.05 if kind != "lattice" else 0.10
        each = (w - rail) / panes
        top = 0.36 if h > 1.2 and kind != "slide" else 0
        drape = rng.random() < 0.55
        tint = colour(rng.choice(["B9A58A", "C9C4B8", "8C4A44", "6B7F8C", "A8906A", "7D8B6A"])) * 0.55
        for k in range(panes):
            px, pw = x + rail + each * k, each - rail
            glass = colour("26323A") * rng.uniform(0.7, 1.35)
            self.rect(px - rail, y, rail, h, frame, depth + 0.05, 70)
            if kind == "shutter":
                self.rect(px, y + rail, pw, h - 2 * rail, glass, depth, 215)
                continue
            if top:
                self.rect(px, y + rail, pw, top - rail, glass * 1.25, depth, 220)
            self.rect(px, y + top + rail, pw, h - top - 2 * rail, glass, depth, 220)
            if drape and kind != "small":
                share = rng.uniform(0.25, 1)
                for f in range(int(pw * share / 0.06)):
                    fold = tint * (0.72 + 0.28 * np.sin(f * 2.1) ** 2)
                    self.rect(px + 0.06 * f, y + top + rail, 0.06, h - top - 2 * rail, fold, depth, 130)
        self.rect(x + w - rail, y, rail, h, frame, depth + 0.05, 70)
        self.rect(x, y, w, rail, frame, depth + 0.05, 70)
        self.rect(x, y + h - rail, w, rail, frame, depth + 0.05, 70)
        if top:
            self.rect(x, y + top, w, rail, frame, depth + 0.05, 70)
        if kind in ("grille", "small"):
            iron = colour(rng.choice(["2B2D30", "4A3A2C", "D8D4C8", "35503F"]))
            for k in range(1, int(w / 0.12)):
                self.rect(x + k * 0.12 - 0.008, y, 0.016, h, iron, -0.02, 90)
            for k in range(1, int(h / 0.38)):
                self.rect(x, y + k * 0.38, w, 0.018, iron, -0.02, 90)
        if kind == "shutter":
            tone = colour(rng.choice(["3F6B55", "6B4A30", "2F5C73", "7A3B2E", "52663B"]))
            for side in (-1, 1):
                sx = x - 0.05 - w / 2 if side < 0 else x + w + 0.05
                self.rect(sx, y, w / 2, h, tone, 0.05, 60)
                for k in range(int((h - 0.16) / 0.075)):
                    self.rect(sx + 0.06, y + 0.08 + 0.075 * k, w / 2 - 0.12, 0.038, tone * 0.62, 0.035, 50)
        self.rect(x - 0.14, y + h + 0.09, w + 0.28, 0.07, trim * 0.95, 0.10, 45)

    def newar(self, x, y, w, h, trim):
        """Dark carved timber window: stepped frame, wide lintel and a lattice screen."""
        wood = trim
        self.rect(x - 0.42, y - 0.20, w + 0.84, 0.14, wood * 1.1, 0.09, 45)
        self.rect(x - 0.30, y + h + 0.06, w + 0.60, 0.13, wood * 1.1, 0.09, 45)
        for k, step in enumerate((0.16, 0.10, 0.05)):
            self.rect(x - step, y - step, w + 2 * step, h + 2 * step, wood * (0.8 + 0.25 * k), 0.06 - 0.03 * k, 45)
        self.rect(x, y, w, h, colour("120D0A"), -0.09, 30)
        s = self.scale
        for a in np.arange(-h, w + h, 0.085):
            for sign in (1, -1):
                t = np.linspace(0, h, 2)
                xs = x + a + (t if sign > 0 else h - t)
                lo, hi = xs.min(), xs.max()
                if hi < x or lo > x + w:
                    continue
                pts = []
                for q in np.linspace(0, h, 24):
                    px = x + a + (q if sign > 0 else h - q)
                    if x <= px <= x + w:
                        pts.append((px * s, (y + q) * s))
                if len(pts) > 1:
                    c = tuple(int(255 * v) for v in (wood * 1.35).clip(0, 1))
                    self.draw[0].line(pts, fill=(*c, 255), width=max(1, int(0.022 * s)))
                    self.draw[1].line(pts, fill=-0.03, width=max(1, int(0.022 * s)))


def front(style, size, out):
    kind, base, trim, other = FRONTS[style]
    rng = np.random.default_rng(700 + style)
    base, trim, other = colour(base), colour(trim), colour(other)
    wall = Wall(size, rng)
    metres = 12.0
    grime, fine, blot = noise(size, 90, rng), noise(size, 2, rng), noise(size, 26, rng)
    streak = noise(size, (150, 5), rng)
    grain = rng.random((size, size), np.float32)
    albedo = np.ones((size, size, 3), np.float32) * base
    high = (fine - 0.5) * 0.004 + (blot - 0.5) * 0.008
    smooth = np.full((size, size), 0.13, np.float32)
    if kind in ("brick", "newar"):
        gap, tone = bricks(size, metres, rng, high=0.062 if kind == "newar" else 0.078)
        ruddy = (0.66 + 0.55 * tone)[..., None] * base
        ruddy = np.where((tone > 0.92)[..., None], ruddy * 0.62, ruddy)
        mortar = colour("A59A8A" if kind == "brick" else "6E4636")
        albedo = ruddy * (1 - gap[..., None]) + mortar * gap[..., None]
        high += -0.011 * gap + 0.004 * tone
    if kind == "cement":
        albedo = albedo * (0.84 + 0.3 * blot[..., None])
    albedo *= (0.90 + 0.12 * fine + 0.06 * grain + 0.10 * (grime - 0.5))[..., None]
    if kind == "plaster":  # peeling paint with render and a little brick behind
        lost = ((blot * 0.55 + fine * 0.18 + grime * 0.42) - 0.80).clip(0, 1) * 30
        lost = lost.clip(0, 1)
        gap, tone = bricks(size, metres, rng)
        behind = np.where((blot > 0.9)[..., None], colour("8F4C38") * (0.7 + 0.5 * tone[..., None]), other)
        albedo = albedo * (1 - lost[..., None]) + behind * lost[..., None]
        high -= 0.006 * lost

    floor = size // 4
    frames = [colour(c) for c in ("6A4429", "4E3524", "E4E0D6", "8A8F92", "3C4A40", "7C5A3A")]
    frame = frames[style % len(frames)]
    kinds = {
        "newar": ["lattice"], "brick": ["timber", "grille", "shutter", "slide"],
        "cement": ["grille", "slide", "small", "timber"], "plaster": ["timber", "grille", "slide", "shutter", "door"],
    }[kind]  # fmt: skip
    for j in range(4):
        y0 = 3.0 * j
        # floor slab edge; brick houses show the concrete frame as well
        slab = trim if kind != "newar" else colour("6B3526")
        if kind == "cement":
            slab = trim * 0.96
        wall.rect(0, y0, metres, 0.24 if kind != "newar" else 0.10, slab * 0.97, 0.05, 40)
        wall.rect(0, y0 + 0.24, metres, 0.05, slab * 0.55, 0.0, 30)
        for i in range(4):
            x0 = 3.0 * i
            if kind in ("brick", "cement"):
                wall.rect(x0 - 0.14, y0, 0.28, 3.0, slab * 0.93, 0.03, 40)
                if i == 0:
                    wall.rect(metres - 0.14, y0, 0.14, 3.0, slab * 0.93, 0.03, 40)
            choice = kinds[int(rng.integers(len(kinds)))]
            tint = frame * rng.uniform(0.85, 1.1)
            if kind == "newar":
                if (i + j * 2) % 3 == 0:  # a wide triple window beside plainer ones
                    wall.newar(x0 + 0.62, y0 + 0.80, 1.76, 1.25, trim)
                    for q in (1, 2):
                        wall.rect(x0 + 0.62 + 0.587 * q - 0.05, y0 + 0.80, 0.10, 1.25, trim * 1.15, 0.03, 45)
                else:
                    wall.newar(x0 + 1.05, y0 + 0.90, 0.9, 1.05, trim)
                continue
            if choice == "small":
                wall.window(x0 + 1.15, y0 + 0.75, 0.7, 0.6, choice, tint, trim)
            elif choice == "door":
                wall.window(x0 + 0.95, y0 + 0.62, 1.1, 2.2, choice, tint, trim)
                iron = colour("2E3134") if rng.random() < 0.6 else colour("E0DCD0")
                wall.rect(x0 + 0.35, y0 + 2.86, 2.3, 0.13, slab, 0.2, 40)
                for k in range(24):
                    wall.rect(x0 + 0.40 + 0.095 * k, y0 + 1.98, 0.02, 0.9, iron, 0.18, 90)
                wall.rect(x0 + 0.35, y0 + 1.93, 2.3, 0.05, iron, 0.2, 90)
            else:
                w = {"slide": 1.75, "timber": 1.65, "grille": 1.5, "shutter": 1.0}[choice]
                wall.window(x0 + 1.5 - w / 2, y0 + 0.72, w, 1.4, choice, tint, trim)
            # concrete sun-shade above the opening
            wall.rect(x0 + 0.45, y0 + 0.52, 2.1, 0.075, slab * 1.02, 0.22, 40)
            if rng.random() < 0.10 and kind != "newar":
                wall.rect(x0 + 2.52, y0 + 2.25, 0.42, 0.55, colour("D9D9D2"), 0.25, 90)
                wall.rect(x0 + 2.55, y0 + 2.33, 0.36, 0.36, colour("5A5C5C"), 0.24, 60)
        if kind != "newar" and j % 2 == 0:
            pipe = colour(rng.choice(["8D8A84", "C9C6BD", "5B4A3C"]))
            at = 3.0 * float(rng.integers(1, 4)) + 0.22
            for q in range(4):
                wall.rect(at, 3.0 * q, 0.07, 3.0, pipe * (1 if q else 0.95), 0.06, 80)

    paint = np.asarray(wall.rgb, np.float32) / 255
    solid = paint[..., 3:]
    relief = np.asarray(wall.high, np.float32)
    gloss = np.asarray(wall.gloss, np.float32) / 255
    glass = solid[..., 0] * (gloss > 0.5)
    worn = paint[..., :3] * (0.88 + 0.10 * grime + 0.08 * fine + 0.05 * grain)[..., None]
    albedo = albedo * (1 - solid) + np.where(glass[..., None] > 0, paint[..., :3], worn) * solid
    high = np.where(solid[..., 0] > 0, relief + high * 0.4, high)
    smooth = np.where(solid[..., 0] > 0, gloss, smooth)

    # soft sky shading below ledges and inside reveals, from the relief itself
    wide = gaussian_filter(high, size / 12 * 0.16, mode="wrap")
    near = gaussian_filter(high, size / 12 * 0.04, mode="wrap")
    above = np.roll(wide, int(size / 12 * 0.18), 0)
    shade = 1 - ((near - high) * 2.6).clip(0, 0.45) - ((above - high) * 3.4).clip(0, 0.5)
    shade = shade.clip(0.28, 1)
    # rain streaks start at ledges and fade down the wall
    y = (np.arange(size) % floor) / floor
    run = (1 - y)[:, None] ** 1.4
    sill = np.zeros((size, size), np.float32)
    ledge = gaussian_filter((relief > 0.08).astype(np.float32), (1, 4), mode="wrap")
    for k in range(1, 26):
        sill = np.maximum(sill, np.roll(ledge, int(k * size / 12 * 0.045), 0) * (1 - k / 26))
    dirt = ((streak - 0.50) * 2.2).clip(0, 1) * (0.45 * run + 0.6 * sill) + 0.22 * ((grime - 0.6) * 2.5).clip(0, 1)
    dirt = (dirt * (1 - 0.8 * glass)).clip(0, 0.72)[..., None]
    albedo = albedo * (1 - dirt) + colour("3B352E") * dirt
    albedo *= (0.50 + 0.50 * shade)[..., None]
    if kind in ("plaster", "cement"):  # hairline cracks follow a warped noise contour
        line = np.abs(noise(size, 60, rng) + 0.04 * fine - 0.5)
        crack = (1 - line / 0.0018).clip(0, 1) * (grime > 0.45) * (1 - solid[..., 0])
        albedo *= (1 - 0.5 * crack)[..., None]
        high -= 0.004 * crack
    high = np.where(glass > 0, -0.13, high)
    save(out, f"front{style}", albedo, high * 0.8, smooth * (1 - 0.5 * dirt[..., 0]), shade, metres)


def road(size, out):
    rng = np.random.default_rng(41)
    metres = 12.0
    stones, fine, broad, mid = rng.random((size, size), np.float32), noise(size, 1.6, rng), noise(size, 150, rng), noise(
        size, 40, rng
    )
    pebble = noise(size, 3.2, rng)
    tone = 0.215 + 0.05 * broad + 0.04 * mid + 0.06 * (pebble - 0.5) + 0.05 * (stones - 0.5)
    tone += 0.11 * ((fine - 0.86) * 7).clip(0, 1)
    high = 0.0045 * pebble + 0.003 * fine
    smooth = 0.20 + 0.16 * broad
    albedo = tone[..., None] * np.array([1.03, 1.0, 0.96], np.float32)
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) * metres / size
    for _ in range(5):  # rectangular trench and pothole patches
        cx, cy = rng.uniform(1.5, 10.5, 2)
        w, h = rng.uniform(0.4, 1.3), rng.uniform(0.35, 1.2)
        wob = 0.05 * (mid - 0.5) * 2
        edge = np.maximum(np.abs(x - cx) - w, np.abs(y - cy) - h) + wob
        inside = (-edge / 0.03).clip(0, 1)
        rim = np.exp(-((edge / 0.035) ** 2))
        new = (0.165 + 0.05 * pebble + 0.04 * (stones - 0.5)) * rng.uniform(0.85, 1.35)
        albedo = albedo * (1 - inside[..., None]) + new[..., None] * inside[..., None]
        albedo *= (1 - 0.28 * rim)[..., None]
        high += 0.006 * inside - 0.006 * rim
    veil = noise(size, 70, rng)
    for s, wide, where in ((75, 0.0024, 0.42), (28, 0.0045, 0.62)):
        line = np.abs(noise(size, s, rng) + 0.05 * (fine - 0.5) - 0.5)
        crack = (1 - line / wide).clip(0, 1) * (veil > where)
        albedo *= (1 - 0.68 * crack)[..., None]
        high -= 0.012 * crack
    dust = ((noise(size, 110, rng) - 0.45) * 1.2 + 0.25 * (mid - 0.5)).clip(0, 0.38)[..., None]
    albedo = albedo * (1 - dust) + colour("8C7C66") * (0.8 + 0.3 * pebble[..., None]) * dust
    shade = (1 - ((gaussian_filter(high, 6, mode="wrap") - high) * 60).clip(0, 0.5)).clip(0, 1)
    save(out, "asphalt", albedo, high, smooth, shade, metres, small=1)


def paving(size, out):
    """Irregular stone flags in running courses, dusty joints with some grass."""
    rng = np.random.default_rng(42)
    metres = 6.0
    rows = 12
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size
    wob = (noise(size, 30, rng) - 0.5) * 0.02
    v = ((y + wob * 0.35) % 1) * rows
    row = np.floor(v).astype(int) % rows
    shift = rng.random(rows)
    cols = rng.integers(6, 10, rows)
    u = ((x + wob * 0.35 + shift[row]) % 1) * cols[row]
    col = np.floor(u).astype(int)
    du = np.minimum(u % 1, 1 - u % 1) * metres / cols[row]
    dv = np.minimum(v % 1, 1 - v % 1) * metres / rows
    gap = (1 - np.minimum(du, dv) / 0.013).clip(0, 1)
    edge = (1 - np.minimum(du, dv) / 0.04).clip(0, 1)
    tone = rng.random((rows, 12)).astype(np.float32)[row, col]
    hue = rng.random((rows, 12)).astype(np.float32)[row, col][..., None]
    fine, pit = noise(size, 2, rng), noise(size, 6, rng)
    grime = noise(size, 70, rng)
    stone = colour("8F887D") * (1 - hue) + colour("9C8672") * hue
    albedo = stone * (0.72 + 0.34 * tone + 0.16 * (fine - 0.5) + 0.20 * (pit - 0.5))[..., None]
    joint = colour("4F463A") * (1 - 0.4 * (grime[..., None] > 0.62)) + colour("3F5126") * 0.4 * (grime[..., None] > 0.62)
    albedo = albedo * (1 - gap[..., None]) + joint * gap[..., None]
    albedo *= (1 - 0.22 * edge)[..., None]
    stain = ((grime - 0.5) * 1.3).clip(0, 0.45)[..., None]
    albedo = albedo * (1 - stain) + colour("5D5245") * stain
    high = -0.014 * gap - 0.005 * edge + 0.006 * tone + 0.0035 * pit + 0.0015 * fine
    shade = 1 - 0.55 * gap - 0.1 * edge
    save(out, "paving", albedo, high, 0.20 + 0.18 * (1 - gap) * (1 - pit), shade, metres, small=1)


def brick(size, out):
    """Plain fine Newar brickwork for temples and walls."""
    rng = np.random.default_rng(45)
    gap, tone = bricks(size, 4.0, rng, high=0.062, joint=0.006)
    fine, grime = noise(size, 2, rng), noise(size, 90, rng)
    albedo = colour("8A4630") * (0.64 + 0.55 * tone + 0.14 * (fine - 0.5))[..., None]
    albedo = albedo * (1 - gap[..., None]) + colour("6B4434") * gap[..., None]
    albedo *= (0.84 + 0.22 * grime)[..., None]
    save(out, "brick", albedo, -0.006 * gap + 0.003 * tone + 0.001 * fine, 0.16 + 0.05 * tone, 1 - 0.4 * gap, 4.0, small=1)


def setts(size, out):
    """Herringbone brick for squares and lanes of the old cities."""
    rng = np.random.default_rng(43)
    metres = 4.0
    n = 32  # short modules across; a brick is two modules by one
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size * n
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    k = (i + j) % 4
    level = k < 2
    across = np.where(level, i - k, i)
    fx = np.where(level, x - i + k, x - i)
    down = np.where(level, j, j - np.where(k == 2, 0, 1))
    fy = np.where(level, y - j, y - down)
    w, h = np.where(level, 2.0, 1.0), np.where(level, 1.0, 2.0)
    near = np.minimum(np.minimum(fx, w - fx), np.minimum(fy, h - fy)) * metres / n
    gap = (1 - near / 0.007).clip(0, 1)
    pick = rng.random((n, n)).astype(np.float32)
    tone = pick[down % n, across % n]
    fine, grime = noise(size, 2, rng), noise(size, 60, rng)
    albedo = colour("8E5440") * (0.62 + 0.5 * tone + 0.18 * (fine - 0.5))[..., None]
    albedo = albedo * (1 - gap[..., None]) + colour("4C4036") * gap[..., None]
    dust = ((grime - 0.4) * 0.9).clip(0, 0.5)[..., None]
    albedo = albedo * (1 - dust) + colour("82705E") * dust
    high = -0.009 * gap + 0.005 * tone + 0.002 * fine
    save(out, "setts", albedo, high, np.full_like(gap, 0.18), 1 - 0.5 * gap, metres, small=1)


def ground(size, out):
    """Detail texture: grey-centred grass and soil grain, normal and smoothness in one map."""
    rng = np.random.default_rng(44)
    blades = noise(size, (5, 1.2), rng) * 0.5 + noise(size, (1.2, 5), rng) * 0.5
    clod, broad = noise(size, 14, rng), noise(size, 60, rng)
    tone = 0.5 + 0.34 * (blades - 0.5) + 0.26 * (clod - 0.5) + 0.20 * (broad - 0.5)
    n = bump(0.03 * blades + 0.05 * clod, 5.0, size)
    packed = np.dstack([tone, n[..., 1] * 0.5 + 0.5, np.full_like(tone, 0.5), n[..., 0] * 0.5 + 0.5])
    Image.fromarray((packed.clip(0, 1) * 255).astype(np.uint8), "RGBA").save(out / "ground_d.png")


SHOPS = ["grocer", "cloth", "shutter", "phones", "pots", "fruit", "medicine", "shutter", "books", "shoes", "sweets",
         "fabric", "shutter", "tools", "tea", "craft"]  # fmt: skip
GOODS = ["B5332A", "D9A441", "3E7C4F", "2F5F8F", "E6E0D0", "7C3F73", "CF6A2B", "4B4B4B", "8FB8C9", "C7B08A"]


def shops(out):
    """Sixteen open or shuttered shop bays, 4.2 m by 2.9 m each, in a 4 by 4 sheet."""
    cell = 1024
    sheet = Image.new("RGB", (4 * cell, 4 * cell))
    high = Image.new("F", (4 * cell, 4 * cell), 0)
    for k, kind in enumerate(SHOPS):
        rng = np.random.default_rng(900 + k)
        image, deep = Image.new("RGB", (cell, cell)), Image.new("F", (cell, cell), 0)
        pen, dig = ImageDraw.Draw(image), ImageDraw.Draw(deep)
        sx, sy = cell / 4.2, cell / 2.9

        def box(x, y, w, h, tone, z=0.0, pen=pen, dig=dig):
            r = [x * sx, y * sy, (x + w) * sx - 1, (y + h) * sy - 1]
            if r[2] > r[0] and r[3] > r[1]:
                pen.rectangle(r, fill=tuple(int(255 * min(1, max(0, v))) for v in tone))
                dig.rectangle(r, fill=z)

        if kind == "shutter":
            tone = colour(["7B8B8F", "4F7A6B", "5B6E8C"][k // 5])
            for i in range(58):
                y = i * 0.05
                box(0, y, 4.2, 0.05, tone * (0.78 + 0.32 * (i % 2)), 0.01 * (i % 2))
            for x in (0, 2.05, 4.1):
                box(x, 0, 0.10, 2.9, tone * 0.55, 0.03)
            for x in (1.0, 3.1):
                box(x, 2.68, 0.16, 0.10, colour("2A2A2A"), 0.03)
            box(0, 2.82, 4.2, 0.08, colour("3A3632"), 0.03)
        else:
            glow = {"medicine": "C9D2CC", "phones": "B9C4CC", "sweets": "C9A878"}.get(kind, "8A745C")
            for i in range(40):  # back wall, brighter under the lamp
                f = np.exp(-(((i - 14) / 16) ** 2))
                box(0, i * 0.0725, 4.2, 0.08, colour(glow) * (0.16 + 0.34 * f), -0.3)
            box(0, 2.45, 4.2, 0.45, colour("4A4038") * 0.7, -0.3)
            rows = {"cloth": 0, "craft": 2, "fabric": 4, "tea": 2}.get(kind, 5)
            for r in range(rows):
                y = 0.42 + r * 0.38
                box(0.15, y + 0.30, 3.9, 0.035, colour("5E4630"), -0.1)
                x = 0.18
                while x < 3.95:
                    tone = colour(rng.choice(GOODS)) * rng.uniform(0.45, 0.95)
                    if kind == "medicine":
                        tone = tone * 0.35 + colour("E8ECE8") * 0.6
                    if kind == "pots":
                        tone = colour(rng.choice(["C9CDD0", "B8862E", "9A6A2C", "DADDDD"])) * rng.uniform(0.5, 1)
                    w = {"books": 0.035, "phones": 0.09, "fabric": 0.26, "shoes": 0.17, "pots": 0.24}.get(kind, 0.10)
                    w *= rng.uniform(0.7, 1.4)
                    h = rng.uniform(0.14, 0.29) if kind not in ("fabric", "books") else rng.uniform(0.24, 0.29)
                    box(x, y + 0.30 - h, w * 0.92, h, tone, -0.06)
                    box(x, y + 0.30 - h, w * 0.92, 0.02, tone * 1.5, -0.06)
                    if w > 0.06 and kind not in ("pots", "fabric"):
                        box(x + w * 0.15, y + 0.30 - h * 0.65, w * 0.6, h * 0.22, colour("E9E4D6") * 0.8, -0.06)
                    x += w + 0.008
            if kind in ("cloth", "craft", "shoes"):  # garments or hangings along a rail
                box(0.1, 0.42, 4.0, 0.025, colour("B9BCBE"), 0.0)
                for i in range(13):
                    tone = colour(rng.choice(GOODS + ["8C1F4B", "1D7A78", "D8457A"])) * rng.uniform(0.6, 1)
                    x, w, h = 0.14 + 0.305 * i, rng.uniform(0.2, 0.28), rng.uniform(0.75, 1.25)
                    box(x, 0.45, w, h, tone, 0.02)
                    for f in range(4):
                        box(x + w * f / 4, 0.47, w * 0.10, h - 0.04, tone * 0.66, 0.0)
                    if kind == "craft":
                        box(x + w * 0.2, 0.62, w * 0.6, h * 0.5, colour("D9A441") * 0.9, 0.03)
            top = {"fruit": "3F6B45", "tea": "5A4A3C", "sweets": "C9CDD0", "phones": "C9CDD0"}.get(kind, "6B4A2E")
            box(0.1, 1.93, 2.55, 0.06, colour(top) * 1.15, 0.12)  # counter
            box(0.1, 1.99, 2.55, 0.91, colour(top) * 0.75, 0.10)
            if kind in ("sweets", "phones", "medicine"):
                box(0.18, 2.05, 2.39, 0.62, colour("1E262B"), 0.08)
                for r in range(3):
                    for i in range(17):
                        tone = colour(rng.choice(["E59A26", "F2E3C0", "B5531F", "E8ECE8"] if kind == "sweets" else GOODS))
                        box(0.22 + 0.137 * i, 2.09 + 0.2 * r, 0.115, 0.13, tone * 0.85, 0.07)
            else:
                for i in range(5):
                    box(0.16 + 0.5 * i, 2.05, 0.44, 0.78, colour(top) * 0.62, 0.08)
            if kind in ("fruit", "grocer", "tools"):
                for r in range(3):
                    for i in range(5):
                        tone = colour(rng.choice(["E07A18", "A9231E", "3F7A32", "E2B93A", "C7B08A", "7C3F73"]))
                        x, y = 2.72 + 0.29 * i, 1.75 + 0.36 * r
                        box(x, y + 0.13, 0.27, 0.20, colour("6B4A2E"), 0.14)
                        for q in range(14):
                            cx, cy = x + rng.uniform(0.03, 0.24), y + rng.uniform(0.03, 0.14)
                            pen.ellipse([(cx - 0.035) * sx, (cy - 0.035) * sy, (cx + 0.035) * sx, (cy + 0.035) * sy],
                                        fill=tuple(int(255 * v) for v in tone * rng.uniform(0.65, 1.0)))  # fmt: skip
            for x in (1.1, 2.9):
                box(x, 0.24, 0.42, 0.05, (1, 0.98, 0.9), 0.02)
            box(0, 0, 4.2, 0.20, colour("3C4448"), 0.14)  # rolled shutter box
            for x in (0, 4.1):
                box(x, 0, 0.10, 2.9, colour("70757A"), 0.14)
        at = (k % 4 * cell, k // 4 * cell)
        sheet.paste(image, at)
        high.paste(deep, at)
    size = 4 * cell
    rng = np.random.default_rng(950)
    albedo = np.asarray(sheet, np.float32) / 255
    relief = np.asarray(high, np.float32)
    grime = noise(size, 60, rng)
    albedo = albedo * (0.84 + 0.14 * grime + 0.10 * rng.random((size, size), np.float32))[..., None]
    row = (np.arange(size) % cell / cell)[:, None]
    dust = ((row - 0.86) * 4).clip(0, 0.5)[..., None]
    albedo = albedo * (1 - dust) + colour("7A6A58") * dust
    near = gaussian_filter(relief, 9)
    shade = (1 - ((near - relief) * 3.5).clip(0, 0.6)).clip(0.2, 1)
    albedo *= (0.45 + 0.55 * shade)[..., None]
    save(out, "shops", albedo, relief * 0.25, np.full((size, size), 0.28, np.float32), shade, 4 * 3.5)


def roof(style, size, out):
    kind, base = ROOFS[style]
    rng = np.random.default_rng(800 + style)
    base = colour(base)
    metres = 9.0
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size
    fine, blot, broad = noise(size, 1.5, rng), noise(size, 18, rng), noise(size, 70, rng)
    smooth = np.full((size, size), 0.14, np.float32)
    metal = np.zeros((size, size), np.float32)
    if kind == "slab":
        albedo = base * (0.80 + 0.22 * broad + 0.14 * (fine - 0.5) + 0.16 * (blot - 0.5))[..., None]
        wet = ((broad * 0.6 + blot * 0.4 - 0.58) * 4).clip(0, 0.6)[..., None]
        albedo = albedo * (1 - wet) + colour("3F3D33") * wet
        line = np.abs(noise(size, 45, rng) - 0.5)
        crack = (1 - line / 0.005).clip(0, 1) * (broad > 0.4)
        albedo *= (1 - 0.45 * crack)[..., None]
        high = 0.003 * fine + 0.006 * blot - 0.006 * crack
        shade = 1 - 0.25 * crack
    elif kind == "sheet":
        wave = np.sin(x * 2 * np.pi * 108)
        sheet = np.floor(x * 9).astype(int) + 9 * np.floor(y * 3).astype(int)
        tone = rng.random(27).astype(np.float32)[sheet]
        albedo = base * (0.80 + 0.18 * tone + 0.10 * wave + 0.10 * (fine - 0.5))[..., None]
        seam = (np.minimum(y * 3 % 1, 1 - y * 3 % 1) < 0.006) | (np.minimum(x * 9 % 1, 1 - x * 9 % 1) < 0.008)
        rust = ((noise(size, (40, 6), rng) + 0.5 * seam - 0.68) * 3.2).clip(0, 0.85)[..., None]
        albedo = albedo * (1 - rust) + colour("7B4526") * (0.7 + 0.5 * fine[..., None]) * rust
        albedo *= (1 - 0.35 * seam)[..., None]
        high = 0.016 * wave
        shade = 0.86 + 0.14 * wave
        smooth, metal = 0.42 - 0.3 * rust[..., 0], 0.35 - 0.3 * rust[..., 0]
    else:
        rows, cols = 45, 48
        v = y * rows
        row = np.floor(v).astype(int)
        u = x * cols + 0.5 * (row % 2) * (rows % 2 == 0)
        col = np.floor(u).astype(int) % cols
        tone = rng.random((rows, cols)).astype(np.float32)[row % rows, col]
        across, down = u % 1 - 0.5, v % 1
        lap = (down / 0.16).clip(0, 1)
        albedo = base * (0.60 + 0.52 * tone + 0.16 * (fine - 0.5))[..., None]
        albedo *= (0.55 + 0.45 * lap)[..., None]
        joint = (np.abs(across) > 0.46).astype(np.float32)
        albedo *= (1 - 0.35 * joint)[..., None]
        moss = ((broad * 0.7 + blot * 0.4 - 0.72) * 3).clip(0, 0.55)[..., None]
        albedo = albedo * (1 - moss) + colour("4D5230") * moss
        high = 0.035 * (1 - down) + 0.02 * np.cos(across * np.pi) - 0.01 * joint
        shade = 0.6 + 0.4 * lap
    save(out, f"roof{style}", albedo, high, smooth, shade, metres, metal, small=1)


def blocks(image, code):
    """Raw BC1/BC3/BC5 blocks of one mip level, made by Pillow's DDS writer."""
    buffer = io.BytesIO()
    image.save(buffer, "DDS", pixel_format=code)
    raw = buffer.getvalue()
    return raw[148 if raw[84:88] == b"DX10" else 128 :]


def window_glow(folder, k, size=1024):
    """Lit rooms behind the glass of one front: an invented half of its sixteen windows, for dusk views."""
    mask = np.asarray(Image.open(folder / f"front{k}_m.png").resize((size, size), Image.BOX), np.float32)[..., 3] / 255
    tone = np.asarray(Image.open(folder / f"front{k}.png").convert("L").resize((size, size), Image.BOX), np.float32) / 255
    glass = np.clip((mask - 0.45) / 0.3, 0, 1)
    if glass.mean() < 0.02:  # carved lattices let light through their holes
        glass = np.clip((0.115 - tone) / 0.05, 0, 1) * 0.55
    rng = np.random.default_rng(700 + k)
    cell, out = size // 4, np.zeros((size, size, 3), np.float32)
    for r in range(4):
        for c in range(4):
            if rng.random() > 0.5:
                continue
            tint = np.array([(1.0, 0.72, 0.42), (1.0, 0.80, 0.55), (0.86, 0.93, 1.0)][rng.choice(3, p=[0.5, 0.35, 0.15])])
            fall = np.linspace(1.0, 0.62, cell)[:, None, None]
            y, x = slice(r * cell, (r + 1) * cell), slice(c * cell, (c + 1) * cell)
            out[y, x] = glass[y, x, None] * tint * fall * rng.uniform(0.55, 1)
    Image.fromarray((out ** (1 / 2.2) * 255).clip(0, 255).astype(np.uint8)).save(folder / f"front{k}_e.png")


def pack(path, out):
    """KTT1: format, width, height, mips, then the chain; rows bottom-up as Unity expects."""
    name = path.stem
    image = Image.open(path)
    kind = "normal" if name.endswith("_n") else "mask" if name.endswith("_m") or name.endswith("_d") else "colour"
    w, h = (max(4, 2 ** round(np.log2(s))) for s in image.size)
    alpha = image.mode == "RGBA" and kind == "colour"
    image = image.convert("RGBA" if alpha or kind == "mask" else "RGB")
    if image.size != (w, h):
        image = image.resize((w, h), Image.LANCZOS)
    image = image.transpose(Image.FLIP_TOP_BOTTOM)
    code, number = ("DXT5", 3) if alpha or kind == "mask" else ("BC5", 5) if kind == "normal" else ("DXT1", 1)
    data, count = b"", 0
    cover = None
    while True:
        level = image
        if alpha:  # keep leaf coverage in the small levels
            a = np.asarray(level).copy()
            share = (a[..., 3] > 110).mean()
            cover = share if cover is None else cover
            lo, hi = 0.2, 6.0
            for _ in range(10):
                gain = (lo + hi) / 2
                lo, hi = (gain, hi) if (a[..., 3] * gain > 110).mean() < cover else (lo, gain)
            a[..., 3] = (a[..., 3] * ((lo + hi) / 2 if count else 1)).clip(0, 255)
            level = Image.fromarray(a, "RGBA")
        data += blocks(level if kind != "normal" else level.convert("RGB"), code)
        count += 1
        if min(image.size) <= 4:
            break
        image = image.resize((image.width // 2, image.height // 2), Image.BOX)
    (out / (name + ".ktt")).write_bytes(b"KTT1" + struct.pack("<4i", number, w, h, count) + data)
    return len(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", default="fronts,road,paving,setts,brick,ground,shops,roofs")
    parser.add_argument("--size", type=int, default=4096)
    parser.add_argument("--pack", type=Path, help="write compressed copies of every image here")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    wanted = args.only.split(",")
    for k in range(len(FRONTS)):
        if "fronts" in wanted or f"front{k}" in wanted:
            front(k, args.size, args.out)
            print("front", k, FRONTS[k][0])
        if "glow" in wanted or "fronts" in wanted or f"front{k}" in wanted:
            window_glow(args.out, k)
    for name, make in (("road", road), ("paving", paving), ("setts", setts), ("brick", brick), ("ground", ground)):
        if name in wanted:
            make(args.size if name == "road" else args.size // 2, args.out)
            print(name)
    if "shops" in wanted:
        shops(args.out)
    for k in range(len(ROOFS)):
        if "roofs" in wanted:
            roof(k, args.size // 4, args.out)
    if args.pack:
        args.pack.mkdir(parents=True, exist_ok=True)
        images = sorted([*args.out.glob("*.png"), *args.out.glob("*.jpg")])
        print("packed", len(images), "images,", sum(pack(p, args.pack) for p in images) // 2**20, "MB")


if __name__ == "__main__":
    main()
