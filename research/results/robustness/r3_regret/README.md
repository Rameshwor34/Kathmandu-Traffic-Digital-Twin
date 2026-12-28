# R3m regret. Uncertain demand on the network read from satellite imagery

**Diagnostic only.** Two [imagery actuation replays](../../../paper/review/replays.csv) reported no controlling detector at Sama Marg phase 9, including low-tier seed 601 from this study. The original screen below covered collisions and signal timing. It did not require a usable detector at every phase. The [critical review](../../../paper/review/critical_review.md) withdraws the interpretation as a clean geometry comparison.

**Actuated control has the lowest recorded maximum case-mean regret.** Largest mean regret over the nine cases, in seconds per vehicle:

| Uncertainty (volume CV) | Actuated | Webster, nominal plan | Max-pressure | Fixed time | Coordinated | Robust leaders of nine |
|---|---:|---:|---:|---:|---:|---:|
| 0.10 | **1.2** | 81.6 | 125.1 | 581.8 | 630.1 | 6 |
| 0.20 | **9.1** | 98.1 | 131.9 | 510.2 | 551.9 | 3 |
| 0.30 | **8.2** | 98.3 | 116.0 | 443.1 | 465.8 | 0 |

Synthetic demand, uncalibrated. The [rule](../../../methodology/realism.md) was fixed before the runs: actuated control had
to have the smallest value in all three tiers. It also has the lowest mean regret in all 27 cases, and
every 95% interval against max-pressure excludes zero (from 3.2 to 144.2 s).

- **Beside the mapped lanes (R2):** actuated's worst values were 5.9, 6.1 and 13.2 s, and max-pressure led some low-demand
  cases. On these lanes it leads none.
- **A low-regret choice is not a sure winner.** At CV 0.30 no case has a leader that wins at least 31 of 32 draws.
  Actuated control wins 22 to 29 there. The robust-leader column uses the R2 criterion and was not part of this rule.
- **Original event screen passed.** 8,640 runs, no signal violations, one run with a collision (allowed: 0.1%, or eight runs). It was a Webster run,
  high tier, balanced, 2,000 veh/h, seed 675. No run was dropped.
- **Checked twice.** The runs were made on the owner's computer. 2,594 of the 2,880 high-tier runs were
  repeated in the cloud and all match in every recorded field.

## Limits

- Lane counts were read at four of 14 stop lines and widths at three more. Seven are hidden and keep the map's lanes.
- Settings were tuned once on this network at nominal demand. Webster's cycle cap lay on the edge of its range.
- No imposed vehicle misses. Phase-level detector availability differs from the mapped network. The 10% and 20% scenarios were tested on the [mapped lanes](../r2_missed/) only. No failure threshold was estimated.
- At 2,500 veh/h, 0.1% to 11.6% of trips were unfinished depending on tier and controller, most under fixed plans, so their delays
  are lower bounds.

[Cases](cases.csv), [summary](summary.csv), [decision](decision.json). `python scripts/run_r3_regret.py analyse` rebuilds all three.
