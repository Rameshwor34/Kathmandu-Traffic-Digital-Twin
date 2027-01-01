# How much room does a turning car need behind a bus?

[Turn trials](../research/results/explorer/turning/turns.csv) · [Walking trials](../research/results/explorer/turning/walking-turns.csv) · [Audit](../scripts/core120_turn_audit.py) · [Earlier junction study](Core120Precision.md)

## Passing the rear of a bus

In the earlier junction experiment all approaching vehicles followed straight lines. In a turn, a car's heading before the bend can point away from an oncoming vehicle even though their paths will meet. The updated viewer looks ahead along the recorded path. It samples the next three seconds every 125 ms and checks oriented rectangles. For an approaching vehicle moving at speed *v* in metres per second, the preview extends its front by 0.22*v* + 0.2 metres, its rear by 0.28*v* + 0.2 metres and each side by 0.2 metres. These are engineering margins. They have not been calibrated against observed drivers.

The turning car follows two straight segments at 6 m/s. We varied the turn direction, the sampled heading at the corner (0°, 45° or 90° before mirroring), oncoming vehicle class, oncoming speed (6 or 10 m/s), longitudinal offset (−3, 0 or 3 m), simulation step (1/60, 1/30 or 0.08 s) and actor order. Each of 648 configurations runs with both policies. Contact means that two rendered rectangles overlap at a sampled instant. Clearance requires the turning tail to pass 8 m along its new axis and the other tail to pass 6 m beyond the intersection before 14 seconds.

| Policy | Sampled overlaps | Failed to clear |
|---|---:|---:|
| Straight-line prediction | 48 / 648 | 0 |
| Preview of turns with clearance margin | 0 / 648 | 0 |

All 48 earlier overlaps involved a bus and a zero-degree heading at the turning point. The two policies both cleared 600 configurations without overlap. In these matched cases the preview added a median of 0.1334 s and at most 0.72 s. Reversing actor order preserved contact, clearance and the recorded completion time in the revised controller. These are deterministic regression cases, including conditions used to tune the margin. They cannot establish a crash risk reduction. The next holdout should include curves of unseen radii, simultaneous turns, signal phases and independent trajectory evidence.

## People crossing on foot

![A simulated pedestrian in the rider's view](core120-views/Crossing.jpg)

The [mapped crossing](https://www.openstreetmap.org/way/696462948) supplies the path. The walker, clothing, pace and timing are illustrative. We retained 45 short, approximately straight ways tagged as footway crossings in the local Nepal extract. We excluded identified signals on the way or its nodes, grade-separated ways, private or prohibited access, and paths longer than 24 m or shorter than 4 m. Missing tags are possible. The viewer suppresses paths obstructed by nearby building walls or roadside objects. This count is neither a census of crossings nor a count of pedestrians.

Walkers wait for a gap, cross, then pause before returning. The rider and nearby replay vehicles can brake for them. Press **B** in a ride to switch back to the recorded traffic. Press **I** to hide illustrative details. No pedestrian count, crossing delay or safety outcome enters the SUMO research dataset.

We separately tested 54 car–pedestrian encounters with the pedestrian following an imposed trajectory, so that pedestrian avoidance cannot conceal a failing car controller. The matrix combines two travel directions, three walking speeds (1.13, 1.29 and 1.45 m/s), three starting distances (3, 4.5 and 6 m) and the three time steps above. A contact is a pedestrian centre within 0.32 m of the car rectangle under the model's axis-wise gap test. All turning vehicles cleared with zero sampled contacts. These checks do not cover crowds or sudden changes in walking direction.

## Mapped roof forms

![Pitched roof geometry in a group of buildings](core120-views/Ridges.jpg)

The roof bake matches the complete regenerated tile manifest to the active geometry before publishing a sidecar. It folds existing roof triangles for tagged gabled and double-pitch buildings, splitting triangles along the ridge and closing the end walls. It omits estimated additions on buildings with an explicit total height. **831 parts** produced 14,464 triangles including end walls. Where the roof tags omit dimensions, the rise is estimated at 40% of half the span, capped at 3.5 m. Neither the roof texture nor the exact ridge position is independently surveyed.

## A second look at the long frames

The 4K harness records the time inside Unity's camera render and the time spent switching the render target and reading one pixel back synchronously. Both are CPU wall-clock intervals, so neither directly measures GPU execution time. We used the [earlier 5,400-frame route](Core120Precision.md#frame-pacing-at-3840--2160) and kept the render target at 3840 × 2160. The scripted camera advances regardless of pedestrians. It is unsuitable for measuring the collision rate of a human rider.

| Run | Initial device load | FPS | p99 ms | Longest ms | Frames over 50 ms |
|---|---:|---:|---:|---:|---:|
| Earlier published street build | 98% | 39.87 | 38.43 | 65.08 | 2 |
| New renderer during heavy GPU use | 98% | 30.39 | 63.89 | 83.10 | 500 |
| Lower contact-shadow and ambient-occlusion sampling | 4% | 40.90 | 35.39 | 54.18 | 2 |
| Staggered job starts and reserved vertex storage | 4% | 37.17 | 38.62 | 47.14 | 0 |

On the heavily shared run, 490 of 500 long frames used under 3 ms of preparation. Median readback time among long frames was 44.45 ms. Background utilization changed substantially during that run. The next run used lower screen-space sampling in the riding preset and had less background contention. The difference cannot be attributed to one setting. Press L to restore the extended street view with medium sampling.

The two long frames in the third row occurred at positions 396 and 821, exactly where the previous published viewer had exceeded 50 ms. Frame 396 spent 41.74 ms in camera rendering and 0.45 ms preparing the scene. Frame 821 spent 28.61 ms rendering and 10.48 ms preparing. The final revision staggers background job starts, reserves vertex storage before decoding and delays retiring old meshes until queued uploads have cleared. This trades a longer lead time for loading distant geometry against starting many tasks in a single frame.

At the same camera positions the final run took **31.35 ms and 26.17 ms**. Maximum time in the streaming code fell from 10.36 to 5.39 ms. Average throughput and the 99th percentile both deteriorated. The 50 ms threshold was met on this run, with no claim of sustained 60 fps or immunity to concurrent workloads. A paired, alternating run sequence is needed before attributing the change to the scheduler.

## Reproduction

Use the [prepared Windows checkout](Core120Guide.md#reproduce-on-windows). Close Unity before updating the local caches. The crossing bake uses osmium, pyproj and Shapely. The Nepal PBF used here has SHA-256 `0e55f240fc4efb092639398af56930a077b4134d30e48967fc4376f8b3835fa1`.

~~~powershell
.venv/Scripts/python scripts/bake_core120.py --gables-only
.venv/Scripts/python scripts/core120_crosswalks.py
./scripts/Render-Core120.ps1 -Mode Check
./scripts/Render-Core120.ps1 -Mode Tour
./scripts/Render-Core120.ps1 -Mode Endurance
.venv/Scripts/python scripts/core120_turn_audit.py
~~~

Unity writes local traces under `.ktdt_cache/core120`. The audit reads the [archived measurements](../research/results/explorer/turning/). The crossing sidecar and the ridge sidecar are optional in older local installations.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). [Other data credits](Core120Export.md).
