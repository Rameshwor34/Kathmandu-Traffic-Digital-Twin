# KTDT plan (written S1, 2026-12-14)

The S1 audit findings come first, because every later unit depends on them. "Claimed" means a doc says it; "verified" means a command was run in that session.

## S1 audit findings

| # | Finding | Evidence | Status / unit |
|---|---|---|---|
| A1 | `docs/HANDOFF.md` does not exist in the Desktop copy. Handoff state was reconstructed from CHECKPOINT/PROGRESS/DECISIONS. | directory listing of `docs/` | Closed in S2: exists in neither copy |
| A2 | Local `main` == last-fetched `origin/main` == `e1050df` (M13R buildings/DEM fix). Reflog: 107 entries, all `Rameshwor Poudel <104821101+Rameshwor34@users.noreply.github.com>`. | `.git/refs`, `.git/FETCH_HEAD`, `.git/logs/HEAD` | A live `git fetch` was not run in S1 (shell unavailable) |
| A3 | The repo-local config sets only `user.email` (noreply). `user.name` must come from the global config. | `.git/config` | The owner confirms in S1 preflight |
| A4 | Labelling contradiction: `STORAGE_REPORT.md` (2026-12-13) says 0.513 GB, 100% "real", 0 synthetic. The M13R CHECKPOINT entry says the DEM, Sentinel-2 and buildings outputs were synthetic fallbacks (4,971 synthetic buildings), and two later commits claim real data. | `docs/STORAGE_REPORT.md`, CHECKPOINT §M13R | Closed in S4: `storage_report.py` labels every file (observed/derived/simulated/synthetic/superseded/project/cache); M13R outputs superseded; DECISIONS ADR S4 |
| A5 | Two valley areas are in use: 117.95 km² ("core", M11 network) and ~133.7 km² (M13R dissolved boundary from 5 municipalities). Earlier pilot (KMC) was 49.475 km². | CHECKPOINT M11/M13R, PROGRESS | Closed in S3: same polygon; 133.7 was a deg2 area formula. Pinned 117.948 km2 (DECISIONS ADR S3) |
| A6 | Building counts 22,912 vs 233,653 are not in the docs I read; the source is unlocated. | grep of `docs/*.md` | Closed in S4: 233,825 kept by the new extractor (233,654 ways + 171 relations); 233,653 unsourced, probably a ways-only count (NOT VERIFIED); 22,912 came from the wrong-boundary M13R extractor with several defects (DECISIONS ADR S4) |
| A7 | SUMO net (M11): 82,210 junctions / 330,555 edges vs graph 31,233 nodes / 75,813 directed edges, 47 TLS. Internal junctions/edges likely inflate the counts. | CHECKPOINT M11 | Closed in S5: 31,421 real junctions and 76,243 real edges; the rest are internal (DECISIONS ADR S5) |
| A8 | Documents copy: DECISIONS (M10) says it is stale at `85b7462` and ignored, but the M13R entry says it *started* in the Documents checkout at `d954b74`. These contradict each other; the Documents copy may hold unpushed work (the `_parse_*` fix). | DECISIONS.md:274, CHECKPOINT §M13R | Closed in S2: Documents was at `e1050df` with 3 uncommitted files; see DECISIONS ADR 2026-12-14 (S2) |
| A9 | ENVIRONMENT.md says Unity 2022.3.62f3 is installed and compiles. The M13R entry says "Unity: NOT installed". `pyproject.toml` says "Unity HDRP". | docs | Recorded in S2 (ENVIRONMENT authoritative); render pipeline decision in S10 |
| A10 | Docs carry a 56 GB storage target (STORAGE_BUDGET/REPORT, "gold band FAIL"). That target is retired as a goal. | `docs/STORAGE_*.md` | Closed in S2: retired in DECISIONS and STORAGE_BUDGET |
| A11 | Last recorded full suite: 1048 passed, 10 skipped, 961 s (M13R, 2026-12-13). Not re-run in S1. | CHECKPOINT | Re-run in S2 |
| A12 | Root holds ~30 `.pytest-tmp-*` dirs (git-ignored). `.freebuff/` is untracked and has its own `.gitignore`. | listing, `.gitignore:128` | Owner decides cleanup; nothing deleted |
| A13 | Netconvert-guessed signal programs are synthetic. No observed timings or counts exist in the repo. | sumo-conversion.md, DECISIONS | Paper constraint |

## Units (one per session)

**S1: Audit, git preflight, setup files, plan.** Done when `.claude/settings.json`, `.claude/agents/{scout,runner,reviewer}.md`, `CLAUDE.md`, `docs/STATE.md` and `docs/PLAN.md` are committed and pushed, with `HEAD == origin/main` shown.

