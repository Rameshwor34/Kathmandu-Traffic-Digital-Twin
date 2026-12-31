# Signal control under uncertain demand on a Kathmandu corridor

[Read the revised manuscript](draft.pdf) · [LaTeX source](draft.tex) · [Original evidence ledger](claims.csv)

[Motorcycle composition study](../results/robustness/mix_confirmation/) · [Additional evidence M01–M06](../results/robustness/mix_confirmation/claims.csv) · [Author review](author_review.md) · [Highlights](highlights.txt)

**[Internal methodological review](review/referee_report.md).** Sections 5.15 and 5.16 compare the decision rule with a simpler mean-delay choice and report what happened to [individual vehicles](review/horizon.md) and [vehicle types](review/classes.md). The [individual extension replay](review/disclosure.md) measures retrospective savings. External human review remains open.

**[Fresh demand test](../results/robustness/prospective/)** — The procedure requested all 213 follow-ups and could not certify a winner. One north–south draw accounted for all 54 open actuation trips. The earlier 123-of-843 result describes a retrospective replay.

**[Adversarial review and stress tests](../results/robustness/challenge/)** cover 2,304 new runs, two pressure intervals, timeout removal, the influence of single draws and an exact stopping criterion. Sections 5.12–5.13 describe when it must abstain. Run `python scripts/analyse_challenge.py` to reproduce the tables.

**Follow-up study.** The [prospective plan and analysis](../results/robustness/clearance/) cover the eight-signal Cologne test and matched extensions of the Kathmandu high-uncertainty panel. The [new ledger](../results/robustness/clearance/claims.csv) supplements the original claims. Run `python scripts/analyse_clearance.py` for the offline audit and `python scripts/plot_clearance.py` for Figure 5.

**Internal recommendation — independent methodological and author review before submission.** Read the [critical review](review/critical_review.md) and the new [held-out comparisons](review/held_out.csv), [bounds on additional delay](review/residual.csv) and [simulator replays](review/replays.csv). Win frequency and worst-case regret can repeatedly favour different controllers. The geometry comparison includes an unplanned change in detector coverage at Sama Marg. Treat both the imagery results and the supplement's two-map values as diagnostics.

The fresh-seed test in Section 5.9 supports a change in relative delay under the simulated fleet composition change. Neither pattern confirmed a ranking reversal. The two external schedules and their post hoc replays illustrate sensitivity to the gridlock timeout. Run `python scripts/analyse_mix_confirmation.py --check` to verify the new tables. A clean committed checkout with NumPy and Matplotlib can build a local ZIP with `python scripts/package_research_review.py PATH_TO_NEW_ZIP`. It generates all five figures from committed tables in an isolated folder and includes the plotting inputs.

[Internal methodology review](review/) · [Decision stability](review/risk.csv) · [Tie-aware win shares](review/leaders.csv) · [Input hashes](review/sources.json)

The revised draft reports the prespecified block check, preserves ties and distinguishes complete detector restoration from choosing between controller families. The uploaded recommendations motivate the exploratory supplement. The study supports a conditional simulation result. Independent domain review and observations remain outstanding.

### Decision study supplement

[Paired volume errors](../results/robustness/information/signed.md) compare both signs of a 30% input perturbation on identical departures. The lower volume input cost 14.92 seconds more on average across 216 schedules. It outperformed the higher input on 67 of them. Run `python scripts/review_signed_volume.py` to check the triplets and bounds.

[Read the decision study supplement](information.pdf) · [Source](information.tex) · [21 evidence records](information_claims.csv) · [Methods and stopping decisions](../results/robustness/information/decision_audit.md)

[Programmed green times](../results/robustness/information/timing.md) changed in 5,103 of 5,184 volume perturbations. In a separate choice test, knowing the miss rate changed the decision under a broad hypothetical range. It had zero value under the narrower range. Verify with `python scripts/review_timing.py`.

[Partial detector repair](../results/robustness/information/partial.md) reduced missed detections by ten percentage points in a separate analysis of the existing simulations. Repair led in 40 of 60 held-out comparisons, timing in 19 and one tied. Unfinished trips can change these rankings.

The supplement is an exploratory extension. Its comparisons remain separate from the primary experimental design. The new comparisons do not support a general purchasing rule. The gate correction failed its two-second screen on held-out traffic. The motorcycle and officer tests need independent observations.

From the repository root run `python scripts/review_information.py` to recompute the linked summaries and verify the claim identifiers. Run `pdflatex -halt-on-error information.tex` from this directory to rebuild. The check uses the committed tables. The source comments link results to records I01 through I21. An independent scientific review is still pending.

