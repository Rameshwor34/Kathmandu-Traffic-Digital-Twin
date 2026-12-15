# Environment (directive v2, M10)

Measured on the owner machine (Windows, repo in
`C:\Users\LENOVO\Desktop\Kathmandu-Traffic-Digital-Twin`). Update at every
milestone with actuals; never record an install as present without a path
+ version probe.

| Tool | Required | Status (2026-12-11) | Evidence |
|---|---|---|---|
| Python venv (`.venv`) | yes | PRESENT | `.\.venv\Scripts\python.exe` 3.12.10; eclipse-sumo 1.29.0, pyarrow 26.0.1, pytest 9.2.0 (see `pip list` at M9) |
| SUMO 1.29.0 (pip wheel) | yes | PRESENT | `.venv\Lib\site-packages\sumo\bin\sumo.exe` via `find_sumo_executable()`; `ktdt.build_all` stage `sumo_verify` |
| Node | viewer only | PRESENT | v24.17.0 (M9 syntax check) |
| .NET SDK 8 | yes (M10) | INSTALLING (bg `bgp_26522e1a9001n0sCTAd8zb3jxk`) | winget `Microsoft.DotNet.SDK.8` 8.0.428 downloading/verifying; `C:\Program Files\dotnet\dotnet.exe` not yet present at last probe |
| Unity Hub | yes | PRESENT (installed) | `C:\Program Files\Unity\Hub\Editor\4.0.3.65535\Unity Hub.exe` (via direct download after winget failure) |
| Unity Editor 2022.3.62f3 LTS | yes (M10/M14+) | INSTALLED | `C:\Program Files\Unity\Hub\Editor\2022.3.62f3\Editor\Unity.exe` (changeset `96770f904ca7`, revision 9860879); project updated from 6000.0.86f1 → 2022.3.62f3 due to Personal licence compatibility |
| Unity Windows IL2CPP module | yes | NOT INSTALLED | Not installed for 2022.3.62f3 (Personal licence build target not required for editor compile); install via Hub when needed for Windows builds |
| Unity licence (Personal) | yes | **OWNER STEP (only human step)** | See checklist below; polled every milestone by batchmode compile |
| ffmpeg | renders (M19) | not yet probed | install at M19 |

## Owner licence checklist (directive §3 — the only human step)

When the editor is installed, the owner does this once (interactive Unity
account action; credentials are never entered in chat/scripts/repo):

1. Open Unity Hub
2. Sign in
3. Manage Licenses → Add → Get a free personal licence
4. Tell the agent: `unity licensed`

Until then: batchmode compile is polled each milestone
(`Unity.exe -batchmode -nographics -quit -projectPath unity\KTDT -logFile logs\unity_compile.log`)
and all non-Unity work continues without waiting.

## Unity Compile Status (M12)

- **Date**: 2026-12-12
- **Unity Version**: 2022.3.62f3 (changeset 96770f904ca7, revision 9860879)
- **Command**: `Unity.exe -batchmode -projectPath unity\KTDT -quit -logFile logs\unity_compile.log -nographics`
- **Result**: SUCCESS (exit code 0)
- **Log**: `logs/unity_compile.log`
- **IL2CPP**: NOT installed for 2022.3.62f3 (not required for editor compile)

## Disk

- C: free at M10 start: 124,399,607,808 B (measured `Get-PSDrive C`).
- Directive transient allowance: up to 140 GB; guard: ≥80 GB free must
  remain after each job's projected output (§6). The counted-corpus
  size target (56 GB) is retired (DECISIONS ADR S2); `docs/STORAGE_REPORT.md` is now a
  data inventory with labels and provenance.


## Known conflict: PROJ database (S2, 2026-12-14)

- Symptom (observed in `.venv`, `tests/test_m13r_geodata.py::TestBakeDemReal`):
  `rasterio._err.CPLE_AppDefinedError: PROJ: proj_create_from_database:
  C:\Program Files\PostgreSQL\18\share\...`. rasterio is loading the PROJ
  database shipped with PostgreSQL 18 / PostGIS instead of its own bundled one,
  so CRS operations fail.
- Effect: 6 of 15 tests in `tests/test_m13r_geodata.py` fail on this machine
  (DEM, Sentinel and manifest classes). The error text was read for the DEM
  fallback test; the other 5 use the same rasterio CRS paths, but their
  messages were NOT individually verified.
- Likely cause: a machine- or user-level `PROJ_LIB` or `PROJ_DATA` variable set by
  the PostgreSQL/PostGIS installer. Check (PowerShell):
  `$env:PROJ_LIB; $env:PROJ_DATA;
  [Environment]::GetEnvironmentVariable('PROJ_LIB','Machine');
  [Environment]::GetEnvironmentVariable('PROJ_LIB','User')`
- Session-only workaround (does not change the system):
  `Remove-Item Env:PROJ_LIB, Env:PROJ_DATA -ErrorAction SilentlyContinue`
  before running pytest or the bakers in the same PowerShell window.
- A permanent fix (removing the variable) may affect PostGIS tooling; the owner
  decides.
- **Resolved in code (S4, `9b27f08`):** the machine sets both
  `PROJ_LIB=C:\Program Files\PostgreSQL\18\share\contrib\postgis-3.6\proj` and
  `GDAL_DATA=C:\Program Files\PostgreSQL\18\gdal-data`.
  `traffic_twin.proj_env.isolate_proj_environment()` removes `PROJ_LIB`, `PROJ_DATA`
  and `GDAL_DATA` for the current process when they point outside the interpreter
  prefix, and prints `[proj_env] ignoring foreign PROJ/GDAL data ...`. It runs from
  `tests/conftest.py` and before the geo imports in `bake_dem_real.py`,
  `bake_sentinel_real.py`, `bake_buildings_real.py` and `create_alignment_overlay.py`.
  The system variables are unchanged, so PostGIS keeps working. After the fix the
  6 `test_m13r_geodata.py` failures pass in `.venv`.