**S2: Reconcile Desktop and Documents copies.** Read-only first: `git log --oneline --all`, `git status`, and `git diff` of Documents vs Desktop `e1050df`. List unpushed commits and uncommitted files, and locate HANDOFF.md. Port the `_parse_*` fix with its tests (fail before, pass after). Fix the doc contradictions A8–A10. Re-run the full suite.
Done: a table of every Documents-only change with its disposition (ported / dropped + why); suite green; pushed. The Documents copy is never deleted.

**S3: Pin one valley boundary.** Choose a single 5-municipality boundary file (Kathmandu, Lalitpur, Bhaktapur, Madhyapur Thimi, Kirtipur). Record its source URL, licence, SHA-256, CRS, and area in EPSG:32645. Explain 117.95 vs 133.7 km² (buffer? core vs dissolved? different source?) with a script that prints both areas. Changing the study area needs owner approval.
Done: `configs/` points to one boundary; a test asserts its SHA and area (tolerance 0.01 km²); a DECISIONS entry.

**S4: Real-only geodata rebake.** Profile the >600 s overlay timeout first (cProfile or timing per stage). Rebake the DEM (GLO-30), Sentinel-2 and OSM buildings, clipped to the S3 boundary. Real data only: fail hard if a source is missing, and keep synthetic fallbacks off. Explain 22,912 vs 233,653 buildings (area, tag filter, multipolygon relations, clip). Produce an alignment overlay with control points. Fix the real/synthetic labels in MANIFEST and STORAGE_REPORT (A4).
Done: per-file provenance table; overlay PNG; tests. Ask first if any download is over 200 MB.
Status: done in S4 (2026-12-15). Profiling was replaced by a size calculation (see ADR S4); the overlay measures co-registration instead of lattice control points.

**S5: SUMO network audit.** Report junctions/edges with and without internal elements (`internal` function, `:`-prefixed IDs), dead ends, strongly connected components, the share of edges reachable from the largest SCC, TLS count vs OSM `highway=traffic_signals`, and a short smoke run with teleport counts.
Done: `scripts/audit_sumo_net.py` + a JSON report + tests; counts reconciled against A7.
Status: done in S5 (2026-12-18). See ADR S5 for the speed, service-road and turn-restriction defects that need an owner decision before S6.

**S5b: Kathmandu network v2 and corridor.** Done (2026-12-18), see ADR S5b: speeds, service roads, access, turn restrictions, Durbar Marg signal, corridor `narayanhiti_north`.

**S6: Experiment harness.** Uses `data/derived/valley_sumonet_v2/` and `configs/experiments/s6_corridor.yaml`. Pick a 2–5 junction corridor (verified signalised; see the junction protocol below). Config-driven runs: controller × demand level/OD pattern × seed. Metrics: delay, queue, throughput, teleports, with warm-up excluded. Deterministic output paths plus a manifest.
Status: done in S6 (2026-12-18), see ADR S6. Run `scripts/run_experiments.py --config <yaml>`, then `scripts/check_warmup.py --config <yaml>`.

**S7: Baselines.** Fixed-time, Webster, actuated, max-pressure. Webster gets a unit test against a textbook example.
Status: done in S7 (2026-12-18), see ADR S7. Run `scripts/run_experiments.py --config configs/experiments/s7_baselines.yaml`.

