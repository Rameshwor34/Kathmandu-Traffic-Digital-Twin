"""Regional mesh invariants, plus a full binary audit when local assets exist."""
from pathlib import Path
import struct

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "unity/KTDT/Assets/StreamingAssets/Valley"


@pytest.fixture
def baker(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT/"scripts"))
    import bake_explorer
    return bake_explorer


def test_road_widths(baker):
    tags = {"highway": "primary"}
    assert baker.width(tags) == 8
    assert baker.width(dict(tags, lanes="3")) == pytest.approx(9.6)
    assert baker.width(dict(tags, lanes="3", width="7.5 m")) == 7.5
    assert baker.width(dict(tags, width="unknown")) == 8
    assert baker.width(dict(tags, width="900")) == 32


def test_zebra_follows_road_and_stays_inside_edges(baker):
    centre = np.array([24., -33.])
    axis = np.array([.6, .8])
    stripes = baker.zebra(centre, [-4*axis, 6*axis], 4)
    assert stripes.shape == (8, 4, 2)
    assert np.allclose(stripes.mean(axis=(0, 1)), centre)
    across = (stripes-centre) @ np.array([.8, -.6])
    assert np.max(np.abs(across)) < 3.7
    assert np.allclose(np.ptp(across, axis=1), .45)
    assert np.allclose(np.abs((stripes-centre) @ axis), 1.35)


@pytest.mark.parametrize("arms", [
    [[3, 0]], [[3, 0], [-3, 0], [0, 4]], [[3, 0], [0, 4]], [[3, 0], [-1, 0]],
])
def test_zebra_skips_ambiguous_or_short_approaches(baker, arms):
    assert baker.zebra(np.zeros(2), arms, 4) is None


def test_mapped_crossing_only_replaces_same_approach(baker):
    from bake_street_details import mapped_nearby
    locations = [[0, 0, 4, 0, -8]]
    assert mapped_nearby(np.array([1, 6]), [0, 1], locations)
    assert not mapped_nearby(np.array([1, 6]), [1, 0], locations)
    assert not mapped_nearby(np.array([8, 6]), [0, 1], locations)
    assert not mapped_nearby(np.array([1, 20]), [0, 1], locations)


@pytest.mark.skipif(not (DATA/"street-names.bin").exists(), reason="local street names absent")
def test_street_name_inventory(baker):
    from bake_street_names import label
    assert label({"name": "कान्ति पथ", "name:en": "Kanti Path"}) == "Kanti Path"
    assert label({"name": "  Hakha   Marg "}) == "Hakha Marg"
    assert label({"name": "कान्ति पथ"}) is None
    with (DATA/"street-names.bin").open("rb") as stream:
        magic, count, segments = struct.unpack("<4sii", stream.read(12))
        assert magic == b"KTN1" and 0 < count <= segments
        names = [stream.read(stream.read(1)[0]).decode("ascii") for _ in range(count)]
        assert len(set(names)) == count and "Kanti Path" in names
        assert all(1 < len(n) <= 60 for n in names)
        data = np.frombuffer(stream.read(), dtype=[("id", "<i4"), ("a", "<f4", 2), ("b", "<f4", 2)])
    assert len(data) == segments and set(data["id"]) == set(range(count))
    lengths = np.linalg.norm(data["a"]-data["b"], axis=1)
    assert np.all((lengths > .04) & (lengths < 1000))


def test_satellite_composite(baker):
    import json
    image = ROOT/"assets/imagery/kathmandu-2026.jpg"
    meta = json.loads(image.with_suffix(".json").read_text())
    manifest = json.loads((ROOT/"research/results/explorer/manifest.json").read_text())
    assert manifest["imagery"] == [scene["scene"] for scene in meta["scenes"]]
    assert manifest["sha256"]["satellite.jpg"] == meta["sha256"]
    assert manifest["replacement_pixels"] == meta["replacement_pixels"]
    assert baker.digest(image) == meta["sha256"]
    assert (meta["west"], meta["north"], meta["epsg"]) == (baker.WEST, baker.NORTH, 32645)
    assert 0 < meta["replacement_pixels"] < meta["pixels"] * .01
    with baker.Image.open(image) as rgb:
        assert rgb.size == (baker.NX*3, baker.NZ*3) and rgb.mode == "RGB"
        assert rgb.width * rgb.height == meta["pixels"]
    if (DATA/"satellite.jpg").exists():
        assert baker.digest(DATA/"satellite.jpg") == meta["sha256"]


