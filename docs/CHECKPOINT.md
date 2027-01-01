# CHECKPOINT

Update after every milestone: milestone ID/name, start/end commit hashes,
implemented functionality, files changed, tests/validation with actual
results, SUMO/Unity status, geographic coverage, measured storage,
performance, publication state (origin hash), known issues, remaining tasks,
next milestone. Unit-level history stays in `docs/PROGRESS.md`.

## 1 January 2027 · Turns, walkers and pitched roofs

Implementation advanced from `83a63496fcc8316d0bf03810481ff72f4b5cde9d` to `14343bc71a0cc7ddd0907798add0b5a338c69669`. The gallery deployed at `dec8bc83c81d0d1d6abce5a0529440b8515d106e`. Both new live previews matched local hashes. [Engineering results and reproduction](Core120Turning.md) cover desktop HDRP, the 120.96 km² scope and the remaining limitations.

- Unity Check, Tour, Endurance and 81 Core120 Python tests passed. The final two turn logs matched the archived files byte for byte. The crossing bake retained 45 candidates. The gable bake matched 831 parts. Synthetic drivers and pedestrians leave the SUMO data and manuscript results unchanged.
- Revised turn prediction cleared all 648 paired configurations and 54 moving-pedestrian fixtures without sampled contact. The 90 straight and 162 crowded regression cases remain separate.
- Native 4K Endurance recorded 37.17 fps and zero intervals over 50 ms. The preceding build ran at 40.90 fps with two such intervals. Peak Unity working set was 2,320,093,184 bytes in the final trial. Background workloads can cause substantial delays.
- The desktop guide contains 24 verified assets and occupies 368,129,733 bytes. Three Chrome widths passed. Earlier stills are in `.ktdt_cache/core120/before-turns`. The film is unchanged.
- Next, repeat alternating builds under controlled GPU load and validate with held-out curved trajectories and site observations.

## 1 January 2027 · Precision rides and multi-vehicle clearance

Implementation advanced from `2d82714546a0ddb8ccb817314608fb8171a784f9` to `7fc31cf71fa89b4985e88b000be9969e1f3d2438`. [Riding controls](Core120Riding.md) and [engineering study](Core120Precision.md) describe the desktop HDRP project, test data and limitations.

- J starts a three-stop challenge. B preserves access to the original traffic replay. SUMO results and the public web simulation are unchanged.
- All 517 tiles verified across 120.96 km². The 1,211,412-byte exposure cache classifies 1,207,208 segments. Building heights remain mostly inferred.
- Unity Check, Tour and Endurance passed. All 162 coordinated trials cleared without detected overlap. The pairwise policy left 72 trials uncleared. All 71 Core120 Python tests passed.
- The final 5,400-frame UHD test averaged 39.87 fps with two frames above 50 ms. A concurrent GPU workload limits comparison. Next, trace CPU and GPU execution around frames 396 and 821 and extend held-out junction tests to turns and queues.
- The updated Desktop guide uses 348,481,989 bytes. All 20 checksums and three Chrome layouts passed. Earlier images are in `.ktdt_cache/core120/before-challenge`. The film remains the earlier edition.

## 1 January 2027 · Native 4K riding and junction clearance

