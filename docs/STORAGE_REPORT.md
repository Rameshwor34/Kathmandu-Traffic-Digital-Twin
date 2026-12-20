# Data inventory (counted roots)

- Generated: 2026-12-20 by `python scripts/storage_report.py`
- **Counted: 1416437083 B (1.416 GB)** in 2611 unique files (0 duplicate files excluded)
- Provenance coverage: 100.0% (2611/2611 rows with source+licence)
- Gross bytes under counted roots (before dedupe): 1416437083 B
- The 50-60 GB storage target is retired (DECISIONS ADR S2); size is not a goal.

## Data labels

Only `observed` and `derived` files may support a real-world claim; `simulated` files
are model outputs on synthetic demand, and `synthetic`/`superseded` files support nothing.

| Label | Bytes | GB | Files | Meaning |
|---|---|---|---|---|
| observed | 0 | 0.000 | 0 | raw observed data (OSM extracts, satellite/DEM downloads) as acquired |
| derived | 1195240767 | 1.195 | 2290 | products computed from observed sources (may embed model assumptions; see source) |
| simulated | 85637574 | 0.086 | 107 | model outputs (SUMO runs, scenario packs, replays); NOT observed traffic |
| synthetic | 0 | 0.000 | 0 | placeholders or fallbacks; never observed, never valid for results |
| superseded | 135474270 | 0.135 | 157 | kept for the record but invalid for any result (reason in SUPERSEDED_PREFIXES) |
| project | 84472 | 0.000 | 57 | repo-authored files (code, configuration, Unity assets) |
| cache | 0 | 0.000 | 0 | rebuildable cache |

Superseded prefixes:

- `data/derived/terrain_imagery_buildings/`: M13R geodata baked against the whole Bagmati-province boundary (20,297.8 km2), not the pinned valley; replaced by data/derived/s4_geodata (DECISIONS ADR S4)

## Per-category breakdown

| Category | Bytes | GB | Files |
|---|---|---|---|
| A open geospatial raw | 0 | 0.000 | 0 |
| B derived terrain/imagery/meshes | 738432615 | 0.738 | 186 |
| C SUMO scenario packs | 0 | 0.000 | 0 |
| D SUMO simulation outputs | 46103949 | 0.046 | 90 |
| E ML datasets | 0 | 0.000 | 0 |
| E ML models/logs | 316549 | 0.000 | 4 |
| F Unity Assets | 594363650 | 0.594 | 2327 |
| F Unity Assets (Packages) | 17491 | 0.000 | 2 |
| G baked replay StreamingAssets | 0 | 0.000 | 0 |
| H Windows player builds | 0 | 0.000 | 0 |
| I rendered video/frames | 37202829 | 0.037 | 2 |

Manifest: `data/MANIFEST.sha256` (path, SHA-256, bytes, category, label, source, licence, producing command). Legacy `data/generated/` (M0–M9 outputs) is outside the counted roots and not counted here.
