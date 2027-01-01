# STATE (update at every session end)

**1 January 2027 · Junctions and UHD** · [Crossing tests and native 4K performance](Core120Riding.md#crossing-conflicts-in-the-desktop-viewer). The 90 constructed crossing cases exercise a local display response. The 5,400-frame scripted ride covers 4.32 km. Neither changes the SUMO research data.

**1 January 2027 · Riding update** · [Compare local yielding and recorded traffic](Core120Riding.md). The desktop project includes building detail, obstacle clearance and a benchmark for the moving rider. B toggles responses and L changes the rendering range. The traffic research results are unchanged.

**1 January 2027 · City guide** · [Website](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/city/) · [Routing, controls, reproducibility and limits](Core120Guide.md) · [Checkpoint](CHECKPOINT.md). This changes the regional visualization. The paper, demand assumptions, calibration status and traffic-control results are unchanged.

Traffic research status through the M18 overload experiments

## HEAD
- [120.96 km² HDRP core](Core120.md) adds a 36-second native UHD film, nine stills, two [aerial comparisons](Core120Survey.md) and [replay validation](Core120Lanes.md). Full-resolution media stay local. The [regional viewer](Valley4K.md) has fourteen additional UHD images. The [map candidate and weather model](Core120Sync.md) remain separate from the traffic experiment.
- [Internal referee report](../research/paper/review/referee_report.md) for revision 3d65500 and the revised manuscripts. Exact comparisons added two certifications in 81 sensitivity checks. The simpler mean rule agreed in 17 of 18 training blocks. The post hoc five-job abstention concerns only the replay. The prospective procedure used all 213 extensions.
- [Elapsed time](../research/paper/review/horizon.md) and [class-specific delay](../research/paper/review/classes.md) now cover all 144,941 scheduled vehicles in the fresh panel. [Programmed green times](../research/results/robustness/information/timing.md) and the value of observing the loss rate are separate from forecasting performance.
- [Partial repair](../research/results/robustness/information/partial.md) appears on supplement page 6. Run python scripts/partial_repair.py for the 100 comparisons and the RESCO partition check. The result is exploratory and conditional on incomplete-trip costs.
- **[Fresh demand test](../research/results/robustness/prospective/)** — The procedure requested all 213 follow-ups and could not certify a winner. One north–south draw accounted for all 54 open actuation trips. The earlier 123-of-843 result describes a retrospective replay. Verify Section 5.14 with `python scripts/analyse_prospective.py`.
- [Adversarial review](../research/results/robustness/challenge/) adds 2,304 matched runs under the 78868ee design. The earlier draft added an exact uncapped test, retrospective follow-up and a fragile pressure reversal. Both timeout-off comparisons remain unresolved under unrestricted residual costs. Verify with `python scripts/analyse_challenge.py`.
- [External replication and extended horizons](../research/results/robustness/clearance/) follow the plan at cf6f1f7. Both Cologne blocks selected actuation under all three rules. Pressure simulations had many more teleports. The 843 Kathmandu replay pairs matched the original panel. At two hours 9,235 cohort records remained open and none were actuated. The post hoc uncapped check in the [earlier draft](../research/paper/draft.pdf) gives a minimum pooled regret advantage of 38.29 s. Run `python scripts/analyse_clearance.py` for 11 input and 417 output checks. Independent methods review, author sign-off and any local field claims remain open.
- [Critical review](../research/paper/review/critical_review.md) of 4769e44. The [paper](../research/paper/draft.pdf) compares the same corridor-wide choice under three rules and gives a sharp sensitivity bound for residual delay. The new calculations are post hoc. Seven pairs replayed exactly. Two R3m actuation replays flagged Sama Marg phase 9, so all imagery and two-map findings are diagnostic. The [supplement](../research/paper/information.pdf) and author checklist reflect this correction. Run `python scripts/review_selection.py` for 298 checks and `python scripts/replay_review.py` with the simulation inputs for the replay evidence. The subsequent eight-signal follow-up is recorded above.
- Rebuilding the author package from revision fb5b6fe with regenerated figures reproduced all 17 pages across both manuscripts, including the rendered pages and extracted text. The archive includes the independent analysis check for the new study. Full simulation regeneration still requires SUMO and the network inputs.
- [Fresh-seed replication](../research/results/robustness/mix_confirmation/) followed the plan at 8fca199. Across 704 Kathmandu and 320 external simulations, the two primary comparisons supported a relative shift, with neither confirming a switch. Geometry warnings and sensitivity to the gridlock timeout restrict transfer. The [revised paper](../research/paper/draft.pdf) and [author checklist](../research/paper/author_review.md) await human scientific review.
- [Historical motorcycle mix](../research/results/robustness/historical_mix/) compares 450 new simulations with matched R1 results. Three of nine leaders changed. One switch is unstable. The Toronto turn-share check and Pune key audit supply external context only. The [solo field checklist](../research/data_collection_protocol/solo-video.html) includes a clip preflight. Automated video counts remain unvalidated.
- The [three-hour Narayanhiti pilot](../research/data_collection_protocol/narayanhiti.md) now has a two-peak review, separate timing flags, coverage and recount checks, and a descriptive comparison of turning shares. Only synthetic fixtures have been tested. Confirm site geometry, collect observations and inspect raw timings before any change to the model.
- [Working supplement](../research/paper/information.pdf) and [decision audit](../research/results/robustness/information/decision_audit.md) cover the matched two-map analysis, 120 instrumented replays and the corrected inflow gate. Its initial +3.61 s/vehicle fell to −0.22 on 162 held-out pairs. Stop this rule. Twelve native RESCO runs measure warning exposure only. The [internal methods and manuscript review](../research/paper/review/) covers paired inputs, split stability, capacity conversions, weighting and incomplete trips. The revised PDFs remain uncalibrated. Independent transport review is outstanding.
- [UTD19](../research/results/robustness/information/utd19.md) verified 134,380,371 records across 39 measurement labels. The strict benchmark retained 15 cities. This tests detector forecasting only.
- [312 follow-up simulations](../research/results/robustness/information/follow.md) show different queue recovery after synthetic takeovers. The motorcycle comparison remains inconclusive. Field observation templates are ready.
- [Information study](../research/results/robustness/information/) completed 15,552 simulations. The Kathmandu crossover is sensitive to teleports and does not transfer to either RESCO network. Field counts remain outstanding.
- R3: [results](../research/results/robustness/r3/). Start-up lost time 1.66 s, so R3b was skipped.
  Missed detections move max-pressure's low-demand leads to actuated. Rankings hold at 0.5 s steps
  (one of nine leaders changes, delay falls 9 to 47%) and with 3.0 to 3.5 m lanes (two change).
- R3h: when both controllers miss the same vehicles, 10% changes two leaders and 20% changes four of
  nine leaders.
- R3i: [regret with missed vehicles](../research/results/robustness/r2_missed/). Actuated stays the low-regret choice
  at 10% missed in all three tiers, and not at 20%. 6,912 runs, none failed.
- R3j: on a copy with lane counts matched to measured discharge, delays rise 1.8 to 10.3 times and max-pressure takes four of
  nine leads. It failed its zero-collision bar (8 of 450 runs), so no verdict.
- **R3m: on a network rebuilt from satellite imagery (15 December 2025), actuated control leads all nine cases** with every
  interval excluding zero. Durbar Marg has two marked lanes northbound, not four. Seven of 14 stop lines are hidden.
- **R3k is withdrawn.** On the discharge-matched copy max-pressure seemed to win at high demand. R3l widened the setting
  ranges and the result did not repeat (one of nine leaders changes). That copy also had one wrong road.
- **Regret on the imagery network is done** ([results](../research/results/robustness/r3_regret/), 8,640 runs): actuated control stays the
  low-regret choice in all three tiers (worst 1.2, 9.1 and 8.2 s) and has the lowest mean regret in all 27 cases.
- Website: a [live page](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/live/) simulates valley traffic at the Kathmandu clock.
  Simulated demand, no feed. Pages serves `codex/project-site`, so copy changed `viewer/live*` files there.
- **Unity runs on the website** ([page](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/unity/), [guide](../viewer/README.md#unity-in-the-browser),
  [decision](DECISIONS.md#adr-2026-12-25-unity-runs-on-the-website)): the streamed city, live simulated traffic, a car to drive. Tested in Chrome on the
  owner's laptop and in software rendering. Phones, and frame rate in a visible tab, are NOT VERIFIED. **Partly published:** 51 of 224 city blocks
  (centre, Swayambhu, Boudha, Bagmati, Patan). The laptop's slow uplink holds the rest. **Next:** upload from `unity/KTDT-Web/Pack` the `<id>.ktc` files not
  listed under `published` in the site's `unity/city/city.json`, then replace its `base.ktc` and `city.json` with the ones in `Pack`.
- The Windows app was rebuilt 2026-12-25 with the houses, objects and the car. The build succeeded, but the app has not been run since.
- **Unity direction changed 2026-12-24 (owner):** Unity computes vehicle physics on top of SUMO. See the Unity track in PLAN. U1 is done and
  [vehicle physics](M20-M21.md#vehicle-physics) runs on the recorded regional traffic. Tracking still fails its limit at Narayanhiti, partly because
  SUMO's corners need more grip than tyres have. Use editor 2022.3.62f3. Version 6000.7 is installed too and would convert the project.
- Unity draws [20,570 mapped objects and 888 bridge decks](M20-M21.md#mapped-objects-and-bridges), and traffic drives on the decks.
  [Houses](M20-M21.md#kathmandu-houses) take missing storeys from 12,087 similar mapped houses. Finishes are illustrative, for the picture only.
- [Local count evidence](../research/results/robustness/information/fieldwork.md) reviewed from the public text of Nepali et al. (2024). Site direction labels and the full movement table remain unresolved.
- `scripts/approach_survey.py` turns a filled [approach sheet](corridor-approaches.csv) into a rebuilt network. No survey data yet.
- [Published evidence](../research/evidence/README.md): modelled junction capacity is 0.49 to 1.53 times what Kathmandu
  measurements imply, because OSM lanes and widths disagree. Still no counts for our junctions.
- Literature: [structured search](../research/literature_review/search_2026-12-22.md). Condition-dependent
  rankings are not new (Jayawardana 2022, Nilsson and Como 2020). The paper's claim is narrowed to match.
- Sublane: the gridlock came from buses and trucks wider than tagged lanes, not from Durbar Marg's shape.
  A lane-width copy (`scripts/build_width_copy.py`) removes it, but all three settings failed the
  zero-collision check, so filtering is still untested. The published network is unchanged.
- Unity: the [paper case](M20-M21.md#paper-case) replays one R2 draw under two controllers. Both
  recordings match their published metrics. Unity compilation is NOT VERIFIED.
- R6: the [draft](../research/paper/draft.pdf) now covers R1 and R2, with claims C036 to C073
  recomputed by `scripts/review_robustness.py`. Field counts are the main gap.
- R2: [results](../research/results/robustness/r2/). 10,368 runs, none failed. A leader is
  robust in 3 of 9 cases at volume CV 0.10, and in none at 0.20 or 0.30. Actuated's
  largest mean regret is 5.9, 6.1 and 13.2 s across the tiers.
- R1: [results](../research/results/robustness/r1/). Actuated beat max-pressure in five of six
  preregistered tests after retuning, and toward centre at 2,500 veh/h is unresolved.
  The leader changed in five of 15 conditions. 4,698 development, 216 plateau and
  3,540 confirmation runs, none failed. Settings frozen for R2: `selection.json`.
- The in-process runner matched 75 published S8 runs. It needs `libsumo==1.29.0` and
  `sumo-data==1.29.0` (the 1.29.0.1 data wheel breaks libsumo on Linux).
- R0: [preregistration of R1 and R2](../research/methodology/robustness.md) and five
  recent papers in [excluded.md](../research/literature_review/excluded.md#recent-closest-work-2025-2026-cited-but-not-counted).
- [Fallback diagnosis](../research/results/movement/diagnosis/) (exploratory, on
  the replication seeds). Two added arms separate the margin from the 150 s wait
  limit. None of the 20 effects has an interval excluding zero, and measured
  starts came from at most four of 36 runs per policy. No controller was changed.
  Of 233 full-run starts, 131 were on four lanes shared by all four policies.
  Windows and Linux gave identical metrics for all 72 new runs.
- [Fresh-seed replication](../research/results/movement/replication/) under
  the plan frozen at fb3b0c5. In 36 new synthetic overload pairs the fallback
  had 13 measured starts and bounded DQN had nine. The paired difference
  was +0.111 per episode (95% interval −0.222 to +0.500). The reduction
  was not confirmed. A second execution matched all 72 runs and 83 warnings.
- [Turn-aware control and overload results](../research/results/movement/) at
  07b6978 and 08f501a. The bounded hybrid averaged 76.09 s across 180 cases,
  versus 95.44 s for actuated and 106.06 s for max-pressure. The fixed-margin
  control with the same priority rule averaged 76.10 s. The independent
  contribution of the neural network remains uncertain.
- The scheduled policy switches to a deterministic rule at 3,000 vehicles/h.
  It averaged 73.74 s across the original matrix. Across all 48 overload runs,
  the fallback reduced measured teleport starts from 16 to two. Both were
  centre-bound, a yield at Durbar Marg on seed 201 and an upstream jam on
  seed 304. Another 35 starts occurred outside measurement. These 48 cases
  informed policy selection and remain separate from the new comparison.
- [DQN audit and comparison](../research/results/dqn/) after f3e1a2e and 35cc75c.
  The hybrid cleared all 12 original cases without teleportation. The 180-case
  comparison favours actuated. Stress cases still show queue spillback.
- M14–M19 through e37aa0d. See the [build and validation guide](M14-M19.md).
- S9 replay runner at 24c3c0e, analysis at a2675c8 and results at 45fad15.
- S8 results at 4ca2d23, frozen evaluation at d979ceb. Earlier:
- After S7: the S7 docs commit, on top of the lane-use and controller commits. Earlier:
- After S6: the S6 docs commit, on top of the harness commit. Earlier:
- After S5b: the S5b docs commit, on top of the network v2 commits. Earlier:
- After S5: the S5 docs commit, on top of `bf698a1` (run files), `95bdb08` (PROJ fix),
  `d176d17` (join comparison), `87292ab` (smoke), `88b6ff0` (audit).
- After S4: the S4 docs commit, on top of `5c0738c` (labels), `7e143cd` (NDVI bound),
  `9d1df15` (Sentinel offset), `c03ac9c` (MANIFEST rows), `dba211e`, `fb14d16`, `16d9abf`,
  `b05c011`, `9b27f08`. Earlier: `c88b569`, `00f246a` (S3); `4bc6047`, `4ae89c5` (S2);
  `e87aef7`, `a4f0db5` (S1).

## Done
- [Fallback replay](../research/results/movement/README.md#what-happened-during-the-two-remaining-waits)
  reproduced both measured overload events and their archived metrics.
  The receiving lanes had halted vehicles in 248 of 300 samples on seed
  201 and all 300 on seed 304. Two executions produced identical CSVs.
  The expanded test selection passed 394 checks. One file-provenance
  test skipped because this Windows host disallowed symlink creation.
- The [turning-count workflow](corridor-field-check.md#2-turning-counts)
  prepares three visits per junction with `create-day`. Each visit has a
  printable tally, CSV and five-cycle timing form. The [review command](corridor-field-check.md#review-the-three-visits)
  checks the date, junction and approaches, then compares the four sampled
  hours. Incomplete counts or police overrides prevent export. The turning-count,
  lane survey, movement, valley, SUMO, explorer and storage tests passed all
  325 checks. Only test fixtures and blank forms were used. Field counts and
  calibration remain pending.
- 2026-12-22: The [corridor field guide](corridor-field-check.md) and
  [blank lane survey](corridor-lanes.csv) cover 12 lanes at six sites,
  including both measured fallback event locations. The S8 geometry places
  lane 0 on the left at these sites. Durbar Marg northbound lane 1 has
  both left and straight connections. The survey checker verifies the
  frozen network hash, model rows and field entries. No field observations
  have been collected. The survey, movement, valley, SUMO, explorer and
  storage tests passed all 299 checks.
- 2026-12-22: [Valley build and M12](../README.md#valley-simulations) use the
  S5b v2 network. The generator checks lane and turn permissions per vehicle
  class. The 13 independent synthetic windows scheduled 3,650 vehicles,
  recorded 3,586 completions by the cutoffs and wrote 293,276 vehicle-steps.
  All 26 Parquet row counts matched the manifest. The 06:00-07:00 replay
  with SUMO_HOME set matched both tables from the full run, where SUMO
  warned that XML validation was disabled. This is a pipeline check only.
- 2026-12-22: [Storage inventory](STORAGE_REPORT.md) passed with source and
  licence entries for all 3,044 files. The 3,014 distinct hashes include
  each asset once. The manifest records 25 matching Unity player assets and
  five shared Mono profile copies separately. Unexpected duplicates still
  fail the audit. The build refreshes the inventory after generating outputs.
  The storage, valley pipeline, SUMO, valley stage and explorer suites passed
  all 281 tests.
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
- S5: SUMO network audit (DECISIONS ADR S5). 31,421 real junctions, 76,243 real edges; 99.3 % of
  car-usable edges in one strongly connected component; 47 signal nodes are 26 groups; 1,000 of 1,000
  synthetic trips finished with 26 teleports, all at one Araniko Highway junction. Joining signals
  did not help, so the M11 net is unchanged.
- S5 test evidence: full suite on Linux (Python 3.13, newer numpy/pandas/rasterio than the lock
  file): 1214 passed, 4 skipped, 2 failed. Both failures are `C:/` path tests that also fail on
  Linux at `49a6cb3`. The Windows run is recorded under S5b.
- S5b: the four open decisions were delegated by the owner and applied (DECISIONS ADR S5b). New
  network `data/derived/valley_sumonet_v2/`; S6 corridor `narayanhiti_north` with 4 signals.
- S5b test evidence: full suite on Linux: 1233 passed, 4 skipped, 2 failed (the same two `C:/`
  path tests). Windows `.venv` (py3.12.10), external basetemp, 2026-12-18, at `6e59880`:
  1235 passed, 4 skipped, 0 failed in 149 s; this also clears the S4 basetemp failure. The Windows
  rebuild of v2 was verified in S6.
- S6: experiment harness (DECISIONS ADR S6): corridor subnetwork, synthetic gateway demand, controller
  interface, delay/queue/throughput metrics, resumable batch runner. Pilot: 45 of 45 runs, repeatable
  to the byte; saturation with placeholder timings between 1,500 and 2,000 vehicles/hour.
  Warm-up check (`scripts/check_warmup.py`): 600 s is enough below saturation; from 2,000 vehicles/hour
  up the load never settles, so S8 must report those levels separately.
- S6 test evidence: Windows `.venv` (py3.12.10), full suite at `ed048ee`: 1254 passed, 4 skipped,
  0 failed in 142 s. Linux (py3.13): 1252 passed, 4 skipped, 2 failed (the `C:/` path tests).
- After the merge with the research folder and the warm-up check, Windows `.venv`, 2026-12-18:
  1256 passed, 4 skipped, 0 failed; pilot and warm-up reports have the same sha256 as on Linux.
- Cross-platform check: Windows and Linux give identical sha256 for `valley_v2.net.xml`
  (`a62b8ff3...`), `corridor.net.xml` (`a4cc4ee9...`) and the pilot `runs.csv` (`ff735e7b...`).
  `valley_v2.osm.xml` differs only in line endings (CRLF on Windows).

- Research folder (2026-12-18, docs only, no code changed): `research/` filled
  (`831d9a0` literature review, then methodology, data protocol + CSV templates, figures plan,
  paper plan + empty `claims.csv`, README References; `.gitignore` now excludes `data/observed/` as PLAN intended). 40 papers, each
  rank checked online on 2026-12-18 (20 journals SJR 2025 Q1, 20 conferences ICORE A*; evidence in
  `research/literature_review/rank_evidence.md`). PDFs were NOT downloaded here (the sandbox proxy
  blocks the hosts); `fetch_papers.ps1` is written but NOT VERIFIED (no PowerShell here). Only the
  8 `commit_pdf = yes` PDFs are un-ignored in `research/literature_review/papers/.gitignore`.
- S7: baselines (DECISIONS ADR S7): fixed-time, Webster, actuated and max-pressure on common stages
  and clearance, with an independent safety monitor. 225 + 96 runs. Max-pressure has the lowest delay up to
  2,000 vehicles/hour; above that actuated usually does, but that order depends on max-pressure's
  decision interval. Three seeds: a hypothesis, not a result.
- S7 also corrected lane use at Durbar Marg and Narayanhiti. The network is now `053f1dd9...`, the
  subnetwork `4a08722f...`; hashes and pilot numbers recorded under S6 are superseded.
- S7 test evidence: Linux (py3.13): 1280 passed, 4 skipped, 2 failed (the `C:/` path tests).
  Windows `.venv` (py3.12.10) at `3f5c2f3`: 1282 passed, 4 skipped, 0 failed. Network, subnetwork,
  pilot, warm-up, baselines (`runs.csv` `6e57063e...`) and sensitivity (`c3aac75a...`) have the same sha256
  on both systems.

- S8: equal tuning budgets and westbound coordination approved by the owner. Completed 180 tuning
  and 900 evaluation runs on Windows, SUMO 1.29.0. [Study results](../research/results/s8/),
  F7–F12 rendered locally and checked, claims C001–C011. Windows full suite at 83db73c
  with plotting script present, 1298 passed, 4 skipped, 0 failed. No Linux S8 rerun.

- S9: all 201 positive runs replayed, 1,439 warnings reconciled, 360 matched reruns.
  [Results](../research/results/s9/) and [draft](../research/paper/draft.pdf).
  Windows full suite at a2675c8 passed 1,300 with 4 skips. All 64 experiment tests passed
  after adding the wrong-lane route checks. Draft citations checked online, ledger hashes
  checked and Table 1 recomputed from seed pairs.

- S9 review at addb6df checked claims C001–C035 and added paired uncertainty.
  Run `python scripts/review_s9.py` with both study caches available.
- S10 web comparison uses the [recorded corridor](../viewer/README.md) from
  3c359fc. All five controller runs matched S8 metrics. Balanced 3,000 veh/h,
  seed 201, seconds 1800–1920. Browser checks covered selection, clock, seeking,
  shared camera, queue comparison and signal links.

## Next
- **Site survey of lane counts and widths** at Keshar Mahal and Durbar Marg. It decides which network is closer to reality.
- Then build the surveyed network (`scripts/approach_survey.py --build`) and rerun R1 and R2 on it. The collision cause is fixed.
- Settings retuned for missed vehicles, and clustered detector faults.
- Yin (2008) and Zhang et al. (2010) are cited from their abstracts. Read them in full before submission.
- Sublane, third attempt: only with a collision tolerance justified and fixed in advance, on new seeds.
- Unity: compile in 2022.3.62f3 and run `KTDT/Install and verify replays`.
- R4 needs field sessions. Keshar Mahal and Durbar Marg come first.
- Keep actuated as the demo default. Check downstream lane storage and turning
  behaviour against field measurements before interpreting the 3,000 veh/h stress cases.
- External manuscript review and field validation.
- On site, use the [lane survey](corridor-field-check.md#3-lane-lengths-and-queues)
  to check the short receiving link, upstream queue and Durbar Marg right turn.
- Confirm physical approaches at Keshar Mahal and Durbar Marg before preparing
  [15-minute counts](corridor-field-check.md#2-turning-counts) for the two peaks
  and an off-peak hour.

## Repository checks and remaining work

- GitHub reports the canonical project as public. A fast-forward-only pull
  found main current, and a push of `6219c5b` followed by fetch verified
  the remote without the earlier relocation notice.
- The [reference library](../research/literature_review/papers/README.md)
  contains seven of eight approved PDFs in Git. The 32 personal-reading
  copies remain local. Savithramma and Sumathi (2023) is still unavailable
  through the journal PDF endpoint (HTTP 502).
- The Nepal PBF URL is recorded in the asset manifest and dataset registry.
  The pilot metadata, MD5 sidecar, SHA-256 pin and Geofabrik replication
  header agree. The rolling URL now serves a different snapshot. The
  original acquisition date remains unknown.
- Noreply author and committer identity verified in the Desktop checkout.
  Historical commits were preserved, including a later personal-email
  exception at `42dba09`. Keep the Documents copy untouched.
- [Licence review](LICENSE_REVIEW.md) remains open for any new data releases
  and the choice of a repository licence. Vehicles Nepal remains excluded.
