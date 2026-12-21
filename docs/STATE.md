# STATE (update at every session end)

Traffic research status through the M18 overload experiments

## HEAD
- [Turn-aware control and overload results](../research/results/movement/) at
  07b6978 and 08f501a. The bounded hybrid averaged 76.09 s across 180 cases,
  versus 95.44 s for actuated and 106.06 s for max-pressure. The fixed-margin
  control with the same priority rule averaged 76.10 s. The independent
  contribution of the neural network remains uncertain.
- The scheduled policy switches to a deterministic rule at 3,000 vehicles/h.
  It averaged 73.74 s across the original matrix. Across all 48 overload runs,
  the fallback reduced measured teleport starts from 16 to two. Both were
  centre-bound, a yield at Durbar Marg on seed 201 and an upstream jam on
  seed 304. Another 35 starts occurred outside measurement. The fallback
  needs independent replication because its selection used these results.
- [DQN audit and comparison](../research/results/dqn/) after f3e1a2e and 35cc75c.
  The hybrid cleared all 12 original cases without teleportation. The 180-case
  comparison favours actuated. Stress cases still show queue spillback.
- M14–M19 through e37aa0d. See the [build and validation guide](M14-M19.md).
- S9 replay runner at 24c3c0e, analysis at a2675c8 and results at 45fad15.
- S8 results at 4ca2d23, frozen evaluation at d979ceb. Earlier:
- After S7: the S7 docs commit, on top of the lane-use and controller commits. Earlier:
- After S6: the S6 docs commit, on top of the harness commit. Earlier:
- After S5b: the S5b docs commit, on top of the network v2 commits. Earlier:
- After S5: the S5 docs commit, on top of `bf698a1` (run files), `95bdb08` (PROJ fix),
  `d176d17` (join comparison), `87292ab` (smoke), `88b6ff0` (audit).
- After S4: the S4 docs commit, on top of `5c0738c` (labels), `7e143cd` (NDVI bound),
  `9d1df15` (Sentinel offset), `c03ac9c` (MANIFEST rows), `dba211e`, `fb14d16`, `16d9abf`,
  `b05c011`, `9b27f08`. Earlier: `c88b569`, `00f246a` (S3); `4bc6047`, `4ae89c5` (S2);
  `e87aef7`, `a4f0db5` (S1).

## Done
- S1: audit (A1-A13 in `docs/PLAN.md`), setup files, plan.
- S2: Documents copy reconciled (DECISIONS ADR S2); `_parse_*` fix + 71 tests (`4ae89c5`); storage target retired.
- S3: study area pinned to the five-municipality valley, 117.948 km2 (EPSG:32645) + 500 m buffer
  (owner decision). `configs/boundaries/kathmandu_valley_5mun.geojson` sha256 `036a968d...`;
  verify with `scripts/create_valley_boundary.py --check`.
- S4: real-only geodata rebaked on the pinned boundary into `data/derived/s4_geodata/`
  (DECISIONS ADR S4 has every number):
  - DEM (GLO-30 DSM, 30 m): 100 % of boundary cells valid, 1,244-2,250 m (EGM2008).
  - Sentinel-2 L2A: S2A_45RUL_20241227 (0.0 AOI cloud); fixed a double-applied -0.1 offset;
    0 % negative reflectance now enforced (< 1 % gate).
  - OSM buildings: 233,825 kept with full accounting; heights mostly estimated (223 observed).
  - Co-registration: OSM footprints vs Sentinel-2 best shift (0, 0) m, within one 10 m cell.
  - PROJ/GDAL conflict fixed per process (`traffic_twin.proj_env`).
  - A4 closed: every counted file labelled; M13R outputs `superseded`; inventory 288 files,
    provenance 100 %, 0 duplicates.
