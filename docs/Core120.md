# Kathmandu core • engineering checkpoint

**1 January 2027** · The [street-level city guide](Core120Guide.md) adds the map, motorcycle, walking mode, landmark profiles, revised traffic meshes, a second film and eight additional captures. The measurements below document the preceding build.

## What is running

This is a map-based reconstruction in the Unity Editor. The geographic extent is 120.96 km². The film and nine native UHD images were captured in the separate [Unity HDRP project](../unity/KTDT-HDRP). Simulated traffic, inferred heights and repeating window materials are visible in the captures. The [regional URP viewer](Valley4K.md) covers a wider area and has 14 separate captures.

| Narayanhiti North | Street approach |
|---|---|
| ![Aerial view of the simulated Narayanhiti intersection](core120-views/Narayanhiti.jpg) | ![Street facing the intersection](core120-views/Street.jpg) |
| **Patan** | **Bagmati** |
| ![Central Patan from above](core120-views/Patan.jpg) | ![Bagmati channel with road and buildings](core120-views/Bagmati.jpg) |

These are reduced previews of native 3840 × 2160 Unity renders. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Contains modified Copernicus Sentinel data 2026. Produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010–2014 and (c) Airbus Defence and Space GmbH 2014–2018 provided under COPERNICUS by the European Union and ESA. All rights reserved. [Detailed credits](Core120Export.md).

## Inspect the evidence

- [Geographic audit](Core120Sources.md) covers 253,046 building polygon parts in 517 occupied cells of 525. Only 209 parts use a height tag. A spatial holdout of 9,070 tagged houses found that using the median of a comparable group reduced mean absolute floor-count error from 1.207 to 0.815 compared with drawing a donor. Accuracy on untagged houses remains unknown.
- [Dallu and Chakupat](Core120Survey.md) cover 0.1002% of the rectangle in usable aerial imagery. Full-core footprint agreement between Microsoft and OSM was 38.1% by intersection over union. The two usable photo masks give different displacement sensitivities. No map was shifted.
- [Rerunning the regional simulation](Core120Lanes.md) matched all 173,567 archived records. In the core, 89 of 133,237 recorded positions fell more than a metre outside the original rendered asphalt. An optional simulation layer shows the geometry of the 13,000 lanes used by these vehicles. The original roads remain visible for comparison.
- [Source updates](Core120Sync.md) include a separate Nepal map candidate with 33 regional updates. The satellite check reads catalogue metadata. Optional weather comes from a model. No update switched the baseline network, changed the paper, or supplied observed traffic.
- [Installed integrations and alternatives](Core120Integrations.md) include the tested read-only project MCP, Unity packages, Cesium transform check, and differences between geographic reference and imagery availability.

## Open the viewer

Open `unity/KTDT-HDRP` in Unity 2022.3.62f3. Wait for the [pinned packages](../unity/KTDT-HDRP/Packages/manifest.json). In an empty scene, enter Play and choose **KTDT → Core → Explore in Play mode**. Focus the Game view. External regional files and the local core bake must be present.

| Control | Effect |
|---|---|
| Right mouse drag, WASD, Q / E, left Shift | Look, move, descend / climb, travel faster |
| 1, 2, 3 | Narayanhiti, Patan, Bagmati |
| 4, 5 | Chakupat and Dallu aerial imagery. City geometry and simulated traffic switch off. |
| F1, F2 | Show coordinates and tile counts, toggle adaptive resolution (65–100% target) |
| L, I | Switch between 9 and 25 nearby building tiles, toggle illustrative roadside objects |
| G, C | Show SUMO lane surfaces, colour vehicles by speed. Red is below 0.1 m/s, yellow below 5 m/s and cyan at least 5 m/s. |
| Space, comma / period | Pause or resume replay, step backward or forward one second |
| M, H, T, Y | Use a fresh Open-Meteo model snapshot, toggle haze, advance time, toggle the day cycle |

