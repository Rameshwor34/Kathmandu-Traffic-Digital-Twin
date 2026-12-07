# Project progress and next milestones

Updated: 2026-12-07

## Baseline

| Field | Value |
|---|---|
| Commit hash | `8e2aefaccece2917fd683751b698a430c0e99192` (main == origin/main) |
| Date | 2026-12-07 |
| Tracked files | 170 |
| Total commits | 55 |
| Test count | 832 passed, 2 skipped (symlink skips), exit code 0, ~30.7 s |
| Test command | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp %TEMP%\kttd-pytest-baseline` |
| Python | 3.12.10; full stack only in `.venv` (pytest absent from global Python) |
| SUMO | NOT installed (`sumo`/`netconvert`/`duarouter` absent, `SUMO_HOME` unset) — GATE required |
| Unity | NOT installed at `C:\Program Files\Unity\Hub\Editor` — GATE required |
| rasterio / traci / sumolib | absent / not declared |
| Verified | Baseline audit written to `docs/audit/baseline-2026-12-07.md`; all commands above executed and output observed |

## Milestones

| Id | Title | Status | Last commit | Evidence |
|---|---|---|---|---|
| M0-U1 | Baseline audit + `docs/PROGRESS.md` | in_progress | — | `docs/audit/baseline-2026-12-07.md` written; 832 passed / 2 skipped verified by running pytest |

## Decisions

- 2026-12-07: Coordinates use EPSG:4326 source / EPSG:32645 (UTM 45N) projected, per `configs/network/network.yaml`; `coords` module to be added in M1-U1 with round-trip tests against `sumolib`.
- 2026-12-07: Stable IDs use `f8:<kind>:<source>:<native>` format; `idmap.csv` per network (Parquet only if pyarrow already a dependency — it is, pyarrow 26.0.1 is present).
- 2026-12-07: Vehicles Nepal dataset recorded as `UNREVIEWED` license status; images not committed, not trained on, privacy review pending.
- 2026-12-07: Kathmandu Metropolitan City municipal pilot (~49.475 km²) is the current scope; full-valley boundary is NOT selected and requires user approval of an AOI polygon (GATE).

## Blocked / Unknown

- SUMO installation: blocked pending GATE approval (large download, section 8). No `netconvert`/`sumo` validation possible until installed.
- Unity installation: blocked pending GATE approval. Unity HDRP work (M8+) cannot be compiled or tested on this machine until an editor is installed.
- Full Kathmandu Valley AOI polygon: unknown; no downloadable KVDA/RSLUP vector boundary identified. Municipal pilot only.
- `data/registry.yaml`: not yet created (M0-U3).
- Defect cleanup (pytest-tmp junk, `.gitignore` extensions): not yet done (M0-U3).

## Next unit

- Id: M0-U2
- First action: Repair defects found by the audit — one defect per commit, each with a regression test: (1) add pytest-tmp patterns to `.gitignore` and clean existing junk directories, (2) extend `.gitignore` for `data/*` and Unity build folders, (3) create `data/registry.yaml` listing the PBF, boundary, and Vehicles Nepal datasets. Then run focused tests + full suite, `git diff --check`, commit, push.
