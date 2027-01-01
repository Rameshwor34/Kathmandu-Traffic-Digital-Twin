# Core120 integration audit

**31 December 2026 · Windows 11 · [Engineering checkpoint](Core120.md)**

The rendering path uses Unity directly. The research path uses SUMO directly. A project-local Model Context Protocol (MCP) server lets Codex inspect the data and rendering outputs without starting an editor or simulator. No hosted map credentials are necessary for this path.

## 1 January 2027 · Street imagery and geometry

The [Pulchowk comparison](Core120Street.md#street-photographs-and-the-model) used the existing local `ktdt_core120` server for coverage, render inventory and nearby footprint checks. The offline page uses the same SQLite lookup. [Panoramax public search](https://api.panoramax.xyz/api/search?bbox=85.263,27.657,85.383,27.747&limit=100) returned ten usable images. The [fetcher](../scripts/core120_panorama.py) checks author, availability, licence, 360° field of view, coordinates, source, JPEG shape and checksum. It fails if a pinned record disappears or changes. There is no live street-image feed during play. The original source metadata and JPEG hashes are in the [catalogue](../research/results/explorer/arcs/panoramas.json).

Pyosmium reads the local OpenStreetMap extract for [entrances](../scripts/core120_doors.py) and the [bridge](../scripts/core120_bridge.py). Shapely compares camera locations with the actual model triangles. The Unity editor builds six HDRP views per camera. FFmpeg with the v360 filter projects them into spherical model views. No new MCP server or paid credentials are required.

## Verified on the study machine

| Component | Evidence and limits |
|---|---|
| Codex | `codex mcp list --json` listed `codex_app`, `cua_repl`, `node_repl` and the new `ktdt_core120`. The first three were pre-existing. The three project tools were invoked through Codex. The in-app browser could not open the interactive Google coverage map in this session. Official documentation was available through web retrieval. |
| Unity | Unity 2022.3.62f3 compiled [HDRP 14.0.12 and Cesium for Unity 1.28.0](../unity/KTDT-HDRP/Packages/manifest.json). The project uses the [Cesium scoped registry](https://cesium.com/learn/unity/unity-quickstart/). The [pinned package](https://github.com/CesiumGS/cesium-unity/blob/v1.28.0/package.json) specifies Unity 2022.3 and Apache-2.0. The separate regional viewer retains URP. Addressables 1.22.3 is a package dependency. The core reads local tile files. |
| Georeference | [Core120World](../unity/KTDT-HDRP/Assets/Core120World.cs) sets a Cesium reference at 85.321201607° E, 27.713946497° N, height 1,300 m. Converting one local vector to Earth-centred coordinates and back gave a numerical discrepancy of 7.97 × 10⁻¹⁰ m. This checks the SDK transform only. The renderer uses a local UTM grid. Alignment to an external globe still requires grid convergence, scale and height-datum checks against control points. |
| Traffic simulation | Local SUMO, libsumo, sumolib and TraCI packages reported 1.29.0. The [simulation backend](../src/traffic_twin/robustness/backend.py) runs experiments in process. [TraCI](https://github.com/eclipse-sumo/sumo/blob/main/docs/web/docs/TraCI/index.md) supplies a direct control interface. [Core120](../scripts/core120_data.py) reads the existing synthetic regional replay. No live traffic sensor or city controller is connected. |
| Geographic lookup | SQLite stores the local footprint index. Rasterio, Shapely and pyproj process source data. PostgreSQL 18 and PostGIS 3.6.2 extension files were present. The audit opened no PostgreSQL database and assumes no database role. Use the project's process-local PROJ isolation to prevent loading the PostgreSQL installation's incompatible projection database. |

## Reproduce the MCP check

For a new checkout, configure the server as shown below before running the Codex command. After building [the data audit](../scripts/core120_data.py) and [the building tiles](../scripts/bake_core120.py), run the following from the repository root with Python 3.11 or newer. The index build is an explicit local write. Rebuild it after a feature change. The standard-input server exposes only reads.

```powershell
python -I scripts/core120_mcp.py --index
python -m pytest -q tests/test_core120_mcp.py
codex mcp get ktdt_core120 --json
```

The [server](../scripts/core120_mcp.py) uses the Python standard library. For a new checkout, add the following section to the trusted project's `.codex/config.toml`, replacing the example path with the absolute root. Preserve unrelated entries. See the [Codex MCP configuration guide](https://developers.openai.com/codex/mcp/).

```toml
[mcp_servers.ktdt_core120]
command = "python"
args = ["-I", "scripts/core120_mcp.py"]
cwd = "C:/path/to/Kathmandu-Traffic-Digital-Twin"
enabled = true
startup_timeout_sec = 15
tool_timeout_sec = 20
```

| Tool and input | Observed response |
|---|---|
| `core120_audit` with no arguments | EPSG 32645, area 120.96 km², 252,801 source building centroids. The result also includes input hashes, aerial provenance and simulation diagnostics. |
| `core120_nearest` with east 333913 and north 3066603 | Ten points. The closest was area 413781486, tile 185, at 22.533 m. Its 9 m height came from the median for a group of comparable buildings. Distance is to a representative point, so this query cannot establish polygon containment. |
| `core120_render_inventory` with no arguments | The final check returned fourteen URP and nine HDRP PNGs plus the 336,864,377-byte film. This readout lists names and byte sizes. Use render logs and image inspection for resolution and content checks. |

Both [protocol tests](../tests/test_core120_mcp.py) passed with the local index. One test skips when the database is absent. The server accepts finite coordinates inside the projected bounds and returns at most ten points within 150 m. It opens SQLite in read-only mode, binds query parameters and compares the index stamp with the feature manifest. There is no arbitrary SQL, file path, shell command, network listener or write tool. The host process still runs under the local account. Review project code and configuration before trusting a checkout. Results returned to a connected assistant enter that session's context.

## Alternatives reviewed

The dates below are the last repository pushes reported by GitHub on the audit date. All listed repositories were unarchived. A push date indicates activity only. Each licence refers to the software repository. Data, service access, attribution and distribution rights require separate review. These alternatives were assessed from upstream material and were not installed.

| Integration | Licence and last push | Decision |
|---|---|---|
| [Coplay Unity MCP](https://github.com/CoplayDev/unity-mcp) | MIT · 31 Dec 2026 | The [main manifest](https://github.com/CoplayDev/unity-mcp/blob/main/MCPForUnity/package.json) indicated 2021.3 as the minimum. The default branch at review was beta. The current editor methods already reproduce the captures. A scene and script editing bridge would expand write access. Revisit a pinned release for interactive authoring. |
| [Blender MCP](https://github.com/ahujasid/mcp-for-blender) | GPL-3.0 · 29 Dec 2026 | Requires Blender and an add-on with an unauthenticated socket and Python execution. Blender was absent from PATH. Reserve for a separate modelling workspace if survey assets warrant manual refinement. |
| [QGIS MCP](https://github.com/piatkowski/qgis-mcp) | GPL-2.0 · 28 Jul 2026 | Requires a running QGIS host, [QGIS 3.22 or newer](https://github.com/piatkowski/qgis-mcp/blob/main/plugin/qgis_mcp/metadata.txt) and a separate Python 3.12+ server. QGIS was absent from PATH. Its default loopback port 9876 conflicts with Blender MCP's default. Existing Python scripts reproduce the spatial comparisons. |
| [Pipeworx Overpass](https://github.com/pipeworx-io/mcp-overpass) | MIT · 9 Nov 2026 | Sends geographic queries to public Overpass instances. A pinned Nepal extract supports repeatable full-area work. Reserve small public queries for investigating individual discrepancies. |
| [Mapbox location](https://github.com/mapbox/mcp-server) and [DevKit](https://github.com/mapbox/mcp-devkit-server) | MIT · 23 and 8 Dec 2026 | Location queries and developer tools are separate. [DevKit](https://docs.mapbox.com/location-ai/mcp-servers/devkit-mcp-server/) can manage styles and, in some installations, create tokens. No Mapbox account authority was needed. The [documentation service](https://docs.mapbox.com/location-ai/mcp-servers/) is optional. |
| [Context7](https://github.com/upstash/context7) and [GitHub MCP](https://github.com/github/github-mcp-server) | MIT · 31 Dec 2026 for both | Direct documentation retrieval and the installed Git and GitHub CLI support this checkout. Avoid forwarding project context to extra services or granting another repository writer. |
| [Postgres MCP](https://github.com/crystaldba/postgres-mcp) | MIT · 25 Dec 2026 | A multi-user PostGIS deployment could use indexed spatial views, a dedicated read-only database role and restricted tool access. A general SQL endpoint is unnecessary for the current local index. |
| [Cesium AI integrations](https://github.com/CesiumGS/cesium-ai-integrations/blob/main/mcp/README.md) | Apache-2.0 · 19 Aug 2026 | The reviewed examples focus on CesiumJS, code generation and documentation. The [Cesium Unity SDK](https://github.com/CesiumGS/cesium-unity) is the active georeference dependency and was last pushed on 31 Dec 2026. |
| [Eclipse SUMO](https://github.com/eclipse-sumo/sumo) | EPL-2.0 · 28 Dec 2026 | No separate official MCP was verified in the reviewed material. The direct [libsumo interface](https://github.com/eclipse-sumo/sumo/blob/main/docs/web/docs/Libsumo.md) keeps the control loop local. |

## Streamed imagery decision

[Google Maps Experience agent tools](https://developers.google.com/maps/ai/maps-experience-agent-tools) are a hosted service. Production access requires an enabled and billed project with appropriate credentials. A prototype demo key does not establish permission to acquire or redistribute textured geometry.

The [Google coverage viewer](https://developers.google.com/maps/documentation/javascript/3d/coverage) distinguishes global terrain from area-specific 3D surface coverage. Full textured coverage of the 120.96 km² rectangle remains unverified. No Google mesh, texture, API key or Cesium ion stream was used for these outputs. Before enabling an optional layer, check the full rectangle, including its edges, against current coverage. Review [Map Tiles usage, attribution, storage and video rules](https://developers.google.com/maps/documentation/tile/policies) and the provider's current account terms. Keep the editable road network, observations, research archive and offline captures independent of restricted content.
