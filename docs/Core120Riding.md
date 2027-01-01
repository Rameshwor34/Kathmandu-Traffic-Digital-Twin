# Riding through the Kathmandu model

[Open the guide](Core120Guide.md) · [Compare the routes](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/map/) · [Frame times](../research/results/explorer/ride_frames.csv)

![Near-camera masonry and utility fixtures, captured in the Unity street view](core120-views/Shops.jpg)

The desktop Unity project has two ways of viewing the same traffic. In a ride, **B** toggles between local yielding and the original SUMO replay. **L** restores extended shadows and building range. These changes apply to the desktop HDRP project. The separate browser driving simulation retains its own behaviour. The film records the earlier build.

[Free riding, braking on a slope and small crossing groups](Core120Street.md)

## Turning traffic and pedestrian crossings

![Rider approaching a crossing](core120-views/Crossing.jpg)

The local ride previews bends in the replay and accounts for the rear of passing buses. People on eligible mapped crossing paths can wait for a gap, walk across and return. Press **B** to disable local responses and remove walkers. Press **I** to toggle illustrative details. [Explore the fixtures, mapped roofs and timing results](Core120Turning.md).

## Three precision stops

Choose a guided route with at least 305 m remaining and press **J**. Steering stays automatic. Use **W** to accelerate, **S** to slow and **Space** to brake. Stop within 3 m of the target and keep Space held for a full second. The counter shows metres remaining. A negative value means you have passed the target. The next stop is 100 m farther along the route. Score up to 100 per stop, with zero for passing the window. Press J to cancel. Use P to resume automatic pace.

[Read the paired junction study and frame-time audit](Core120Precision.md). The challenge runs in the desktop Unity project and its score stays out of the research data.

## Street appearance and clearance

The model adds side racks to selected shops, drainpipes, louvred units, deeper timber window surrounds, rain streaks below sills and surface variation in the asphalt. These are procedural details. They establish neither the condition nor the use of any real building. The mapped footprints and street positions have not been moved to fit the motorcycle.

Free riding tests a 0.39 m radius capsule along the bike between 0.28 and 1.72 m behind its front reference point. The update subdivides travel into steps of at most 0.23 m and checks the body after each turn. Wall edges shorter than 2 m now participate. Tree trunks, poles, benches and signal supports have approximate ground-plane bounds. On foot, the viewer checks the segment from the old to the proposed position, including when dismounting. It can slide along an unobstructed axis. The chase camera shortens its offset when a wall intersects the sight line.

The manual guard approximates road clearance in loaded tiles. Projected outlines cannot resolve every bridge, stair, overhang, entrance, curb or decorative mesh. The automatic guide follows lane geometry, including areas where that geometry conflicts with a drawn wall. Close traffic at an intersection can overlap or stall. Press B to return to the original replay or R to restart.

## What a reaction means

The [local traffic code](../unity/KTDT-HDRP/Assets/Core120Interaction.cs) adjusts the animation clock of a nearby vehicle. It tests forward and lateral separation from the player and similarly oriented leaders. A braking-distance rule limits progression along the recorded path. After clearance, progression can reach 1.15 times the recorded rate until the vehicle catches up. The guide separately looks ahead along its route. Free riding checks nearby vehicle bodies before accepting a step.

The system starts tracking vehicles within 65 m. A replay wrap, jump or mode switch clears local offsets. Vehicles can disappear at the end of a record. Signals remain on the source clock. The response changes visual positions, displayed speeds and some counts. The recorded data and controller experiments are untouched. Use the original replay for inspecting SUMO outputs. Local delays have no scientific or road-safety interpretation.

In the deterministic check, a simulated car travelling at 6 m/s approached an obstacle 12 m ahead, stopped 1.42 m short and advanced 11.98 m in the two seconds after the obstacle moved aside. The test checked that the stored position stayed unchanged. Separate checks covered same-direction following, lateral and rear separation, wall intersection and end clearance. A 30-second guided run from metre 285 advanced 338.86 m in the model.

