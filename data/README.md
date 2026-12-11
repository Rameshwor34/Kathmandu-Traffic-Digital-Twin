# Data layout and rebuild (directive v2 §6, M10)

## Counted roots (the 50–60 GB corpus, target 56 GB)

Measured by `python scripts/storage_report.py` → `docs/STORAGE_REPORT.md`
+ `data/MANIFEST.sha256`. All contents below are **git-ignored** (never
committed); only manifests/registry/provenance are tracked.

| Root | Category | Budget |
|---|---|---|
| `data/raw/` | A open geospatial raw | 6 GB |
| `data/derived/` | B terrain/imagery/meshes | 5 GB |
| `data/scenarios/` | C SUMO scenario packs | 1 GB |
| `data/sim_out/` | D SUMO simulation outputs (Parquet) | 16 GB |
| `data/ml/` | E ML datasets | 4 GB |
| `data/models/` | E ML models/logs | 3 GB |
| `unity/KTDT/Assets/` (binaries) | F Unity Assets | 6 GB |
| `unity/KTDT/StreamingAssets/` | G baked `.ktdt` replays | 6 GB |
| `builds/` | H Windows player builds | 4 GB |
| `renders/` | I rendered video/frames | 6 GB |

Legacy M0–M9 outputs under `data/generated/` are **not** counted (outside
§4 roots) and stay git-ignored as before.

## Rebuild everything

```powershell
.\.venv\Scripts\python.exe -m ktdt.build_all --target-gb 56
```

Resumable and idempotent: each stage is cache-keyed on its input hashes
(`.ktdt_cache/`); re-running skips finished stages. `--force` re-runs all,
`--only <stage>` runs one. Stages land per milestone (M10: storage report,
SUMO verify, protocol goldens; see `src/ktdt/build_all.py` PENDING list).

External fetches (open-licensed sources only, §7) go through
`scripts/fetch_assets.ps1` and per-category fetchers added at their
milestones; every fetched/produced file gets a provenance row in
`data/provenance.json` (source URL or command, licence) so
`tests/test_storage_integrity.py` stays at 100%.

## Verify

```powershell
.\.venv\Scripts\python.exe scripts\storage_report.py            # totals + manifest
.\.venv\Scripts\python.exe -m pytest tests/test_storage_integrity.py -q
.\.venv\Scripts\python.exe -m ktdt.audit                        # §13 acceptance (M20 gate)
```
