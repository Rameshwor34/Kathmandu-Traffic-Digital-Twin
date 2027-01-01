# Kathmandu at street level

[Open the city guide](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/) · [Plan a model route](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/map/) · [Drive a car in WebGL](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/unity/)

![Boudhanath in the morning, with the surrounding mapped roof outlines and hills](core120-views/Boudhanath.jpg)

Try Patan Durbar Square to Boudhanath. The browser draws 7.69 km along the model lanes, with 279 connections. Swap the pins and the route measures 7.88 km. The network directs traffic through particular turns. A pin also projects onto a particular lane, which may face away from the destination. The two factors can produce different routes in each direction. The 62 m and 85 m gaps to the pins are excluded. They say nothing about where a visitor could enter either site.

## Choose a viewer

| Viewer | What it does |
|---|---|
| Browser map | Search [78 destinations and 1,948 street labels](Core120Places.md), click either pin control to set a location, swap endpoints, zoom and scrub along the route. Try ठमेल. The animation advances at an illustrative speed. |
| WebGL | The existing regional viewer supports flying, following a bus or driving a car. It runs a separate simulation and does not consume the planned route. |
| Desktop folder named KTDT City Guide | Open `index.html` for the silent 25-second UHD film, eight original PNGs and offline map. All three work without a server. `SHA256SUMS.txt` covers the 20 files, including the local Windows shortcut. |
| Desktop Unity HDRP | With the project closed, open **Launch Kathmandu in Unity**. The shortcut points to the editor and prepared local assets on the study machine. With the project open, use **KTDT → Core → Start city guide**. Focus the Game view. This starts in a temporary scene above Boudhanath. |

The film cuts between five shots. The two riding shots come from different parts of a route starting at the Narayanhiti camera position. The other three are landmark orbits. The internet edition uses 1280 × 720 video and 1600 × 900 gallery images. The browser map calculates paths on the visitor's device. Its four files total about 8.57 MB.

| Approaching a junction | Dharahara |
|---|---|
| ![Motorcycle approaching a simulated junction](core120-views/Ride.jpg) | ![Model of Dharahara above the city](core120-views/Dharahara.jpg) |

## Ride in Unity

Press **Tab** or click **Map & places**. Search for a street or place, or select a pin. **Go to place** frames the destination from above. **Ride route** begins on a nearby lane when there is at least 5 m to travel. The start uses the camera's horizontal position, or the rider's current position during a ride. It can differ from the browser's origin pin. Check the reported gaps first.

