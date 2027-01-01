"""Project six Unity views into a panorama. Input is exclusively rendered model geometry."""
from hashlib import sha256
import json
import subprocess

import numpy as np
from PIL import Image
from core120_panorama import CACHE, DIR, stops

OUT = DIR/"comparison"


def render(key):
    files = [OUT/f"{key}-{i}.png" for i in range(6)]
    faces = []
    for file in files:
        with Image.open(file) as face:
            if face.size != (1024, 1024) or face.format != "PNG":
                raise ValueError("Missing 1024 px face")
            faces.append(np.asarray(face.convert("RGB")))
    path = OUT/(key+".jpg")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2", "-framerate", "1",
                    "-i", str(OUT/(key+"-%d.png")), "-filter_threads", "3",
                    "-vf", "tile=6x1,v360=input=c6x1:output=equirect:in_forder=rludfb:w=3072:h=1536:interp=cubic",
                    "-frames:v", "1", "-q:v", "2", "-threads", "2", str(path)], check=True)
    with Image.open(path) as image:
        pano = np.asarray(image.convert("RGB"))
    if pano.shape != (1536, 3072, 3) or pano.std() < 5:
        raise ValueError("Empty rendering")
    error = projection_error(faces, pano)
    if max(error) > 20:
        raise ValueError(f"Check projection and face rotations {error}")
    raw = path.read_bytes()
    return dict(id=key, width=3072, height=1536, size=len(raw), sha256=sha256(raw).hexdigest(),
                face_rgb_mae=error)


def projection_error(faces, pano):
    """Reproject an interior grid of rays on each cube face into the final sphere."""
    x, y = np.meshgrid(np.arange(38, 988, 12), np.arange(38, 988, 12))
    a, b = (x+.5)/512-1, 1-(y+.5)/512
    one = np.ones_like(a)
    rays = [(one, b, -a), (-one, b, a), (a, one, -b), (a, -one, b), (a, b, one), (-a, b, -one)]
    result = []
    for face, (u, v, w) in zip(faces, rays, strict=True):
        tx = np.floor(3072*(.5+np.arctan2(u, w)/(2*np.pi))).astype(int) % 3072
        ty = np.floor(1536*(.5-np.arctan2(v, np.hypot(u, w))/np.pi)).astype(int)
        result.append(round(float(np.abs(pano[ty, tx].astype(float)-face[y, x]).mean()), 3))
    return result


def main():
    log = (DIR/"Compare.log").read_text(encoding="utf-8", errors="replace")
    shots = stops()
    if json.loads((CACHE/"manifest.json").read_text(encoding="utf8"))["items"] != shots:
        raise ValueError("Camera manifest changed")
    if f"KTDT completed HDRP comparison {len(shots)}" not in log:
        raise ValueError("Run Render-Core120.ps1 -Mode Compare first")
    result = []
    for shot in shots:
        key = shot["id"]
        if "KTDT model sphere "+key not in log:
            raise ValueError("Camera missing from render log")
        result.append(render(key))
        print(key[:8], result[-1]["face_rgb_mae"])
    summary = dict(camera_sha256=sha256((CACHE/"manifest.json").read_bytes()).hexdigest(), items=result)
    (OUT/"models.json").write_text(json.dumps(summary, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