def test_surface_categories(baker):
    assert [baker.road_finish(x) for x in (None, "asphalt", "mud", "compacted",
                                           "concrete:plates", "paving_stones")] == [0, 0, 1, 2, 3, 4]


def test_landcover_directions(baker):
    from bake_landcover import code
    east = baker.shp.box(0, 0, 80, 16)
    north = baker.shp.box(0, 0, 16, 80)
    assert (code("farmland", east, 42)-1) % 16 == 0
    assert (code("farmland", north, 42)-1) % 16 == 8
    assert code("orchard", east, 42) == code("farmland", east, 42)+64
    assert code("wood", north, 42) == 130


@pytest.mark.skipif(not (DATA/"landcover.bin").exists(), reason="local land cover absent")
def test_landcover_grid(baker):
    import json
    path = DATA/"landcover.bin"
    report = json.loads((ROOT/"research/results/explorer/landcover.json").read_text())
    assert baker.digest(path) == report["sha256"]
    grid = np.fromfile(path, "u1").reshape(baker.NZ*6, baker.NX*6)
    assert grid.max() == 132
    assert np.count_nonzero(grid==132)*25/1e6 == pytest.approx(report["estimated_yards_km2"])
    assert baker.digest(DATA/"buildings.bin") == report["buildings_sha256"]
    assert np.count_nonzero(grid)*25/1e6 == pytest.approx(sum(report["raster_km2"].values())+report["estimated_yards_km2"])
    for x, z in ((-4784, -6188), (18450, -7750)):
        i = int((x-baker.X0)/5)
        j = int((z-baker.Z0+baker.NZ*30)/5)
        assert 1 <= grid[j, i] <= 64 or grid[j, i] == 132


def test_ribbon_has_continuous_mitres(baker):
    p = np.array([[0., 0.], [0., 5.], [5., 5.]])
    q = baker.ribbon(p, -2, 2)
    assert q.shape == (2, 4, 2)
    np.testing.assert_allclose(q[0, [1, 3]], q[1, [0, 2]])
    np.testing.assert_allclose(q[0, [0, 2]], [[-2, 0], [2, 0]])
    assert np.isfinite(baker.ribbon(p[[0, 1, 0]], -2, 2)).all()


@pytest.mark.skipif(not (DATA/"streets.bin").exists(), reason="local regional bake absent")
def test_all_batches_inside_surface(baker):
    with (DATA/"surface.bin").open("rb") as f:
        magic, nx, nz, x, z = struct.unpack("<4s2i2f", f.read(20))
        assert (magic, nx, nz) == (b"KTV1", 1344, 1216)
        assert x == pytest.approx(baker.X0) and z == pytest.approx(baker.Z0)
        heights = np.fromfile(f, dtype="<f4")
        assert len(heights) == (nx+1)*(nz+1) and np.isfinite(heights).all()
    seen = set()
    carriageway = 0
    with (DATA/"streets.bin").open("rb") as f:
        magic, n = struct.unpack("<4si", f.read(8))
        assert magic == b"KTR1" and n > 0
        for _ in range(n):
            code, kind, count = struct.unpack("<3i", f.read(12))
            assert (code, kind) not in seen
            seen.add((code, kind))
            if kind == 0:
                carriageway += count
            assert 0 <= code < 42*38 and kind in range(3) and 0 < count <= 500000
            pts = np.fromfile(f, dtype="<f4", count=count*8).reshape(count, 4, 2)
            assert x <= pts[:, :, 0].min() <= pts[:, :, 0].max() <= x+30*nx
            assert z-30*nz <= pts[:, :, 1].min() <= pts[:, :, 1].max() <= z
            np.testing.assert_array_equal(np.floor((pts[:, 0, 0]-x)/960), code % 42)
            np.testing.assert_array_equal(np.floor((z-pts[:, 0, 1])/960), code // 42)
        assert not f.read(1)
    assert {kind for _, kind in seen} == {0, 1, 2}
    import json
    stats = json.loads((ROOT/"research/results/explorer/surfaces.json").read_text())
    assert baker.digest(DATA/"streets.bin") == stats["streets_sha256"]
    assert baker.digest(DATA/"surfaces.bin") == stats["sha256"]
    materials = np.fromfile(DATA/"surfaces.bin", "u1")
    assert len(materials) == carriageway and set(np.unique(materials)) == set(range(5))


def test_height_sources_and_route_constraints(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT/"scripts"))
    from bake_regional_buildings import height
    from bake_regional_traffic import allowed, extend
    import random
    assert height([1, "house", "8 m", "4"]) == (8, "osm_height")
    assert height([2, "house", None, "4"]) == (12, "levels_x3")
    assert height([3, "unknown", None, None]) == (3, "global_default")
    assert allowed({"allow": "motorcycle passenger"})
    assert not allowed({"disallow": "passenger"})
    assert not allowed({"allow": "pedestrian"})
    assert extend("a", {"a": ["b"], "b": ["a"]}, {"a": 15, "b": 15},
                  {"a"}, random.Random(1)) == ["b"]


