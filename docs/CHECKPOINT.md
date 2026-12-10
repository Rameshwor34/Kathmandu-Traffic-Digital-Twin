# CHECKPOINT

Update after every milestone: milestone ID/name, start/end commit hashes,
implemented functionality, files changed, tests/validation with actual
results, SUMO/Unity status, geographic coverage, measured storage,
performance, publication state (origin hash), known issues, remaining tasks,
next milestone. Unit-level history stays in `docs/PROGRESS.md`.

## M0 - Audit and foundation documentation (this session)

- Start commit: `a5f1ed2` (local checkout fast-forwarded 6 commits from
  `89e0ac5` to `origin/main` at session start; clean tree, ff-only).
- End commit: `e3ee8a81975b365609cf5f5976d7fc53d53314e9` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented: completed the M0 documentation set that did not yet exist -
  `docs/CHECKPOINT.md` (this file), `docs/DECISIONS.md`,
  `docs/STORAGE_BUDGET.md`, `docs/LICENSE_REVIEW.md`, `assets/MANIFEST.csv`,
  `scripts/fetch_assets.ps1`; hardened `.gitignore` with global `*.osm.pbf`,
  `*.tif`, `*.tiff` patterns + regression cases in
  `tests/test_config/test_gitignore.py`. No functional code changed. Prior
  M0 units (baseline audit `1906c9e`, gitignore repair `85aec5f`, data
  registry + repo check `f6ee842`) and M1-U1..U3b (`89e0ac5`, `4f4e599`,
  `01eea2a`, `04b98df`, `ebd4d8f`, `a5f1ed2`) were already complete on origin;
  this session audited and documented them, it did not redo them.
- Files changed: `.gitignore`, `tests/test_config/test_gitignore.py`,
  `assets/MANIFEST.csv` (new), `scripts/fetch_assets.ps1` (new),
  `docs/CHECKPOINT.md` (new), `docs/DECISIONS.md` (new),
  `docs/STORAGE_BUDGET.md` (new), `docs/LICENSE_REVIEW.md` (new).
- Tests/validation (actual output this session, 2026-12-10):
  - Created `.venv` in this checkout; `pip install -r requirements-dev.txt`;
    Python 3.12.10, osmnx 2.2.0, networkx 3.7, geopandas 1.2.0,
    shapely 2.2.0, pyproj 3.8.0, pytest 9.2.0; `pip check` clean.
  - Full suite before edits: 911 passed, 3 skipped (matches `docs/PROGRESS.md`).
  - `scripts/fetch_assets.ps1`: see session report (boundary asset
    downloaded+hash-verified here; PBF reported MANUAL - no URL recorded,
    file lives in the Desktop checkout; Vehicles Nepal SKIP-NEVER-FETCH).
- SUMO status: NOT installed (`SUMO_HOME` unset; `sumo`/`netconvert` absent;
  `traci`/`sumolib` not importable). GATE required before M4/M5.
- Unity status: NOT installed (no editor under
  `C:\Program Files\Unity\Hub\Editor`). GATE required before M9.
- Geographic coverage: Kathmandu Metropolitan City municipal pilot
  (~49.475 km2, EPSG:32645), AOI parameterized in
  `configs/network/network.yaml`. Full-valley boundary NOT yet located.
- Storage (measured 2026-12-10): tracked 1,016,986 B / 184 files; external
  recorded 481,386,234 B (in Desktop checkout, absent here); drive C: free
  135,562,051,584 B. Details: `docs/STORAGE_BUDGET.md`.
- Performance measurements: none this milestone (no simulation/rendering run).
- Publication: single remote `origin` (Rameshwor34/Kathmandu-Traffic-Digital-Twin),
  branch `main`, repo PRIVATE. Origin hash after this milestone = end commit
  above (verified via `git ls-remote` equality at push time).
- Known issues: (1) Two local copies of the repo (Desktop - canonical dev
  copy with `.venv` + external data; Documents - this workspace, now with its
  own `.venv`). Keep them from diverging: always ff-pull before work.
  (2) `data/registry.yaml` and `assets/MANIFEST.csv` now duplicate asset
  records; reconcile at M10. (3) PBF `source_url` not recorded anywhere - add
  when next fetched. (4) Email is a Gmail address; owner to confirm it is
  linked/verified on GitHub (see `docs/LICENSE_REVIEW.md`).
- Remaining tasks: M2-U1 per `docs/PROGRESS.md` (extraction readiness against
  the parameterized AOI config; PBF+boundary already on disk in Desktop copy).
- Next milestone: M2 (per roadmap: OSM extraction with OSMnx / extraction
  readiness unit M2-U1). Exactly one milestone next session.