| Key | Action |
|---|---|
| W / S, Space, P | Accelerate, slow, brake, restore or switch automatic pace. Steering follows the path in guided mode. |
| A / D, left / right arrow, R | Look to either side during a guided ride, jump 30 m along the route, restart. |
| F | Take the handlebars on a mapped road. W / S drive forward or reverse, A / D steer. F again replans to the selected destination. |
| E | Park and walk using WASD and right drag. E again returns to the bike. Walks stay within 180 m of the bike and approximately 10 m of the drawn road. |
| V, K | Cycle chase, rider and elevated cameras. Toggle the synthesized motor and wind, initially muted. |
| Tab, Esc | Open or close the route map. Esc closes the map first, then ends the ride. |
| F1, F2, F3 | Show controls and model information, toggle adaptive resolution, hide the interface. |
| F4, F5, F6 | Visit Boudhanath, Dharahara and Swayambhunath. |
| B | Switch between nearby traffic that yields and the original replay during a ride. |
| L | Toggle the shorter rendering range for riding. Outside a ride, change the number of nearby cells. |
| G, C | Inspect the replay's lane layer and speed colours. This layer covers the subset used by traffic in the replay. |
| 1–5, M, H, T, Y | [Existing views and weather controls](Core120.md#open-the-viewer). A stale weather record leaves the lighting under manual control. |

![Swayambhunath and the paired eastern shrines above a model of the valley](core120-views/Swayambhu.jpg)

## Where the model can mislead

The 120.96 km² rectangle uses mapped footprints, mapped streets, regional land cover and terrain. [Five replacement profiles](Core120Heritage.md) cover the three main landmarks and two smaller shrines. Windows, shop signs, balconies, utility wires, prayer flags, roadside objects, most heights and vehicle bodies are interpretations. A named search location can have only a generic building. [The usable aerial survey masks](Core120Survey.md) cover 0.1002% of the core. Position and appearance outside those observations need independent checks.

The local rider is a visualization. Its optional sound and lean depend on display speed. The guided path follows the model even where drawn asphalt or walls differ. [SUMO trajectories and signal states](Core120Lanes.md) replay a synthetic two-minute interval. The [street-level update](Core120Riding.md) lets nearby vehicles slow down during interactive rides. The stored trajectories, traffic lights and paper experiments remain unchanged. Narrow streets, grade separation, short gaps and path crossings can cause overlaps or deadlocks. No observed trips, safe walking directions, congestion forecasts or controller rankings can be inferred from these views.

## How the route is computed

1. [Build](../scripts/core120_routes.py) from the pinned regional SUMO network in UTM 45N. Keep motorcycle-eligible lanes within the rectangle and follow explicit connections through internal junction lanes. Discard joins with gaps over 0.15 m. Preserve the largest strongly connected component. The filter removed 29 discontinuous connections and left 3,907 candidate lanes outside the component.
2. [The graph](../research/results/explorer/routes.json) contains 224,901 lanes including 167,646 internal junction lanes, 319,860 directed connections and 977,950 vertices. These are simulator elements. A single street can have many of them. No extra lane changes, inferred turn permissions or time-dependent restrictions are inserted.
3. Project both points onto the nearest non-internal lane and run a distance-based A* search. Count the used parts of the first and last lanes. When the target is behind the origin on a one-way lane the search needs a connected circuit. The browser and Unity use the same graph. Different floating-point precision can affect tied paths.
4. [The binary test](../tests/test_core120_graph.py) traverses both the graph and its transpose, and checks all endpoints and the pinned hash. The largest retained endpoint separation was zero in the encoded coordinates. A browser check of 50 sampled routes verified 9,980 successive transitions against adjacency lists. These checks validate connectivity in this representation. Real-world access and positioning remain unverified.

## Reproduce on Windows

Follow [regional preparation](M20-M21.md) and [the core bake](Core120Sources.md#reproduce-the-measurements). Use Unity 2022.3.62f3, the pinned HDRP packages, PowerShell 7 and FFmpeg with libass and either NVENC or libx264. Close the project before batch renders. Preserve earlier captures if needed. The encoder and Desktop exporter refuse to overwrite their final destinations.

~~~powershell
.venv/Scripts/python scripts/bake_core120.py --verify-only
.venv/Scripts/python scripts/core120_survey.py
.venv/Scripts/python scripts/core120_lanes.py
.venv/Scripts/python scripts/core120_places.py
.venv/Scripts/python scripts/core120_routes.py
.venv/Scripts/python scripts/export_core120_atlas.py
./scripts/Render-Core120.ps1 -Mode Check
./scripts/Render-Core120.ps1 -Mode Ride
./scripts/Render-Core120.ps1 -Mode Tour
./scripts/Render-Core120.ps1 -Mode Journey
./scripts/Encode-Core120.ps1 -Journey
./scripts/Export-Core120Guide.ps1
~~~

Use `-Software` on the encoder for libx264. The offline map contains its own graph, place list and raster. The website export uses a separate lossless WebP and two gzip files. The browser checks the decoded graph and place index against SHA-256 on HTTPS and localhost.

~~~powershell
.venv/Scripts/python scripts/export_core120_atlas.py --web
.venv/Scripts/python scripts/export_core120_web.py
.venv/Scripts/python -m http.server 8041 --bind 127.0.0.1 --directory .ktdt_cache/core120/web
~~~

With Chrome and Node's `playwright-core` available, run `node scripts/core120_guide_check.cjs http://127.0.0.1:8041/ --preview` in a second terminal. This captures the actual route map, opens all five chapters, checks the responsive gallery and exercises route search. Deploy the generated web folder under `city/` alongside the existing site and `unity/` viewer. Keep personal drafts, source extracts, editor caches, full-size images, UHD video and local shortcuts off the site.

## Capture measurements

Windows 11, RTX 5060 Laptop GPU, Direct3D 11. The Play test at a stationary Narayanhiti camera forced a one-pixel readback after each render. The first city guide build took 3.168 s for 120 frames at 1280 × 720, averaging 37.88 fps. The median interval was 27.53 ms and the 95th percentile 35.64 ms. The [earlier build](Core120.md) reached 49.95 fps in its run. Workload and background activity can differ. See the [native 4K moving-camera measurements and crossing tests](Core120Riding.md#architecture-and-4k-rendering) for the updated build.

The 600 native 3840 × 2160 frames took 150.88 s in batch mode including startup. The peak editor working set was 2,426,843,136 bytes. Peak sampled device-wide GPU memory was 4,516 MiB during this render. FFmpeg decoded the complete 24 fps export. A separate Play test checked route selection, arrival and resumption, steering, braking, walking, remounting and replanning. An offline audio test checked the mute ramp, nonzero engine signal and amplitude bounds without changing device volume.

## Credits and derived data

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) via Geofabrik Nepal. The [compressed lane graph](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/map/navigation.bin.gz) and [place index](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/map/places.json.gz) are available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The [encoder](../scripts/core120_routes.py) defines the binary format. Contains modified Copernicus Sentinel data 2026. Produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010–2014 and (c) Airbus Defence and Space GmbH 2014–2018 provided under COPERNICUS by the European Union and ESA. All rights reserved. [Additional credits and imagery dates](Core120Export.md).
