"""Bake still street animals from Microsoft Rocketbox (MIT): dogs, a cow and pigeon-sized birds.

    python scripts/core120_kit_animals.py --source <rocketbox> --out .ktdt_cache/core120/kit
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core120_kit_people as people
from core120_kit_shapes import arrays, write

# kit name: folder, texture stem, length in metres, colour change, near and far shares
ANIMALS = {
    "dog": ("Dog_Beagle_01", "beagle_color", 0.95, (1.02, 0.94, 0.84), 0.6, 0.12),
    "cow": ("Cow_Brown_01", "cow_brown_color", 2.15, (1, 1, 1), 0.6, 0.12),
    "pigeon": ("Bird_Sparrow_01", None, 0.33, None, 0.35, 0.08),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, (folder, stem, length, tint, near, far) in ANIMALS.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        home = args.source / "Assets/Animals" / folder
        body = next(o for o in people.read(home / "Export" / (folder + ".fbx")) if o.type == "MESH")
        mesh = bpy.data.meshes.new_from_object(body)
        mesh.transform(people.FACE @ body.matrix_world)
        co = np.array([v.co[:] for v in mesh.vertices])
        size = length / np.ptp(co[:, 1])
        middle = (co.max(0) + co.min(0)) / 2
        for v, p in zip(mesh.vertices, co):
            v.co = ((p[0] - middle[0]) * size, (p[1] - middle[1]) * size, (p[2] - co[:, 2].min()) * size)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        mesh.shade_smooth()
        picture = next((home / "Textures").glob(f"*{stem or 'color'}.tga"))
        image = np.asarray(Image.open(picture).convert("RGB").resize((512, 512), Image.LANCZOS), np.float32) / 255
        if tint:
            image = image * np.array(tint)
        else:  # blue-grey pigeon plumage from the same feather pattern
            grey = image.mean(2, keepdims=True)
            image = (0.16 + 0.55 * grey) * np.array([0.92, 0.97, 1.06])
        Image.fromarray((image.clip(0, 1) * 255).astype(np.uint8)).save(args.out / f"{name}.jpg", quality=93)
        write(args.out / f"{name}.kmd", [[arrays(obj, near)], [arrays(obj, far)]])


if __name__ == "__main__":
    main()