def test_mapped_finishes(baker):
    from bake_regional_buildings import finishes
    assert finishes({}, 7) == (7, 0, False, False)
    assert finishes({"roof:material": "CGI", "building:material": "brick"}, 5) == (0, 2, True, False)
    assert finishes({"roof:material": "tin", "roof:colour": " Red "}, 1) == (1, 4, False, True)
    assert finishes({"roof:material": "mixed", "building:structure": "brick"}, 2) == (2, 0, False, False)


def test_greenhouse_preserves_footprint_and_height(baker):
    from greenhouses import envelope
    corners = np.array([[0., 0.], [24., 0.], [24., 12.], [0., 12.]])
    walls = np.column_stack((corners, np.roll(corners, -1, axis=0), np.zeros((4, 2))))
    roof = np.column_stack((corners[[[0, 2, 1], [0, 3, 2]]].reshape(2, 6), [3., 3.]))
    faces = envelope(roof, walls)[:, :, :3]
    normals = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    assert normals[:, 1].sum() / 2 == pytest.approx(288)
    assert faces[:, :, 1].min() == 0 and faces[:, :, 1].max() == 3
    assert set(faces[:, :, 2][faces[:, :, 1] == 3]) == {3., 9.}


@pytest.mark.skipif(not (DATA/"greenhouses.bin").exists(), reason="greenhouses absent")
def test_greenhouse_replacements():
    import hashlib
    import json
    stats = json.loads((ROOT/"research/results/explorer/buildings.json").read_text())
    houses = triangles = 0
    keys = {}
    with (DATA/"greenhouses.bin").open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == stats["greenhouses_sha256"]
        f.seek(0)
        magic, tiles = struct.unpack("<4si", f.read(8))
        assert magic == b"KTH1" and 0 < tiles <= stats["tiles"]
        for _ in range(tiles):
            key, count = struct.unpack("<2i", f.read(8))
            edges, centres = set(), set()
            for _ in range(count):
                a, b, n = struct.unpack("<3i", f.read(12))
                assert a >= 3 and b > 0 and n > 0
                edges.update(row.tobytes() for row in np.fromfile(f, "<f4", a*4).reshape(-1, 4))
                centres.update(row.tobytes() for row in np.fromfile(f, "<f4", b*2).reshape(-1, 2))
                faces = np.fromfile(f, "<f4", n*15).reshape(-1, 3, 5)
                assert np.isfinite(faces).all()
                triangles += n
            keys[key] = edges, centres
            houses += count
        assert not f.read(1)
    assert houses == stats["greenhouses"] and triangles == stats["greenhouse_faces"]
    with (DATA/"buildings.bin").open("rb") as f:
        for _ in range(struct.unpack("<4si", f.read(8))[1]):
            cell, a, b = struct.unpack("<3i", f.read(12))
            if cell not in keys:
                f.seek(32*(a+b), 1)
                continue
            edges, centres = keys.pop(cell)
            walls = np.fromfile(f, "<f4", a*8).reshape(-1, 8)
            roofs = np.fromfile(f, "<f4", b*8).reshape(-1, 8)
            edges.difference_update(row[:4].tobytes() for row in walls)
            centres.difference_update(row.tobytes() for row in roofs[:, :6].reshape(-1, 3, 2).mean(1))
            assert not edges and not centres
    assert not keys


