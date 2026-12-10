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

## M2-U1 - Extraction readiness against the parameterized AOI config

- Start commit: `85b74622f6159c15ce485096c8ce5c082a0eaa33` (Desktop canonical
  copy, ff-pulled from `a5f1ed2` at session start; clean tree).
- End commit: `0a2319b2f2e892e667ebb8018c8a89ee3a36e948` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented (ADR 2026-12-10 in `docs/DECISIONS.md`):
  - B1 contract: optional `study_area.aoi_id`, `osm_extraction.{tier,seed,
    output_dir,source_pbf_path,audit_tags,buffer_metres}` validated in
    `traffic_twin.config` only when present (backward compatible); real
    `configs/network/network.yaml` now carries tier L1_valley, seed 42,
    output_dir `data/generated/osm`, 14 audit_tags.
  - C2 dry-run: `traffic_twin.extraction.dryrun` + `scripts/osm_dryrun.py` -
    validates config, resolves boundary/PBF, verifies SHA-256 vs config pin
    and `assets/MANIFEST.csv`, measures AOI area in EPSG:32645, prints plan,
    writes nothing by default (optional `--output-json` inside project).
  - C3 tag audit: `traffic_twin.extraction.audit` - pure per-tag
    present/missing/malformed counts+fractions for nodes/edges, validators
    for lanes/maxspeed/oneway/width, deterministic gap register CSV writer.
    Gaps documented, never imputed.
  - C4 stable IDs: `edge_native_id/parse_edge_native_id/make_edge_stable_id`
    in `stable_ids.py` (`<way>:<fwd|rev>:<segment>`), existing formats unchanged.
  - C5 smoke: synthetic mini-OSM fixture (`tests/data/mini_kathmandu.osm.xml`,
    <1 KB, labelled synthetic) exercises `graph_from_xml`+audit always; real
    PBF smoke (`test_smoke_real_pbf.py`, marker `requires_external_data`)
    verified size+SHA-256 and counted nodes in a ~0.5 km Ratnapark bbox by
    full osmium scan - PASSED, 551 s (skips cleanly where PBF absent).
- Files changed: `docs/DECISIONS.md`, `configs/network/network.yaml`,
  `src/traffic_twin/config/__init__.py`, `src/traffic_twin/stable_ids.py`,
  `src/traffic_twin/extraction/audit.py` (new),
  `src/traffic_twin/extraction/dryrun.py` (new), `scripts/osm_dryrun.py`
  (new), `pytest.ini` (marker), `tests/test_config/test_aoi_contract.py`
  (new), `tests/test_extraction/test_audit.py` (new),
  `tests/test_extraction/test_dryrun.py` (new),
  `tests/test_extraction/test_smoke_real_pbf.py` (new),
  `tests/test_stable_ids_segment.py` (new), `tests/data/mini_kathmandu.osm.xml`
  (new), `docs/STORAGE_BUDGET.md`, this checkpoint. No extraction outputs
  written to tracked paths (`data/generated/` is git-ignored).
- Tests/validation (actual output this session, 2026-12-10, Desktop `.venv`):
  Python 3.12.10; `pip check` clean; osmium 4.3.2 + pyrosm 0.29.1 present
  (pyrosm unpinned - NOT depended on).
  New tests first run: 58 passed / 2 failed (wrong expectations in new tests
  + real bug: gap examples missing for missing-tag elements - fixed in
  `audit.py`); then 60 passed. Full suite final: **975 passed, 3 skipped,
  0 failed in 748.89 s** (baseline 914 passed; +60 unit, +1 real-PBF smoke;
  smoke scan dominates runtime). Dry-run CLI on configured AOI: `status:
  ready`, area 49.4746 km2 (pin 49.475), buffered (+500 m) 69.6250 km2,
  boundary+PBF SHA-256 match MANIFEST, exit 0. Pre-push scans: no tracked
  file >50 MB, `git diff --check` clean, `.osm.pbf/.tif/.tiff` ignore probes
  matched, secrets scan on staged diffs clean (per commit).
- SUMO status: NOT installed (unchanged; GATE pending owner). Unity: NOT
  installed (unchanged; GATE pending owner).
- Geographic coverage: unchanged - KMC municipal pilot AOI `kmc_pilot`
  (49.475 km2 core, 69.625 km2 buffered), tier L1_valley contract in place;
  full-valley boundary still NOT located. No real extraction run this unit.
- Storage (measured): tracked content unchanged in kind (+~35 KB new code/
  tests/docs); external PBF/boundary re-verified by SHA-256 this session.
  Estimated L1/L2/L3 output sizes added to `docs/STORAGE_BUDGET.md`
  (labelled ESTIMATE, unmeasured).
- Performance: real PBF node scan 551 s for 415 MB file (Python callback per
  node - pyosmium has no C++ bbox filter; osmium 4.x API is
  `osmium.apply(reader, handler)`). Dry-run incl. PBF SHA-256: seconds.
- Known issues: (1) smoke test adds ~9 min when PBF present - deselect with
  `-m "not requires_external_data"`; (2) `data/registry.yaml` vs
  `assets/MANIFEST.csv` duplication still to reconcile (M10); (3) Documents
  copy now behind Desktop by this milestone's commits - ff-pull before use.
- Remaining tasks: M2-U2 (proposal): execute Valley/pilot L1 extraction +
  audit on real data via existing pilot pipeline under the new contract,
  select candidate L2 corridors via NetworkX centrality.
- Next milestone: M2-U2 (one milestone next session; prerequisites/risks in
  session report).
