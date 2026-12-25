"""Fill unity/KTDT-Web with the shared runtime code and settings of unity/KTDT.

The browser version needs an editor with the Web module (6000.7.0f1 here). The desktop project stays on 2022.3, so the shared
sources are copied, and the few physics names that changed after 2022 are rewritten in the copy. Never edit the copies.
"""
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE, TARGET = ROOT / "unity/KTDT", ROOT / "unity/KTDT-Web"
VERSION = "6000.7.0f1"
RENAMED = [
    (r"\bPhysicMaterial\b", "PhysicsMaterial"),
    (r"\bbody\.drag\b", "body.linearDamping"),
    (r"\bbody\.angularDrag\b", "body.angularDamping"),
    (r"\bbody\.velocity\b", "body.linearVelocity"),
    (r"\bFindObjectOfType\b", "FindFirstObjectByType"),
]


def modern(text):
    for old, new in RENAMED:
        text = re.sub(old, new, text)
    return text


def main(target=TARGET):
    runtime = target / "Assets/KtdtRuntime"
    kept = set()
    for path in sorted((SOURCE / "Assets/KtdtRuntime").rglob("*")):
        if path.suffix not in (".cs", ".shader", ".asmdef"):
            continue
        place = runtime / path.relative_to(SOURCE / "Assets/KtdtRuntime")
        place.parent.mkdir(parents=True, exist_ok=True)
        text = modern(path.read_text(encoding="utf-8-sig"))
        if not place.exists() or place.read_text(encoding="utf-8") != text:
            place.write_text(text, encoding="utf-8")
        kept.add(place)
    for path in runtime.rglob("*"):
        if path.suffix in (".cs", ".shader", ".asmdef") and path not in kept:
            print("no longer in the desktop project:", path.name)
    world = target / "Assets/KtdtWorld"
    world.mkdir(parents=True, exist_ok=True)
    for name in ("ValleyURP.asset", "ValleyRenderer.asset"):
        for end in ("", ".meta"):
            if not (world / (name + end)).exists():
                shutil.copy2(SOURCE / "Assets/KtdtWorld" / (name + end), world / (name + end))
    settings = target / "ProjectSettings"
    if not settings.exists():
        settings.mkdir()
        for name in ("InputManager", "TagManager", "TimeManager", "DynamicsManager"):
            shutil.copy2(SOURCE / f"ProjectSettings/{name}.asset", settings / f"{name}.asset")
        (settings / "ProjectVersion.txt").write_text(f"m_EditorVersion: {VERSION}\n")
    (target / "Pack").mkdir(exist_ok=True)
    print(len(kept), "shared files in", runtime)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else TARGET)
