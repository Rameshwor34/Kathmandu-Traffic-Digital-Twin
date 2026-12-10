# STORAGE_BUDGET

Measured on this machine, Windows PowerShell. Update every milestone with
actual measured sizes. Only meaningful content counts toward the long-term
50-60 GB content goal: source datasets, processed layers, licensed assets,
scenes, validated recordings and outputs. Caches, duplicates, temp files and
build intermediates never count.

GitHub facts: single files over 100 MB are rejected (warn above 50 MB), so
the repository holds code/configs/schemas/docs/small samples/manifests only.
Large binaries live in an external asset store (local folder outside git,
e.g. the Desktop checkout's `datasets/external/`, or a dedicated asset drive)
and are tracked only through `assets/MANIFEST.csv`; rebuild/verify them with
`scripts/fetch_assets.ps1`. Git LFS is not currently used; check quota before
any future use for modest binaries.

## Current usage (measured 2026-12-10, checkout at commit `a5f1ed2`)

| Category | Size (bytes) | Notes |
|---|---|---|
| Tracked git content (`git ls-files`, 184 files) | 1,016,986 | Code, tests, configs, docs. Largest single file ~58 KB. |
| External source data (recorded in `data/registry.yaml`) | 481,386,234 | Nepal OSM PBF 415,262,907 + Bagmati boundary 1,085,038 + Vehicles Nepal zip 65,038,289. Present in the Desktop checkout; NOT present in this Documents checkout (`datasets/external/` absent here). |
| Processed layers / scenes / recordings | 0 | None produced yet. |

Total meaningful content so far: ~0.48 GB of the 50-60 GB long-term goal
(~1%). Do not download bulk data speculatively to chase the goal.

## Disk headroom (measured 2026-12-10)

- Drive C: 375,502,135,296 B used, 135,562,051,584 B free (~126 GiB free of
  the 512 GB SSD). Leave a safe margin; re-check before any large acquisition
  (SUMO/Unity installs, DEM rasters, licensed asset packs).

## Planned usage (no speculative downloads; acquire only at its milestone)

| Planned content | Milestone | Gate |
|---|---|---|
| SUMO install + validated valley network/demand artifacts | M4-M6 | SUMO installation GATE (see `docs/PROGRESS.md`) |
| DEM terrain, building footprints, road meshes | M12 | Licence review per asset |
| Unity project skeleton + scenes (Library/Temp/Build git-ignored) | M9-M12 | Unity installation GATE; GPU budget check first |
| Recorded frames / replay data for protocol v1 | M8 | Keep recordings small/validated; count only validated ones |

Estimated extraction-output sizes (ESTIMATE only - no real extraction output
exists yet; basis: AOI areas measured by dry-run 2026-12-10, KMC core
49.475 km2 / buffered 69.625 km2, typical GraphML edge-attribute density):

| Output | ESTIMATE | Notes |
|---|---|---|
| L1 pilot GraphML (buffered KMC) | 20-80 MB | ESTIMATE, unmeasured; git-ignored (`data/generated/`), tracked via manifest only |
| L1 audit_report.json + gap_register.csv + extraction_manifest.json | < 1 MB each | ESTIMATE |
| L2 corridor subset GraphML | 1-10 MB per corridor | ESTIMATE |
| L3 junction subset GraphML | < 1 MB | ESTIMATE |

## Rules

- Run the >50 MB staged-file check (master prompt section 6) before every
  `git add` commit. Nothing over 50 MB enters git, ever; nothing over 100 MB
  can.
- Every external asset gets a row in `assets/MANIFEST.csv` (or
  `data/registry.yaml` until M10 reconciles the two) with size + SHA-256.
- Assets with `redistribution_allowed=no` are never committed or pushed.