@pytest.mark.skipif(not (DATA/"education.bin").exists(), reason="education asset absent")
def test_education_edges(baker):
    import json
    stats = json.loads((ROOT/"research/results/explorer/buildings.json").read_text())
    path = DATA/"education.bin"
    assert baker.digest(path) == stats["education_sha256"]
    edges = np.fromfile(path, "<f4").reshape(-1, 4)
    assert len(edges) == stats["education_edges"] >= stats["education_parts"] * 3
    assert np.isfinite(edges).all()
    missing = set(row.tobytes() for row in edges)
    with (DATA/"buildings.bin").open("rb") as f:
        for _ in range(struct.unpack("<4si", f.read(8))[1]):
            _, a, b = struct.unpack("<3i", f.read(12))
            walls = np.fromfile(f, "<f4", a*8).reshape(-1, 8)
            missing.difference_update(row[:4].tobytes() for row in walls)
            f.seek(b*32, 1)
    assert not missing


def test_gable_ridge_and_footprint(baker):
    from gabled_roofs import fold
    corners = np.array([[0., 0.], [10., 0.], [10., 6.], [0., 6.]])
    edges = np.stack((corners, np.roll(corners, -1, axis=0)), axis=1)
    base = corners[[[0, 2, 1], [0, 3, 2]]]
    for orientation, axis, expected in (("along", 2, 3), ("across", 0, 5)):
        faces = fold(baker.shp.Polygon(corners), base, edges, 12,
                     {"roof:height": "2", "roof:orientation": orientation})
        points = faces.reshape(-1, 3)
        assert points[:, 1].min() == 12 and points[:, 1].max() == 14
        assert np.allclose(points[points[:, 1] == 14, axis], expected)
        normals = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
        assert normals[:, 1].min() >= 0
        assert normals[:, 1].sum() / 2 == pytest.approx(60)


@pytest.mark.skipif(not (DATA/"gables.bin").exists(), reason="regional gables absent")
def test_all_gable_meshes():
    import hashlib
    import json
    stats = json.loads((ROOT/"research/results/explorer/buildings.json").read_text())
    buildings = triangles = sheets = 0
    with (DATA/"gables.bin").open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == stats["gables_sha256"]
        f.seek(0)
        magic, tiles = struct.unpack("<4si", f.read(8))
        assert magic == b"KTG1" and 0 < tiles <= stats["tiles"]
        for _ in range(tiles):
            key, count = struct.unpack("<2i", f.read(8))
            assert 0 <= key < 84*76 and count > 0
            buildings += count
            for _ in range(count):
                walls, bases, n, code = struct.unpack("<4i", f.read(16))
                assert walls >= 3 and bases > 0 and n > 0 and 0 <= code < 96
                keys = np.fromfile(f, "<f4", (walls + bases) * 2)
                faces = np.fromfile(f, "<f4", n * 9).reshape(-1, 3, 3)
                assert np.isfinite(keys).all() and np.isfinite(faces).all()
                assert 0 < np.ptp(faces[:, :, 1]) <= 8.001
                normals = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
                assert (np.linalg.norm(normals, axis=1) > 0).all()
                assert normals[:, 1].sum() > 0
                if code >> 3 == 2:
                    sheets += 1
                    slope = normals[normals[:, 1].argmax()]
                    assert np.linalg.norm(slope[[0, 2]]) > 1e-5
                    assert np.isfinite(np.linalg.norm(slope) / slope[1])
                triangles += n
        assert not f.read(1)
    assert buildings == stats["gables"] and triangles == stats["gable_faces"]
    assert 0 < sheets <= buildings


