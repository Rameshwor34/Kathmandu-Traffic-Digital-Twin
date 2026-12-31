"""Re-run the regional SUMO demand to recover lane IDs and audit the Unity road surface."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np
import shapely as shp

# Keep rasterio's GDAL runtime out of libsumo's process on Windows.
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/".ktdt_cache/explorer"
OUT = ROOT/".ktdt_cache/core120"
VALLEY = ROOT/"unity/KTDT/Assets/StreamingAssets/Valley"
ORIGIN = np.array([334488.94, 3066643.29])

NET = ROOT/"data/derived/valley_sumonet_v2/valley_v2.net.xml"
ROUTES = BASE/"regional.rou.xml"
RESULT = ROOT/"research/results/explorer/lanes.json"


def sha(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def crop(xy):
    x, y = xy.T
    return (328665 <= x) & (x < 340665) & (3059895 <= y) & (y < 3069975)


def check_frame(raw, unity, offset):
    if any(raw[k] != unity[k] for k in ("time", "states", "queues")):
        raise ValueError("Frame clock, signal or queue mismatch")
    xy = np.asarray([v[1:3] for v in raw["vehicles"]], dtype=float).reshape(-1, 2)-offset
    indices = np.flatnonzero(crop(xy))
    local = xy[indices]-ORIGIN
    rows = unity["vehicles"]
    if len(rows) != len(indices):
        raise ValueError("Core vehicle count mismatch")
    for i, v, point in zip(indices, rows, local, strict=True):
        a = raw["vehicles"][i]
        if (a[0] != v["id"] or a[5] != v["kind"] or round(a[3], 3) != v["angle"]
                or round(a[4], 3) != v["speed"] or list(np.round(point, 3)) != [v["x"], v["z"]]):
            raise ValueError("Core pose, speed or vehicle identity mismatch")
    return indices, local


def recover():
    sys.path.insert(0, str(ROOT/".ktdt_cache/simlib"))
    import libsumo as sim
    archive = BASE/"regional.json.gz"
    original = json.loads(gzip.decompress(archive.read_bytes()))
    unity = json.loads((OUT/"traffic.json").read_text())
    manifest = json.loads((OUT/"audit.json").read_text())["traffic"]
    if sha(NET) != manifest["network_sha256"] or sha(archive) != manifest["replay_sha256"]:
        raise ValueError("Changed network or replay")
    offset = np.array(original["offset"])
    frames = original["runs"]["regional"]["frames"]
    lanes, widths, records = {}, {}, []
    collisions = teleports = raw_count = 0
    sim.start(["sumo", "-n", str(NET), "-r", str(ROUTES), "--seed", "221",
               "--no-step-log", "--error-log", str(OUT/"alignment-sumo.log")])
    try:
        signals = sorted(sim.trafficlight.getIDList())
        approaches = [sorted(set(sim.trafficlight.getControlledLanes(s))) for s in signals]
        if signals != original["signals"]:
            raise ValueError("Signal identifiers changed")
        t = 0
        for raw, rendered in zip(frames, unity["frames"], strict=True):
            while t < raw["time"]:
                sim.simulationStep()
                t += 1
                collisions += sim.simulation.getCollidingVehiclesNumber()
                teleports += sim.simulation.getStartingTeleportNumber()
            actual = [[int(v), *sim.vehicle.getPosition(v), sim.vehicle.getAngle(v),
                       sim.vehicle.getSpeed(v), sim.vehicle.getTypeID(v)] for v in sim.vehicle.getIDList()]
            states = [sim.trafficlight.getRedYellowGreenState(s) for s in signals]
            queues = [sum(sim.lane.getLastStepHaltingNumber(lane) for lane in group) for group in approaches]
            if (sim.simulation.getTime() != raw["time"] or actual != raw["vehicles"] or states != raw["states"]
                    or queues != raw["queues"] or sim.simulation.getArrivedNumber() != raw["exits"]):
                raise ValueError(f"Replay differs at {t} s. Do not transfer lane IDs.")
            raw_count += len(actual)
            indices, points = check_frame(raw, rendered, offset)
            for i, p, v in zip(indices, points, rendered["vehicles"], strict=True):
                lane = sim.vehicle.getLaneID(str(actual[i][0]))
                if lane not in lanes:
                    lanes[lane] = shp.LineString(np.array(sim.lane.getShape(lane))[:, :2]-offset-ORIGIN)
                    widths[lane] = sim.lane.getWidth(lane)
                records.append((t, v["id"], v["kind"], lane, v["x"], v["z"], *p))
    finally:
        sim.close()
    if collisions or teleports:
        raise ValueError("Unexpected teleport or collision")
    info = dict(sumo=sim.__version__, frames=len(frames), seed=221, records=raw_count,
                signals=len(signals), collisions=collisions, teleports=teleports,
                distinct_lanes=len(lanes), hashes={p.name: sha(p) for p in
                    (NET, ROUTES, archive, OUT/"traffic.json", VALLEY/"streets.bin")})
    return info, records, lanes, widths


def lane_surface(lanes, widths, out):
    """Make complete lane strips independent of the locations of observed gaps."""
    ordered = sorted(lanes)
    lines = np.asarray([lanes[k] for k in ordered])
    radius = np.asarray([widths[k] / 2 for k in ordered])
    if not np.isfinite(radius).all() or np.min(radius) <= 0:
        raise ValueError("Invalid lane width")
    # Include round joins and caps. Densify long triangles to follow the local terrain.
    strips = shp.buffer(lines, radius, quad_segs=3)
    tri = shp.get_parts(shp.constrained_delaunay_triangles(strips))
    xy = shp.get_coordinates(tri).reshape(-1, 4, 2)[:, :3].copy()
    finished = []
    while len(xy):
        lengths = np.linalg.norm(xy-np.roll(xy, -1, axis=1), axis=2)
        long = lengths.max(axis=1) > 10
        finished.append(xy[~long])
        selected = xy[long]
        i = lengths[long].argmax(axis=1)
        a, b, c = [selected[np.arange(len(i)), (i+k) % 3] for k in range(3)]
        mid = (a+b)*.5
        xy = np.concatenate([np.stack([a, mid, c], 1), np.stack([mid, b, c], 1)])
    triangles = np.concatenate(finished).astype("<f4")
    mid = triangles.mean(axis=1)
    key = (np.floor((mid[:, 0]+5823.94)/480).astype(int).clip(0, 24)
           + 25*np.floor((3331.71-mid[:, 1])/480).astype(int).clip(0, 20))
    order = np.argsort(key, kind="stable")
    keys, counts = np.unique(key, return_counts=True)
    with out.open("wb") as stream:
        stream.write(struct.pack("<4si", b"KTL1", len(keys)))
        start = 0
        for k, n in zip(keys, counts, strict=True):
            stream.write(struct.pack("<ii", k, n))
            triangles[order[start:start+n]].tofile(stream)
            start += n
    return triangles


def road_sets(path):
    with path.open("rb") as f:
        magic, count = struct.unpack("<4si", f.read(8))
        if magic != b"KTR1":
            raise ValueError("Street file format")
        for _ in range(count):
            cell, kind, n = struct.unpack("<3i", f.read(12))
            if kind or not (8 <= cell % 42 <= 22 and 11 <= cell // 42 <= 23):
                f.seek(n*32, 1)
                continue
            q = np.fromfile(f, "<f4", count=n*8).reshape(n, 4, 2)
            # The two faces use the same diagonal as Core120World.Street.
            yield q[:, [[0, 1, 2], [3, 2, 1]]].reshape(-1, 3, 2)
        if f.tell() != path.stat().st_size:
            raise ValueError("Road index length")


def summary(d):
    return dict(n=len(d), median_m=round(float(np.median(d)), 5),
                p95_m=round(float(np.quantile(d, .95)), 5), max_m=round(float(np.max(d)), 5),
                over_1m=int((d > 1).sum()), over_5m=int((d > 5).sum()))


def report(info, records, lanes, widths):
    xy = np.array([r[4:6] for r in records])
    error = np.linalg.norm(xy-np.array([r[6:] for r in records]), axis=1)
    points = shp.points(xy)
    lane_dist = shp.distance(points, [lanes[r[3]] for r in records])
    triangles = shp.polygons(np.concatenate(list(road_sets(VALLEY/"streets.bin"))))
    surface = shp.STRtree(triangles)
    gap = shp.distance(points, triangles[surface.nearest(points)])
    temp = OUT/"lanes.tmp"
    strips = lane_surface(lanes, widths, temp)
    model = shp.polygons(strips)
    index = shp.STRtree(model)
    distance = shp.distance(points, model[index.nearest(points)])
    if not np.isfinite(distance).all() or distance.max() > .001:
        raise ValueError("Model road layer fails to cover replay")
    info.update(model_layer=dict(triangles=len(strips), sha256=sha(temp), gap=summary(distance)))
    if not np.isfinite([error, lane_dist, gap]).all():
        raise ValueError("Non-finite comparison")
    hot = Counter(r[3] for r, g in zip(records, gap, strict=True) if g > 1)
    worst = []
    seen = set()
    for i in np.argsort(-gap, kind="stable"):
        t, v, kind, lane, x, z, *_ = records[i]
        if gap[i] <= 1 or lane in seen:
            continue
        seen.add(lane)
        worst.append(dict(lane=lane, seconds=t, vehicle=v, kind=kind, east=round(x+float(ORIGIN[0]), 3),
                          north=round(z+float(ORIGIN[1]), 3), off_road_m=round(float(gap[i]), 3),
                          samples_over_1m=hot[lane]))
        if len(worst) == 10:
            break
    info.update(core=len(records), pose_rounding=summary(error), assigned_lane=summary(lane_dist),
                asphalt_gap=summary(gap), inside_or_touching=int((gap == 0).sum()),
                affected_lanes=len(hot), top_lane_gaps=worst,
                over_1m_by_class=dict(Counter(r[2] for r,g in zip(records, gap, strict=True) if g > 1)),
                vehicles_over_1m=len({r[1] for r, g in zip(records, gap, strict=True) if g > 1}),
                distinct_vehicles=len({r[1] for r in records}))
    return info


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    result = report(*recover())
    if args.write:
        RESULT.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")
    elif json.loads(RESULT.read_text()) != result:
        raise ValueError("Lane report changed")
    (OUT/"lanes.tmp").replace(OUT/"lanes.bin")
    print(result["assigned_lane"], result["asphalt_gap"])
