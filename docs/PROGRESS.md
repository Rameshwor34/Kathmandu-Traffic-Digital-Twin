# Project progress and next milestones

Updated: 2026-11-28

## Current verified state

- The checkout was clean on `main`, tracking `origin/main`, at `ee23d8e` before this milestone.
- Windows Python 3.12.10 is available in `.venv`. `pip check` passes. OSMnx 2.2.0, NetworkX 3.7, GeoPandas 1.2.0, Shapely 2.2.0, and PyProj 3.8.0 import.
- `pyogrio` 0.13.0 is installed but cannot import its native extension: Windows Application Control blocks the DLL; Pyogrio reports that GDAL could not be found. Do not rely on GPKG/GeoJSON exports until separately rechecked.
- Free space observed at audit: about 30.4 GB on C:.
- All five YAML configs parse and now pass structural/domain/cross-config checks through `traffic_twin.config`.
- The network config now selects Kathmandu Metropolitan City as a municipal graph-QA pilot, not as the Valley. Its CC BY 4.0 boundary is checksum-pinned, 49.475 km² by reprojection to EPSG:32645, and cross-checked by current OSM relation 12394677 identity. See [study-area-review.md](study-area-review.md) and the boundary manifest at `datasets/metadata/kathmandu-metropolitan-pilot.yaml`.
- SUMO executables (`sumo`, `netconvert`) were not found on PATH; `sumolib` and `traci` are not installed in `.venv`.
- Live Overpass OSMnx requests stalled and are not part of the verified extraction path. The extractor now uses the official Geofabrik Nepal PBF snapshot instead.
- A bounded Osmium two-pass extraction of the 396 MB Nepal PBF completed successfully in 900 seconds or less. The resulting graph has 15,090 nodes and 38,158 directed edges, 33 weak components, a 99.185% largest component fraction, and 23 traffic-signal nodes.
- Test command on this host: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp <unique-project-local-directory>`. Result: **21 passed**. The host's default pytest temp cleanup raised a Windows access-denied error, so the command uses a unique project-local ignored temp directory.
- `.\.venv\Scripts\python.exe -m pip check`: **No broken requirements found**.

## Implemented in this milestone

- `load_config` uses PyYAML's safe loader, rejects duplicate keys, checks YAML errors, enforces a mapping root and `schema_version: 1`, and reports file-read failures as `ConfigError`.
- `resolve_project_path` rejects absolute paths and path traversal outside the project root.
- `validate_all_configs` checks the five config files, recursively verifies configured `*_reference` paths (while allowing explicit `not_selected` placeholders), and checks the provisional 900-second interval agreement.
- Domain checks cover positive demand/count intervals, forecasting split fractions, and simulation-only signal control.
- The pinned Bagmati GeoJSON was fetched and checksum-verified, and the Kathmandu feature area was recomputed from the saved ignored copy (49.475 km² in EPSG:32645).
- `scripts/extract_osm_pilot.py` validates the pinned boundary and PBF MD5, clips Nepal snapshot data locally with bounded Osmium passes, writes GraphML and provenance under ignored `datasets/external/osm`, verifies GraphML reload counts, and has a hard 900-second subprocess limit with no retry.
- Focused tests cover valid configs, invalid YAML and domain values, duplicate keys, unsafe paths, boundary checksum/feature selection, and graph QA summaries.

## Prioritized backlog

1. **Locate the official KVDA/RSLUP vector geometry.** Kathmandu Metropolitan City is pinned only as the first graph-QA pilot. Keep searching for the full Valley geometry before Valley-wide extraction or claims. Current sources and scope tradeoffs are in [study-area-review.md](study-area-review.md).
2. **Resolve road-data access for the pilot.** The one Overpass-backed OSMnx attempt stalled. Find a suitable licensed snapshot/source or a sustainable endpoint before another query; preserve attribution, query parameters, date/version, original identifiers, and tags. Do not repeat the stalled request.
3. **Complete graph QA once source data are available.** Use GraphML, verify topology/round-trip, and inspect road-tag and traffic-signal coverage. Retest vector export only if it becomes necessary.
4. **Check/install SUMO after a usable pilot graph exists.** Convert the pilot network and validate the converted graph before adding demand.
5. **Add a seeded synthetic baseline only after conversion.** Mark all assumptions, compare simple simulation baselines, and make no claims about observed Kathmandu performance.
6. **Verify traffic-video sources before perception work.** Confirm the upstream Vehicles Nepal repository, actual original-video availability, and license/permissions. The manifest describes image crops without bounding boxes; they do not support video counting or demand ground truth.
7. **Only then consider forecasting/control.** Use suitable measured data or explicitly synthetic simulation data, compare naive baselines, and keep all signal control simulation-only.

## Known limits

- No KVDA Valley boundary geometry has been found. Kathmandu Metropolitan City is only the first graph-QA pilot extent; the first OSM network request stalled and yielded no graph. No SUMO run, video download, or calibration was performed in this milestone.
- The prior README described successful GeoPackage/GeoJSON operations, but the current audit contradicts that claim because the Pyogrio native extension is blocked. Treat geospatial vector export as unavailable until retested successfully.
- The Vehicles Nepal manifest records historical local-dataset measurements. This milestone did not re-fetch upstream content, verify current asset availability, or obtain a license.