@pytest.mark.skipif(not (DATA/"buildings.bin").exists(), reason="regional buildings absent")
def test_all_regional_buildings():
    import hashlib
    import json
    stats = json.loads((ROOT/"research/results/explorer/buildings.json").read_text())
    seen = set()
    walls = roofs = mapped = 0
    with (DATA/"buildings.bin").open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == stats["sha256"]
        f.seek(0)
        magic, tiles = struct.unpack("<4si", f.read(8))
        assert magic == b"KTB1" and tiles == stats["tiles"]
        for _ in range(tiles):
            key, a, b = struct.unpack("<3i", f.read(12))
            assert 0 <= key < 84*76 and key not in seen
            assert 0 < a <= 200000 and 0 < b <= 200000
            seen.add(key)
            data = np.frombuffer(f.read((a+b)*32), dtype="<f4").reshape(a+b, 8)
            assert np.isfinite(data).all()
            assert (data[:a, 6] > np.maximum(data[:a, 4], data[:a, 5])).all()
            assert data[:, 7].min() >= 0 and data[:a, 7].max() <= 31  # 16 finishes and the road-front flag
            assert data[a:, 7].max() < 12 * 8
            assert (data[:, 7] == np.floor(data[:, 7])).all()
            mapped += np.count_nonzero(data[a:, 7] >= 8)
            walls += a
            roofs += b
        assert not f.read(1)
    assert walls == stats["walls"] and roofs == stats["roof_triangles"]
    assert mapped >= stats["mapped_roofs"] >= stats["mapped_roof_colours"] > 0
    assert 0 < stats["mapped_walls"] <= stats["features"]
    assert sum(stats["height_sources"].values()) == stats["features"]


def test_stop_matching_and_spacing(baker):
    from transit_stops import match, calls
    shapes = {"a":("0,0 0,400",400), "b":("0,400 0,800",400)}
    matches = match(shapes,[0,0],[(1,(-4,150)),(2,(4,150)),(3,(-5,1)),(4,(-5,700))])
    assert [s["node"] for s in matches["a"]] == ["1"]
    assert matches["a"][0]["end"] == pytest.approx(154.3)
    assert [edge for edge,_ in calls(["first","a","b","last"],matches,dict(a=400,b=400))] == ["b"]


def test_bus_routes_and_permissions(baker):
    from bake_regional_traffic import allowed, bus_routes
    assert not allowed({"disallow":"bus truck"}, ("bus",))
    assert not allowed({"allow":"passenger motorcycle"}, ("bus",))
    assert allowed({"allow":"bus passenger"}, ("bus",))
    graph = {"start":[(False,"turn"),(True,"straight")],
             "straight":[(True,"start"),(True,"end")]}
    lengths = {"start":600,"turn":200,"straight":500,"end":500}
    trips = list(bus_routes(graph,lengths))
    assert trips == list(bus_routes(graph,lengths))
    assert (0, ["start","straight","end"]) in trips
    assert all(len(path)==len(set(path)) and sum(lengths[e] for e in path)>=1500
               for _,path in trips)