**S8: Sweeps and figures.** First fix one tuning rule for all controllers, on seeds that are not reported (ADR S7). At least 5 demand levels/OD patterns × at least 10 seeds. 95% CIs, paired tests (Wilcoxon signed-rank on shared seeds, Holm correction) and rank-stability statistics (Kendall's τ across scenarios). RL (PPO/DQN) only after the baselines are complete. Every result gets a row in `paper/claims.csv` (claim → script → output file).

S8 completed on 2026-12-19. See [protocol](../research/methodology/s8.md) and [results](../research/results/s8/).

**S9: Paper draft.** Frame it as a testbed plus robustness study. Every number in it is traceable through `claims.csv`; every citation is verified online; the reviewer agent pass happens before sharing. No GNN forecasting claim on synthetic demand.

**S10+: Visuals.** First a deck.gl/Three.js dashboard (dark theme, flows, signals, queues, controller A/B replay from recorded runs). Then Unity: terrain, buildings, instanced vehicles. Proposed render pipeline: URP. On an RTX 5060 8 GB / 16 GB RAM machine, URP with GPU instancing and LOD handles thousands of vehicles. HDRP adds cost the demo doesn't need. HDRP would need specific features to justify it (volumetrics, physically based sky).

## Robustness extension after S9 (R0-R6)

Design and decision rules: [robustness.md](../research/methodology/robustness.md).

| Unit | Content | Approval | Status |
|---|---|---|---|
| R0 | Recent literature, R1 and R2 preregistration | Owner, 2026-12-22 | Done, public at 1c0988e |
| R1 | Does the ranking survive retuning? Wider grids, fresh confirmation seeds | Owner, 2026-12-22 | Done 2026-12-22, [results](../research/results/robustness/r1/) |
| R2 | Does the ranking survive uncertain demand? 32 draws per case and tier, regret | Owner, 2026-12-22 | Done 2026-12-22, [results](../research/results/robustness/r2/) |
| R3 | Discharge, detection (both controllers), step length, lane widths, lane counts, motorcycle filtering | Owner, 2026-12-22 | Done. Lanes read from imagery favour actuated control (R3m), also under [uncertain demand](../research/results/robustness/r3_regret/). R3k was withdrawn after wider tuning (R3l). Filtering failed twice, [results](../research/results/robustness/r3/) |
| R4 | Turning counts to an observed-informed prior. Results only with real sessions | Owner, 2026-12-22 | Not started |
| R5 | Independent max-pressure check with `sumoITScontrol`, outside the repository | Ask first | Not started |
| R6 | Paper revision, claims from C036 | After R1 and R2 | Draft done 2026-12-22, [gaps before submission](../research/paper/README.md) |

### Product track (owner request, 2026-12-22, after R2)

One codebase for a website, an installable web app, then Android and iOS builds that wrap it.
It extends `viewer/` and replays recorded runs. Every screen labels demand as synthetic.
It must not suggest measured Kathmandu traffic until observed data exist. The [live page](../viewer/README.md#live-traffic-simulation)
(2026-12-24, owner request) follows the Kathmandu clock and says on screen that its traffic is simulated. Start with
a design note covering users, data size limits, licences for each layer and hosting cost.
Store accounts, signing keys and any fees are the owner's to create and approve.

### Unity track (owner request, 2026-12-24)

Goal: Unity computes the traffic physics and looks as real as possible, built on the SUMO layer.
[Decision and limits](DECISIONS.md#adr-2026-12-24-unity-computes-vehicle-physics-on-top-of-sumo).

| Unit | Content | Done when |
|---|---|---|
| U1 | Compile and open the current explorer on the owner's computer | Done 2026-12-25. No errors, 299 frames/s over the valley and 154 at street level (2560 × 1440, editor) |
| U2 | Live SUMO traffic with the detailed street vehicles and signal lamps. Today it is drawn as boxes on one corridor | Live and recorded views match for the same second |
| U3 | Physics vehicles: one car, motorcycle and bus that steer, brake and lean along a SUMO route | First pass done 2026-12-25 on the recorded regional traffic, [results](M20-M21.md#vehicle-physics). Tracking misses its limit at Narayanhiti |
| U4 | Two-way link: Unity's positions go back to SUMO, near vehicles use physics, far ones follow SUMO | No vehicle is lost or doubled at a handover, and queues at a red light agree with a SUMO-only run within a bar set beforehand |
| U5 | Filtering motorcycles, which SUMO's lanes and our failed sublane tests do not give | Described as a visual model until field video exists |
| U6 | Whole valley at the Kathmandu clock, with day, night and weather | Frame rate held on the owner's computer |
| UW | Unity on the website | Started 2026-12-25: running with 51 of 224 blocks. Done when all blocks are up and a phone test is recorded |
| U7 | Look: vehicle models, road surface, lighting, crowds, sound. URP against HDRP on one street. [Mapped objects and Kathmandu-style houses](M20-M21.md#mapped-objects-and-bridges) done 2026-12-25 | Owner chooses. Licences recorded in `LICENSE_REVIEW.md` |

## Manual turning-count protocol (owner collects; draft, refined in S6)
- Choose 2–3 junctions from the S6 corridor, visually confirmed to have operating signals (not police-controlled at count time). Note this, since OSM signal tags are not proof of operation.
- Per junction: 2 weekday peaks (08:30–10:00 and 16:30–18:00) plus 1 off-peak hour, counted in 15-min bins.
- Count each approach × movement (left/through/right/U), by class: motorcycle, car/taxi, microbus/van, bus, truck, other.
- Record cycle length and green splits with a stopwatch over 5 cycles, and note any manual override.
- Video is optional for recounting. No faces or plates are published, and raw video stays private.
- Output: one CSV per session (`date, junction_id, approach, movement, class, bin_start, count, observer`) plus a notes file. Observed data is labelled `observed` and stored under `data/observed/` (ignored; summary tracked).

## Risks
- Real signal timings are unknown. Treat all programs as synthetic until the protocol data exist.
- Demand is synthetic. Claims are limited to ranking robustness under assumed demand, not accuracy.
- The full suite is slow (961 s). Use targeted tests per commit and the full suite at session end.