The overlay counts vehicles within 1,800 m on each horizontal axis. Counts include vehicles outside the camera frustum. They describe a neighbourhood of the simulation. Positions between recorded seconds use linear interpolation for small advances. Speed colours use the most recent integer sample. The replay wraps after the last second. A stale or absent weather record leaves lighting under manual control.

## Reproduce on Windows

Use PowerShell 7, Python 3.11 or newer with the project dependencies, libsumo 1.29.0 and a graphics-capable Windows session. Follow [regional preparation](M20-M21.md) and [the core download and bake steps](Core120Sources.md#reproduce-the-measurements) first. Keep Unity closed during a rebake. A verified replacement retains the previous tile set outside the active directory. The aggregate reports and scripts are tracked. The source extracts, Unity caches, frames and full-resolution exports are local.

~~~powershell
.venv/Scripts/python scripts/bake_core120.py --verify-only
.venv/Scripts/python scripts/core120_survey.py
.venv/Scripts/python scripts/core120_lanes.py
.venv/Scripts/python scripts/core120_places.py
.venv/Scripts/python scripts/core120_routes.py
.venv/Scripts/python -I scripts/core120_mcp.py --index
./scripts/Render-Core120.ps1 -Mode Check
./scripts/Render-Core120.ps1 -Mode Render
./scripts/Render-Core120.ps1 -Mode Fly
./scripts/Encode-Core120.ps1
./scripts/Export-Core120.ps1 -Destination "../KTDT Core 120 HDRP"
~~~

The render script starts Unity with Direct3D 11 and validates the bake before launching. Check runs an actual Play mode cycle, writes a review image and exercises weather, aerial loading, adaptive resolution, speed colours, lane streaming and traffic progression. Render and Fly write to `.ktdt_cache/core120` and replace same-named image files. Preserve previous outputs before rerendering. The encoder refuses to replace an existing movie. It needs FFmpeg with libass, FFprobe and NVENC or the `-Software` switch. Export requires a new directory.

Open the exported **index.html** in a browser. The 36-second film has four nine-second chapters with 216 frames each. It moves from Patan to Bagmati, across the separate Dallu orthophoto and then over Narayanhiti. The film uses JPEG intermediates and an H.264 encode at 24 fps without audio. Each shot uses eight warm-up renders before capture. All 864 output frames decoded successfully. The film SHA-256 is `185cce2cfa10ca6b029dc1ab18298a2fc811b3c0a1e204245dbe543cf252b953`. The nine stills are PNGs. The gallery includes the 525-cell comparison, the separate roof inspection tool and two prepared PNG surveys. Retain the source notices with exports.

## Measurements on the study laptop

The three [sampling logs](../research/results/explorer/core120-metrics/) record elapsed seconds, working set, private memory, device memory and GPU utilisation. They start when Unity launches. The final 120-render interval is a separate measurement from the Play mode code.

| Run | Wall time including boot | Unity peak working set | Sampled peak device memory |
|---|---:|---:|---:|
| Nine native UHD stills | 85.98 s | 2.15 GiB | 4,107 MiB |
| 864 native UHD film frames, excluding encoding | 239.10 s | 2.31 GiB | 4,512 MiB |
| Final Play mode test | 57.07 s | 2.06 GiB | 3,094 MiB |

The memory samples include all GPU clients. The editor working set is a process peak. The two capture runs predate the on-demand aerial loading change and the optional diagnostic lane overlay. Neither used that overlay or a weather feed. Both specified a fixed render target with temporal antialiasing and no resolution scaling. Capture wall time includes editor startup, imagery readback and storage.

On the final Play run, 120 synchronised renders at a stationary Narayanhiti camera took 2.403 s at 1280 × 720. The mean was 49.95 fps, median interval 19.00 ms and 95th percentile 28.18 ms. The run used 25 nearby building tiles, 50 road batches, manual lighting and the mapped street surface. The test forces a GPU readback of one pixel per frame. A preliminary run under different lighting gave 56.00 fps. Neither short sample measures sustained travel through the city or interactive UHD speed.

The working checkout occupied about 32 GiB, including generated files. The HDRP project with Unity cache occupied about 5 GiB. The regional stream occupied 0.52 GiB. Intermediate 4K frames accounted for 2.40 GiB. The two export folders were approximately 0.42 and 0.17 GiB on the Desktop. The drive had about 11 GiB free at the delivery check. A larger streamed data source would require another storage review.

## Rendering and remaining work

The camera uses HDRP Lit materials, a physically based sky, a directional sun and approximate sky fill, atmospheric fog, volumetric clouds, contact shadows, ambient occlusion, screen-space reflections and ACES tone mapping. Sun position and exposure are illustrative. The renderer uses local coordinates, terrain tiles, per-tile meshes, mipmaps, instancing-enabled materials, pooled vehicles and asynchronous building reads. It streams at most one new building cell, one lane cell and one road batch per update. A lower-detail terrain and satellite overview stays resident. High-resolution drone textures are loaded only on demand. Distant buildings in the HDRP view give way to the overview.

This is an editor workflow. A standalone HDRP player, Addressables-based streaming, baked occlusion, measured instancing gains, advanced global illumination, ray tracing, DLSS and detailed surveyed façades remain open. Bridges, terrain discontinuities and junction widths need inspection. The two orthophotos provide no vertical mesh. No complete licensed textured 3D service or live traffic feed was verified. Prioritise independent controls for road joins and building height, additional permitted imagery and a longer traversal test on the target GPU before making accuracy or deployment claims.

## Scope and sequence

The working four-signal research model and regional Unity 2022.3 Explorer remain independent. The core uses the existing EPSG:32645 grid. Columns 18–42 and rows 24–44 of the 480 m grid cover 328665–340665 m east and 3059895–3069975 m north. This choice spans 12 × 10.08 km (120.96 km²) around the existing study and includes the palace, Boudhanath, Patan and Kirtipur. It does not cover all of Bhaktapur. Local scene coordinates use east and north relative to (334488.94, 3066643.29) m with a 1300 m height offset. A projected metre and a Unity unit have the same scale.

1. Preserve the original pipeline. Export and test the 14 native UHD regional views and the north/south coverage check.
2. Run the core in a separate HDRP project. Pin Unity, Cesium and render packages. Keep the same local grid, bounded active tiles, and a separate overview. Retain editable OSM-derived geometry, archived traffic and the offline path.
3. Validate the coverage, projection, road offsets, source rights and height attribution. Add licensed observations where available. Keep aerial observations distinct from synthetic façades.
4. Check reference frames, generate an actual flythrough, measure resources and benchmark the delivery. Evaluate online options only when coverage, permission and credentials allow.
5. Expose geographically bounded inventory and provenance through local read-only tools. Keep raw data, model output, time, and simulated state distinct. Record unresolved validation and access limits.

## Starting state

On 31 December 2026 the repository had 927 tracked paths at 414727b on main. Earlier milestones cover OSM extraction, SUMO network conversion, mixed vehicle experiments, the streaming valley, desktop/WebGL clients and reproducible research. Branches include a pre-rewrite checkpoint and a project site. Keep the independent research records and the URP project settings intact.

Windows 11 reported 16,478,072 KiB usable memory, approximately 5 GB then available, 32.68 GB free disk, i7-13500HX and RTX 5060 Laptop with 8,151 MiB VRAM, driver 610.74. Unity 2022.3.62f3 and 6000.7.0f1 were available. The Explorer uses URP 14.0.12. Addressables 1.22.3, Recorder, Python, SUMO, FFmpeg, git, GitHub CLI, uv, and Node were available. Initial active MCP tools came from the Codex app, computer use and Node. No project GIS or rendering MCP was active. No plugin-directory search API was available in the session. Avoid installing redundant general-purpose command bridges.