@pytest.mark.skipif(not (DATA.parent/"regional.ktdt").exists(), reason="regional replay absent")
def test_regional_replay(baker):
    from queue_report import report
    import hashlib
    import io
    import json
    stats = json.loads((ROOT/"research/results/explorer/regional.json").read_text())
    data = (DATA.parent/"regional.ktdt").read_bytes()
    assert report(data) == (ROOT/"research/results/explorer/queues.csv").read_text()
    assert hashlib.sha256(data).hexdigest() == stats["replay_sha256"]
    assert hashlib.sha256(data[:-32]).digest() == data[-32:]
    stream = io.BytesIO(data[:-32])

    def block():
        return json.loads(stream.read(struct.unpack("<I", stream.read(4))[0]))

    assert stream.read(8) == b"KTDT\x01\x00\x00\x00"
    meta = block()
    assert meta["controller"] == "regional" and meta["frames"] == 121
    assert len(meta["signals"]) == stats["signal_count"] == 48
    assert meta["origin"] == [334488.94, 3066643.29]
    heads = json.loads((DATA/"heads.json").read_text())["heads"]
    assert len(heads) == stats["signal_heads"] > 0
    for h in heads:
        assert 0 <= h["signal"] < len(meta["signals"])
        assert h["dx"]**2 + h["dz"]**2 == pytest.approx(1)
    ids = set()
    buses, moving_buses = set(), set()
    schedule = json.loads((DATA/"stops.json").read_text())
    stops = {s["node"]:s for s in schedule["stops"]}
    pending = {(s["frame"],int(s["vehicle"])):s["node"] for s in schedule["dwell"]}
    assert len(stops) == stats["stop_nodes"] > 0
    for stop in stops.values():
        assert np.hypot(stop["dx"],stop["dz"]) == pytest.approx(1)
        assert np.hypot(stop["signX"]-stop["x"],stop["signZ"]-stop["z"]) <= 12
    assert len(pending) == stats["dwell_samples"] > 0
    assert len({(v,node) for (_,v),node in pending.items()}) == stats["observed_calls"]
    samples = moving_south = 0
    moving_cells = set()
    tracks = {}
    for t in range(181, 302):
        now, n = struct.unpack("<dI", stream.read(12))
        assert now == t and n > 0
        signals = block()
        assert len(signals["states"]) == len(signals["queues"]) == 48
        assert all(0 <= h["link"] < len(signals["states"][h["signal"]]) for h in heads)
        frame = set()
        for _ in range(n):
            vehicle, kind, x, z, angle, speed = struct.unpack("<IBffff", stream.read(21))
            assert vehicle not in frame and kind < len(meta["types"])
            assert -14464 < x < 25857 and -21629 < z < 14852 and speed >= 0
            frame.add(vehicle)
            tracks.setdefault((meta["types"][kind], vehicle), []).append((x, z))
            if (t-181,vehicle) in pending:
                node = stops[pending.pop((t-181,vehicle))]
                assert meta["types"][kind]=="bus" and speed<.1
                assert np.hypot(x-node["x"],z-node["z"]) < 13
            if meta["types"][kind]=="bus":
                buses.add(vehicle)
                if speed>1:
                    moving_buses.add(vehicle)
            moving_south += int(z < -5000 and speed > 1)
            if speed > 1:
                moving_cells.add((int((x+7600)//1000), int((z+13370)//1000)))
        ids.update(frame)
        samples += n
    assert moving_south > 0
    longest = {}
    for (kind, vehicle), path in tracks.items():
        if len(path) != meta["frames"]:
            continue
        steps = np.linalg.norm(np.diff(path, axis=0), axis=1)
        if steps.max() < 24 and steps.sum() > longest.get(kind, (0,))[0]:
            longest[kind] = (steps.sum(), vehicle)
    manifest = json.loads((ROOT/"research/results/explorer/manifest.json").read_text())
    assert manifest["tours"] == [
        f"{longest[k][1]} {longest[k][0]:.0f} m" for k in ("motorcycle", "bus", "car")
    ]
    assert not pending
    assert len(moving_cells) == stats["moving_km_cells"] > 37
    assert stats["scheduled"] == stats["signal_trips"] + stats["distributed_trips"] + stats["bus_trips"]
    assert 0 < len(moving_buses) == stats["moving_buses"] <= len(buses) == stats["buses"] <= stats["bus_trips"]
    assert stats["colliding_vehicle_samples"] == stats["teleports"] == 0
    assert not stream.read()
    assert len(ids) == stats["distinct_vehicles"] and samples == stats["samples"]


@pytest.mark.skipif(not (DATA/"details.bin").exists(), reason="street details absent")
def test_detail_tiles_and_inputs():
    import hashlib
    import json
    stats = json.loads((ROOT/"research/results/explorer/details.json").read_text())
    for name, digest in stats["sha256"].items():
        with (DATA/name).open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == digest
    records = []
    with (DATA/"details.bin").open("rb") as f:
        magic, n = struct.unpack("<4si", f.read(8))
        assert magic == b"KTD1" and n == stats["cells"]
        last = -1
        for _ in range(n):
            key, count = struct.unpack("<2i", f.read(8))
            assert last < key < 168*152 and 0 < count <= 10000
            last = key
            records.append(np.frombuffer(f.read(count*32), dtype="<f4").reshape(count, 8))
        assert not f.read(1)
    a = np.concatenate(records)
    assert np.isfinite(a).all()
    assert np.all((0 <= a[:,7]) & (a[:,7] < 8))
    labels = ["tree", "lamp", "bench", "frontage", "tank", "crossing"]
    counts = np.bincount(a[:,0].astype(int))
    assert dict(zip(labels, counts, strict=True)) == stats["counts"]
    norm = np.linalg.norm(a[:,3:5], axis=1)
    assert np.all(np.isclose(norm,1) | ((a[:,0]==3) & np.isclose(norm,2)))
    fronts = a[a[:,0]==3,5]
    assert (fronts<0).any() and (fronts>0).any()
    assert np.abs(fronts).max() <= 6
    assert np.all(a[a[:,0]==5,5] >= 3)


def test_river_widths(baker):
    from bake_nature import width
    assert width("Bagmati River", "21 m") == 21
    assert width("Bagmati", "") == 32
    assert width("Hanumante", "unknown") == 18
    assert width("", "-1") == 9


@pytest.mark.skipif(not (DATA/"channels.bin").exists(), reason="M23 bake absent")
def test_nature_layers():
    import json
    stats = json.loads((ROOT/"research/results/explorer/nature.json").read_text())
    water = np.fromfile(DATA/"channels.bin", dtype="u1").reshape(7296,8064)
    woods = np.fromfile(DATA/"woods.bin", dtype="u1").reshape(1824,2016)
    ridge = np.fromfile(DATA/"ridges.bin", dtype="<f4").reshape(320,320)
    assert np.isfinite(ridge).all()
    assert round(float(ridge.max()+1300)) == stats["highest_sample_m"] > 7000
    assert woods.max() == 1 and int(woods.sum()) == stats["woodland_cells"] > 0
    assert np.array_equal(np.unique(water), [0,95,255])
    # F3 Bagmati, in bottom-up texture coordinates.
    assert water[round((3066643.29-3001-3045015)/5),round((334488.94-5-320025)/5)] == 255
    assert not (water[::-1].reshape(1824,4,2016,4).max(axis=(1,3))*woods).any()


def test_walks_break_at_gaps_and_obstacles(baker):
    from bake_walks import paths
    q = np.concatenate([baker.ribbon(np.array([[i,0.],[i+1,0.]]),-.7,.7) for i in [0,1,2,4,5]])
    tree = baker.shp.STRtree([baker.shp.Point(1.5,0)])
    runs = list(paths(q,tree))
    assert [r[:,0].tolist() for r in runs] == [[0,1],[2,3],[4,5,6]]


@pytest.mark.skipif(not (DATA/"walks.bin").exists(), reason="walk paths absent")
def test_walk_inventory():
    import hashlib
    import json
    stats = json.loads((ROOT/"research/results/explorer/walks.json").read_text())
    for name, digest in stats["sha256"].items():
        with (DATA/name).open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == digest
    metres = 0
    with (DATA/"walks.bin").open("rb") as f:
        magic,n = struct.unpack("<4si",f.read(8))
        assert magic == b"KTW2" and n == stats["paths"] > 0
        for _ in range(n):
            count, = struct.unpack("<i",f.read(4))
            assert 2 <= count <= 10000
            points = np.fromfile(f,"<f4",count*2).reshape(-1,2).astype(float)
            lengths = np.linalg.norm(np.diff(points,axis=0),axis=1)
            assert np.isfinite(points).all() and lengths.min() > .1
            assert lengths.sum() >= 12
            metres += lengths.sum()
        assert not f.read()
    assert round(metres,2) == stats["metres"]