## Crossing conflicts in the desktop viewer

The [junction code](../unity/KTDT-HDRP/Assets/Core120Junctions.cs) projects the two current headings onto the ground. For crossing paths it estimates entry and exit distances for the space occupied by both vehicles. Bus length matters because the back may still occupy the junction after the front has cleared. Overlapping arrival windows trigger a speed limit for the later arrival. A vehicle already inside the conflict zone is allowed to clear it. Arrival differences below 0.18 seconds use a deterministic ID tie break. The local clock can then resume along the original path. The guide uses the same conflict test to constrain the rider's approach speed.

The look-ahead is about three seconds. Angular separations with an absolute sine below 0.39 bypass this test. Same-direction following and existing clearance checks are separate. The model uses the current heading, so sharp changes of direction, multi-party queues, narrow merges and near-parallel oncoming traffic remain difficult. The tie break has no legal interpretation. This feature cannot establish road safety or represent measured driver behaviour.

The Unity Check command ran 90 two-car cases using the actual local playback code. Both vehicles began 17 m from the crossing before offsets, with a reference speed of 8 m/s. The combinations covered five angles (45°, 60°, 90°, 120°, 135°), three time steps (1/60, 1/30 and 0.08 seconds), three offsets (−2, 0 and 2 m) and both processing orders. An independent oriented-rectangle check tested overlap at sampled instants. All 90 deliberately conflicting reference cases overlapped. With local response, none overlapped at the sampled instants and all cleared the progress threshold. These are engineered stress tests, not independent observations or a collision reduction estimate for real streets.

## Architecture and 4K rendering

[Near-camera building detail](../unity/KTDT-HDRP/Assets/Core120Frontage.cs) adds projecting timber bays with narrow mullions, canopy brackets, tiled eaves, roof parapets and selected louvred shutters. Brick windows use a second lattice pattern, and plaster has darker weathering near slab joints. These are illustrative motifs. The detail follows the wall plane and is symmetric where the source winding is ambiguous. It does not supply independently verified façade geometry.

For the native test, the editor renders directly into a 3840 × 2160 target with dynamic resolution disabled. The street profile skips unneeded transparent and refraction passes, decals, subsurface scattering, volumetric fog and several post effects. The model's window and windscreen materials are opaque. The street profile also uses a lower temporal antialiasing quality setting. Thin edges can shimmer. Press **L** to compare with the extended profile. For a hands-on check, select a fixed 3840 × 2160 Game resolution in Unity and leave F2 adaptive scaling off. The editor can scale the resulting image to fit the laptop display.

| Same first 1,800 camera positions | Mean fps | p50 ms | p95 ms | p99 ms | Worst ms | Frames over 50 ms |
|---|---:|---:|---:|---:|---:|---:|
| Previous ride settings | 33.39 | 29.82 | 35.40 | 46.22 | 84.21 | 10 |
| Updated details, response and settings | 42.14 | 21.86 | 33.12 | 44.99 | 83.25 | 9 |

[Paired frame measurements](../research/results/explorer/ride_uhd.csv) cover metres 285 to 1,724.2, at 0.8 m per frame and 1/15 s of simulation time per frame. The baseline uses commit `ca3e6d0` with the UHD test harness added. The graphics and traffic changes were tested together. One run per version in fixed order limits attribution. The average improved more than the slowest frames. This is a synchronized batch-mode measurement in the Unity editor with a fixed path, including tile streaming and a one-pixel GPU readback each frame. It does not measure user input latency, display presentation, or performance throughout the entire study area.

### Longer 4K test

