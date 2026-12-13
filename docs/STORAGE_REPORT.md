# Storage report (directive v2 §4 counting rule)

- Generated: 2026-12-13 by `python scripts/storage_report.py`
- Target: 56 GB (counted band 50–60 GB, hard stop 60 GB)
- **Counted corpus: 512562620 B (0.513 GB)** of 56 GB target (0.9%)
- Gold band check: FAIL (outside 50-60 GB)
- Files counted (deduped): 279 (0 duplicate files excluded)
- Provenance coverage: 100.0% (279/279 rows with source+licence)
- Gross bytes under counted roots (before dedupe): 512562620 B

## Real / Synthetic / Cache breakdown

| Type | Bytes | GB | Files |
|---|---|---|---|
| real | 512562620 | 0.513 | 279 |
| synthetic | 0 | 0.000 | 0 |
| cache | 0 | 0.000 | 0 |

## Per-category breakdown

| Category | Bytes | GB | Files | Budget GB | of budget |
|---|---|---|---|---|---|
| A open geospatial raw | 0 | 0.000 | 0 | 6 | 0.0% |
| B derived terrain/imagery/meshes | 466671600 | 0.467 | 167 | 5 | 9.3% |
| C SUMO scenario packs | 0 | 0.000 | 0 | 1 | 0.0% |
| D SUMO simulation outputs | 45839247 | 0.046 | 79 | 16 | 0.3% |
| E ML datasets | 0 | 0.000 | 0 | 4 | 0.0% |
| E ML models/logs | 0 | 0.000 | 0 | 3 | 0.0% |
| F Unity Assets | 33771 | 0.000 | 31 | 6 | 0.0% |
| F Unity Assets (Packages) | 18002 | 0.000 | 2 | 0 | — |
| G baked replay StreamingAssets | 0 | 0.000 | 0 | 6 | 0.0% |
| H Windows player builds | 0 | 0.000 | 0 | 4 | 0.0% |
| I rendered video/frames | 0 | 0.000 | 0 | 6 | 0.0% |

Manifest: `data/MANIFEST.sha256` (path, SHA-256, bytes, category, source, licence, producing command). Legacy `data/generated/` (M0–M9 outputs) is outside the §4 roots and not counted here.
