# Riding a curve in the Kathmandu viewer

[Desktop controls](Core120Riding.md) · [Earlier turn tests](Core120Turning.md) · [Run records](../research/results/explorer/arcs/)

## Street photographs and the model

Start with stop **08** in the desktop guide. Choose **View 3D model** to see what the renderer places in front of the same camera. Drag to look around, scroll or pinch to zoom, and use the filmstrip or Page Up and Page Down to move between stops. The comparison keeps the viewing direction and zoom. The map marks the recorded coordinates. The Buildings tab lists the five closest footprint reference points in the local index. Estimated heights do not identify objects in a photograph.

In the Unity city view, press **F9** or choose **Street photos**. Exit the ride first. Use left and right to change photographs, right-drag or WASD to look, the wheel to zoom, Space to switch to the live model and Esc to return. The comparison moves a camera and never teleports the motorcycle.

The ten [Panoramax records](../research/results/explorer/arcs/panoramas.json) are 3072 × 1536 spherical photographs by Niruta Neeupane from 2022 and 2023, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). [Example source record](https://api.panoramax.xyz/api/collections/7a324326-cd8c-4a92-8574-8e8bc893dbf1/items/24799adc-32d2-49ae-89ad-15ede0a8f459). The local viewer embeds the unchanged source JPEGs with attribution. The repository includes metadata and checksums. The photos remain separate from the synthetic traffic and rendered buildings.

Camera positions span 99.98 m east to west and 136.19 m north to south near Pulchowk Road, Lalitpur. This is a small cluster within the 120.96 km² study area. The [alignment check](../research/results/explorer/arcs/alignment.csv) measures distances to the union of projected roof triangles and to rendered asphalt in UTM zone 45N. Nine points intersect the asphalt. At stop 05 the same coordinates also fall 1.142 m inside a roof. The model eye moves 1.645 m onto asphalt clear of that roof. Stop 10 is 2.521 m outside the road and retains its recorded position. These are disagreements between data layers. Their cause is unknown.

### A bridge that the street model missed

![Pulchowk pedestrian bridge as rendered in the Unity model](core120-views/Pulchowk.jpg)

The regional bridge generator assumed a shallow arch over water. At this site it left a rail running across the road. The HDRP replacement removes 552 old triangles from two tiles within a narrow envelope along the mapped line, then attaches a raised deck and stair mesh. This leaves the regional source file intact.

[Deck 120443300](https://www.openstreetmap.org/way/120443300) runs 23.484 m between the middle vertices of the [west](https://www.openstreetmap.org/way/120443303) and [east](https://www.openstreetmap.org/way/120443305) stairways. The deck crosses two carriageways. [Source vertices](../research/results/explorer/arcs/bridge.json) fix the plan position. The model uses an estimated elevation, shallow arch, ochre rails and solid side panels. The southern stair approaches are short, so the illustration includes return flights. The steps act as obstacles for the player and walkers. The bridge has no walkable upper route. Dimensions and clearances are unsuitable for engineering decisions.

Five records report a heading of 0°. For stops 08–10 the viewer uses the approximate deck midpoint at image columns 1055, 1196 and 0 of 3072. Column zero lies at the wrap seam. The estimator subtracts the column's angular displacement from the grid bearing to the mapped midpoint. Original metadata remains intact. Two other zero headings remain unverified. Camera height is set to 1.95 m above the terrain. The bridge was used to orient these views and cannot independently validate their accuracy. The model still misses boundary walls, street furniture, vegetation and individual shopfronts visible in the photographs.

Each offline model sphere uses six 1024 × 1024 HDRP views at one fixed traffic time and sun position. Volumetric clouds and fog are disabled for those six views to avoid inconsistent sky histories. FFmpeg projects the six faces into a 3072 × 1536 panorama. The [projection check](../research/results/explorer/arcs/models.json) compares a grid of rays on each face with the corresponding output pixels. Its RGB errors quantify rendering consistency only. The illustration above is a perspective view from the model sphere.

## What the rider controls

Start a route in Unity and press **F** for free riding. W opens the throttle. S slows the bike, then reverses at low speed. Space brakes. A and D turn the handlebars, which take time to reach the requested angle. Steering becomes less sensitive as speed rises. The route-following mode retains its assisted pace controller.

The manual model integrates a 1.4 m wheelbase at steps no longer than 1/90 second. It samples the terrain beneath the two wheels, limits longitudinal acceleration, and reduces the available cornering force during braking. The rider leans toward the centre of a turn. The assumed grip coefficient is 0.82. These are design choices for a desktop game. They have no calibration to a specific Nepalese motorcycle, tyre or road surface.

The stopping check compares numerical integration with constant deceleration on a uniform grade. With speed *v*, grade *s* expressed as rise over run and gravity *g*, the predicted full-braking distance is *v²*√(1 + *s²*) / [2*g*(0.82 + *s*)]. It assumes zero reaction time and a straight line. The check evaluates model consistency only.

At 12 m/s the simulated braking distance was 9.95 m on an 8% descent, 8.95 m on level ground and 8.18 m on an 8% climb. The [nine runs](../research/results/explorer/arcs/braking.csv) agreed with the formula to within 5 mm. These values are unsuitable for real-world stopping guidance.

## What happens around the bend

For nearby responsive traffic, two recorded positions and their headings define a candidate cubic Hermite curve. The viewer uses the curve only if the headings straddle the straight line and satisfy the angle and distance checks. It caps deviation from that line at 0.65 m. The same path drives the displayed position and the preview. Press **B** to return to the original replay.

The curved fixtures sample quarter circles at one-second intervals over three seconds. We vary radius (6, 10 or 14 m), turn direction, opposing vehicle (car, motorcycle or bus), longitudinal offset (−3, 0 or 3 m), time step (1/60, 1/30 or 0.08 s) and enumeration order. A trial clears when the turning vehicle's rear passes 2 m beyond the arc and the opposing rear passes 3 m beyond their nominal intersection. The time limit is 17 s. The rectangle checks run at each simulated step. These repeated layouts are engineering tests and include development cases.

The first development run placed the stationary test rider in one exit lane. Moving it outside the manoeuvre removed 54 artificial stalls. Twelve contacts remained on the 6 m radius with a bus at the +3 m starting offset. Reserving the swept lane of a through bus up to three seconds ahead, back to its current tail, removed these contacts. All [324 final cases](../research/results/explorer/arcs/arcs.csv) cleared within 11.7 seconds without sampled overlap. Reversing actor order produced the same recorded times. A wider bus reservation can delay a driver unnecessarily, especially on a congested approach.

## Small crossing groups

Each of the 45 candidate crossing paths can support up to three people. One follows the mapped line and two use parallel offsets of 0.94 m. These offsets, start times, walking speeds, clothing and direction choices are illustrative. The model checks each offset for clearance against walls and street objects. Nearby walkers wait for gaps and avoid stepping closer to one another within 0.76 m. There is no measured pedestrian demand. Crossings with little space may have fewer walkers or none.

![A small group moving both ways at a mapped crossing](core120-views/Crossing.jpg)

The desktop Tour at [OSM way 696462948](https://www.openstreetmap.org/way/696462948) recorded three walkers moving in the same frame. The closest pair was 0.993 m apart in the ground plane. A single snapshot cannot establish clearance across the entire walk or characterise a crowd at other sites.

## Building entrances

The source extract contains 58 candidate entrance nodes under the selected tags and study bounds. The bake accepts 37, including 13 main entrances and 24 without a more precise type. A node must project within 0.35 m of a wall. Three samples across the doorway must be inside the footprint to one side and clear at depths of 0.16 and 0.52 m to the other. The renderer omits overlapping generated shop bays. Door materials, handles, transoms and dimensions are interpretations. The mapped node does not establish public access. Wall collisions remain in force.

## Distant terrain at native 4K

The riding preset switches terrain patches whose bounding boxes are farther than 3.5 km from the streaming focus to a coarser interior mesh. The switch is evaluated when the camera changes streaming cells. A full 128 × 128 patch uses 32,768 triangles. Its distant version uses 4,480 triangles, retaining every 30 m boundary sample and joining the interior at 120 m intervals around centre points. This reduces the triangle count for a distant full patch by 86.3%. It does not imply an equivalent frame-rate gain. Nearby terrain, road elevations, collision tests and the motorcycle slope calculation use the source elevation grid. Distant ridge silhouettes can differ from the full grid. Use **L** to restore the extended view.

### Timing on the study laptop

**F8** switches the street preset between standard and lighter effects while riding. The lighter setting uses FXAA and disables ambient occlusion and contact shadows. The resolution stays fixed when adaptive resolution (**F2**) is off. **L** selects the extended view.

Each trace records 5,400 intervals along a 4.32 km scripted ride at native 3840 × 2160, including synchronous readback in the editor. Other GPU work was running. The two trials were sequential, with no load matching. They predate the photo viewer and Pulchowk bridge, which lies over 3.7 km from this route.

| Preset | Mean fps | Median ms | p95 ms | p99 ms | Worst ms | Over 50 ms |
|---|---:|---:|---:|---:|---:|---:|
| [Standard](../research/results/explorer/arcs/terrain.csv) | 30.53 | 28.69 | 54.54 | 68.88 | 168.62 | 360 |
| [Lighter](../research/results/explorer/arcs/ride.csv) | 31.27 | 29.96 | 47.94 | 66.72 | 107.38 | 238 |

The lighter run had fewer long frames but a slightly slower median. Of 360 long frames in the standard run, 337 took under 3 ms to prepare. The [standard](../research/results/explorer/arcs/terrain-resource.csv) and [lighter](../research/results/explorer/arcs/ride-resource.csv) resource samples include device-wide GPU use. Repeated alternating runs under controlled load are needed to estimate the effect of F8. Neither run sustained 60 fps.

## Reproduce

From the prepared [Windows checkout](Core120Guide.md#reproduce-on-windows), close Unity before baking. Use the same [OSM extract and crossing cache](Core120Turning.md#reproduction) as the previous tests.

~~~powershell
.venv/Scripts/python scripts/core120_doors.py
.venv/Scripts/python scripts/core120_bridge.py
.venv/Scripts/python scripts/core120_mcp.py --index
.venv/Scripts/python scripts/core120_panorama.py --fetch
.venv/Scripts/python scripts/core120_photo_audit.py
.venv/Scripts/python scripts/core120_panorama.py --prepare
./scripts/Render-Core120.ps1 -Mode Compare
.venv/Scripts/python scripts/core120_spheres.py
.venv/Scripts/python scripts/core120_panorama.py --models --output .ktdt_cache/core120/panoramas.html
./scripts/Render-Core120.ps1 -Mode Check
./scripts/Render-Core120.ps1 -Mode Tour
./scripts/Render-Core120.ps1 -Mode Endurance
Copy-Item .ktdt_cache/core120/endurance-times.csv .ktdt_cache/core120/baseline-times.csv
$env:KTDT_LIGHT_RIDE='1'
try { ./scripts/Render-Core120.ps1 -Mode Endurance } finally { Remove-Item Env:KTDT_LIGHT_RIDE }
.venv/Scripts/python scripts/core120_arc_audit.py
~~~

The Compare and Check steps are also in the editor under **KTDT > Core** and write the same logs. An earlier build named the two bridge blocks one number too low, so the block with the new deck failed to load. `tests/test_core120_bridge.py` now compares the numbers in the code with the regional mesh.

The audit reads archived results. Unity writes local traces into `.ktdt_cache/core120`. The terrain surface and crossing observations are synthetic renderings based on map geometry. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). [Terrain and imagery credits](Core120Export.md).