The [5,400-frame run](../research/results/explorer/ride_endurance.csv) covered 4,319.2 m between the first and last sample. The timed portion ran for 121.12 seconds of wall time. It advanced the synthetic clock by about six minutes and therefore repeated the two-minute traffic record. The average was **44.58 fps**, with 20.52 ms median, 30.57 ms p95 and 47.48 ms p99 frame times. The worst frame took 87.97 ms and 39 frames exceeded 50 ms. Rates over successive 300-frame windows ranged from 41.37 to 46.88 fps. There were still occasional visible hitches. This run ended farther along the route than the paired test above, so its average is a separate measurement.

![Last frame of the 4K run in the street rendering profile](core120-views/Endurance.jpg)

Unity saved the final frame after stopping the timer. The Endurance command writes `Endurance.png` and `endurance-times.csv` under `.ktdt_cache/core120`. Ride4K writes `Ride4K.png` and `ride4k-times.csv`. The report reads the checked-in data unless a new table is specified.

## Earlier 720p moving-camera benchmark

Unity 2022.3.62f3 on the RTX 5060 Laptop GPU, Direct3D 11, 1280 × 720. The camera advances from metre 285 to 572.2 on the Narayanhiti to Boudhanath route, 0.8 m per frame with a fixed replay time increment of 1/15 second. There are 20 warm-up frames followed by 360 timed renders. A one-pixel GPU readback synchronizes each render. The path is fixed across runs so braking cannot make one run easier by changing the scene. This measures editor rendering and streaming under scripted movement. It excludes interactive input handling, real-time pacing and sustained thermal effects.

| Build | Mean fps | Median ms | p95 ms | p99 ms | Worst ms |
|---|---:|---:|---:|---:|---:|
| Previous viewer with measurement harness | 54.45 | 16.90 | 25.85 | 33.59 | 61.24 |
| Detail and response changes | 53.92 | 17.23 | 26.08 | 30.58 | 58.21 |
| Reduced shadow and cell range | 54.03 | 17.50 | 25.95 | 33.23 | 37.13 |
| Final run 1 | 56.68 | 16.67 | 24.53 | 31.13 | 37.53 |
| Final run 2 | 56.54 | 16.72 | 24.96 | 30.64 | 37.47 |
| Final run 3 | 62.34 | 15.08 | 22.84 | 28.05 | 30.76 |

The street preset uses up to nine building cells, a 2048 shadow map out to 185 m, contact shadows to 38 m, distance fog without volumetric fog, and no screen-space reflections. Vehicle meshes outside 480 m are generally omitted during rides. Nearby object counts retain the wider neighbourhood. The overhead and full-quality capture modes retain the wider building and shadow settings. The editor launcher requests a 45 fps cap. The benchmark uses uncapped manual renders. One baseline, fixed run order and changing background load limit attribution. This test cannot establish interactive 4K performance.

Run the following from a [prepared checkout](Core120Guide.md#reproduce-on-windows) with the HDRP editor closed.

~~~powershell
./scripts/Render-Core120.ps1 -Mode Ride
./scripts/Render-Core120.ps1 -Mode Ride4K
./scripts/Render-Core120.ps1 -Mode Endurance
./scripts/Render-Core120.ps1 -Mode Check
./scripts/Render-Core120.ps1 -Mode Tour
.venv/Scripts/python scripts/core120_ride_report.py
.venv/Scripts/python scripts/core120_ride_report.py --uhd
.venv/Scripts/python scripts/core120_ride_report.py --endurance
.venv/Scripts/python scripts/core120_ride_report.py --combine .ktdt_cache/core120/ride-times.csv --table .ktdt_cache/core120/new-comparison.csv
~~~

Ride replaces its local timing CSV. Copy it between trials. The report reads the checked-in runs by default. Its optional combine mode requires a fresh output path. To reconstruct the baseline, use the previous viewer at `2b10312` with only the Ride command registration, scripted Update bypass, ReplayRide helper and camera harness. Omit the response counters and the follow-up pace test from that harness.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). [Copernicus and imagery credits](Core120Export.md).