The draft uses [S8 controller comparisons](../results/s8/),
[S9 teleport replays and sensitivity estimates](../results/s9/), and the preregistered
[R1 retuning](../results/robustness/r1/) and [R2 demand uncertainty](../results/robustness/r2/) studies. All demand is synthetic.
The field survey and external peer review are pending. The sections below
preserve the original planning notes.

## Numerical review

Evidence hashes refer to repository content with LF line endings. The check normalizes CRLF in Python source and the supplement's text tables. It preserves the original byte checks for simulation manifests, route files and raw data.

After reproducing S8 and S9, run `python scripts/review_s9.py` from the repository
root. This second implementation enumerates sign combinations for exact tests,
recomputes bootstrap intervals and Holm adjustments, counts discordant rank
pairs and checks the paired sensitivity estimates against cached reruns. It also
checks source hashes and claim references. For warning and route validation
run `python scripts/analyse_s9.py` before the review.

The 2026-12-19 review reproduced the reported results. The revision adds
the paired uncertainty for Webster versus actuation, defines the whole-edge
queue measurement and qualifies the wrong-lane finding as a connectivity check.

To rebuild from the committed public tables, use Python 3.12 with NumPy and Matplotlib and run the following commands from the repository root.

~~~powershell
python scripts/review_selection.py
python scripts/review_decisions.py
python scripts/review_information.py
python scripts/plot_robustness.py
python scripts/plot_clearance.py
Push-Location research/paper
pdflatex -halt-on-error draft.tex
pdflatex -halt-on-error information.tex
Pop-Location
~~~

The source comments identify historical C and I claims and the [R01–R11 review checks](review/) and [R12–R15 critical review](review/critical_review.md). F8, F14, F15 and F16 now render without a historical checkout or simulator cache. The old S9 numerical replication still requires local run inputs.

For R1 and R2, `python scripts/review_robustness.py` recomputes claims C036 to C073 from the raw
run tables without the analysis modules, then checks the ledger values and file hashes.
The companion review reads the low, medium and high tables even where the older ledger points to one representative file.

## Before submission to a Q1 or A* venue

| Gap | Why a reviewer would raise it | Status |
|---|---|---|
| No observed counts or signal timings | Priors and nominal demand are assumed | Needs field sessions (R4) |
| One corridor | Rankings may not transfer | The supplement tests timing versus actuation on two single-signal RESCO sites and warning exposure on two multi-signal sites. Replication of the full five-family study remains open. |
| Step length | Halving it cuts delay by 9 to 47% | Done: one of nine leaders changes ([R3e](../results/robustness/r3/)). Only one alternative step was tested |
| Lane counts and widths | Junction capacity is 0.49 to 1.53 times the [measured relation](../evidence/README.md) | Tested (R3g, R3j to R3m). On lanes read from satellite imagery actuated control leads all nine cases. It is also the low-regret choice there in all three uncertainty tiers. A copy matched to discharge first favoured max-pressure, which did not survive wider tuning. Two imagery replays flagged the same detector gap. Verify phase coverage before inferring a geometry effect. Obtain a site survey before recommending a local configuration. |
| Lane-based motorcycles | 45% assumed share. Two attempts failed: gridlock (cause found), then a few collisions | A third needs a tolerance fixed in advance |
| Imperfect detection | 20% missed changes four of nine leaders | Tested, including regret (R3h, R3i). The regret rule held at the tested 0% and 10% loss rates and failed at 20%. Clustered faults and retuning not tested |
| Prior-work search has one reader | Needed for any novelty claim | [Structured search](../literature_review/search_2026-12-22.md) done. No priority claimed. Scopus, Web of Science and TRID not searched |
| No review by a domain expert | Current checks are automated | Owner |

## Historical framing and planning notes

These early plans predate the current selection study and do not describe its completion status. `docs/PLAN.md` (S9): "Every number in it is traceable through
`claims.csv`; every citation is verified online; the reviewer agent pass happens before
sharing. No GNN forecasting claim on synthetic demand."

**Working title (candidate):** *How Stable Are Signal-Controller Rankings Under Uncertain
Demand? A Provenance-Tracked SUMO Testbed of the Kathmandu Valley.*

**Research question.** On a reproducible, provenance-tracked network of the Kathmandu Valley,
does the ranking of classical signal controllers (fixed-time, Webster, actuated, max-pressure)
on an urban corridor stay the same across demand levels, demand patterns and random seeds,
when demand is synthetic and the class mix is motorcycle-dominated?

