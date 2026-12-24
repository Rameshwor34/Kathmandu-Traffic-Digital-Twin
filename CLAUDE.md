# KTDT — Kathmandu Traffic Digital Twin

Current state: read `docs/STATE.md` first. Plan: `docs/PLAN.md`. Do not read `docs/CHECKPOINT.md` whole; grep it.

## Goal (priority order)
1. Correct, reproducible valley pipeline on real data.
2. Publishable paper: provenance-tracked SUMO testbed for Kathmandu, and how robust signal-controller rankings are to demand uncertainty.
3. Interactive simulation: Unity computes vehicle physics on top of the SUMO layer, as realistic as possible. The web page is the light public view.
Filling a storage budget is not a goal. Never generate or download data to fill one.

## Hard rules
- No fabricated data, results or citations. Label synthetic vs observed everywhere.
- No calibration or real-world accuracy claims without observed counts.
- Never delete data, force-push, handle credentials, or publish Vehicles Nepal derivatives.
- Ask before installs, downloads >200 MB, or changes to study area or method.
- Done = command run + output shown + tests pass + commit pushed and verified; otherwise say "NOT VERIFIED".
- Write complete files, not fragments. Commands for the owner are PowerShell.

## Git
- Work on `main` of github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin (public). Only the eight paper IDs approved in research/literature_review/papers.csv may have reference PDFs tracked. Never squash, rewrite history or force-push.
- Make one commit per coherent, tested change and push right after. No padding, no empty or backdated commits.
- Use conventional messages: `feat|fix|test|docs|exp: what and why`.
- Before each commit: `git status`, `git diff --cached`; stage files by name. Never stage secrets, raw data, large binaries or unlicensed assets.
- After each push: `git fetch`, then confirm `HEAD == origin/main` and report the hash. If the push is rejected, stop and show why.
- Do not change git config without asking.

## Commands (last verified per docs; re-verify before relying on them)
- Tests: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $env:TEMP\ktdt-pytest`
  (pytest exists only in `.venv`; full suite took ~961 s at M13R; use targeted tests per commit).
- Markers: `requires_external_data`, `requires_sumo` (they must skip cleanly when the dependency is absent).
- Repo check: `.\scripts\check_repository.ps1`
- Build: `.\.venv\Scripts\python.exe -m ktdt.build_all` (synthetic fallbacks only with `--allow-synthetic`).
- Network v2: `.\.venv\Scripts\python.exe scripts\extract_turn_restrictions.py`, then `scripts\build_valley_net_v2.py` (about 1 min).
- Experiments: `.\.venv\Scripts\python.exe scripts\build_s6_subnet.py`, then `scripts\run_experiments.py --config configs\experiments\s6_pilot.yaml` (45 runs, about 3 min); `s7_baselines.yaml` compares the controllers (225 runs, about 13 min with 2 processes).
- Net audit: `.\.venv\Scripts\python.exe scripts\audit_sumo_net.py --smoke-trips 1000` (about 4 min; SUMO needs about 2.7 GB).
- SUMO 1.29.0 comes from the eclipse-sumo wheel in `.venv` (`find_sumo_executable()`).
- Unity 2022.3.62f3 editor compile: `Unity.exe -batchmode -nographics -quit -projectPath unity\KTDT -logFile logs\unity_compile.log`

## Repo map
- `src/traffic_twin/`: config, osm (preflight), extraction (PBF to GraphML), network (QA, road policy), analysis, experiments (S6 harness), sumo (netconvert, demand, runner, TraCI), protocol, `coords.py`, `stable_ids.py`, `tiling.py`
- `src/ktdt/`: `build_all.py` (staged, cached build), `audit.py`, `sim_out_to_parquet.py`, `bake_replay.py`
- `scripts/`: extraction, bakers (`bake_dem_real.py`, `bake_sentinel_real.py`, `bake_buildings_real.py`), `create_valley_boundary.py`, `check_repository.ps1`
- `configs/network/network.yaml`: AOI (valley, 117.948 km2 + 500 m), CRS (EPSG:4326 to EPSG:32645), buffer
- `configs/sumo/kathmandu_net.yaml` (speeds, access, joins) and `configs/experiments/s6_corridor.yaml`: inputs of network v2
- `configs/boundaries/kathmandu_valley_5mun.geojson`: pinned AOI; verify with `scripts\create_valley_boundary.py --check`
- `data/registry.yaml`, `data/MANIFEST.sha256`, `data/provenance.json`: tracked manifests. Everything else under `data/` is git-ignored.
- `datasets/external/`: Nepal PBF (ignored). `VehiclesNepal/`: license UNREVIEWED; never publish derivatives.
- `tests/`: pytest suite. `unity/KTDT/`: Unity project (only .cs/.asmdef/manifest tracked). `viewer/`: web viewer.
- `docs/`: STATE, PLAN, DECISIONS, CHECKPOINT (long log), ENVIRONMENT, LICENSE_REVIEW
- `.claude/agents/`: scout (search), runner (tests/bakes), reviewer (claims/stats)

## Session discipline
- One unit per session (see PLAN). At the end: update `docs/STATE.md`, commit, push, verify, then end with
  `PUSHED: <hashes> | NEXT: <unit> | MODEL: <name> | EFFORT: <level> | new session: yes/no`.
- Grep before reading. Inspect data with short summary scripts, never by reading raw files.
- After 2 failed fixes, stop, summarize the evidence and ask to escalate.
