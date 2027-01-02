"""Copy the city files the Windows app reads beside a finished build, and say how large it is.

    python scripts/package_core120_app.py builds/Kathmandu
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache/core120"
VALLEY = ROOT / "unity/KTDT/Assets/StreamingAssets/Valley"
CITY = ["tiles.json", "patches.json", "traffic.json", "traffic_busy.bin", "navigation.bin", "places.json", "map.png", "lanes.bin",
        "ridges.bin", "exposure.bin", "doors.json", "crossings.json", "temples.json", "dallu.png", "chakupat.png"]  # fmt: skip
REGION = ["surface.bin", "satellite.jpg", "streets.bin", "details.bin", "objects.bin", "landcover.bin", "channels.bin", "signs.png"]


def main(app):
    target = app / "Kathmandu_Data/StreamingAssets"
    jobs = [(CACHE / n, target / "core120" / n) for n in CITY]
    jobs += [(VALLEY / n, target / "Valley" / n) for n in REGION]
    for folder in ("tiles", "kit", "panoramax"):
        jobs += [(p, target / "core120" / p.relative_to(CACHE)) for p in sorted((CACHE / folder).rglob("*")) if p.is_file()]
    jobs.append((ROOT / "research/results/explorer/arcs/bridge.json", target / "research/results/explorer/arcs/bridge.json"))
    copied = 0
    for source, place in jobs:
        have = place.stat() if place.exists() else None
        if have and have.st_size == source.stat().st_size and have.st_mtime >= source.stat().st_mtime - 2:
            continue
        place.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, place)
        copied += 1
    (app / "READ ME.txt").write_text(
        "Kathmandu - a synthetic street scene on mapped streets and buildings\r\n\r\n"
        "Open Kathmandu.exe. Tab opens the map: search a place, then Go to place or Ride route.\r\n"
        "W A S D walks, Shift runs, hold the right mouse button to look around. X switches between walking and flying.\r\n"
        "The arrow at the top left points to the next of 17 landmarks to find.\r\n"
        "Escape leaves a ride.\r\n\r\n"
        "Streets, building outlines, courtyards and place names: OpenStreetMap contributors (ODbL).\r\n"
        "Terrain: Copernicus DEM GLO-30. Land cover: ESA WorldCover (CC BY 4.0).\r\n"
        "People and animals: Microsoft Rocketbox (MIT). Traffic: Eclipse SUMO with invented demand.\r\n"
        "Facades, palaces' details, shops, people, lamps and traffic are illustrative, not surveys.\r\n", encoding="utf-8")  # fmt: skip
    size = sum(p.stat().st_size for p in app.rglob("*") if p.is_file())
    print(f"{copied} files copied, app folder {size / 2**20:.0f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
