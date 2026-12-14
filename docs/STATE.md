# STATE (update at every session end)

Updated: 2026-12-14, S2

## HEAD
- After S2: see the S2 docs commit (`docs: record S2 reconciliation ...`), on top of `4ae89c5` (fix) and `e87aef7` (S1).

## Done
- S1: audit (A1–A13 in `docs/PLAN.md`), setup files, plan. Pushed `a4f0db5`, `e87aef7`.
- S2: Documents copy audited read-only (at `e1050df`, 3 uncommitted files; disposition table in
  DECISIONS ADR 2026-12-14 (S2)). HANDOFF.md exists in neither copy.
- S2: `_parse_height`/`_parse_levels` fix + 71 regression tests (`4ae89c5`): HEAD failed 31/71,
  the Documents partial fix 28/71; the new fix passes 71/71 in `.venv` (win32, py3.12.10).
- S2: storage target retired; A8–A10 doc contradictions recorded; PROJ conflict documented.
- S2 test evidence (`.venv`, win32, py3.12.10, 2026-12-15, via VS Code Testing):
  all files except the two below: 1043 collected, 1039 passed, 4 skipped, 0 failed (716 s);
  `test_bake_buildings_parsing.py` 71 passed; `test_m13r_geodata.py` 9 passed, 6 failed (PROJ conflict).

## Next
- S3: pin one 5-municipality boundary (SHA, area); explain 117.95 vs 133.7 km².

## Blockers / open questions for owner
- PROJ conflict: rasterio loads PostgreSQL 18/PostGIS `proj.db`; 6 tests in
  `tests/test_m13r_geodata.py` fail on this machine (pass on clean Linux). See ENVIRONMENT.md.
  Owner decides whether to remove the machine `PROJ_LIB`/`PROJ_DATA` variable.
- Push from the cloud sandbox is blocked (403); pushes go through VS Code Sync on the owner PC.
- Commit e1050df and earlier use author email `p.rameshwarpoudel20342074@gmail.com`; S1+ use the
  noreply address from repo config. Owner: verify the Gmail address on GitHub if those should count.
- Keep the Documents copy until S4 compares its `data/` tree (only record of synthetic M13R outputs).
- Real/synthetic labelling of M13R geodata is contradictory (A4); no claims from it until S4.