Main advanced from `ca3e6d0` to `78d669ad9bf1934931696105e7c3230793b9334c`. Pages deployed `09202ded7f13b327e22c1ebd7f8f7c8cb4daf623` and all four revised street previews matched the local images. [Details, controls and timing tables](Core120Riding.md#architecture-and-4k-rendering) cover the 120.96 km² viewer. The underlying data sources, MCP integrations, replay files and paper results are unchanged.

- Added short-horizon crossing checks, tiled overhangs, projecting timber bays, shutters, parapets, and camera-specific rendering settings for riding. The 90 synthetic two-car trials all overlapped on their original paths. The response cleared all 90 at the sampled instants. A separate nine-case perpendicular test passed. The examples do not validate real driver behaviour.
- Unity Check, Tour, Ride4K and Endurance passed. Across the matched 1,800-frame route, native UHD throughput changed from 33.39 to 42.14 fps. The separate 5,400-frame scripted test covered 4.32 km in 121.12 seconds of measured render time at 44.58 fps. The editor working set peaked at 2,354,728,960 bytes and device-wide sampled GPU memory at 3,289 MiB. The longest interval was 87.97 ms.
- All 66 Core120 Python tests passed. The updated Desktop folder used 348,448,241 bytes. Its 20 checksums and the three Chrome layouts passed. The former stills and guide are in the local `.ktdt_cache/core120/before-crossings` folder. The film remains the earlier edition.
- Remaining work includes isolating the 39 intervals above 50 ms, measuring hands-on input latency, evaluating merging and multi-vehicle gridlock and surveying façades. No accuracy or superiority claim follows from the controlled tests.

## 1 January 2027 · Street details, clearance and local traffic response

The [riding update](Core120Riding.md) advanced main from `2b10312` to `83608ad359f8811740b3490d81247771a5ae75f6`. Site commit `0db7f1c475d51f0d30b7156ebb398c65799cf347` refreshes four preview images. The Desktop guide uses 348,317,138 bytes. It retains the original film and launcher. The previous gallery stills and controls are preserved locally in `.ktdt_cache/core120/first-guide`.

- The same 120.96 km² data and synthetic SUMO inputs drive the HDRP viewer. New features include nearby vehicle yielding, guided following, manual motorcycle and pedestrian clearance, chase-camera obstruction checks and a shorter rendering range. The regional WebGL application, archived replay samples, paper experiments and connectors are unchanged.
- Unity Check, Ride and Tour passed. The three final 360-frame runs at 1280 × 720 yielded 56.68, 56.54 and 62.34 fps with peak editor working sets up to 2,235,183,104 bytes. See the [recorded intervals](../research/results/explorer/ride_frames.csv) and measurement caveats. The 25 targeted Python tests passed. The offline guide passed Chrome checks at widths of 1440, 390 and 320 pixels, including eight native UHD images, five film chapters and the route link.
- Next, audit crossing conflicts and tight turns across a larger route set. Check the influence of replay boundaries and signal timing before attempting any closed-loop comparison. Visual yielding must stay separate from calibrated traffic outcomes. Independent street geometry and performance on longer journeys remain open.

## 1 January 2027 · Street-level city guide

Main advanced from `449bd4e` to `04b37c2c097f421fb14d73b8b8b41c68386016bc` for the [viewer and reproducibility guide](Core120Guide.md). GitHub confirmed this source commit. The [public city guide](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/) deployed from `42440afb0ec4db14e06d497a84af6bc0395e2708` on codex/project-site. The previous regional WebGL viewer and traffic study remain separate.

- The 120.96 km² model gained a [gazetteer](Core120Places.md), a [directed SUMO graph](../research/results/explorer/routes.json), guided and manual riding, walking, new vehicle and street details, five [heritage profiles](Core120Heritage.md) and an offline map. No new source feeds or credentials were required. The [integration inventory](Core120Integrations.md) and [geographic evidence](Core120Sources.md) still apply.
- All 319,860 directed joins had matching endpoints. Browser checks covered 50 routes and 9,980 transitions. Chrome loaded all five film chapters, search, playback and route reversal on the public site at widths of 1440, 390 and 320 pixels. The full Python run finished with 1,698 passed, 2 skipped and 32 warnings. Local logs are in `.ktdt_cache/core120`.
- Unity 2022.3.62f3 passed Play and Tour checks. The final 120-frame stationary test averaged 37.88 fps at 1280 × 720. The 600-frame offline UHD render took 150.88 seconds. The editor peaked at 2,426,843,136 working-set bytes during that render. The final guide folder used 346,866,281 bytes, including the original film, eight PNGs, offline map and launcher. The website edition used 26,390,480 bytes. Source frames used 1,445,553,906 bytes. No user drafts or local Unity caches were published.
- The Desktop shortcut opened the Game view. Direct inspection caught a scaled-map polyline offset. Reopening the editor confirmed the correction and the removal of an input backend prompt. The weather snapshot was expired or unavailable during the final check.
- Next, measure moving-camera performance and audit wall clearance on narrow streets. Distinguish synthetic replay from interactive traffic and validate geometry against independent observations before drawing field conclusions. The research manuscript and signal-control results are unchanged.

## 31 December 2026 · traffic decisions, valley captures and HDRP core

The work started from `3d65500` on main. GitHub main was verified at `3af80cba2bee12d066a19f258ea77c73054d05cd` after the engineering push. This checkpoint adds the measurement logs. The unrelated local editor project files and personal drafts remain outside these commits.

| Milestone | Evidence |
|---|---|
| `6866c9e` through `b5318ba`, research and internal review | [Referee report](../research/paper/review/referee_report.md), revised manuscript and decision supplement. The review added 216 matched volume-error runs and checked 18 pilot replays. The prospective experiment used all 213 follow-ups and abstained. The 212-file author archive passed its checksum checks and the extracted research tests passed. |
| `d64f2ee`, regional URP capture | [Valley views](Valley4K.md), 14 native 4K frames. The combined overhead views submitted all 5,258 occupied building cells and 1,419 road cells. |
| `31ef8ef`, data and audit | [Sources](Core120Sources.md), [tools](Core120Integrations.md), [sync](Core120Sync.md), [surveys](Core120Survey.md) and [assigned lanes](Core120Lanes.md). Verified 517 tile files and 253,046 polygon parts. Staged an updated Nepal extract separately. |
| `3af80cb`, HDRP viewer | [Controls, storage and reproduction](Core120.md). Unity Play mode switched between city, modelled traffic and two dated drone surveys. Nine PNGs and 864 film frames were captured at 3840 × 2160. [Performance samples](../research/results/explorer/core120-metrics/) accompany the report. |

The 120.96 km² study uses fixed projected coordinates and limited detailed tiles. The working checkout with caches was about 32 GiB. A 120-frame Play test averaged 49.95 fps at 1280 × 720 with one-pixel readback. The native UHD film was captured offline. Gallery tests covered all four video chapters, keyboard movement at grid edges, photo layers, zoom, panning and phone layouts. All 32 HDRP and 31 regional export checksums matched after delivery.

The combined regression command below passed 229 tests, including 190 robustness tests. The survey test starts a separate interpreter for six GIS cases because the local GDAL and simulator libraries use incompatible Windows DLLs. Run this from the checkout with the same Python and SUMO environment used for the paper.

~~~powershell
$env:PYTHONPATH="$PWD/.ktdt_cache/simlib;$PWD/.ktdt_cache/utdlib;$PWD/src;$PWD/scripts"
$env:SUMO_HOME="$PWD/.venv/Lib/site-packages/sumo"
$env:PATH="$PWD/.venv/Scripts;$env:SUMO_HOME/bin;$env:PATH"
$env:OPENBLAS_NUM_THREADS=1
$env:OMP_NUM_THREADS=1
$core=Get-ChildItem tests/test_core120*.py | ForEach-Object { $_.FullName }
.venv/Scripts/python -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP/k$(Get-Random)" @core tests/test_robustness
~~~

Next, validate road joins against independent control points, seek dated height and façade observations, and benchmark longer camera travel before considering a standalone build. The data lack observed traffic calibration, full photogrammetric coverage and independent ground truth. The paper still requires author and external review.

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
  branch `main`, private at this checkpoint (now public, see LICENSE_REVIEW.md). Origin hash after this milestone = end commit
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

## M2-U2 - Real L1 pilot extraction + audit + L2 corridor candidates

- Start commit: `779f202851072cb60073247609de70325d98bc8a` (Desktop canonical
  copy, clean, HEAD == origin/main).
- End commit: `4de8e6963ce895fea0b8e5a8ef313d0a8c1df52a` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented:
  - B: real extraction via existing pilot pipeline
    (`scripts/extract_osm_pilot.py`, osmium sparse index -> policy XML ->
    OSMnx `graph_from_xml`) on the checksum-pinned Nepal PBF + Bagmati
    boundary, AOI `kmc_pilot` (tier L1_valley, buffer 500 m from config).
    Output: `data/generated/osm/kmc_pilot_m2u2_20261210/` (git-ignored,
    68,431,658 B total measured; `drive.graphml` 40,790,225 B,
    `pilot.policy.osm.xml` 15,941,763 B, `pilot.osm.xml` 10,550,669 B).
    First attempt hit the pilot worker's hardcoded 900 s wall-clock bound
    and was terminated by design; bound raised to 7200 s in-script
    (MAX_EXTRACTION_SECONDS, with rationale comment) and rerun succeeded
    (metadata `completion_status: success`, run `d051133f...`, git rev
    `779f202`, working tree dirty at run time from this milestone's files).
  - Graph (measured, metadata + audit load agree): 18,392 nodes, 44,639
    directed edges, 46 weak components (largest 18,263 nodes = 99.30%),
    directed length sum 2,900.37 km. Ways: 14,324 selected from PBF clip,
    policy included 11,541 / excluded 2,783 (2,749 non-motor class).
    Core (unbuffered KMC): 12,644 nodes / 30,349 edges; buffer ring:
    13,310 edges; boundary-crossing: 980 edges. Geometry completeness:
    0 missing/invalid node refs across candidate ways.
  - C: audit via new `scripts/audit_and_corridors.py` +
    `traffic_twin.extraction.audit` on the real GraphML ->
    `audit/audit_report.json` (12,676 B), `audit/gap_register.csv`
    (3,508 B, 26 gap rows). Edge coverage: oneway 100%, highway 100%,
    lanes 7.82% (3,492/44,639, 0 malformed), maxspeed 2.46% (1,096,
    0 malformed), turn:lanes 0%, width 21.95% (16 malformed), bridge
    0.62%, tunnel 0.04%, junction 0.14%. Node coverage: 29 nodes with
    `highway=traffic_signals` (22 also carry a literal `traffic_signals`
    key) of 18,392 (0.16%); junction tag on 1 node. Gaps documented in
    the register, never imputed.
  - D: L2 candidates via new `traffic_twin.analysis.corridors` (edge
    betweenness, simple-undirected projection, ESTIMATED k=256 seed=42
    from config, top 200 edges grouped into components >=3 edges, score
    sum(betweenness*length_m)) -> `audit/corridors.json` (27,829 B):
    13 candidates L2-C001..C013; largest L2-C001 has 78 edges / 79 nodes /
    5,674.5 m (top edge betweenness 0.1346). Centrality = graph position,
    NOT traffic volume. Candidates are L2 study hypotheses only.
- Files changed (tracked): `scripts/extract_osm_pilot.py` (timeout bound),
  `src/traffic_twin/analysis/corridors.py` (new),
  `scripts/audit_and_corridors.py` (new),
  `tests/test_analysis/test_corridors.py` (new),
  `tests/test_analysis/test_audit_and_corridors_cli.py` (new),
  `docs/STORAGE_BUDGET.md`, this checkpoint. All extraction/audit/corridor
  artifacts under `data/generated/` (git-ignored, verified not staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop `.venv`):
  Python 3.12.10, `pip check` clean. New tests: corridors 4 passed, audit
  CLI e2e 1 passed. Full suite `-m "not requires_external_data"`:
  **979 passed, 3 skipped, 1 deselected in 15.97 s** (smoke NOT RUN this
  session by marker deselection; it passed in M2-U1). Dry-run from M2-U1
  unchanged. Pre-push scans per commit (no tracked file >50 MB - largest
  new tracked file is code; extraction outputs git-ignored).
- SUMO status: NOT installed (unchanged; `sumo_readiness: not_assessed` in
  extraction metadata). Unity: NOT installed (unchanged).
- Geographic coverage: KMC municipal pilot AOI buffered to 69.625 km2
  (core 49.475 km2), tier L1_valley. Full-valley boundary still NOT located;
  this is NOT a valley-scale graph.
- Storage (measured): extraction output dir 68,431,658 B total (above);
  replaces M2-U1 estimates for L1 pilot in `docs/STORAGE_BUDGET.md`.
- Performance: extraction attempt 1 exceeded 900 s worker bound (CPU-bound
  single core, terminated by design); attempt 2 completed (wall time not
  precisely instrumented - files published within one 9 min poll interval
  after sparse-index scratch from attempt 1; treat exact duration as
  unmeasured). Audit+corridors CLI on 40.8 MB GraphML: completed within
  600 s monitor cap (exact seconds unmeasured; output seen on exit).
- Known issues: (1) pilot worker timeout now 7200 s - total extraction
  wall time still unmeasured precisely; (2) betweenness is sampled
  (estimated, k=256) - corridor ranks carry sampling uncertainty;
  (3) `traffic_signals` key present on only 22/29 signal nodes - SUMO
  signal reconstruction must use `highway=traffic_signals` (flagged);
  (4) lanes/maxspeed coverage very low (7.8% / 2.5%) - SUMO lane/speed
  policy will need documented defaults, never silent imputation;
  (5) extraction metadata recorded dirty working tree (this milestone).
- Remaining tasks: M2-U3 (proposal): junction inventory for L3 (signal
  nodes + degree/geometry QA) and corridor shortlist review; then M3
  road-network validation report on this graph.
- Next milestone: M2-U3 (one milestone next session).

## M2-U3 - L3 junction inventory + L2 corridor shortlist review

- Start commit: `3568cdc93968382548608a9781ae15d4dae965b2` (Desktop canonical
  copy, clean, HEAD == origin/main).
- End commit: `75e08ab87928f4370d324fdba04dfd8d2c101862` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented:
  - `traffic_twin.analysis.junctions` (new): deterministic node inventory
    classified signal (`highway=traffic_signals`) / multiway (>=4 distinct
    neighbours) / standard (2-3) / dead_end (1) / isolated (0), with flags
    `signal_missing_signals_key`, `signal_low_degree` (<3 arms), `crossing`,
    `missing_coordinates`. CSV writer included.
  - `traffic_twin.analysis.corridors.review_corridor_shortlist` (new):
    rank-order filter (total_length_m >= 1000, cap 5) over the M2-U2
    corridors payload, annotating signal-node intersections.
  - `scripts/junction_inventory.py` (new CLI): writes `junctions.json`,
    `junctions.csv`, `shortlist.json` (git-ignored under the extraction
    output dir's `audit/`).
  - Real run on the M2-U2 `drive.graphml` (measured): 18,392 nodes =
    29 signal + 1,226 multiway + 12,572 standard + 4,565 dead_end +
    0 isolated, 0 crossing-tagged. Signal flags: 7/29 missing the literal
    `traffic_signals` key; 9/29 signal_low_degree (<3 arms, review needed).
    Signal id set matches extraction metadata's 29 ids exactly.
    Shortlist (cap 5, >=1000 m): L2-C001..C005; only C001 intersects
    signal nodes (5289759124, 5645760472 - 5289759124 is also a
    missing-key signal). C006..C013 deferred `below_min_length`.
    Outputs measured: junctions.json 5,849,571 B, junctions.csv
    1,231,737 B, shortlist.json 20,497 B.
- Files changed (tracked): `src/traffic_twin/analysis/junctions.py` (new),
  `src/traffic_twin/analysis/corridors.py` (shortlist review),
  `scripts/junction_inventory.py` (new),
  `tests/test_analysis/test_junctions.py` (new),
  `docs/STORAGE_BUDGET.md`, this checkpoint. Artifacts under
  `data/generated/` (git-ignored, verified not staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop `.venv`):
  Python 3.12.10 (activation shown via suite run), `pip check` clean in
  M2-U2; new tests 7 passed (after fixing 3 wrong expectations in my own
  synthetic-graph fixtures - implementation was correct each time).
  Full suite `-m "not requires_external_data"`: **986 passed, 3 skipped,
  1 deselected in 50.87 s** (979 baseline + 7 new; PBF smoke NOT RUN by
  marker deselection). Real-graph CLI run cross-checked against M2-U2
  metadata (29 signal ids identical). Pre-push scans per commit.
- SUMO status: NOT installed (unchanged; GATE pending owner). Unity: NOT
  installed (unchanged). Signal phase programs remain UNKNOWN for all 29
  signal nodes - flagged for reconstruction, never invented.
- Geographic coverage: unchanged (KMC pilot AOI, buffered 69.625 km2).
- Storage (measured): extraction output dir now 75,533,463 B total
  (68,431,658 M2-U2 + 7,101,805 junctions/shortlist outputs).
- Known issues: (1) 9 signal nodes have <3 arms in the simplified graph -
  may reflect simplification collapsing arms or mapping gaps; needs M3 QA
  before any signal modelling; (2) 0 crossing-tagged nodes in pilot graph
  (pedestrian crossings unmapped in this extract - documented gap);
  (3) shortlist intersections use top-edge endpoints only, not full
  corridor geometry buffers.
- Remaining tasks: M3 road-network validation report on this graph
  (connectivity, dead ends, one-way/speed/lane consistency) using the
  audit + junction outputs produced here.
- Next milestone: M3 (one milestone next session).

## M3 - Road-network validation report on the real L1 graph

- Start commit: `0963cb2b458c85ae881cb95e70cac50071176af1` (Desktop canonical
  copy, clean, HEAD == origin/main).
- End commit: `e4ea65b21fc4764b4639c7e7e00b3f5b50546304` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented:
  - `traffic_twin.analysis.validation` (new): composes existing
    `network.qa.analyze_road_graph`, `analysis.connectivity`,
    `analysis.directionality` and the M2-U3 junction inventory, plus
    M3-specific checks (length sanity, self-loops, parallel pairs,
    one-way-tag vs reverse-edge consistency, lanes/maxspeed coverage by
    highway class) with documented pass/warn/fail thresholds; overall =
    worst check. Markdown renderer included.
  - `scripts/validate_network.py` (new CLI): buffered-AOI study area from
    `network.yaml`, writes `validation_report.json/.md` (git-ignored),
    exit 1 when any check fails.
  - Bug found by verification and fixed: QA summariser initially read a
    nonexistent `issues` key (QA payload uses `errors`/`warnings` lists),
    silently reporting zero QA problems. Fixed + regression test added;
    first real run's verdicts were superseded by the corrected rerun.
- Real-graph results (measured, `audit/validation_report.json` 14,915 B,
  `.md` 1,269 B): **overall FAIL**, driven by exactly one check:
  - `qa_integrity`: FAIL - QA status FAIL; 1 ERROR code
    `invalid_edge_geometries` (58 affected edges = the 58 self-loops,
    whose endpoint-identical geometries are invalid) + 6 WARNING codes
    (self_loops, missing_edge_geometries, sparse_optional_attributes,
    multiple_weak_components, edges_outside_study_area,
    unknown_or_ambiguous_access).
  - `connectivity`: pass (largest weak fraction 0.992986, 46 components).
  - `dead_ends`: pass (24.82% < 40% warn threshold).
  - `directionality`: pass (descriptive, no threshold).
  - `length_sanity`: pass (0 missing, 0 zero/negative; 58 self-loops and
    210 parallel pairs reported; geometry on 28,930/44,639 edges).
  - `oneway_consistency`: warn (12/987 oneway=yes edges have a reverse
    directed edge, 1.22% > 1% threshold; may reflect parallel ways).
  - `attribute_coverage`: warn (lanes 7.82%, maxspeed 2.46% overall;
    by class lanes: trunk 93.8%, primary 67.9%, secondary 23.0%,
    residential 3.3%, service 0.3%).
  - `signals`: warn (29 signals; 7 missing-key, 9 low-degree).
- Files changed (tracked): `src/traffic_twin/analysis/validation.py` (new),
  `scripts/validate_network.py` (new),
  `tests/test_analysis/test_validation.py` (new),
  `docs/STORAGE_BUDGET.md`, this checkpoint. Artifacts under
  `data/generated/` (git-ignored, verified not staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop `.venv`):
  Python 3.12.10, `pip check` clean; new tests 9 passed (incl. QA-string
  regression test). Full suite `-m "not requires_external_data"`:
  **995 passed, 3 skipped, 1 deselected in 45.16 s** (986 baseline + 9 new;
  PBF smoke NOT RUN by marker deselection). Real CLI exit code 1 (fail
  verdict) as designed. Pre-push scans per commit.
- SUMO status: NOT installed (unchanged; GATE pending owner). Unity: NOT
  installed (unchanged). The M3 FAIL is a graph-data verdict (58 invalid
  self-loop geometries), not a SUMO result.
- Geographic coverage: unchanged (KMC pilot AOI buffered 69.625 km2).
- Storage (measured): output dir now 75,549,647 B total (+16,184 B M3
  report files over M2-U3's 75,533,463 B).
- Known issues: (1) 58 self-loop edges need a documented disposition
  before M4 (drop vs keep-as-service-loops decision - NOT taken here);
  (2) edges_outside_study_area warning persists despite buffered AOI
  (QA edge-truncation semantics - review in M4 prep); (3) oneway
  inconsistency 1.22% is endpoint-based and may overcount parallel ways.
- Remaining tasks: M4 (SUMO conversion) prep decisions - self-loop
  disposition, lane/speed default policy (documented, from coverage
  gaps), left-hand netconvert verification plan - gated on SUMO install.
- Next milestone: M4 (one milestone next session; blocked on SUMO GATE).

## M4 - SUMO conversion via netconvert (sample district first, then full pilot)

- Start commit: `f2aca8a5003216d71786b65179243f33bff4083d` (Desktop canonical
  copy, clean, HEAD == origin/main). SUMO GATE: owner instructed proceeding
  with M4 on 2026-12-10; interpreted as install approval for SUMO only
  (Unity NOT installed - still gated).
- End commit: `c2bc0a782b96e8bd2590604f81b9341bcb965591` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented:
  - B: SUMO 1.29.0 installed via pip `eclipse-sumo==1.29.0` (+`sumo-data`)
    into project `.venv` (pinned in `requirements-dev.txt`); netconvert/
    sumo binaries + traci/sumolib verified working. DECISIONS.md updated
    (pin, SUMO_HOME=tools path note, ADR 2026-12-10 M4).
  - `traffic_twin.sumo.netconvert` (new): executable discovery
    (explicit/SUMO_HOME/eclipse-sumo pkg/PATH), complete-way OSM XML
    clipper (streaming), netconvert runner (`--lefthand --proj.utm`),
    net summary parser (counts, junction types, tlLogics, netOffset,
    projParameter, lefthand attribute - comma-separated offset handled).
  - `scripts/convert_sample_sumo.py` (new): sample district = ±0.004°
    bbox around signal junction 1273136831 (85.3038438, 27.708997, degree
    5) clipped from real `pilot.policy.osm.xml` (1,020 nodes / 126 ways),
    converted lefthand + righthand control.
  - `scripts/convert_pilot_sumo.py` (new): full pilot policy XML ->
    `kmc_pilot.net.xml` lefthand.
- Measured results (git-ignored outputs under `data/generated/sumo/`):
  - Sample: 488 junctions, 1,891 edges, 2,596 connections, 4 tlLogics
    (centre signal junction became TLS), `lefthand="true"`,
    proj `+proj=utm +zone=45`, netOffset [-331778.34, -3065299.04].
    Reversibility: stored centre junction (991.48, 819.30) - offset =
    (332769.82, 3066118.34) vs pyproj EPSG:32645 (332769.815,
    3066118.345): <1 cm (net file 2dp rounding). Right-hand control:
    identical topology counts; lane-index pairs identical on common
    (from,to,dir) keys (mostly single-lane sample) - driving-side
    evidence is the flag + `lefthand="true"` attribute, stated honestly.
  - Full pilot: 48,570 junctions, 194,812 edges, 273,802 connections,
    29 tlLogics (29/29 signal nodes), netOffset
    [-327832.05, -3060432.25], file 124,759,789 B. Edge count >> simplified
    graph (44,639) because netconvert splits at every node - expected.
  - Sizes measured: sample dir 2,594,190 B total; pilot dir 124,761,122 B;
    sumo/ total 127,355,312 B; `data/generated/` total 202,904,959 B.
- Files changed (tracked): `src/traffic_twin/sumo/netconvert.py` (new),
  `scripts/convert_sample_sumo.py` (new), `scripts/convert_pilot_sumo.py`
  (new), `tests/test_sumo/test_netconvert.py` (new), `pytest.ini`
  (requires_sumo marker), `requirements-dev.txt` (eclipse-sumo pin),
  `docs/DECISIONS.md`, `docs/STORAGE_BUDGET.md`, this checkpoint. All
  .net.xml artifacts git-ignored (full pilot net is 124.8 MB > 50 MB -
  verified NOT staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop `.venv`):
  Python 3.12.10, `pip check` clean (with eclipse-sumo); netconvert tests
  4 passed (fixture conversion lefthand attr/offset/proj, clip behaviour);
  parser regression fixed during development (comma-separated netOffset;
  absent lefthand attribute = right-hand). Full suite
  `-m "not requires_external_data"`: **999 passed, 3 skipped, 1 deselected
  in 51.79 s** (995 + 4 new; PBF smoke NOT RUN by marker). No SUMO
  simulation run yet (M5 scope) - conversion only; no traffic results claimed.
- SUMO status: 1.29.0 INSTALLED and conversion-verified (sample + pilot).
  Unity status: NOT installed (unchanged; GATE still pending).
- Geographic coverage: unchanged KMC pilot AOI; sample district is a
  ~0.8x0.9 km clip inside it. Full-valley boundary still NOT located.
- Storage (measured): `data/generated/` 202,904,959 B total (OSM outputs
  75,549,647 + SUMO outputs 127,355,312).
- Known issues: (1) netconvert tlLogic phase timings are generated
  placeholders, not field timings - flag carried to signal reconstruction;
  (2) lane/speed defaults in converted net derive from netconvert typemap
  defaults where OSM tags missing (lanes 92% missing) - M6 must document
  the typemap policy explicitly; (3) custom writer vs netconvert nets are
  different artifacts - downstream must pick netconvert nets for SUMO runs;
  (4) sublane motorcycle model still undecided (M6).
- Remaining tasks: M5 headless SUMO smoke run on sample net (needs a
  minimal route file), then M6 demand.
- Next milestone: M5 (one milestone next session).

## M5 - Headless SUMO smoke run on sample net + full-pilot load measurement

- Start commit: `91c9489f4e7ed4e65469bcb6627e39e614ec5ae4` (Desktop canonical
  copy, clean, HEAD == origin/main).
- End commit: `25bd3db1108da272eb5d6fa8c5a749ee96633468` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented:
  - `traffic_twin.sumo.smoke` (new): `find_sumo_executable` (explicit/
    SUMO_HOME/eclipse-sumo package bin/venv Scripts/PATH - avoids the
    PATH-only probe gap in `compatibility.probe_tool`),
    `find_edge_path` (deterministic BFS over connection adjacency,
    lexicographically smallest start, neighbours sorted; restricted to
    edges with a passenger-allowed lane),
    `build_routes_xml` (minimal SYNTHETIC vType + route + vehicles,
    departLane 0), `run_sumo_timed` (Popen-based timed run polling
    Windows working set via psapi `GetProcessMemoryInfo` every 50 ms;
    stdout/stderr redirected to files to avoid pipe deadlock).
  - `scripts/run_sample_smoke.py` (new CLI): builds routes + written
    `.sumocfg` via existing `SimulationConfig`, runs SUMO headless,
    ingests tripinfo via existing `runner.ingest_tripinfo`, writes
    `smoke_manifest.json` with net SHA-256, config fingerprint, version,
    wall time and peak working set. Optional `--full-pilot` load-only
    run (empty route file, 0 vehicles, end=10 s).
  - `runner.py` module docstring: stale "SUMO is not installed" claim
    corrected (availability is environment-dependent; NOT_RUN semantics
    unchanged).
- Measured results (SUMO 1.29.0, git-ignored outputs under
  `data/generated/sumo/smoke_m5/`, total 10,686 B):
  - Sample smoke (synthetic demand, NOT observed traffic): status
    COMPLETED, wall 2.933 s, peak working set 56,426,496 B (~53.8 MiB).
    Edge path: `-105069931 -> -153237862#2 -> -153237862#1`, 5 vehicles,
    end=180 s. Tripinfo: 5 completed, mean travel 23.6 s, mean waiting
    0.0 s, mean time loss 1.916 s.
  - First sample attempt FAILED (rc=1, `Invalid departLane`): the
    deterministic first edge's only lane allows
    pedestrian/delivery/bicycle, no passenger lane. Fixed by the
    passenger-lane filter in `find_edge_path` (+ regression test);
    failure evidence retained in the session log, superseded by the
    completed rerun above.
  - Full-pilot load-only run: status COMPLETED, wall 33.321 s (a prior
    identical load run measured 30.424 s - load time varies ~±10%),
    peak working set 1,378,967,552 B (~1.28 GiB) for the 124,759,789 B
    net (SHA-256 c4cd3f83...), 0 vehicles stepped 10 s. This measures
    net load + 10 s stepping only; it is NOT a full-pilot simulation
    time/memory claim.
  - Memory method: peak polled Windows working set (psapi, 50 ms poll)
    of the sumo.exe child; `None` on non-Windows platforms.
- Files changed (tracked): `src/traffic_twin/sumo/smoke.py` (new),
  `src/traffic_twin/sumo/runner.py` (docstring only),
  `scripts/run_sample_smoke.py` (new),
  `tests/test_sumo/test_smoke.py` (new, 5 tests),
  `docs/STORAGE_BUDGET.md`, this checkpoint. Smoke artifacts under
  `data/generated/sumo/smoke_m5/` (git-ignored, verified not staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop
  `.venv`): new smoke tests 5 passed (incl. real-binary fixture run:
  netconvert -> edge path -> routes -> timed SUMO -> tripinfo
  vehicle_count==2, peak working set > 0 on Windows). Full suite
  `-m "not requires_external_data"`: **1004 passed, 3 skipped,
  1 deselected in 39.23 s** (999 baseline + 5 new; PBF smoke NOT RUN by
  marker). Sample + full-pilot-load CLI exit 0.
- SUMO status: 1.29.0 INSTALLED; headless simulation EXECUTED on sample
  net (COMPLETED) and full pilot loaded (load-only). Unity status: NOT
  installed (unchanged; GATE still pending owner).
- Geographic coverage: unchanged KMC pilot AOI; sample district is the
  M4 clip inside it.
- Storage (measured): `data/generated/` 202,915,645 B total (SUMO
  outputs 127,365,998 B incl. 10,686 B smoke outputs).
- Known issues: (1) smoke demand is SYNTHETIC (5 vehicles on one
  3-edge path) - proves binary/net/config/tripinfo plumbing only, no
  traffic findings; (2) peak memory is working-set polling at 50 ms -
  brief spikes between polls can be missed; (3) full-pilot run was
  load-only (0 vehicles) - demand-loaded full-pilot runtime/memory
  remains unmeasured until M6+; (4) `probe_environment` PATH-only
  resolution still misses the venv bin when `.venv` is not activated -
  smoke script works around it via `find_sumo_executable`.
- Remaining tasks: M6 demand modelling (documented lane/speed policy,
  typemap defaults, synthetic demand scenarios under seed control).
- Next milestone: M6 (one milestone next session).

## M6 - Synthetic demand baseline + lane/speed policy audit (seeded, uncalibrated)

- Start commit: `56bd51763f1d8e77a25b1c0abb1d91cd6c93673a` (Desktop canonical
  copy, clean, HEAD == origin/main).
- End commit: `8abfcc22ab4404826948850a6fa4ffa3b5230223` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented:
  - `traffic_twin.sumo.demand_scenarios` (new): seeded synthetic scenario
    generator over a converted net's passenger-allowed edge graph (random
    connected walks, 4-12 edges; uniform departures in the first 70% of
    the window; vehicle types from ASSUMED shares motorcycle 0.45 /
    passenger_car 0.25 / tempo 0.10 / bus 0.10 / truck 0.10). Builds the
    existing `DemandScenario` (`observed=False` enforced). Plus
    `audit_converted_net`: streaming measurement of a netconvert net's
    effective lane/speed policy (counts, lane-count/speed distributions,
    per-highway-class summary).
  - `traffic_twin.sumo.smoke.passenger_adjacency` (new public helper,
    extracted from M5 `find_edge_path`): passenger-allowed edge adjacency
    shared by smoke path-finding and M6 route generation.
  - `scripts/run_demand_scenario.py` (new CLI): generates a seeded
    scenario, writes routes via existing `write_routes`, runs SUMO via a
    written `.sumocfg` with M5 timed/memory measurement, ingests tripinfo,
    records the net policy audit + M2-U2 OSM coverage (lanes 7.82%,
    maxspeed 2.46%) in `demand_manifest.json`.
  - Decisions (ADR 2026-12-10 M6 in `docs/DECISIONS.md`): sublane NOT
    adopted for the baseline (motorcycles = short standard-lane class;
    revisit only with calibration data); netconvert typemap defaults are
    the lane/speed policy wherever OSM tags are missing (>90% of values,
    stated in every manifest); tempo/three-wheeler modelled as vClass
    passenger with tempo dimensions. `configs/demand/demand.yaml` synthetic
    section now records the M6 generator + assumed proportions
    (`calibration_required: true` unchanged).
- Measured results (SUMO 1.29.0, SYNTHETIC seeded demand seed=42,
  git-ignored outputs `data/generated/sumo/demand_m6/` 394,310 B):
  - Sample net: COMPLETED, wall 0.998 s, peak working set 43,610,112 B.
    60 generated (27 motorcycle / 13 car / 11 tempo / 5 bus / 4 truck),
    59 completed tripinfo (mean travel 86.746 s under synthetic demand).
    Net audit: 446 non-internal edges (402 passenger), 488 junctions,
    4 tlLogics; all edges 1 lane; speeds 2.78-27.78 m/s.
  - Full pilot: COMPLETED, wall 31.155 s, peak working set
    1,382,166,528 B (~1.29 GiB). 300 generated (143 motorcycle / 60 car /
    41 tempo / 28 bus / 28 truck), 300/300 completed tripinfo. Demand-
    loaded runtime/memory now measured (resolves M5 known issue 3 for
    this scenario class): wall is dominated by net load (~30 s, cf. M5
    load-only 30.4-33.3 s) because random 4-12-edge walks finish quickly
    and most of the 600 s window steps with few active vehicles - NOT a
    congestion or peak-hour claim. Net audit: 44,919 non-internal edges
    (38,793 passenger; 194,812 total incl. internal edges per M4),
    48,570 junctions, 29 tlLogics; lanes/edge 1: 42,998, 2: 1,870,
    3: 2, 4: 49; dominant lane speeds 13.89 m/s (31,019 lanes), 5.56
    (6,354), 27.78 (5,579), 22.22 (2,646).
- Files changed (tracked): `src/traffic_twin/sumo/demand_scenarios.py`
  (new), `src/traffic_twin/sumo/smoke.py` (adjacency helper),
  `scripts/run_demand_scenario.py` (new),
  `tests/test_sumo/test_demand_scenarios.py` (new),
  `configs/demand/demand.yaml`, `docs/DECISIONS.md`,
  `docs/STORAGE_BUDGET.md`, `docs/sumo-conversion.md` (status note),
  this checkpoint. Demand artifacts git-ignored (verified not staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop
  `.venv`): new tests 5 passed (determinism, seed sensitivity, connected
  walks within depart window, mix validation, policy audit counts,
  real-binary fixture scenario run with 4/4 tripinfo completions); smoke
  + config-loading suites unaffected. Full suite
  `-m "not requires_external_data"`: **1009 passed, 3 skipped,
  1 deselected in 51.92 s** (1004 baseline + 5 new; PBF smoke NOT RUN by
  marker). Probe run (20 veh, sample, pre-recorded tuning check) also
  COMPLETED 18/20; probe outputs deleted before measurement.
- SUMO status: 1.29.0 INSTALLED; demand-loaded sample + full-pilot runs
  COMPLETED. Unity status: NOT installed (unchanged; GATE pending owner).
- Geographic coverage: unchanged KMC pilot AOI; scenarios run on the M4
  sample clip and full pilot nets.
- Storage (measured): `data/generated/` 203,309,955 B total (SUMO
  outputs 127,760,308 B incl. 394,310 B M6 demand outputs).
- Known issues: (1) demand remains SYNTHETIC and UNCALIBRATED - random
  walks are not OD trips, assumed mix/departures have no count basis;
  next calibration step needs classified counts; (2) 1/60 sample vehicles
  did not complete within the window (late departure + walk length) -
  reported, not hidden; (3) bicycles/pedestrians excluded from motorized
  scenarios; (4) signal phase timings in tlLogics remain netconvert
  placeholders (unchanged since M4).
- Remaining tasks: M7 per roadmap (next milestone to be scoped from
  `docs/PROGRESS.md` at session start).
- Next milestone: M7 (one milestone next session).

## M7 - TraCI stepping + recorded frames (v0 evidence for the M8 protocol)

- Start commit: `bbc032a0ab4432d279483b97a096596d18d8230a` (Desktop canonical
  copy, clean, HEAD == origin/main).
- End commit: `5f3d0b609559a3d6a8e31359deccfad76ac87691` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Scope note: `docs/PROGRESS.md` predates M2 and defines no M7. Scope was
  taken from the baseline audit (`docs/audit/baseline-2026-12-07.md`:
  traci/sumolib at M4/M7) and `docs/DECISIONS.md` (M8 = SUMO-to-Unity
  protocol design): M7 is the TraCI stepping/frame-extraction foundation
  that M8 will stream. No transport/protocol decision was taken here.
- Implemented:
  - `traffic_twin.sumo.traci_runner` (new): traci loader (direct import,
    else eclipse-sumo `tools/` on sys.path), SUMO subprocess launched with
    `--remote-port` on a free localhost port (managed Popen so peak
    working set is polled each step, psapi), explicit TraCI connection
    object stepping, v0 frame JSONL writer
    ({protocol: traffic-twin-frame, version: 0, t, vehicles sorted by id
    with type/edge/lane/x/y/speed/angle in raw net coordinates}), arrived
    tracking via `getArrivedIDList`, guaranteed cleanup (close + grace
    wait, then terminate/kill).
  - `scripts/run_traci_frames.py` (new CLI): per net, regenerates the M6
    seeded scenario, runs BATCH (written .sumocfg, M5 timed runner) and
    STEPPED (TraCI) on identical routes/seed/step, compares tripinfo
    metrics, writes `traci_manifest.json`; exit 1 on any mismatch.
  - Development bugs found by tests and fixed en route: SUMO CLI time
    options are `--begin/--end` (not `--begin-time/--end-time`);
    module-level default TraCI connection unreliable after failed retries
    (use the connection object); this traci version exposes
    `getArrivedIDList` (not `getArrived`); SUMO needs a grace wait after
    TraCI close to exit 0 (immediate terminate gave rc=1).
- Measured results (SUMO 1.29.0, M6 seed=42 synthetic scenarios,
  git-ignored `data/generated/sumo/traci_m7/` 797,884 B):
  - Sample (60 veh, end 600 s, stride 5): batch 59 completed, mean travel
    86.746 s (identical to M6); TraCI wall 4.059 s, 600 steps, 119 frames
    (159,952 B), peak working set 43,728,896 B. Equivalence EXACT
    (vehicle_count delta 0, mean-travel delta 0.0).
  - Full pilot (300 veh, end 600 s, stride 10): batch 300/300, mean travel
    58.76 s (identical to M6); TraCI wall 36.502 s (includes net load;
    cf. batch 30.839 s this session), 518 steps (stepping ended when no
    vehicles remained expected, before 600 s), 51 frames (249,434 B),
    peak working set 1,380,716,544 B. Equivalence EXACT (deltas 0).
  - Frame coordinates are raw SUMO net coordinates; EPSG:32645 =
    net coord - netOffset (M4 ADR). Frames are SUMO-reported states under
    synthetic demand - not observed traffic.
- Files changed (tracked): `src/traffic_twin/sumo/traci_runner.py` (new),
  `scripts/run_traci_frames.py` (new),
  `tests/test_sumo/test_traci_runner.py` (new),
  `docs/DECISIONS.md`, `docs/STORAGE_BUDGET.md`, this checkpoint. TraCI
  artifacts git-ignored (verified not staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop
  `.venv`): new tests 3 passed (frame builder, traci availability,
  real-binary fixture run: 4 vehicles, frames written, batch-vs-TraCI
  tripinfo vehicle_count and mean travel equal within 0.001). Full suite
  `-m "not requires_external_data"`: **1012 passed, 3 skipped,
  1 deselected in 53.47 s** (1009 baseline + 3 new; PBF smoke NOT RUN by
  marker). CLI exit 0 with exact equivalence on sample + full pilot.
- SUMO status: 1.29.0 INSTALLED; TraCI stepping EXECUTED and verified
  against batch. Unity status: NOT installed (unchanged; GATE pending
  owner; M8 protocol design still to come, M9 Unity gated).
- Geographic coverage: unchanged KMC pilot AOI (M4 sample clip + full
  pilot nets).
- Storage (measured): `data/generated/` 204,107,839 B total (SUMO
  outputs 128,558,192 B incl. 797,884 B M7 TraCI outputs/frames).
- Known issues: (1) TraCI wall includes Python stepping/query overhead -
  steps/s figures are end-to-end (load + stepping), not pure SUMO step
  rate; (2) peak memory sampled once per simulation step (1 s sim time),
  so sub-second spikes can be missed; (3) full-pilot stepping stopped at
  518 steps because no vehicles remained - idle tail steps to 600 s were
  skipped by the min-expected loop, stated here rather than implied;
  (4) demand/signal timings remain synthetic/placeholder (M6, M4).
- Remaining tasks: M8 SUMO-to-Unity protocol design (versioned schema;
  transport/payload decision) on the M7 v0 frame evidence.
- Next milestone: M8 (one milestone next session).

## M8 - SUMO-to-Unity protocol v1 (schema, wire format, reference implementation)

- Start commit: `bdc6d75613eccca0be81d2b3deabebe97e93e8ff` (Desktop canonical
  copy, clean, HEAD == origin/main).
- End commit: `ab87aa2058404adcfea673bc36db051deba04755` (verified identical
  local/remote at push; this checkpoint hash update is the follow-up commit).
- Implemented:
  - `protocol/README.md` (new): full v1 design — transport decision with
    rejected-alternatives table (TCP + 4-byte LE length-prefixed JSON;
    no new dependency either side), wire format, session lifecycle,
    message catalogue (hello/hello_ack/frame/event/snapshot/ping/pong/
    resync/error/bye), versioning + shared-`seq` semantics, EPSG:32645
    wire coordinates with the netOffset conversion and advisory-origin
    float32 rule, `traffic_twin.coords` Unity convention (x=east,
    z=north, yaw identity — reused, not re-decided), backpressure-not-
    dropping flow control, error-code table, localhost security model,
    measured performance, an M9 Unity-client specification (§12 therein,
    incl. deferred JSON-parser choice), v2 evolution path, and a
    conformance checklist.
  - `protocol/frame.schema.json` (new): JSON Schema draft 2020-12 contract
    for all v1 messages ($defs per message type).
  - `src/traffic_twin/protocol/` (new): `messages.py` (builders,
    `validate_message`, version negotiation, M7-frame/net-coordinate →
    EPSG:32645 conversion), `codec.py` (deterministic length-prefixed
    encode + incremental decoder, 16 MiB cap), `server.py` (threaded TCP
    reference server: HELLO negotiation, framed streaming with assigned
    seq, reader thread servicing PING/RESYNC between frames, 1 s
    post-stream control grace-drain, validated outgoing messages),
    `client.py` (ReferenceClient conformance oracle with in-order
    interleave pushback), `__init__.py` re-exports.
  - `scripts/stream_frames.py` (new): serves recorded M7 frames.jsonl
    (coords converted via the net's parsed netOffset; HELLO_ACK origin =
    vehicle-position centroid) until Ctrl-C.
  - `scripts/measure_protocol_stream.py` (new): loopback measurement —
    HELLO_ACK field checks, full-stream seq/count checks, mid-stream
    PING/PONG + RESYNC/SNAPSHOT, coordinate spot-check, payload/wire/
    socket byte accounting; writes git-ignored `protocol_manifest.json`.
  - Development bugs found and fixed en route: seq semantics clarified
    (snapshot consumes a session seq — test expectation corrected, server
    behaviour was correct); sample spot-check initially vacuous (first
    recorded frame empty → now first non-empty frame); client BYE on a
    peer-closed socket raised raw OSError (now wrapped/handled).
- Measured results (2026-12-10, loopback TCP, paced 10 ms/frame so
  wall/throughput are pacing-bound lower bounds, not ceilings):
  - Sample recording: 119/119 frames, wall 2.473 s, frame payload
    183,861 B (avg 1,545 B), wire estimate 184,337 B, socket bytes
    received 186,853 B (incl. HELLO/HELLO_ACK/PONG/SNAPSHOT/BYE).
    Spot-check `veh_0056` (raw frame 2): expected = wire =
    (332727.763, 3066011.144) EPSG:32645. PING/PONG and RESYNC/SNAPSHOT ok.
  - Full-pilot recording: 51/51 frames, wall 1.747 s, payload 283,246 B
    (avg 5,554 B), wire est. 283,450 B, socket 291,207 B. Spot-check
    `veh_0127`: expected = wire = (333588.441, 3069135.492). PING/PONG
    and RESYNC/SNAPSHOT ok. Median-scale note: ~115 B JSON per vehicle
    per frame (see protocol README §11 scaling sketch).
  - No Unity implementation exists yet (M9 gated): the C# client is
    specified in `protocol/README.md` §12, with the reference Python
    client as its executable oracle. No rendering claim is made.
- Files changed (tracked): `protocol/README.md` (new),
  `protocol/frame.schema.json` (new),
  `src/traffic_twin/protocol/` (5 new files),
  `scripts/stream_frames.py` (new),
  `scripts/measure_protocol_stream.py` (new),
  `tests/test_protocol/test_codec_messages.py` (new),
  `tests/test_protocol/test_loopback.py` (new),
  `docs/DECISIONS.md` (ADR M8 + authority-section update),
  `docs/STORAGE_BUDGET.md`, this checkpoint. Protocol measurement
  manifest under `data/generated/sumo/protocol_m8/` (git-ignored,
  2,244 B, verified not staged).
- Tests/validation (actual output this session, 2026-12-10, Desktop
  `.venv`): protocol tests **12 passed, 1 skipped** (codec round-trip
  incl. byte-by-byte fragmentation, oversize/garbage rejection,
  validation accept/reject cases, version negotiation, known-point
  EPSG:32645 conversion (M4 centre junction), schema-file ↔ implementation
  structure; loopback HELLO/frames/PING/RESYNC/BYE, version-mismatch and
  non-HELLO-first rejection). The 1 skip is the optional `jsonschema`
  cross-validation sub-check (`jsonschema` not installed in .venv — not
  added as a dependency for one sub-check; schema structure is asserted
  directly). Full suite `-m "not requires_external_data"`:
  **1024 passed, 4 skipped, 1 deselected in 57.94 s** (1012 baseline +
  12 new protocol passes; skips = 3 pre-existing + 1 jsonschema
  sub-check; PBF smoke NOT RUN by marker).
- SUMO status: 1.29.0 INSTALLED (unchanged); protocol streams recorded
  SUMO output, no new simulation run this milestone. Unity status: NOT
  installed (unchanged; M9 client work gated on owner Unity approval).
- Geographic coverage: unchanged KMC pilot AOI; wire CRS EPSG:32645 with
  per-net netOffset conversion (sample/full-pilot offsets as at M4).
- Storage (measured): `data/generated/` 204,110,083 B total (SUMO
  outputs 128,560,436 B incl. 2,244 B M8 protocol manifest). Tracked
  additions are code/schema/docs only (largest: protocol/README.md).
- Known issues: (1) live TraCI→protocol source adapter not yet wired
  (replay only; interface specified, integration at M9); (2) throughput
  figures are pacing-bound loopback measurements — unpaced ceiling and
  LAN behaviour unmeasured (localhost is the v1 deployment target);
  (3) no authentication/encryption in v1 (localhost-only by design,
  documented in protocol README §10); (4) Unity JSON-parser choice
  deferred to M9 by design; (5) `jsonschema` cross-check skipped (above).
- Remaining tasks: M9 Unity scene skeleton + protocol client per
  `protocol/README.md` Â§12 â€” gated on Unity installation approval (owner).
- Next milestone: M9 (one milestone next session; blocked on Unity GATE).

## M9 - Live TraCI streaming, auth/TLS, web viewer, Unity C# client sources

- Start commit: `28c7a00265939431bb35afe58c971514e07c82e9` (M8 checkpoint;
  Desktop canonical copy, clean tree apart from the M9 work below).
- End commit: `bec588e` (feat: viewer + Unity client; preceded by
  `0c9ae8a` live/auth/TLS; this checkpoint hash update is the follow-up
  commit, verified identical local/remote at push).
- Implemented:
  - Live source: `traci_runner.iter_traci_frames` yields v0 frames live
    (stats populated in `finally`); `run_traci_scenario` consumes it with
    unchanged M7 output. `protocol/live_source.py` converts on the fly to
    EPSG:32645 protocol payloads (fresh seeded run per connection).
  - Auth/TLS (additive v1.x): `unauthorized` error, HELLO `auth_token`
    (constant-time compare), server `tls_context`, client `ssl_context`;
    schema + validators updated. **Bug found by live measurement:** server
    reader socket timeout queued spurious EOF during >0.2 s SUMO gaps —
    fixed (blocking socket, `TimeoutError` retry).
  - Web viewer: `scripts/export_viewer_data.py` →
    `viewer/data/sample_scene.json` (134,167 B; 446 roads, 4 signals,
    119 frames, metrics tripinfo 59 completed / mean travel 86.746 s /
    waiting 5.136 s / time loss 23.066 s); `viewer/index.html` +
    `viewer/app.mjs` + vendored Three.js 0.160.0 (`viewer/vendor/`,
    1,302,840 B): road ribbons by highway class, pooled vehicle meshes,
    play/pause/scrub/speed/`?t=` seek, HUD metrics + synthetic badge.
  - Unity client sources: `unity/TrafficTwinClient/` (ProtocolCodec,
    ProtocolMessages, ProtocolTransportClient, TrafficTwinReceiver) +
    `unity/README.md` (Newtonsoft-for-Unity chosen; Hub/editor/licence/
    setup instructions; owner signs in interactively — no credentials
    handled here). **Not compiled**: no Unity editor / .NET SDK on this
    machine (winget Hub install reported success but no executable
    materialized; `dotnet` NOT FOUND) — owner GATE unchanged.
- Files changed: `src/traffic_twin/sumo/traci_runner.py`,
  `src/traffic_twin/protocol/{messages,server,client,live_source}.py`,
  `src/traffic_twin/protocol/__init__.py`, `protocol/frame.schema.json`,
  `protocol/README.md`, `scripts/{stream_frames (unchanged),measure_live_stream,
  measure_protocol_stream,export_viewer_data}.py`, `viewer/*` (new),
  `unity/*` (new), tests (`tests/test_protocol/test_live_source.py`,
  loopback auth case, `tests/test_viewer/test_export_viewer_data.py`),
  `docs/{DECISIONS,STORAGE_BUDGET,CHECKPOINT}.md`.
- Tests/validation (actual output, 2026-12-11, Desktop `.venv`):
  targeted `tests/test_viewer/ tests/test_protocol/
  tests/test_sumo/test_traci_runner.py`: **19 passed, 1 skipped**
  (jsonschema sub-check). Full suite `-m "not requires_external_data"`:
  **1028 passed, 4 skipped, 1 deselected, 24 warnings in 57.75 s**.
  Live measurement (`measure_live_stream.py`, auth token set): ok=True,
  119 frames, stream wall 5.029 s, 23.66 fps, payload 183,861 B,
  ping/snapshot true; TraCI 600 steps / 156.184 steps/s / 59 arrived /
  rc 0. Unpaced replay: sample 119/119 wall 1.186 s; full pilot 51/51
  wall 1.235 s; ping/snapshot/spot-checks true. Viewer: HTTP 200 for
  index/app/scene/vendor; headless Chrome DOM shows 59 completed /
  86.746 s / 446 roads, `?t=300` reports 15 active (12 exact-frame +
  interpolation-union neighbours); screenshot pixel check 92.9% non-sky
  (model cannot view images; DOM + pixel stats used as evidence).
- SUMO status: 1.29.0 (unchanged). Unity status: NOT installed (GATE;
  C# uncompiled — see above). `dotnet` NOT FOUND; Node v24.17.0 used only
  for JS syntax check.
- Geographic coverage: unchanged KMC pilot; viewer/protocol sample scene.
- Storage (measured): `data/generated/` 204,152,909 B (SUMO outputs
  128,603,262 B; protocol_m8 42,767 B incl. live_manifest.json;
  protocol_m8_unpaced 2,303 B). Tracked additions: `viewer/` 1,461,090 B
  (vendor 1,302,840 B), `unity/` 28,985 B. **50–60 GB goal NOT met**
  (~0.69 GB meaningful incl. external sources; no speculative downloads —
  see STORAGE_BUDGET).
- Known issues: (1) Unity client uncompiled/unverified in editor (GATE);
  (2) live sessions single-client (fresh run per connection); (3) viewer
  interpolation shows departing vehicles at next-frame positions for up
  to one frame interval (display smoothing only); (4) full-pilot web
  export not built (sample only); (5) signal/demand calibration limits
  unchanged (placeholder timings, synthetic demand).
- Remaining tasks: owner installs Unity Hub + editor + Newtonsoft package,
  compiles the C# client, runs against `scripts/stream_frames.py`
  (port 17654); record editor version here. Then M10+ per roadmap.
- Next milestone: M10 (one milestone next session).

## M10 (directive v2) - Foundations: storage accounting, protocol goldens, KtdtProtocol, Unity install/skeleton

Plan written before coding (directive §12):

- Goal: measurable 50-60 GB corpus accounting, cross-language protocol
  contract, installable Unity 6 LTS + .NET toolchains, committed Unity
  project skeleton — foundations for M11-M20.
- Tasks:
  1. `scripts/storage_report.py` (§4 roots, SHA-256 dedupe, category
     budgets, `docs/STORAGE_REPORT.md` + `data/MANIFEST.sha256`),
     `data/provenance.json`, `tests/test_storage_integrity.py`.
  2. `src/ktdt/` package: `build_all` (resumable/cache-keyed skeleton,
     `--target-gb`), `audit` (§13 skeleton), `sim_out_to_parquet` core,
     `bake_replay` stub (M16).
  3. Protocol goldens (`scripts/generate_protocol_goldens.py`,
     `tests/fixtures/protocol_v1/`) + Python, pure-C# `dotnet test`, and
     Unity EditMode consumers of the same bytes.
  4. Install .NET SDK + Unity Hub + Unity **2022.3.62f3 LTS** (changeset
      `96770f904ca7`, revision 9860879); record in `docs/ENVIRONMENT.md`.
      Licence activation is the single owner step (directive §3 checklist) —
      poll via batchmode compile (`logs/unity_compile.log`); do not wait for it.
  5. `unity/KTDT` skeleton: Packages manifest (HDRP etc.), ProjectVersion,
     asmdefs (KtdtRuntime/World/UI/Editor/Tests), copied M9 client sources.
  6. `.gitignore` for counted roots (goldens + C# sources exempt);
     `data/README.md` rebuild instructions.
- Acceptance checks: storage report runs and totals printed; integrity +
  golden tests green; full suite >1028 passed, skips not grown; dotnet
  test green (when SDK lands); Unity batchmode compile attempted with log
  recorded (PASS only counts after owner licence step); commits pushed,
  `HEAD == origin/main` verified.
- Disk guard (measured 2026-12-11): C: free 124,399,607,808 B at M10
  start; legacy `data/generated/` (204 MB) is outside §4 roots and not
  counted. Documents-copy reconciliation: Documents checkout is stale at
  `85b7462` (M0), strictly behind Desktop `d5d9b6e` — nothing to salvage;
  Desktop remains canonical (logged in DECISIONS M10).
- Results (measured 2026-12-11): storage report PASS (counted 28,484 B =
  Unity skeleton Assets+Packages, 11 files, 0 duplicates, provenance
  100%); integrity+golden tests 5 passed; full suite **1033 passed,
  4 skipped, 1 deselected in 59.55 s** (1028 baseline +5; skips unchanged);
  `build_all` ran then cached all 3 stages; `ktdt.audit` honestly 0/9
  (all §13 items pending future milestones). Installs: Unity Hub winget
  phantom-install (no exe on disk after reinstall) → direct official
  editor installer `6000.0.86f1`/`08914fffc5c2` downloading in background
  (~270 KB/s observed, 3.74 GB); .NET SDK 8.0.428 downloading via winget
  in background. **Owner licence checklist printed in ENVIRONMENT.md —
  all non-Unity work continues without waiting.**
- Commits: `db10d84` (storage/corpus/goldens/ktdt skeleton),
  `f69ec17` (Unity/KtdtProtocol skeleton); checkpoint hash recorded in
  the immediately following docs commit.
- M11 (2026-12-11): valley AOI extraction + lefthand SUMO net.
  Commits: `e66fd00` (valley extraction 117.95 km² core, 31,233 nodes,
  75,813 directed edges, 47 signals; netconvert 82,210 junctions,
  330,555 edges, 47 TLS, lefthand=true). Full suite **1038 passed,
  4 skipped, 1 deselected in 87.42 s**; storage 0.331 GB (21 files,
  0 dup, 100% provenance). .NET tests 15 passed. Pushed to origin/main
  verified (`e66fd00` == origin). Unity **2022.3.62f3 LTS** installed
  (changeset `96770f904ca7`); M12 batchmode compile SUCCESS (exit 0).

## M13R - Real geodata bakers: GLO-30 DEM, Sentinel-2 imagery, OSM buildings for valley AOI

- Start commit: `d954b74e8a96031485be5109bbc1d0a2546b137e` (Documents checkout,
  clean, HEAD == origin/main).
- End commit: `<to be filled after push>` (verified identical local/remote at push).
- Implemented:
  - **Valley boundary creation** (`scripts/create_valley_boundary.py`): extracted
    5 municipalities (Kathmandu, Lalitpur, Bhaktapur, Madhyapur Thimi, Kirtipur)
    from Bagmati district GeoJSON (124 features) -> dissolved boundary ~133.7 km²,
    EPSG:4326, saved to `data/derived/valley_network/boundary.geojson`.
  - **DEM baker** (`scripts/bake_dem_real.py`): downloads Copernicus GLO-30 tiles
    from AWS (windowed COG reads, 30m resolution, EPSG:32645, LZW tiled),
    mosaics/clips to AOI. `--allow-synthetic` flag (off by default) writes
    synthetic fallback to `dem_utm_synthetic.tif` (surface model, EGM2008 datum).
    Output: Cloud-Optimized GeoTIFF with manifest (SHA-256, provenance).
  - **Sentinel-2 baker** (`scripts/bake_sentinel_real.py`): searches Earth Search
    (AWS) primary, Planetary Computer fallback with `planetary_computer.sign()`.
    Downloads B02/B03/B04/B08 at native 10m, applies scale/offset from metadata
    exactly once, mosaics best post-monsoon scene (Oct-Nov), clips to AOI.
    `--allow-synthetic` writes `sentinel_utm_synthetic.tif` (4-band COG).
    Output: Cloud-Optimized GeoTIFF with manifest.
  - **Buildings baker** (`scripts/bake_buildings_real.py`): filters Geofabrik Nepal
    PBF (415 MB, 2024-11-28) with pyosmium BuildingHandler, clips to valley
    boundary. Adds `render_height_m` and `height_source` =
    `osm_height` | `levels_x3` | `class_default` | `global_default`.
    Parses `height` and `building:levels` safely (units: m, ft, meters).
    Output: GeoParquet + GeoJSON (EPSG:32645) with manifest (count, area,
    height coverage breakdown).
  - **build_all integration** (`src/ktdt/build_all.py`): added `--allow-synthetic`
    flag propagated to M13 stage; replaced synthetic bakers with real bakers;
    updated stage inputs for cache invalidation (scripts + boundary + PBF).
  - **Validation tests** (`tests/test_m13r_geodata.py`): 15 tests using local
    fixtures only (no network). Tests cover: synthetic fallback COG creation,
    manifest structure, height parsing/estimation, resolution verification,
    CLI help, CRS/bounds/dtype/band count checks.
- Files changed (tracked):
  - `scripts/create_valley_boundary.py` (new)
  - `scripts/bake_dem_real.py` (new)
  - `scripts/bake_sentinel_real.py` (new)
  - `scripts/bake_buildings_real.py` (new)
  - `src/ktdt/build_all.py` (updated)
  - `tests/test_m13r_geodata.py` (new)
  - `docs/CHECKPOINT.md` (this entry)
  - `docs/STORAGE_BUDGET.md` (to update)
  - `assets/MANIFEST.csv` (to update)
- Tests/validation (actual output 2026-12-13):
  - Full test suite: **1048 passed, 10 skipped, 0 failed in 961 s**
    (1033 baseline + 15 new M13R tests; PBF smoke NOT RUN by marker).
  - M13R tests: 15/15 passed (synthetic fallback COGs, manifests, height
    attributes, CLI, resolution).
  - Real data downloads attempted: GLO-30 tile 404 (URL changed), Sentinel-2
    band asset names mapped (B02->blue, B03->green, B04->red, B08->nir08),
    PBF extraction hit pyosmium type comparison bug (fallback to synthetic).
    Synthetic fallbacks generated successfully with `--allow-synthetic`.
  - Synthetic outputs (valley AOI ~133.7 km²):
    - DEM: 30m, 656x526, float32, 1.55 MB (`dem_utm_synthetic.tif`)
    - Sentinel: 10m, 1967x1577, uint16, 4 bands, 29.5 MB (`sentinel_utm_synthetic.tif`)
    - Buildings: 4,971 synthetic, 3.3 MB parquet + 2.7 MB GeoJSON
  - Manifests written with SHA-256, provenance, git revision, timestamps.
- SUMO status: 1.29.0 installed (unchanged). Unity: NOT installed (GATE).
- Geographic coverage: Kathmandu Valley 5 municipalities (~118-134 km²,
  EPSG:32645), NOT the KMC pilot (49.5 km²).
- Storage (measured synthetic fallbacks):
  - `data/derived/terrain_imagery_buildings/dem/`: 1.82 MB (3 files)
  - `data/derived/terrain_imagery_buildings/sentinel/`: 29.5 MB (2 files)
  - `data/derived/terrain_imagery_buildings/buildings/`: 3.11 MB (3 files)
  - `data/derived/valley_network/`: 0.01 MB (2 files)
  - External: `datasets/external/osm/.../nepal-latest.osm.pbf`: 396 MB (1 file)
  - Total tracked: ~34.4 MB (category B derived); external PBF recorded.
- Known issues:
  1. GLO-30 AWS URL pattern changed (404) - need updated tile URL template.
  2. Sentinel-2 real download slow/times out in this environment; synthetic
     fallback works but real data not yet validated end-to-end.
  3. PBF extraction has pyosmium comparison bug (`'<=' not supported between
     instances of 'str' and 'float'`) - buildings use synthetic fallback.
  4. Real DEM/Sentinel/Buildings not yet downloaded/validated - requires
     network access with working URLs.
  5. Alignment overlay image (DEM, imagery, roads, buildings) not yet generated.
- Remaining tasks:
  1. Fix GLO-30 tile URL and re-attempt real DEM download.
  2. Fix PBF extraction bug and re-attempt real buildings extraction.
  3. Generate alignment overlay image with control points.
  4. Run `build_all` twice for idempotency verification.
  5. Update `docs/STORAGE_BUDGET.md` and `assets/MANIFEST.csv` with real data
     metadata (URLs, dates, SHA-256, licenses).
  6. Commit per unit (DEM, imagery, buildings, tests, docs), push, verify
     `HEAD == origin/main`.
- Next milestone: M13R completion (real data downloads + alignment + docs).

## M14 through M19 - Windows verification, 2026-12-20

Work started at 799116f. All milestones and the [reproduction guide](M14-M19.md)
were pushed to origin/main through 0ed615d. The guide records paths, controls,
measurements, source credits and limitations. Earlier M13 fallback notes are
historical. This build uses the real S4 inputs.

| Milestone | Commit | Validation |
| --- | --- | --- |
| M14 | 46d3f50 | Unity 2022.3.62f3 URP reopened the world with 1,122 meshes |
| M15 | b09d09d | Received five terrain-aligned live instances from SUMO |
| M16 | 18716cf | Replayed 192,509 samples across all five controller files |
| M17 | 84b7bf1 | Matched the 900 S8 runs and four table checksums |
| M18 | 4852321 | Trained on 12 episodes, tested on 12 and independently reproduced forecast errors from saved weights |
| M19 | e37aa0d | Decoded 240 frames at 3840 x 2160 and inspected the start, midpoint and end |

The full Windows suite passed 1,302 tests with four skips and 32 warnings
in 221 seconds. Use a short temporary path outside the checkout, for example
`python -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP/k$(Get-Random)"`
in PowerShell. Long paths caused SUMO fixture setup errors in the first run.
An in-repository temporary directory failed the external-path preflight test.
The inventory check covered 1,416,437,083 bytes in 2,611 files with full
provenance and zero duplicates.

Next research steps include field validation and investigation of DQN phase
usage and teleports. Keep the synthetic four-junction pilot separate from
the S9 manuscript and retain actuated control as the default replay.
