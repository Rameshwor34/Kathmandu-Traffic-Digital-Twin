# When every driver yields, who moves first?

**KTDT engineering study · 1 January 2027 · Draft for replication**

[Raw crossing trials](../research/results/explorer/precision/crowds.csv) · [Profiling traces](../research/results/explorer/precision/) · [Audit script](../scripts/core120_ride_audit.py) · [Riding guide](Core120Riding.md)

## Question

Can the interactive traffic layer prevent a local standstill without introducing vehicle overlap? A pairwise controller can stop both streams safely but indefinitely. An overlap count alone would miss that failure. We test clearance and overlap separately and keep the experiment apart from the transport demand model.

## Method

We generated three-, four- and six-vehicle encounters on two roads intersecting at 60°, 90° or 120°. Vehicles follow straight tracks at a nominal 8 m/s on lanes displaced 1.8 m from each centreline. Truck-sized clearance is represented by a 10 m bus. The other bodies measure 4.2 m for a car and 2 m for a motorcycle. Vehicles start 21 m from the junction centre along their approach, with a longitudinal offset of −2, 0 or +2 m on one road. The six-vehicle case adds two followers 15 m behind the leaders.

Each of 27 layouts runs with three time steps (1/60, 1/30 and 0.08 s) and two iteration orders. Each configuration receives both policies. The resulting 324 deterministic runs are paired sensitivity checks. Counting them as 324 independent samples would exaggerate the evidence.

Both policies adjust playback clocks locally and retain the same following rules. The original policy repeatedly compares projected arrival times. With the new policy, intersecting approaches within 30 m that share a competitor keep their initial predicted arrival order while they remain grouped. An ID breaks ties. Once a body occupies the crossing it has priority to clear. The ordering is a display convention and makes no claim about local traffic law.

At each step a separate four-axis rectangle test checks for overlap. Clearance requires every tail to move beyond 7 m past the centre along its direction of travel before the 21 s cutoff. The recorded time for an uncleared run is its final sampled time. There is no assumption that an uncleared vehicle would wait forever.

## Results

| Policy | Runs | Any sampled overlap | Failed to clear | Median time among successful runs |
|---|---:|---:|---:|---:|
| Pairwise | 162 | 0 | 72 | 5.92 s |
| Persistent order | 162 | 0 | 0 | 6.25 s |

Thirty-six failures involved four vehicles and 36 involved six. No three-vehicle case failed. Reversing iteration order preserved the recorded outcomes and clearance time for the new policy. The medians use different subsets.

Among the **90 configurations both policies cleared**, persistent ordering was faster in 42, tied in 36 and slower in 12. The median paired difference was zero and the largest additional delay was 0.48 s. The slowest coordinated run across all configurations cleared at 10.48 s. This separates the recovery of stalled encounters from any speed benefit in moving traffic.

### Which arrangements stalled?

The three-vehicle tests alone would have missed the problem. For each road angle, the pairwise policy stalled in 12 of 18 four-vehicle trials and 12 of 18 six-vehicle trials. With zero offset it stalled at all three angles for both vehicle counts. Changing the side that arrived first changed the outcome.

| Approach angle | Offset on second road that cleared under pairwise control with four or six vehicles | Slowest coordinated clearance with four vehicles | Slowest coordinated clearance with six vehicles |
|---|---|---:|---:|
| 60° | −2 m | 6.32 s | 8.50 s |
| 90° | −2 m | 8.96 s | 10.48 s |
| 120° | +2 m | 6.42 s | 8.56 s |

The offset is a starting position shift along the second road. A positive value brings that stream closer. A useful follow-up is to mirror the lanes, permute vehicle identifiers and rotate the bus among approaches. That would help separate angle effects from vehicle order and body dimensions.

## Architecture as a separate source of uncertainty

We projected 701,432 baked roof triangles onto the horizontal plane and indexed them across tile boundaries. At 15%, 50% and 85% of each wall length we checked occupancy at 0.18 m and 0.68 m on either side. A wall receives directional trim when all three near probes on one side meet a roof and the opposite side is clear at both depths. This avoids relying on ring winding.

| Classification | Segments | Rendering decision |
|---|---:|---|
| Positive normal | 1,069,741 | Face projecting eaves along the normal |
| Negative normal | 2,136 | Reverse the normal |
| Both near sides occupied | 62,937 | Omit extra wall trim |
| Inconsistent or degenerate | 72,394 | Omit extra wall trim |

The classification leaves the collision perimeter, base mesh, regional shopfront layer and materials intact. It cannot establish occupancy between probes, building use, or wall exposure above a lower neighbour. Of 253,046 mapped parts, 209 use a mapped height and 13,994 use levels multiplied by three metres. Other heights are estimates. Independent street photographs and surveyed dimensions are still needed to quantify architectural accuracy.

