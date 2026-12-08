# Project progress and next milestones

Updated: 2026-12-08

## Baseline

| Field | Value |
|---|---|
| Commit hash | `8e2aefaccece2917fd683751b698a430c0e99192` (main == origin/main) |
| Date | 2026-12-07 |
| Tracked files | 170 |
| Total commits | 55 |
| Test count | 885 passed, 3 skipped (symlink skips), exit code 0, ~29 s |
| Test command | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp %TEMP%\kttd-pytest-baseline` |
| Python | 3.12.10; full stack only in `.venv` (pytest absent from global Python) |
| SUMO | NOT installed (`sumo`/`netconvert`/`duarouter` absent, `SUMO_HOME` unset) — GATE required |
| Unity | NOT installed at `C:\Program Files\Unity\Hub\Editor` — GATE required |
| rasterio / traci / sumolib | absent / not declared |
| Verified | Baseline audit written to `docs/audit/baseline-2026-12-07.md`; `data/registry.yaml` created; `scripts/check_repository.ps1` passes (git diff --check clean, pytest 885/3) |

## Milestones

| Id | Title | Status | Last commit | Evidence |
|---|---|---|---|---|
| M0-U1 | Baseline audit + `docs/PROGRESS.md` | complete | `1906c9e` | `docs/audit/baseline-2026-12-07.md`; 832 passed / 2 skipped |
| M0-U2 | Repair `.gitignore` defects + regression test | complete | `85aec5f` | `.gitignore` extended; `tests/test_config/test_gitignore.py` (13 tests); full suite 845 passed / 2 skipped |
| M0-U3 | `data/registry.yaml` + `scripts/check_repository.ps1` | complete | `f6ee842` | `data/registry.yaml`; `scripts/check_repository.ps1` ALL CHECKS PASSED |
| M1-U1 | `coords` module + round-trip tests | complete | `89e0ac5` | `src/traffic_twin/coords.py`; 10 passed / 1 skipped (sumolib unavailable) |
| M1-U2 | stable-ID scheme + idmap writer/reader | complete | `4f4e599` | `src/traffic_twin/stable_ids.py`; 17 passed; full suite 872 passed / 3 skipped |
| M1-U3 | tiling scheme + tile-index generator | complete | (this commit) | `src/traffic_twin/tiling.py`; 13 passed; full suite 885 passed / 3 skipped |
| M1-U3b | valley AOI polygon (KMC pilot, approved 2026-12-08) | complete | (this commit) | `configs/network/network.yaml` buffer_metres added; `docs/study-area-review.md` records pilot as stage toward full valley; full-valley boundary task opened as non-blocking |

## Decisions

- 2026-12-07: Coordinates use EPSG:4326 source / EPSG:32645 (UTM 45N) projected, per `configs/network/network.yaml`; `coords` module added in M1-U1 with round-trip tests (error ≤ 0.01 m) and an honest sumolib cross-check that skips when SUMO is absent.
- 2026-12-07: Stable IDs use `f8:<kind>:<source>:<native>` format; `idmap.csv` per network (Parquet only if pyarrow already a dependency — it is, pyarrow 26.0.1 is present).
- 2026-12-07: Vehicles Nepal dataset recorded as `UNREVIEWED` license status; images not committed, not trained on, privacy review pending.
- 2026-12-08: Kathmandu Metropolitan City municipal pilot (~49.475 km²) AOI approved (option 1). AOI parameterized in `configs/network/network.yaml` (boundary path, geometry_crs, buffer_metres) so nothing downstream hardcodes KMC. Pilot is a stage toward the full valley; full-valley boundary located as a separate non-blocking task.

## Blocked / Unknown

- SUMO installation: blocked pending GATE approval (large download, section 8). No `netconvert`/`sumo` validation possible until installed.
- Unity installation: blocked pending GATE approval. Unity HDRP work (M8+) cannot be compiled or tested on this machine until an editor is installed.
- Full Kathmandu Valley AOI polygon: not yet located (non-blocking open task). No downloadable KVDA/RSLUP vector boundary identified. Municipal pilot is the active scope. See `docs/study-area-review.md` "Non-blocking task: locate full-Kathmandu-Valley boundary".

## Next unit

- Id: M2-U1 (dataset registry completion + download readiness, GATE required)
- First action: M2 data (PBF 415 MB + boundary 1 MB) is already on disk and checksum-verified in `data/registry.yaml`; no new download needed for M2-U1. Proceed to M2-U3-equivalent extraction readiness: verify the extraction pipeline reads the parameterized AOI config (boundary path, CRS, buffer_metres) from `configs/network/network.yaml`. Any future download requires separate GATE approval (section 8).
