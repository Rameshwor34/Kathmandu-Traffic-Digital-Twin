# Kathmandu Traffic Digital Twin (KTDT)

[**Open website**](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/) · [**City guide and film**](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/) · [**Plan a route**](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/map/)

A research-oriented, data-driven urban traffic digital twin for Kathmandu Valley, Nepal.

**New: [ride a motorcycle through the whole mapped valley in your browser](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/ride/)**, with jobs, a map, traffic, rain and dusk ([how it works and its limits](docs/Ride.md)).

**Also: [walk Basantapur, Patan and Boudhanath in your browser](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/street/).** [The detailed street kit](docs/Core120Kit.md) puts palaces, people, shops, temples and evening lights on the mapped city, in Unity, a Windows app and the website. Illustrative detail is listed separately from mapped data.

![Ride past illustrative shopfronts on a mapped street](docs/core120-views/KitStreet.jpg)

[Compare Pulchowk street photographs with Unity](docs/Core120Street.md#street-photographs-and-the-model) · [See the pedestrian bridge](docs/Core120Street.md#a-bridge-that-the-street-model-missed) · [Native 4K ride measurements](docs/Core120Street.md#timing-on-the-study-laptop)

[Try the three-stop motorcycle challenge](docs/Core120Riding.md#three-precision-stops) · [Turning vehicles and pedestrian crossings](docs/Core120Turning.md) · [Why four-way traffic stalled](docs/Core120Precision.md) · [Desktop controls and frame times](docs/Core120Riding.md)

**[Explore the 120.96 km² Unity HDRP reconstruction](docs/Core120.md)** · [Inspect the aerial surveys](docs/Core120Survey.md) · [Compare lanes with drawn roads](docs/Core120Lanes.md) · [Regional 4K viewer](docs/Valley4K.md)

[![Boudhanath in Unity with a model of the surrounding city](docs/core120-views/Boudhanath.jpg)](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/)

Search 78 places and 1,948 street names, then swap the endpoints to see how directed turns affect a route. [The city guide](docs/Core120Guide.md) explains the Unity motorcycle controls, building estimates and geographic limits. [Boudhanath and four other landmark profiles](docs/Core120Heritage.md) use mapped positions and interpretive geometry. [Source credits](docs/Core120Export.md). The regional replay uses synthetic traffic and a different network from the four-junction study.

> **Current study.** How far does the best signal controller on the four-junction Narayanhiti North corridor depend on assumed demand, driver behaviour, simulator rules and lane counts? All demand is synthetic and uncalibrated. See the [paper draft](research/paper/draft.pdf), [robustness results](research/results/robustness/) and [current state](docs/STATE.md).

[Internal review and reproducible checks](research/paper/review/referee_report.md) · [Revised manuscript](research/paper/draft.pdf)

**Who benefits from a lower mean?** Across 144,941 paired simulated vehicles, actuation lowered recorded mean delay in all five [vehicle classes](research/paper/review/classes.md). A small majority of motorcycles still experienced less delay under pressure control. On 12 schedules, a lower mean elapsed time under actuation coincided with a higher 95th percentile and more vehicles losing than gaining. [See the matched journeys](research/paper/review/horizon.md).

**[Fresh demand test](research/results/robustness/prospective/)** — The procedure requested all 213 follow-ups and could not certify a winner. One north–south draw accounted for all 54 open actuation trips. The earlier 123-of-843 result describes a retrospective replay.

**[Adversarial follow-up](research/results/robustness/challenge/).** In 2,304 additional Kathmandu simulations, disabling the waiting-time timeout left both paired decisions unresolved under unrestricted residual delay. The recorded leader changed with the pressure interval. An exploratory stopping test on the original panel certified the choice after revealing 123 of 843 extensions.

**[Eight-signal transfer and extended simulations](research/results/robustness/clearance/).** All three rules selected actuation in both Cologne blocks. In Kathmandu, 843 matched extensions left 9,235 cohort records incomplete. Actuation had no open trips. Even unlimited further delay on open trips cannot reverse its pooled maximum case-mean regret advantage of 38.29 seconds per scheduled vehicle. This is a conditional simulation result.

**Fresh-seed study.** Raising the simulated motorcycle share from 45% to 69% shifted relative delay toward max-pressure by 3.21 and 4.36 seconds per vehicle in two traffic patterns. Neither test confirmed a switch in the preferred controller. [Read the paired tests, external checks and limits](research/results/robustness/mix_confirmation/).

**Choosing one controller across nine cases.** Under high demand uncertainty with zero imposed detector loss, max-pressure won 73 of 144 draws in each block. Actuation had lower worst-case regret in both. The [incomplete-trip analysis](research/paper/review/residual.csv) shows when extra delay can overturn a choice. The [replay audit](research/paper/review/replays.csv) found a phase without a controlling detector on the imagery network. We treat that network as diagnostic.

## Would better forecasts or better detectors save more time?

[Read the decision study supplement](research/paper/information.pdf) · [Check the evidence](research/paper/information_claims.csv) · [Explore the decision tests](research/results/robustness/information/decision_audit.md)

[Reconstructing the green times](research/results/robustness/information/timing.md) showed when volume errors changed the programmed action. A separate decision test found no benefit from knowing the imposed miss rate if the possible values were 0, 10 and 20%. A wider range changed the result.

**[What happens when traffic cameras fail?](research/results/robustness/open/)** In simulation, cameras that go dark for minutes do far more harm than cameras that miss the same share of vehicles at random. The same study covers motorcycle share, police takeovers and a second corridor.

**[Should a signal plan assume extra traffic?](research/results/robustness/margin/)** Padding a one-day count by 30% changed simulated delay by −0.69 s (95% interval −2.92 to 1.60), which is no measurable gain. [Every finding and open question](research/findings.md).

[Partial detector repair](research/results/robustness/information/partial.md) reduced missed detections by ten percentage points in a separate analysis of the existing simulations. Repair led in 40 of 60 held-out comparisons, timing in 19 and one tied. Unfinished trips can change these rankings.

The timed plan caught up when enough vehicles went undetected, but the comparison changed across networks. A separate check of five-minute blockage warnings found a small average loss on 162 held-out pairs. These simulations cannot establish what Kathmandu should buy.

The [research note and reproducible results](research/results/robustness/information/) compare forecast-based timing with vehicle detection, test two external networks and examine motorcycle undercounting and officer interventions. The 15,552-run extension and [312 follow-up runs](research/results/robustness/information/follow.md) use synthetic Kathmandu demand. The note also reports a seven-day test on Xuancheng departures and a [UTD19 forecast audit](research/results/robustness/information/utd19.md) with 567,201 held-out detector windows.

## Drive through Kathmandu in the browser

[**Start the 3D simulation**](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/unity/): the Unity city runs in a web page.
Fly over the valley, follow a bus or a car, or drive a car among the traffic. The streets, building outlines, bridges and
hills are mapped. Most building heights and fronts, and the amount of traffic, are assumed. The traffic is the live simulation
described below, and Unity adds vehicle physics near the viewer. It needs WebGL 2 and downloads about 27 MB plus the city blocks that you
visit. No research result uses it. See the [viewer guide](viewer/README.md#unity-in-the-browser).

## Live traffic simulation

[**Watch it**](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/live/): up to 10,000 simulated vehicles move on the valley's
main roads at the current time in Kathmandu, in the browser. Drag the daily curve to see another hour, zoom in to
follow single vehicles, or select a road to read its speed.

It is **simulated, not measured**. The project found no open live traffic feed for Kathmandu, so the page
takes the time from the clock and the amount of traffic from a daily curve fitted to a 2011 survey (JICA 2012). The
vehicle total, hourly detail, trip lengths and signal timings are assumed. A small car-following model runs it, not
SUMO, and no research result uses it. Observed counts can replace the curve in one file:
see the [viewer guide](viewer/README.md#live-traffic-simulation).

The [overload replication](research/results/movement/replication/) tested
two additional controllers on 36 fresh pairs of synthetic routes. It did
not confirm the earlier reduction in teleport starts under the fallback.

## Project Goals

- Build a geospatially grounded Kathmandu Valley road network (✅ M11: 5-municipality valley network extracted)
- Simulate heterogeneous synthetic traffic demand (✅ M12: demand & simulation configs)
- Develop computer-vision-based traffic observation (planned)
- Benchmark traffic forecasting (M18 queue prediction pilot)
- Compare classical controllers on shared traffic scenarios (S7–S8)
- Build an interactive GIS and 3D digital twin (M14–M16)
- Produce reproducible scientific experiments (✅ M10–M13: config, preflight, QA, storage manifest)

## Technology Stack (verified in `.venv`)

### Geospatial
- OSMnx 2.2.0, NetworkX 3.7, GeoPandas 1.2.0, Shapely 2.2.0, PyProj 3.8.0
- pyosmium (OSM PBF parsing), rasterio 1.4.3 (COG handling), pyproj
- SUMO 1.29.0 (netconvert validated in pipeline)

### Computer Vision
- YOLO, ByteTrack, OpenCV (📋 pending integration)

### Forecasting / ML
- NumPy graph convolution for 30-second queue forecasts (M18)

### Reinforcement Learning
- Shared DQN trained in SUMO via TraCI (M18)

### Visualization / 3D
- S10 uses Three.js and Canvas. Unity 2022.3.62f3 uses URP 14.0.12 and Recorder 4.0.3.

## Research Principles (enforced in pipeline)

1. **Preserve data provenance** — every artifact has SHA-256, source URL, licence, date in `data/MANIFEST.sha256`
2. **Distinguish observed and synthetic traffic demand** — configs mark calibration status explicitly
3. **Establish strong classical baselines** — before ML/RL
4. **Use reproducible experiments** — deterministic seeds, pinned dependencies, manifest-gated builds
5. **Report statistical uncertainty** — confidence intervals, not point estimates
6. **Respect privacy in traffic footage** — plate/face blur required before publish
7. **Document simulation limitations** — every report carries standing limitations section

## S10 controller replay

Run `python -m http.server 8766 --bind 127.0.0.1 --directory viewer` from the
repository root and open [the dashboard](http://127.0.0.1:8766/corridor.html).
Compare any two of five controllers on the same synthetic traffic. The
[viewer guide](viewer/README.md) describes the two-minute recording.

## Active milestone roadmap

| Phase | Milestone | Status | Description |
|-------|-----------|--------|-------------|
| **I** | M10: Config & Preflight | ✅ Done | YAML config system, OSM preflight, road-graph QA, storage manifest |
| | M11: Valley Network | ✅ Done | 5-municipality AOI (Kathmandu, Lalitpur, Bhaktapur, Madhyapur Thimi, Kirtipur), SUMO net, GraphML |
| | M12: Demand & Sims | ✅ Done | Class-aware synthetic routes, SUMO configs, trip and trajectory data |
| | **M13: Terrain/Imagery/Buildings** | ✅ Done, revised in S4 | GLO-30, Sentinel-2 L2A, 233,825 retained OSM buildings |
| | M14: Unity World | Verified | Real S4 elevation, Sentinel imagery and 233,825 OSM buildings in URP |
| | M15: Unity Vehicle Layer | Verified | Instanced traffic and loopback SUMO client |
| | M16: Replay Bake | Verified | Five checksummed KTDT clips tested in Unity |
| **II** | M17: Scenario Sweeps | Verified | 900 S8 runs and four analysis tables checked |
| | M18: ML Layer | Pilot and follow-up complete | [Original pilot](research/results/m18/) and [guarded Double DQN comparison](research/results/dqn/). The [turn-aware follow-up](research/results/movement/) lowered mean delay to 76.09 s across 180 matched simulations. The deterministic rule averaged 74.14 s |
| | M19: Cinematic Renders | Verified | 10-second Unity Recorder flight at 3840 × 2160, 24 fps |
| **III** | M20 Valley explorer | Windows build verified | [Free flight, nineteen viewpoints, layer toggles and replay controls](docs/M20-M21.md) |
| | M21 Regional roads | First pass verified | 40.32 × 36.48 km terrain, combined Sentinel imagery and 7,582 km of streamed OSM roads. [Bake and player checks](research/results/explorer/manifest.json) |
| | M22 Regional buildings | First pass | [556,638 mapped features](research/results/explorer/buildings.json), [shopfronts, trees and crossings](docs/M20-M21.md#neighborhood-details), and a [48-controller SUMO demonstration](research/results/explorer/regional.json) |
| | M23 Valley environment | First pass | [Rivers, wooded hills, northern relief, landmarks, day/night and weather](docs/M20-M21.md#m23-environment) |
| | M24–M25 Street life | First pass | [Balconies, cables and walking pedestrians](docs/M20-M21.md#m24-and-m25-street-life) |
| | M26–M28 Street exploration | First pass | [Vehicle tracking, lighting, drainage and walking collision](docs/M20-M21.md#m26-through-m28) |
| | M29–M30 Architecture and navigation | First pass | [Patan lane, façade details and interactive satellite map](docs/M20-M21.md#m29-and-m30-architecture-and-navigation) |
| | M31 Rooftop terraces | First pass | [Solar heaters, stairwells and drying lines](docs/M20-M21.md#m31-rooftop-terraces) |
| | M32 Regional buses | First pass | [100 synthetic SUMO bus trips and a bus-follow camera](docs/M20-M21.md#traffic-beyond-narayanhiti) |
| | M33 Bus stops | First pass | [Scheduled calls at seven mapped stops](docs/M20-M21.md#traffic-beyond-narayanhiti) |
| | M34 Road surfaces | First pass | [Terrain-aligned asphalt and lane markings](docs/M20-M21.md#m34-road-surfaces) |
| | M35 Queue inspector | First pass | [Ranked signal queues, history and replay stepping](docs/M20-M21.md#m35-queue-inspector) |
| | M36 Queue report | Verified | [Compare all 48 simulated controllers](research/results/explorer/queues.csv) |
| | M37 Queue map | First pass | [Inspect simulated queues on satellite imagery](docs/M20-M21.md#m37-queue-map) |
| | M38 Map navigation | First pass | [Pan and select overlapping signals or places](docs/M20-M21.md#m38-map-navigation) |
| | M39 Street entrances | First pass | [Fit shopfronts and steps to sloping streets](docs/M20-M21.md#m39-street-entrances) |
| | M40 Building finishes | First pass | [Inspect mapped roof colours and materials with F10](docs/M20-M21.md#m40-mapped-building-finishes) |
| | M41 Gabled roofs | First pass | [Inspect pitched roofs on 1,729 mapped footprint parts](docs/M20-M21.md#m41-gabled-roofs) |
| | M42 Sheet metal roofs | First pass | [View corrugated panels and ridge caps on 1,414 pitched roofs](docs/M20-M21.md#m42-sheet-metal-roofs) |
| | M43 Greenhouses | First pass | [Explore 1,551 mapped greenhouse footprint parts with F12](docs/M20-M21.md#m43-greenhouses) |
| | M44 Ground cover and streets | First pass | [Inspect fields, street surfaces and masonry](docs/M20-M21.md#m44-ground-cover-and-streets) |
| | M45 Satellite update and road surfaces | Verified | [December 2026 Sentinel-2 mosaic and mapped road materials](docs/M20-M21.md#m45-satellite-update-and-road-surfaces) |
| | M46 Educational buildings | First pass | [Explore classroom façades on mapped school and campus buildings](docs/M20-M21.md#m46-educational-buildings) |
| | M47 Roadside trees | First pass | [Inspect branching trees and layered foliage near the street](docs/M20-M21.md#m47-roadside-trees) |
| | M48 Ride view | First pass | [Follow the regional replay from vehicle eye level](docs/M20-M21.md#m48-ride-through-the-regional-replay) |
| | M49 Regional tours | First pass | [Ride a motorcycle, bus or car through two minutes of simulated traffic](docs/M20-M21.md#m49-regional-tours) |
| | M50 Tour map | First pass | [Explore recorded paths and jump to a point in the replay](docs/M20-M21.md#m50-tour-map) |
| | M51 Local bus details | First pass | [View Nepali bus signs and exterior details](docs/M20-M21.md#m51-local-bus-details) |
| | M52 Pedestrian crossings | First pass | [Inspect 90 mapped crossing locations](docs/M20-M21.md#m52-mapped-pedestrian-crossings) |
| | M53 Sidewalk paving | First pass | [Walk along the new paving in Unity](docs/M20-M21.md#m53-sidewalk-paving) |
| | M54 Shop hours | First pass | [Watch storefronts open and close with the local clock](docs/M20-M21.md#m54-shop-hours) |
| | M55 Street names | First pass | [Identify nearby roads while walking, riding or using the map](docs/M20-M21.md#m55-nearby-street-names) |

See the [Unity and experiments guide](docs/M14-M19.md) for setup, controls, credits and limitations. The explorer includes a separate synthetic [regional replay](docs/M20-M21.md#traffic-beyond-narayanhiti). The controller experiments still cover four junctions. Generated scenes, models and movies stay local.

## Quick Start (Windows PowerShell)

```powershell
# Prerequisites: Python 3.12, Git, 3 GB free for downloads
git clone https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin.git
cd Kathmandu-Traffic-Digital-Twin

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt

# Verify environment
python -c "import osmnx, rasterio, osmium, geopandas; print('OK')"

# Run full test suite (uses temp dir outside repo)
$testTemp = Join-Path $env:TEMP ('kttd-pytest-' + [guid]::NewGuid().ToString())
if (Test-Path $testTemp) { throw "Refusing to reuse an existing test directory" }
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testTemp

```

### Reproduce the corridor study

From the repository root with the v2 network and SUMO 1.29.0 available, follow the
[S8 instructions](research/methodology/s8.md#reproduction). The valley_network stage builds the v2
network used to extract the corridor. M12 uses separate synthetic demand.

## Repository Layout

```
├── configs/                    # 5 YAML configs (network, demand, forecasting, perception, control)
├── src/
│   ├── ktdt/                   # Build pipeline (build_all.py, audit.py, bake_replay.py)
│   └── traffic_twin/           # Core package (config, network, qa, preflight)
├── scripts/
│   ├── bake_dem_real.py        # GLO-30 DEM downloader (✅ REAL)
│   ├── bake_sentinel_real.py   # Sentinel-2 L2A downloader (✅ REAL)
│   ├── bake_buildings_real.py  # OSM buildings extractor (✅ REAL)
│   ├── create_alignment_overlay.py  # 2×2 verification plot + control points
│   ├── storage_report.py       # Real/synthetic/cache breakdown
│   ├── extract_osm_pilot.py    # Valley network extractor (M11)
│   └── osm_preflight.py        # Preflight checks
├── data/
│   ├── derived/
│   │   ├── valley_network/     # Valley extraction and policy OSM XML
│   │   ├── terrain_imagery_buildings/
│   │   │   ├── dem/            # dem_utm.tif (REAL, 30m, EPSG:32645)
│   │   │   ├── sentinel/       # sentinel_utm.tif (REAL, 10m, 4 bands)
│   │   │   └── buildings/      # buildings.parquet (REAL, 22,912 features)
│   │   └── valley_sumonet_v2/  # SUMO net and turn restrictions
│   ├── sim_out/m12_valley_*/ # M12: synthetic routes and Parquet
│   └── MANIFEST.sha256         # Provenance manifest (all artifacts)
├── datasets/external/osm/.../nepal-latest.osm.pbf  # 415 MB (gitignored)
├── docs/
│   ├── CHECKPOINT.md           # Canonical milestone log
│   ├── STORAGE_REPORT.md       # Real/synthetic/cache breakdown
│   ├── PROGRESS.md             # Milestone tracker
│   └── *.md                    # Technical docs (extraction, analytics, SUMO, etc.)
├── tests/
│   ├── test_m13r_geodata.py    # 15 M13R validation tests (✅ all pass)
│   └── ...                     # 1043 other tests
├── requirements.txt / requirements-dev.txt / requirements-lock.txt
└── pytest.ini
```

## Historical M13 inputs and outputs (superseded by S3–S5)

See [the S4 inventory and S5 network notes](docs/STATE.md) for the current dataset counts and provenance limits.

| Dataset | Source | Size | Status |
|---------|--------|------|--------|
| **GLO-30 DEM** | Copernicus (AWS/Planetary Computer) | 518 MB (12 tiles) | ✅ REAL — mosaicked & clipped to AOI |
| **Sentinel-2 L2A** | Earth Search (AWS) | ~1.2 GB (3 scenes) | ✅ REAL — B02/B03/B04/B08, 10m, post-monsoon |
| **OSM Nepal PBF** | Geofabrik | 415 MB | ✅ REAL — buildings extracted (22,912) |
| **Valley Boundary** | localboundaries.oknp.org (Bagmati 5-muni union) | 12 KB | ✅ Pinned SHA-256 |
| **Vehicles Nepal** | github.com/sdevkota007/vehicles-nepal-dataset | 4,797 crops | 📋 Classification only (not demand ground truth) |

All real artifacts carry SHA-256, source URL, licence, acquisition date in `data/MANIFEST.sha256` and per-stage `*_manifest.json`.

## Historical M13R geodata (superseded)

### DEM — GLO-30 Copernicus (Surface Model, EGM2008)
- **Source**: `https://data.cosmic.esa.int/Copernicus_DSM_COG_10_N{lat}_00_E{lon}_00_DEM/...`
- **Tiles**: 12 (N27E085–N28E086), 30m, float32, EGM2008 vertical datum
- **Output**: `data/derived/terrain_imagery_buildings/dem/dem_utm.tif` (1.06 MB COG, EPSG:32645)
- **SHA-256**: `1ef6be7f299317cc724664fd24028f18a485991f9fe4b25c6e317dbd7302e904`
- **Note**: Surface model (includes buildings/vegetation), not bare earth. Never silently altered.

### Sentinel-2 L2A — Post-Monsoon 2023
- **Source**: Earth Search STAC (AWS), `planetary_computer.sign()` fallback
- **Scenes**: S2B_45RUK_20231121, S2A_45RTK_20231126, S2A_45RUK_20231126
- **Bands**: B02 (blue), B03 (green), B04 (red), B08 (nir08) — native 10m, no downsampling
- **Cloud filter**: SCL judged inside AOI, ≤10% cloud
- **Output**: `data/derived/terrain_imagery_buildings/sentinel/sentinel_utm.tif` (6.1 MB COG, 4-band uint16)
- **SHA-256**: `1743938302f237c9cda5a98f7c02a838bbdc2197fac75c4ef135a9c8a643ae0c`
- **Scale/offset**: Read from metadata, applied exactly once.

### OSM Buildings — Geofabrik Nepal PBF
- **Source**: `https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf` (SHA-256: `0e55f240fc4efb092639398af56930a077b4134d30e48967fc4376f8b3835fa1`)
- **Extractor**: pyosmium single-pass with `NodeLocationsForWays` + `sparse_file_array` index
- **Filter**: `building=*` ways clipped to valley boundary (5 municipalities)
- **Output**: `data/derived/terrain_imagery_buildings/buildings/buildings.parquet` (1.56 MB, 22,912 features)
- **Heights**: Raw `height` and `building:levels` kept nullable. Added `render_height_m` + `height_source`:
  - `osm_height` (0), `levels_x3` (0), `class_default` (22,908), `global_default` (4)
- **Types**: `yes` (22,640), `house` (199), `residential` (40), `school` (22), `construction` (6), `hut` (2), `ruins` (2), `detached` (1)

### Alignment Verification
- All layers verified in **EPSG:32645** with control points
- Overlay script: `scripts/create_alignment_overlay.py` → 2×2 plot + GeoJSON control points
- DEM (30m), Sentinel-2 (10m), buildings, roads — shared bounds, CRS, no resampling drift

### Safety & Reproducibility
- `--allow-synthetic` **off by default** — synthetic fallbacks write to `*_synthetic.*` paths only
- Downloads to temp → validate (SHA-256, bounds, CRS) → atomic move
- Unit tests use local fixtures only, no network
- `build_all` idempotent: second run shows `[cached] terrain_imagery_buildings (M13)`

## Historical M13R test status

```
# M13R specific (15 tests)
tests/test_m13r_geodata.py .......... 15 passed

# Full suite
========================= 1048 passed, 10 skipped in ~300s =========================
```

Key test categories:
- Config loading & validation (5 YAMLs, cross-ref checks)
- OSM preflight & road-graph QA (integrity, spatial, connectivity, access)
- Extraction pipeline (synthetic fixtures, complete-geometry validation)
- M13R geodata (DEM/Sentinel/buildings manifests, CLI help, resolution, CRS)
- Analytics contracts (connectivity, centrality, topology, vulnerability, control)

## Build pipeline (`python -m ktdt.build_all`)

The default build includes M10 through M13. Run M14–M19 explicitly with `--only`.

| Stage | Target | Key Outputs |
|-------|--------|-------------|
| M10 | storage_report, sumo_verify, protocol_goldens | `data/MANIFEST.sha256`, `docs/STORAGE_REPORT.md` |
| M11 | valley_network | `data/derived/valley_network/` and `data/derived/valley_sumonet_v2/valley_v2.net.xml` |
| M12 | demand_and_sims | `data/sim_out/m12_valley_<timestamp>/` (routes, tripinfo, FCD, manifest) |
| **M13** | **terrain_imagery_buildings** | **dem_utm.tif, sentinel_utm.tif, buildings.parquet** |
| M14 | unity_world | GeneratedWorld/Kathmandu.unity and renders/world.png |
| M15 | unity_vehicle_layer | Instanced rendering and live client |
| M16 | replay_bake | StreamingAssets/*.ktdt |
| M17 | scenario_sweeps | Matched S8 result verification |
| M18 | ml_layer | data/models/m18/ |
| M19 | cinematic_renders | renders/corridor.mp4 |

Follow the [stage instructions](docs/M14-M19.md) for the required inputs and command order.

### Valley simulations

Run these commands from the repository root. With the SUMO wheel installed in
`.venv`, set `SUMO_HOME` for this PowerShell session so SUMO can find its XML schemas.

```powershell
$env:SUMO_HOME = (Resolve-Path .venv\Lib\site-packages\sumo).Path
.\.venv\Scripts\python.exe -m ktdt.build_all --only valley_network
.\.venv\Scripts\python.exe -m ktdt.build_all --only demand_and_sims
```

The first stage checks the v2 network against its build manifest. If the network
is missing, it extracts turn restrictions from the local Nepal PBF and runs the
v2 builder. An inconsistent existing network fails verification. Check the source
files before rebuilding with `scripts/extract_turn_restrictions.py` followed by
`scripts/build_valley_net_v2.py`.

M12 runs 13 independent time windows covering one day. Each starts with an
empty network. The vehicle mix and demand are synthetic and uncalibrated.
Routes follow seeded random walks over the lanes and turns allowed for each
vehicle class. Tripinfo counts vehicles that finish before each cutoff.
Floating car data (FCD) records individual vehicle positions at each step.

To replay a single window with its full-day demand seed, run
`.\.venv\Scripts\python.exe scripts\run_m12_scenarios.py --intervals 06:00-07:00`.
The full-day build checks both Parquet files for each window before reusing
its cached run. Add `--force` to the full-day build to generate a new run.

## Documentation Index

| Document | Purpose |
|----------|---------|
| `docs/CHECKPOINT.md` | Canonical milestone log (M10–M19) |
| `docs/PROGRESS.md` | Detailed milestone tracker with evidence |
| `docs/STORAGE_REPORT.md` | Real/synthetic/cache size breakdown |
| `docs/extraction-pipeline.md` | Reproducible extraction contract |
| `docs/network-analytics.md` | Road-graph analytics (connectivity, centrality, etc.) |
| `docs/sumo-conversion.md` | SUMO netconvert, simulation foundation |
| `docs/osm-preflight-and-graph-qa.md` | Preflight/Graph QA semantics |
| `docs/study-area-review.md` | Boundary tradeoffs (pilot vs valley) |

## Contributing

1. Fork → feature branch → PR to `main`
2. `pytest` must pass (1048+ tests)
3. `build_all` must succeed for affected stages
4. New real data: update `data/MANIFEST.sha256` via `storage_report.py`
5. No force-push; linear history on `main`

## License

Project code: MIT. Data artifacts: per-source licences (OSM ODbL, Copernicus, Sentinel-2, Geofabrik). See `data/MANIFEST.sha256` for per-file licences.

## Citation

If you use this digital twin foundation in research, please cite the repository and the upstream data sources (Copernicus GLO-30, ESA Sentinel-2, OpenStreetMap contributors).

## References

Forty peer-reviewed papers that shape this project, chosen and checked on 2026-12-18. Each title links straight to a free PDF (the author, institutional, arXiv or open-access publisher copy; the version is recorded per paper). Rank sources: journals are Q1 in SCImago Journal Rank 2025 (Scopus data, released March 2026); conferences are A* in ICORE (CORE) 2026. The evidence for each rank, the reasons papers were left out and a themed synthesis are in [`research/literature_review/`](research/literature_review/README.md).

PDFs: running `research\literature_review\fetch_papers.ps1` downloads all 40 into `research/literature_review/papers/`. Only the 8 papers whose licence allows redistribution are tracked in git there (`commit_pdf = yes` in `papers.csv`); the rest stay local because the publisher holds the copyright.

1. Kušić, K.; Schumann, R.; Ivanjko, E. (2023). [A digital twin in transportation: Real-time synergy of traffic data streams and simulation for virtualizing motorway dynamics](https://arodes.hes-so.ch/record/13272/files/Kusic_2023_A_digital_twin.pdf). *Advanced Engineering Informatics 55, 101858*. Q1. DOI: [10.1016/j.aei.2022.101858](https://doi.org/10.1016/j.aei.2022.101858).
2. Wu, C.; Kreidieh, A. R.; Parvate, K.; Vinitsky, E.; Bayen, A. M. (2022). [Flow: A Modular Learning Framework for Mixed Autonomy Traffic](https://arxiv.org/pdf/1710.05465). *IEEE Transactions on Robotics 38(2)*. Q1.
3. Zhang, H.; Feng, S.; Liu, C.; Ding, Y.; Zhu, Y.; Zhou, Z.; Zhang, W.; Yu, Y.; Jin, H.; Li, Z. (2019). [CityFlow: A Multi-Agent Reinforcement Learning Environment for Large Scale City Traffic Scenario](https://arxiv.org/pdf/1905.05217). *The World Wide Web Conference (WWW '19)*. A*.
4. Mei, H.; Lei, X.; Da, L.; Shi, B.; Wei, H. (2023). [LibSignal: An open library for traffic signal control](https://par.nsf.gov/servlets/purl/10525352). *Machine Learning (Springer)*. Q1. DOI: [10.1007/s10994-023-06412-y](https://doi.org/10.1007/s10994-023-06412-y).
5. Ault, J.; Sharon, G. (2021). [Reinforcement Learning Benchmarks for Traffic Signal Control](https://people.engr.tamu.edu/guni/papers/NeurIPS-signals.pdf). *NeurIPS 2021, Datasets and Benchmarks Track*. A*.
6. Boeing, G. (2017). [OSMnx: New methods for acquiring, constructing, analyzing, and visualizing complex street networks](https://escholarship.org/content/qt4720r36p/qt4720r36p_noSplash_3396ae446fd0030547eac4f6d8ac8198.pdf). *Computers, Environment and Urban Systems 65, 126-139*. Q1. DOI: [10.1016/j.compenvurbsys.2017.05.004](https://doi.org/10.1016/j.compenvurbsys.2017.05.004).
7. Barrington-Leigh, C.; Millard-Ball, A. (2017). [The world's user-generated road map is more than 80% complete](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0180698&type=printable). *PLOS ONE 12(8), e0180698*. Q1. DOI: [10.1371/journal.pone.0180698](https://doi.org/10.1371/journal.pone.0180698).
8. Osorio, C. (2019). [High-dimensional offline origin-destination (OD) demand calibration for stochastic traffic simulators of large-scale road networks](https://web.mit.edu/osorioc/www/papers/osoODCalib.pdf). *Transportation Research Part B 124, 18-43*. Q1. DOI: [10.1016/j.trb.2019.01.005](https://doi.org/10.1016/j.trb.2019.01.005).
9. Krishnakumari, P.; van Lint, H.; Djukic, T.; Cats, O. (2020). [A data driven method for OD matrix estimation](https://repository.tudelft.nl/file/File_03387f12-db1f-41b9-96fa-901f9ca0adde). *Transportation Research Part C 113, 38-56*. Q1. DOI: [10.1016/j.trc.2019.05.014](https://doi.org/10.1016/j.trc.2019.05.014).
10. Wang, P.; Hunter, T.; Bayen, A. M.; Schechtner, K.; González, M. C. (2012). [Understanding Road Usage Patterns in Urban Areas](https://bayen.berkeley.edu/sites/default/files/srep01001.pdf). *Scientific Reports 2, 1001*. Q1. DOI: [10.1038/srep01001](https://doi.org/10.1038/srep01001).
11. Çolak, S.; Lima, A.; González, M. C. (2016). [Understanding congested travel in urban areas](https://escholarship.org/content/qt906783m4/qt906783m4.pdf). *Nature Communications 7, 10793*. Q1. DOI: [10.1038/ncomms10793](https://doi.org/10.1038/ncomms10793).
12. Barmpounakis, E.; Geroliminis, N. (2020). [On the new era of urban traffic monitoring with massive drone data: The pNEUMA large-scale field experiment](https://infoscience.epfl.ch/bitstreams/478df41e-cc3f-4aa6-b624-e62781062ba9/download). *Transportation Research Part C 111, 50-71*. Q1. DOI: [10.1016/j.trc.2019.11.023](https://doi.org/10.1016/j.trc.2019.11.023).
13. Redmon, J.; Divvala, S.; Girshick, R.; Farhadi, A. (2016). [You Only Look Once: Unified, Real-Time Object Detection](https://openaccess.thecvf.com/content_cvpr_2016/papers/Redmon_You_Only_Look_CVPR_2016_paper.pdf). *CVPR 2016*. A*.
14. Zhang, Y.; Sun, P.; Jiang, Y.; Yu, D.; Weng, F.; Yuan, Z.; Luo, P.; Liu, W.; Wang, X. (2022). [ByteTrack: Multi-Object Tracking by Associating Every Detection Box](https://www.ecva.net/papers/eccv_2022/papers_ECCV/papers/136820001.pdf). *ECCV 2022*. A*.
15. Levin, M. W.; Hu, J.; Odell, M. (2020). [Max-pressure signal control with cyclical phase structure](https://par.nsf.gov/servlets/purl/10282511). *Transportation Research Part C 120, 102828*. Q1. DOI: [10.1016/j.trc.2020.102828](https://doi.org/10.1016/j.trc.2020.102828).
16. Tsitsokas, D.; Kouvelas, A.; Geroliminis, N. (2023). [Two-layer adaptive signal control framework for large-scale dynamically-congested networks: Combining efficient Max Pressure with Perimeter Control](https://arxiv.org/pdf/2210.10453). *Transportation Research Part C 152, 104128*. Q1. DOI: [10.1016/j.trc.2023.104128](https://doi.org/10.1016/j.trc.2023.104128).
17. Wei, H.; Chen, C.; Zheng, G.; Wu, K.; Gayah, V.; Xu, K.; Li, Z. (2019). [PressLight: Learning Max Pressure Control for Signalized Intersections in Arterial Network](https://jhc.sjtu.edu.cn/~gjzheng/files/papers/kdd2019_presslight/kdd2019_presslight_paper.pdf). *KDD 2019*. A*.
18. Zhang, L.; Wu, Q.; Shen, J.; Lü, L.; Du, B.; Wu, J. (2022). [Expression might be enough: representing pressure and demand for reinforcement learning based traffic signal control](https://proceedings.mlr.press/v162/zhang22ah/zhang22ah.pdf). *ICML 2022 (PMLR 162)*. A*.
19. Wei, H.; Zheng, G.; Yao, H.; Li, Z. (2018). [IntelliLight: A Reinforcement Learning Approach for Intelligent Traffic Light Control](https://faculty.ist.psu.edu/jessieli/Publications/2018-KDD-IntelliLight.pdf). *KDD 2018*. A*.
20. Chen, C.; Wei, H.; Xu, N.; Zheng, G.; Yang, M.; Xiong, Y.; Xu, K.; Li, Z. (2020). [Toward A Thousand Lights: Decentralized Deep Reinforcement Learning for Large-Scale Traffic Signal Control](https://jhc.sjtu.edu.cn/~gjzheng/files/papers/aaai2020_toward/aaai2020_toward_paper.pdf). *AAAI 2020*. A*.
21. Oroojlooy, A.; Nazari, M.; Hajinezhad, D.; Silva, J. (2020). [AttendLight: Universal Attention-Based Reinforcement Learning Model for Traffic Signal Control](https://papers.neurips.cc/paper_files/paper/2020/file/29e48b79ae6fc68e9b6480b677453586-Paper.pdf). *NeurIPS 2020*. A*.
22. Chu, T.; Wang, J.; Codecà, L.; Li, Z. (2019). [Multi-Agent Deep Reinforcement Learning for Large-Scale Traffic Signal Control](https://arxiv.org/pdf/1903.04527). *IEEE Transactions on Intelligent Transportation Systems*. Q1. DOI: [10.1109/TITS.2019.2901791](https://doi.org/10.1109/TITS.2019.2901791).
23. Mei, H.; Li, J.; Shi, B.; Wei, H. (2023). [Reinforcement Learning Approaches for Traffic Signal Control under Missing Data](https://www.ijcai.org/proceedings/2023/0251.pdf). *IJCAI 2023*. A*.
24. Da, L.; Gao, M.; Mei, H.; Wei, H. (2024). [Prompt to Transfer: Sim-to-Real Transfer for Traffic Signal Control with Prompt Learning](https://arxiv.org/pdf/2308.14284). *AAAI 2024 (vol. 38, pp. 82-90)*. A*. DOI: [10.1609/aaai.v38i1.27758](https://doi.org/10.1609/aaai.v38i1.27758).
25. Savithramma, R. M.; Sumathi, R. (2023). [Intelligent traffic signal controller for heterogeneous traffic using reinforcement learning](https://www.sciopen.com/article_pdf/10.1016/j.geits.2023.100124.pdf). *Green Energy and Intelligent Transportation 2(6), 100124*. Q1. DOI: [10.1016/j.geits.2023.100124](https://doi.org/10.1016/j.geits.2023.100124).
26. Haydari, A.; Yilmaz, Y. (2022). [Deep Reinforcement Learning for Intelligent Transportation Systems: A Survey](https://arxiv.org/pdf/2005.00935). *IEEE Transactions on Intelligent Transportation Systems 23(1), 11-32*. Q1. DOI: [10.1109/TITS.2020.3008612](https://doi.org/10.1109/TITS.2020.3008612).
27. Noaeen, M.; Naik, A.; Goodman, L.; Crebo, J.; Abrar, T.; Far, B.; Shakeri Hossein Abad, Z.; Bazzan, A. L. C. (2022). [Reinforcement learning in urban network traffic signal control: A systematic literature review](https://engrxiv.org/preprint/download/1611/version/2453/3319/2441). *Expert Systems with Applications*. Q1. DOI: [10.1016/j.eswa.2022.116830](https://doi.org/10.1016/j.eswa.2022.116830).
28. Henderson, P.; Islam, R.; Bachman, P.; Pineau, J.; Precup, D.; Meger, D. (2018). [Deep Reinforcement Learning that Matters](https://arxiv.org/pdf/1709.06560v2). *AAAI 2018*. A*. DOI: [10.1609/aaai.v32i1.11694](https://doi.org/10.1609/aaai.v32i1.11694).
29. Agarwal, R.; Schwarzer, M.; Castro, P. S.; Courville, A.; Bellemare, M. G. (2021). [Deep Reinforcement Learning at the Edge of the Statistical Precipice](https://proceedings.neurips.cc/paper_files/paper/2021/file/f514cec81cb148559cf475e7426eed5e-Paper.pdf). *NeurIPS 2021*. A*.
30. Demšar, J. (2006). [Statistical Comparisons of Classifiers over Multiple Data Sets](https://jmlr2020.csail.mit.edu/papers/volume7/demsar06a/demsar06a.pdf). *Journal of Machine Learning Research 7, 1-30*. Q1.
31. Benavoli, A.; Corani, G.; Demšar, J.; Zaffalon, M. (2017). [Time for a Change: a Tutorial for Comparing Multiple Classifiers Through Bayesian Analysis](https://jmlr2020.csail.mit.edu/papers/volume18/16-305/16-305.pdf). *Journal of Machine Learning Research 18, 1-36*. Q1.
32. Li, Y.; Yu, R.; Shahabi, C.; Liu, Y. (2018). [Diffusion Convolutional Recurrent Neural Network: Data-Driven Traffic Forecasting](https://arxiv.org/pdf/1707.01926). *ICLR 2018*. A*.
33. Yu, B.; Yin, H.; Zhu, Z. (2018). [Spatio-Temporal Graph Convolutional Networks: A Deep Learning Framework for Traffic Forecasting](https://ijcai.org/proceedings/2018/0505.pdf). *IJCAI 2018, pp. 3634-3640*. A*.
34. Guo, S.; Lin, Y.; Feng, N.; Song, C.; Wan, H. (2019). [Attention Based Spatial-Temporal Graph Convolutional Networks for Traffic Flow Forecasting](https://guoshnbjtu.github.io/pdfs/AAAI2019-GuoS.2690.pdf). *AAAI 2019*. A*.
35. Wu, Z.; Pan, S.; Long, G.; Jiang, J.; Zhang, C. (2019). [Graph WaveNet for Deep Spatial-Temporal Graph Modeling](https://ijcai.org/proceedings/2019/0264.pdf). *IJCAI 2019, pp. 1907-1913*. A*.
36. Zheng, C.; Fan, X.; Wang, C.; Qi, J. (2020). [GMAN: A Graph Multi-Attention Network for Traffic Prediction](https://arxiv.org/pdf/1911.08415). *AAAI 2020*. A*.
37. Bai, L.; Yao, L.; Li, C.; Wang, X.; Wang, C. (2020). [Adaptive Graph Convolutional Recurrent Network for Traffic Forecasting](https://proceedings.neurips.cc/paper_files/paper/2020/file/ce1aad92b939420fc17005e5461e6f48-Paper.pdf). *NeurIPS 2020, pp. 17804-17815*. A*.
38. Jiang, W.; Luo, J. (2022). [Graph neural network for traffic forecasting: A survey](https://arxiv.org/pdf/2101.11174). *Expert Systems with Applications 207, 117921*. Q1. DOI: [10.1016/j.eswa.2022.117921](https://doi.org/10.1016/j.eswa.2022.117921).
39. Liu, X.; Xia, Y.; Liang, Y.; Hu, J.; Wang, Y.; Bai, L.; Huang, C.; Liu, Z.; Hooi, B.; Zimmermann, R. (2023). [LargeST: A Benchmark Dataset for Large-Scale Traffic Forecasting](https://arxiv.org/pdf/2306.08259). *NeurIPS 2023, Datasets and Benchmarks Track*. A*.
40. Shao, Z.; Wang, F.; Xu, Y.; Wei, W.; Yu, C.; Zhang, Z.; Yao, D.; Sun, T.; Jin, G.; Cao, X.; Cong, G.; Jensen, C. S.; Cheng, X. (2025). [Exploring Progress in Multivariate Time Series Forecasting: Comprehensive Benchmarking and Heterogeneity Analysis](https://finleywang.github.io/assets/pdf/2024_TKDE_BasicTS.pdf). *IEEE Transactions on Knowledge and Data Engineering 37(1)*. Q1. DOI: [10.1109/TKDE.2024.3484454](https://doi.org/10.1109/TKDE.2024.3484454).