## Frame pacing at 3840 × 2160

The test uses Unity 2022.3.62f3, Direct3D 11 and an RTX 5060 Laptop GPU. After 20 warm-up frames the camera follows a fixed route from metre 285 at 0.8 m per sample. Each step advances replay time by 1/15 s. A one-pixel synchronous readback forces completion. The 1,800-frame route is a prefix of the 5,400-frame route. The longer test covers 4,319.2 m between endpoints and cycles the same short traffic replay.

| Change in sequence | Frames | FPS | p95 ms | p99 ms | Worst ms | Over 50 ms |
|---|---:|---:|---:|---:|---:|---:|
| Instrumented starting point | 1,800 | 43.92 | 31.38 | 39.77 | 72.27 | 7 |
| Incremental trim and wall probes | 1,800 | 42.24 | 32.35 | 35.50 | 47.42 | 0 |
| Background buildings and coordinated traffic | 1,800 | 42.77 | 31.63 | 35.16 | 55.71 | 2 |
| [Earlier published viewer](Core120Riding.md#architecture-and-4k-rendering) | 5,400 | 44.58 | 30.57 | 47.48 | 87.97 | 39 |
| Background buildings and coordinated traffic | 5,400 | 37.10 | 41.24 | 52.72 | 83.79 | 91 |
| Background roadside preparation | 5,400 | 44.10 | 30.31 | 32.21 | 74.77 | 2 |
| Background roads, shared GPU | 5,400 | 39.87 | 34.16 | 38.43 | 65.08 | 2 |

Six of the original seven long frames coincided with a detail rebuild. Reusing the dynamic mesh and splitting construction into batches reduced the maximum measured detail time from 47.13 to 2.63 ms on the first short comparison. The long run exposed other sources of delay. For the 91 slow frames, 72 spent under 3 ms in the measured preparation interval. In that run the device monitor already showed 64% GPU utilization 81 ms after editor launch. This makes attributing the difference to the software alone unsafe.

The roadside revision moved tree, pole and mapped object preparation to the background. Frame 402 took 74.77 ms with only 0.12 ms of preparation. Frame 2504 took 50.50 ms with 18.83 ms in streaming. We therefore moved street decoding, elevation sampling and index construction to worker tasks while retaining mesh submission on Unity's main thread. The first spike remains unexplained.

Each row represents one run in a fixed order on a shared laptop. Percentiles use the nearest rank and FPS is the reciprocal of the mean interval. The frame log includes the interval between editor callbacks, preparation time and its stream and detail components. The remainder includes rendering, readback and other overhead. These measurements cannot isolate GPU execution time or establish input latency. A stronger comparison would alternate builds under controlled background load and report run-level variation.

The final street build (`7fc31cf`) started with 98% device utilization and another Python workload active. Maximum measured streaming time was 6.40 ms. The two slow frames were 396 (65.08 ms, 0.55 ms preparation) and 821 (51.72 ms, 6.56 ms preparation). Measured preparation accounts for little of either interval. The remaining stalls require a synchronized CPU and GPU trace. The highest sampled device-wide memory was 5,715 MiB. Unity's peak working set was 2,327,711,744 bytes.

## Reproduction

Start from the [prepared Windows project](Core120Guide.md#reproduce-on-windows) with Unity closed. The exposure bake needs NumPy and Shapely 2. It validates each input tile and binds its output to the manifest. With no valid sidecar, the renderer falls back to its previous two-sided treatment.

~~~powershell
.venv/Scripts/python scripts/core120_exposure.py
./scripts/Render-Core120.ps1 -Mode Check
./scripts/Render-Core120.ps1 -Mode Ride4K
./scripts/Render-Core120.ps1 -Mode Endurance
.venv/Scripts/python scripts/core120_ride_audit.py
~~~

Unity writes fresh logs and CSVs under `.ktdt_cache/core120`. The audit reads the archived traces so a local run cannot silently replace the published observations. The [fixture](../unity/KTDT-HDRP/Assets/Core120CrowdTests.cs) uses the same local response function as the ride. Press B to bypass it in the viewer. No test writes to the SUMO trajectories.

## Scope and next test

Straight approaches exclude turning vehicles, merging, changing lanes, irregular priority, pedestrians and signal coordination. A sampled rectangle check can miss a contact between steps. Static ID tie breaks can favour one stream. The next experiment should hold out complete junctions, vary queue length and speed, and record maximum delay by approach along with contact and clearance. For field validation, compare time-stamped entries, exits and accepted gaps against independent annotated clips. These fixtures cannot establish field safety, junction capacity or superiority over another game.
