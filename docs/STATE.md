# STATE (update at every session end)

Updated: 2026-12-15, S4

## HEAD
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

## Next
- S5: SUMO network audit (A7): junctions/edges with and without internal elements, dead ends,
  SCCs, reachability, TLS count vs OSM `highway=traffic_signals`, short smoke run with teleports.
  Also check which boundary the M11 network extraction used (S3 found the Bagmati-province file
  at `data/derived/valley_network/boundary.geojson`).

## Blockers / open questions for owner
- Push from the cloud sandbox is blocked (403); pushes go through VS Code Sync on the owner PC.
- `src/ktdt/audit.py` and `build_all.py --target-gb` still refer to the retired 50-60 GB target;
  clean up when those tools are next touched.
- `assets/MANIFEST.csv` `osm_nepal_pbf` has an empty `source_url`; the owner should confirm where
  the PBF was downloaded (Geofabrik is assumed in `data/provenance.json`, not verified).
- Commits up to e1050df use `p.rameshwarpoudel20342074@gmail.com`; S1+ use the noreply address.
- Keep the Documents copy (owner decides; nothing deleted).
