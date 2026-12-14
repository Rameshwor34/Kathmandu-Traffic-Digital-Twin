# STATE (update at every session end)

Updated: 2026-12-15, S3

## HEAD
- After S3: the S3 docs commit, on top of `00f246a` (boundary pin). Earlier: `4bc6047`, `4ae89c5` (S2), `e87aef7`, `a4f0db5` (S1).

## Done
- S1: audit (A1-A13 in `docs/PLAN.md`), setup files, plan.
- S2: Documents copy reconciled (DECISIONS ADR S2); `_parse_*` fix + 71 tests (`4ae89c5`); storage target retired.
- S3: study area pinned to the five-municipality valley, 117.948 km2 (EPSG:32645) + 500 m buffer
  (owner decision). `configs/boundaries/kathmandu_valley_5mun.geojson` sha256 `036a968d...`;
  verify with `scripts/create_valley_boundary.py --check`. 133.7 km2 was a deg2 area formula (DECISIONS ADR S3).
- S3 test evidence (`.venv`, win32, py3.12.10, VS Code Testing, 2026-12-15): full suite
  1135 passed, 4 skipped, 6 failed in 1669 s. The 6 are the known PROJ-conflict failures in
  `test_m13r_geodata.py`. Linux (py3.13): 1134 passed, 8 skipped, 2 Windows-path tests fail by design.

## Next
- S4: rebake DEM/Sentinel/buildings against the pinned boundary, real data only. The M13R outputs on
  Desktop were baked against a copy of the whole Bagmati province (20,297.8 km2), so treat them as invalid.
  Explain 22,912 vs 233,653 buildings; fix real/synthetic labels (A4) and the remaining malformed
  MANIFEST.csv rows; profile the >600 s overlay timeout first.

## Blockers / open questions for owner
- PROJ conflict: rasterio loads PostgreSQL 18/PostGIS `proj.db`; 6 tests fail on this machine (see
  ENVIRONMENT.md). S4 rasterio bakes will hit it too: decide on the PROJ_LIB/PROJ_DATA fix before S4.
- Push from the cloud sandbox is blocked (403); pushes go through VS Code Sync on the owner PC.
- Commits up to e1050df use `p.rameshwarpoudel20342074@gmail.com`; S1+ use the noreply address.
- Keep the Documents copy until S4 compares its `data/` tree.
- S4 downloads (GLO-30 tiles, Sentinel-2 scenes) need owner approval if any single download is > 200 MB.