- S4 test evidence: Windows `.venv` (py3.12.10), full suite, 2026-12-15: 1189 passed,
  4 skipped, 1 failed in 1684 s. The failure,
  `test_osm_preflight.py::test_staging_collision_blocks_destination_readiness`, comes from running
  with `--basetemp .ktdt_cache/pytest-tmp` (inside the repo, so the path is not `<external>/`);
  CLAUDE.md requires `$env:TEMP\ktdt-pytest`. Reproduced on Linux: fails with an in-repo basetemp,
  passes with an external one. The Windows rerun with an external basetemp is NOT VERIFIED (VS Code
  could not be driven from the background). The 6 S3 PROJ failures are gone.
- S4 reproducibility check NOT RUN: rebake buildings with the current code (`dba211e`, quick bbox
  reject) to `.ktdt_cache/s4_verify/buildings` and compare with `buildings.parquet` (`b05c011`,
  sha256 `64ed10c2...`). The chain is prepared in `.ktdt_cache/chain.json` (F5 in VS Code).
- S5: SUMO network audit (DECISIONS ADR S5). 31,421 real junctions, 76,243 real edges; 99.3 % of
  car-usable edges in one strongly connected component; 47 signal nodes are 26 groups; 1,000 of 1,000
  synthetic trips finished with 26 teleports, all at one Araniko Highway junction. Joining signals
  did not help, so the M11 net is unchanged.
- S5 test evidence: full suite on Linux (Python 3.13, newer numpy/pandas/rasterio than the lock
  file): 1214 passed, 4 skipped, 2 failed. Both failures are `C:/` path tests that also fail on
  Linux at `49a6cb3`. The Windows run is recorded under S5b.
- S5b: the four open decisions were delegated by the owner and applied (DECISIONS ADR S5b). New
  network `data/derived/valley_sumonet_v2/`; S6 corridor `narayanhiti_north` with 4 signals.
- S5b test evidence: full suite on Linux: 1233 passed, 4 skipped, 2 failed (the same two `C:/`
  path tests). Windows `.venv` (py3.12.10), external basetemp, 2026-12-18, at `6e59880`:
  1235 passed, 4 skipped, 0 failed in 149 s; this also clears the S4 basetemp failure. The Windows
  rebuild of v2 was verified in S6.
- S6: experiment harness (DECISIONS ADR S6): corridor subnetwork, synthetic gateway demand, controller
  interface, delay/queue/throughput metrics, resumable batch runner. Pilot: 45 of 45 runs, repeatable
  to the byte; saturation with placeholder timings between 1,500 and 2,000 vehicles/hour.
  Warm-up check (`scripts/check_warmup.py`): 600 s is enough below saturation; from 2,000 vehicles/hour
  up the load never settles, so S8 must report those levels separately.
- S6 test evidence: Windows `.venv` (py3.12.10), full suite at `ed048ee`: 1254 passed, 4 skipped,
  0 failed in 142 s. Linux (py3.13): 1252 passed, 4 skipped, 2 failed (the `C:/` path tests).
- After the merge with the research folder and the warm-up check, Windows `.venv`, 2026-12-18:
  1256 passed, 4 skipped, 0 failed; pilot and warm-up reports have the same sha256 as on Linux.
- Cross-platform check: Windows and Linux give identical sha256 for `valley_v2.net.xml`
  (`a62b8ff3...`), `corridor.net.xml` (`a4cc4ee9...`) and the pilot `runs.csv` (`ff735e7b...`).
  `valley_v2.osm.xml` differs only in line endings (CRLF on Windows).

- Research folder (2026-12-18, docs only, no code changed): `research/` filled
  (`831d9a0` literature review, then methodology, data protocol + CSV templates, figures plan,
  paper plan + empty `claims.csv`, README References; `.gitignore` now excludes `data/observed/` as PLAN intended). 40 papers, each
  rank checked online on 2026-12-18 (20 journals SJR 2025 Q1, 20 conferences ICORE A*; evidence in
  `research/literature_review/rank_evidence.md`). PDFs were NOT downloaded here (the sandbox proxy
  blocks the hosts); `fetch_papers.ps1` is written but NOT VERIFIED (no PowerShell here). Only the
  8 `commit_pdf = yes` PDFs are un-ignored in `research/literature_review/papers/.gitignore`.