**Contributions (to be claimed only if the experiments support them):**

1. An open, provenance-tracked SUMO network of the five-municipality Kathmandu Valley study
   area, with every modelling rule (road classes, speeds, access, turn restrictions, signals)
   documented and audited, and every file labelled observed, published, derived, simulated or
   synthetic.
2. A controller-ranking robustness protocol: ≥5 demand levels/patterns × ≥10 seeds, paired
   tests with Holm correction, bootstrap confidence intervals and Kendall's τ across scenarios.
3. Results on one corridor (`narayanhiti_north`) whose signal status is checked in the field,
   reported as a what-if study for any junction that is not operating.

## What the paper must not claim

- Calibration or real-world accuracy, unless observed counts exist, and then only for the
  counted junctions and times (see `../data_collection_protocol/`).
- That a corridor junction is signal-controlled today without a field check.
- Any forecasting accuracy (GNN or otherwise) on synthetic demand.
- RL results, unless RL is enabled after the baselines and reported with the practice in
  Agarwal et al. (2021) and Henderson et al. (2018).
- "47 signalised intersections": the network has 47 OSM signal nodes forming 26 junction groups.

## Outline

1. **Introduction.** Signal control in heterogeneous, motorcycle-heavy traffic; why simulation
   studies in data-poor cities need explicit provenance; the ranking-robustness question.
2. **Related work.** Simulation and testbeds (SUMO, Flow, CityFlow, RESCO, LibSignal);
   max-pressure and its variants; learning-based control and its evaluation problems; OD and
   demand estimation; heterogeneous and lane-free traffic; evaluation statistics. Draw only on
   `../literature_review/papers.csv` plus the local studies listed in
   `../literature_review/excluded.md`, each re-checked at writing time.
3. **Testbed.** Study area, data sources and licences, network build v2 and its audit, the
   corridor and its signal evidence. Figures F1–F5 (`../figures/README.md`).
4. **Method.** Demand design, controllers, simulation protocol, metrics, statistics
   (`../methodology/README.md`).
5. **Results.** Delay, throughput and queues by demand level (F8–F9); rank stability (F10);
   paired tests (F11); seed sensitivity (F12); field plausibility check if counts exist (F13).
6. **Discussion.** What changes rankings; what synthetic demand can and cannot tell us; what
   field data would change.
7. **Threats to validity.** Synthetic demand, unverified signals, OSM completeness (8.2 % of
   ways carry lane tags), assumed class mix, SUMO's lane-based model for lane-free motorcycle
   traffic.
8. **Reproducibility.** Commands, versions (SUMO 1.29.0), seeds, hashes, `claims.csv`.

## Target venues (to be decided after S8, on the results)

Candidates, all checked against the same 2026 rank sources as the literature review
(`../literature_review/rank_evidence.md`) before submission:

- IEEE Transactions on Intelligent Transportation Systems (SJR 2025 Q1)
- Transportation Research Part C: Emerging Technologies (SJR 2025 Q1)
- Advanced Engineering Informatics (SJR 2025 Q1), for the testbed angle
- A shorter version at a transport or simulation conference, if the journal scope does not fit

The choice depends on what the results actually show; a negative or mixed result (rankings are
not stable) is still publishable as a robustness finding and should be reported as such.

## Evidence ledger: `claims.csv`

`docs/PLAN.md` refers to `paper/claims.csv`; it lives here, at `research/paper/claims.csv`.
Every number, comparison or qualitative claim in the draft gets one row before it is written
into the text. The first entries cover S8.

| Column | Meaning |
|---|---|
| `claim_id` | `C001`, `C002`, ... cited in the draft as a comment next to the sentence |
| `claim` | the sentence or number exactly as it appears in the paper |
| `section` | paper section number |
| `data_label` | observed, published, derived, simulated or synthetic |
| `script` | script and arguments that produce the value |
| `output_file` | path of the recorded output the value is read from |
| `output_sha256` | hash of that output file |
| `value` | the number as recorded, before rounding |
| `seeds` | seeds behind the value, if simulated |
| `verified_by` | who checked the row and how (re-ran, read the file) |
| `verified_on` | ISO date |

## Writing rules

- Every citation is checked online at writing time: the paper exists, the authors, year and venue
  are right, and the cited statement is in it.
- Numbers come from `claims.csv`, never from memory or from earlier documents.
- Synthetic and simulated results are named as such in the abstract, results and captions.
- Before sharing, a separate reviewer pass checks every claim against its row.
