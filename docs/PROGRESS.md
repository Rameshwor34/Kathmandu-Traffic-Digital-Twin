# Project progress and next milestones

Updated: 2026-11-28

## Current verified state

- The checkout was clean on `main`, tracking `origin/main`, at `ee23d8e` before this milestone.
- Windows Python 3.12.10 is available in `.venv`. `pip check` passes. OSMnx 2.2.0, NetworkX 3.7, GeoPandas 1.2.0, Shapely 2.2.0, and PyProj 3.8.0 import.
- `pyogrio` 0.13.0 is installed but cannot import its native extension: Windows Application Control blocks the DLL; Pyogrio reports that GDAL could not be found. Do not rely on GPKG/GeoJSON exports until separately rechecked.
- Free space observed at audit: about 30.4 GB on C:.
- All five YAML configs parse and now pass structural/domain/cross-config checks through `traffic_twin.config`.
- Test command on this host: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp .pytest_cache\test-tmp`. Result: **14 passed**. The host's default pytest temp cleanup raised a Windows access-denied error, so the command uses a project-local ignored temp directory.
- `.\.venv\Scripts\python.exe -m pip check`: **No broken requirements found**.

## Implemented in this milestone

- `load_config` uses PyYAML's safe loader, rejects duplicate keys, checks YAML errors, enforces a mapping root and `schema_version: 1`, and reports file-read failures as `ConfigError`.
- `resolve_project_path` rejects absolute paths and path traversal outside the project root.
- `validate_all_configs` checks the five config files, recursively verifies configured `*_reference` paths (while allowing explicit `not_selected` placeholders), and checks the provisional 900-second interval agreement.
- Domain checks cover positive demand/count intervals, forecasting split fractions, and simulation-only signal control.
- Focused tests cover valid configs and invalid syntax, duplicate keys, root type, schema version, domain constraints, missing files/references, and unsafe paths.

## Prioritized backlog

1. **Select study scope before downloading a network.** Compare an authoritative, reproducible Kathmandu Valley boundary with one or more explicitly named pilot corridors/municipal areas. Record source, relation identifiers, retrieval date, area method, and scope limitations. Do not equate Kathmandu Metropolitan City with the Valley.
2. **Choose a small first vertical slice and check SUMO availability.** Specify one reproducible OSM extraction, graph QA outputs, SUMO conversion, and a clearly synthetic seeded baseline scenario. Estimate runtime/storage before extraction; keep raw/generated artifacts out of Git.
3. **Implement extraction and graph QA.** Preserve OSM attribution, query parameters, timestamp/version where available, original identifiers and tags. Use GraphML first if that is the portable format verified in this environment; retest export paths before depending on GDAL.
4. **Convert and simulate the pilot.** Add deterministic synthetic demand only after the scope/network exists; label every assumption and compare simple simulation baselines. No claims about observed Kathmandu performance.
5. **Verify traffic-video sources before perception work.** Confirm the upstream Vehicles Nepal repository, actual original-video availability, and license/permissions. The manifest currently describes image crops without bounding boxes; they do not support video counting or demand ground truth.
6. **Only then consider forecasting/control.** Use suitable measured data or explicitly synthetic simulation data, compare naive baselines, and keep all signal control simulation-only.

## Known limits

- No study boundary has been selected or verified for the current checkout. No new OSM extraction, SUMO run, video download, or calibration was performed in this milestone.
- The prior README described successful GeoPackage/GeoJSON operations, but the current audit contradicts that claim because the Pyogrio native extension is blocked. Treat geospatial vector export as unavailable until retested successfully.
- The Vehicles Nepal manifest records historical local-dataset measurements. This milestone did not re-fetch upstream content, verify current asset availability, or obtain a license.