- S7: baselines (DECISIONS ADR S7): fixed-time, Webster, actuated and max-pressure on common stages
  and clearance, with an independent safety monitor. 225 + 96 runs. Max-pressure has the lowest delay up to
  2,000 vehicles/hour; above that actuated usually does, but that order depends on max-pressure's
  decision interval. Three seeds: a hypothesis, not a result.
- S7 also corrected lane use at Durbar Marg and Narayanhiti. The network is now `053f1dd9...`, the
  subnetwork `4a08722f...`; hashes and pilot numbers recorded under S6 are superseded.
- S7 test evidence: Linux (py3.13): 1280 passed, 4 skipped, 2 failed (the `C:/` path tests).
  Windows `.venv` (py3.12.10) at `3f5c2f3`: 1282 passed, 4 skipped, 0 failed. Network, subnetwork,
  pilot, warm-up, baselines (`runs.csv` `6e57063e...`) and sensitivity (`c3aac75a...`) have the same sha256
  on both systems.

- S8: equal tuning budgets and westbound coordination approved by the owner. Completed 180 tuning
  and 900 evaluation runs on Windows, SUMO 1.29.0. [Study results](../research/results/s8/),
  F7–F12 rendered locally and checked, claims C001–C011. Windows full suite at 83db73c
  with plotting script present, 1298 passed, 4 skipped, 0 failed. No Linux S8 rerun.

- S9: all 201 positive runs replayed, 1,439 warnings reconciled, 360 matched reruns.
  [Results](../research/results/s9/) and [draft](../research/paper/draft.pdf).
  Windows full suite at a2675c8 passed 1,300 with 4 skips. All 64 experiment tests passed
  after adding the wrong-lane route checks. Draft citations checked online, ledger hashes
  checked and Table 1 recomputed from seed pairs.

- S9 review at addb6df checked claims C001–C035 and added paired uncertainty.
  Run `python scripts/review_s9.py` with both study caches available.
- S10 web comparison uses the [recorded corridor](../viewer/README.md) from
  3c359fc. All five controller runs matched S8 metrics. Balanced 3,000 veh/h,
  seed 201, seconds 1800–1920. Browser checks covered selection, clock, seeking,
  shared camera, queue comparison and signal links.

## Next
- Keep actuated as the demo default. Check downstream lane storage and turning
  behaviour against field measurements before interpreting the 3,000 veh/h stress cases.
- External manuscript review and field validation.
- Owner, on site: `docs/corridor-field-check.md`, now including which lanes turn where.
- `run_m12_scenarios.py` and `ktdt.build_all` still point at the M11 net; switch when next touched.

## Blockers / open questions for owner
- Push from the cloud sandbox worked on 2026-12-18 (the remote prints a "repository moved" notice
  to the same URL).
- GitHub reports the repo as PUBLIC, while the docs call it private. Owner to confirm. While it
  is public, only the 8 openly licensed paper PDFs may be committed (owner chose on 2026-12-18 to
  keep it public with 8).
- Owner: run `research\literature_review\fetch_papers.ps1` after `git pull`, then commit the
  licensed PDFs it downloads.
- `src/ktdt/audit.py` and `build_all.py --target-gb` still refer to the retired 50-60 GB target;
  clean up when those tools are next touched.
- `assets/MANIFEST.csv` `osm_nepal_pbf` has an empty `source_url`; the owner should confirm where
  the PBF was downloaded (Geofabrik is assumed in `data/provenance.json`, not verified).
- Commits up to e1050df use `p.rameshwarpoudel20342074@gmail.com`; S1+ use the noreply address.
- Keep the Documents copy (owner decides; nothing deleted).
