# Does the traffic follow the road?

[Measured results and ten outlying lanes](../research/results/explorer/lanes.json) · [Audit code](../scripts/core120_lanes.py) · [Viewer controls](Core120.md)

The archived regional file records vehicle positions without lane IDs. To recover those IDs we reran SUMO 1.29.0 using the same network, route file and seed 221. Every position, heading, speed, vehicle class and ID in all 173,567 regional records matched exactly. The 121 one-second frames from 181 to 301 s also matched on each signal string, each queue total and the number of arrivals. No vehicle collisions or teleports were reported during this run.

Only after those equality checks did the audit use the rerun's assigned lane geometries. It matched the ID, time, class and rounded position, speed and heading of every core record against the input to Unity. All 48 regional signal strings and queue counts were checked at each time. The original four-junction paper uses a separate experiment.

## Three distances answer different questions

| Quantity across 133,237 core positions | Median | 95th percentile | Maximum |
|---|---:|---:|---:|
| Rounding when writing local Unity coordinates | 0.40 mm | 0.60 mm | 0.71 mm |
| Distance to the assigned SUMO lane centreline | 0.23 mm | 0.51 mm | 0.70 mm |
| Distance outside the union of rendered asphalt triangles | 0 m | 0 m | 3.247 m |

The submillimetre figures measure a coordinate conversion between model files. They say nothing about the position of a physical road. The earlier [nearest road centreline](Core120Sources.md) uses the middle of a rendered road, which often has multiple lanes. It can differ by metres from a lane centre even on a correctly aligned road.

The 1,924 distinct vehicles in the core generated repeated samples. The reference point fell on or inside the mapped asphalt in 132,047 samples (99.11%). Of the 1,190 outside, **89** exceeded 1 m. Those 89 samples covered 37 vehicles and 38 lane IDs, with 44 motorcycle, 41 car and 4 bus records. The largest gap was a bus on internal lane `:1966262117_2_0` at 181 s near (334620.254, 3061436.793) m. Inspect road joins, widths, turns and offsets before modifying the geographic layer.

## Inspect the simulation geometry

Press **G** in the HDRP viewer to show the diagnostic layer, then **C** for speed colours. The layer uses 13,000 distinct lane shapes traversed by the replay. Each strip spans half the SUMO width on each side with round joins and end caps. The surface uses 588,781 triangles with long edges subdivided for terrain display. Each triangle belongs to a 480 m tile. The layer is optional and separate from the mapped street surface. All core positions intersect its 2D union, as expected from construction. The code uses complete lane shapes and no hand-drawn patches at the 89 outlying positions.

This check uses a vehicle reference point at each recorded second. It does not test the full vehicle body, subsecond interpolation through curves, front-to-rear slope, grade separation, collisions with scenery or which tiles were visible to the camera. Both layers derive from the same map. Field measurements are still needed for external validation.

## Reproduce

With the [regional simulation](../scripts/bake_regional_traffic.py), [core inputs](Core120Sources.md) and SUMO environment present, run the following in a separate Python process. Importing the GIS and simulator DLLs together can cause a Windows loader conflict. The audit uses NumPy, Shapely 2.1 or newer with constrained triangulation, and libsumo. The local installation warned about a PyArrow ABI difference. This run used no Arrow data.

~~~powershell
.venv/Scripts/python scripts/core120_lanes.py
.venv/Scripts/python -m pytest -q tests/test_core120_lanes.py
~~~

The command compares the complete result with the published JSON before replacing the local `.ktdt_cache/core120/lanes.bin`. The script stores network, demand, replay, rendered geometry and model-layer hashes. Different versions of the geometry libraries can change triangulation order. Inspect differences before deliberately updating the reference with `--write`.
