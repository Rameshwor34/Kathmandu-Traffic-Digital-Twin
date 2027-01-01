# Riding through the Kathmandu model

[Open the guide](Core120Guide.md) · [Compare the routes](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/map/) · [Frame times](../research/results/explorer/ride_frames.csv)

![Near-camera masonry and utility fixtures, captured in the Unity street view](core120-views/Shops.jpg)

The desktop Unity project has two ways of viewing the same traffic. In a ride, **B** toggles between local yielding and the original SUMO replay. **L** restores extended shadows and building range. These changes apply to the desktop HDRP project. The separate browser driving simulation retains its own behaviour. The film records the earlier build.

## Street appearance and clearance

The model adds side racks to selected shops, drainpipes, louvred units, deeper timber window surrounds, rain streaks below sills and surface variation in the asphalt. These are procedural details. They establish neither the condition nor the use of any real building. The mapped footprints and street positions have not been moved to fit the motorcycle.

Free riding tests a 0.39 m radius capsule along the bike between 0.28 and 1.72 m behind its front reference point. The update subdivides travel into steps of at most 0.23 m and checks the body after each turn. Wall edges shorter than 2 m now participate. Tree trunks, poles, benches and signal supports have approximate ground-plane bounds. On foot, the viewer checks the segment from the old to the proposed position, including when dismounting. It can slide along an unobstructed axis. The chase camera shortens its offset when a wall intersects the sight line.

The manual guard approximates road clearance in loaded tiles. Projected outlines cannot resolve every bridge, stair, overhang, entrance, curb or decorative mesh. The automatic guide follows lane geometry, including areas where that geometry conflicts with a drawn wall. Close traffic at an intersection can overlap or stall. Press B to return to the original replay or R to restart.

## What a reaction means

The [local traffic code](../unity/KTDT-HDRP/Assets/Core120Interaction.cs) adjusts the animation clock of a nearby vehicle. It tests forward and lateral separation from the player and similarly oriented leaders. A braking-distance rule limits progression along the recorded path. After clearance, progression can reach 1.15 times the recorded rate until the vehicle catches up. The guide separately looks ahead along its route. Free riding checks nearby vehicle bodies before accepting a step.

The system starts tracking vehicles within 65 m. A replay wrap, jump or mode switch clears local offsets. Vehicles can disappear at the end of a record. Signals remain on the source clock. The response changes visual positions, displayed speeds and some counts. The recorded data and controller experiments are untouched. Use the original replay for inspecting SUMO outputs. Local delays have no scientific or road-safety interpretation.

In the deterministic check, a simulated car travelling at 6 m/s approached an obstacle 12 m ahead, stopped 1.42 m short and advanced 11.98 m in the two seconds after the obstacle moved aside. The test checked that the stored position stayed unchanged. Separate checks covered same-direction following, lateral and rear separation, wall intersection and end clearance. A 30-second guided run from metre 285 advanced 338.86 m in the model.

## Moving-camera benchmark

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
./scripts/Render-Core120.ps1 -Mode Check
./scripts/Render-Core120.ps1 -Mode Tour
.venv/Scripts/python scripts/core120_ride_report.py
.venv/Scripts/python scripts/core120_ride_report.py --combine .ktdt_cache/core120/ride-times.csv --table .ktdt_cache/core120/new-comparison.csv
~~~

Ride replaces its local timing CSV. Copy it between trials. The report reads the checked-in runs by default. Its optional combine mode requires a fresh output path. To reconstruct the baseline, use the previous viewer at `2b10312` with only the Ride command registration, scripted Update bypass, ReplayRide helper and camera harness. Omit the response counters and the follow-up pace test from that harness.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). [Copernicus and imagery credits](Core120Export.md).
