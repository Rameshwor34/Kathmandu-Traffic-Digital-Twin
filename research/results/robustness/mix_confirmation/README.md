# Does motorcycle share change which controller to choose?

**Finding.** In the two fresh Kathmandu simulations at 2,000 vehicles/hour, a larger motorcycle share improved the *relative* delay of max-pressure. Neither traffic pattern met the planned condition for a switch. Evidence of a relative shift can coexist with uncertainty about which controller wins.

[Prospective plan](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/blob/8fca199/research/results/robustness/mix_confirmation/plan.md) · [New run ledger](claims.csv) · [Seed-level differences](blocks.csv) · [Intervals](contrasts.csv) · [All screens](screens.csv)

## Which observations are independent?

The [exploration](../historical_mix/) suggested two switches at 2,000 vehicles/hour after ten seeds. We fixed the plan at 8fca199 before drawing new outcomes. This tests two decisions selected from that exploration. It is an internal replication conditional on one SUMO model and tuned parameter set. Fresh simulation seeds do not provide new empirical traffic observations. The [historical figure](https://openjicareport.jica.go.jp/pdf/12345476_02.pdf#page=48) supplies a stress level, with uncertainty about transfer from passage counts to arrivals. The stress arm retains motorcycles and assigns each other scheduled vehicle to that class with probability 24/55. Other class shares shrink proportionally in expectation. The vehicle type changes length, speed and acceleration together. This experiment does not identify a behavioural mechanism.

The 40 seeds are paired across the two controllers and two mixes within each pattern. We resample the same seed indices for both patterns. One seed contributes a block, irrespective of trip count. Each delay is a run mean in seconds per vehicle over the scheduled entry cohort. The [plan](plan.md) fixes the percentile bootstrap, six-contrast adjustment, sample size and decision rule. Intervals address simulation variation conditional on the experiment. They omit model misspecification, selection of the original settings and uncertainty about actual demand.

| Pattern | Actuation minus pressure at 45% | At 69% | Paired change, adjusted interval | Positive changes |
|---|---:|---:|---:|---:|
| Balanced | −2.61 | +0.60 | +3.21 [1.41, 5.04] | 32/40 |
| Centre-bound | +0.15 | +4.51 | +4.36 [2.55, 6.33] | 33/40 |

For a switch the adjusted interval must be wholly negative at 45%, wholly positive at 69% and wholly positive for the change. Balanced traffic fails at 69%. Centre-bound traffic fails at 45%. Relative changes stayed positive in both halves and under all single-seed omissions. Neither direction of change alone warrants selecting pressure for the corridor.

## What the stress tests changed

* **Primary.** 320 runs, full detection, mapped geometry and 300 s gridlock timeout. All cohort trips finished. There were 27 and 36 measured teleport starts respectively. Among the 22 and 17 seed blocks without any measured teleport in any of their four runs, changes were +2.76 and +3.95 s. These subsets are selected on outcomes.
* **Matched twelve-seed subset.** On the first twelve seeds the corresponding full-sample changes were +2.21 and +4.70 s. Disabling the timeout gave +3.06 and +4.73. Targeting 20% invisible vehicles on the original map with the timeout active gave +5.74 and +3.01. The same hash rule masks the same vehicle identities for both mixes and arms. Counts concern scheduled vehicles and can differ from the target fraction.
* **Separate-turn geometry.** We used the R3k lane copy and froze the original settings. All 96 actuated runs on this copy reported phases without controlling detectors, including at zero imposed loss. Neither pattern had a four-run seed block free of measured teleports. Some trips never entered. These rows remain visible as diagnostics. They cannot isolate a pure lane or detection effect. This copy differs from the paper's imagery variant.
* **Outcome limits.** All 704 Kathmandu runs passed the measured collision and monitored timing checks. The absence of measured events is conditional on the observation window. Warnings and incomplete trips are reported separately. SUMO time loss and departure delay, including the backlog rule for non-entry, do not capture all real costs.

## External checks outside the primary plan

We used two [RESCO single-junction networks](https://github.com/Pi-Star-Lab/RESCO/tree/f1ed9a174f8de41fc9d8689373b836bc882570dc) with fixed routed trips and the native hour shifted to time zero. Only schedules, paths and geometry are external. The KTDT class mixture and signal settings are synthetic. We used the two Cologne stage states at zero-based indices 2 and 6 and the three Ingolstadt states at indices 0, 2 and 4. Both controllers install KTDT clearance logic before the first step. SUMO warns about missing yellow in Cologne's default program at network load. This program is replaced before stepping. Neither controller produced measured collisions or monitored clearance violations. There is no downstream signal within either single-junction network.

We used seeds 93101–93120, with a deterministic class draw per vehicle per schedule and seed, followed by the same promotion rule as above. The traffic schedule is fixed within each city, so these are fleet and simulator replicates of one hour. Assigning synthetic vehicle classes to German schedules does not validate South Asian mixed traffic.

| Schedule | Nominal change | Change with timeout disabled | Measured teleport starts, nominal |
|---|---:|---:|---:|
| Cologne | −0.97 s | +1.13 s | 3 |
| Ingolstadt | +3.03 s | +2.94 s | 2 |

Pressure had lower mean delay at both shares on both schedules. In Cologne, dropping the single affected block changed the direction. We therefore ran a **post hoc** no-timeout replay on both schedules, retaining every seed. The five nominal teleport starts disappeared. Both replayed changes were positive. This instability rules out a general transfer claim. The 160 nominal and 160 replay runs are distinct from the 704 Kathmandu comparisons.

## Reproduction

For the small reproducibility check, use Python 3.11+ and NumPy from the repository root. This validates the recorded input combinations, computes the paired contrasts and checks the committed outputs and hashes. It does not require SUMO or access to field records.

```powershell
python scripts/analyse_mix_confirmation.py --check
```

For a full regeneration, first prepare the original S6 and R1 network assets and the pinned SUMO 1.29.0 environment as described in the repository. Put SUMO's bin directory on PATH, set SUMO_HOME and make libsumo available. Use a clean RESCO checkout at the commit linked above. Rebuild the R3k network copy if absent. Run from a separate clean checkout to preserve prior results. Each run writes only generated tables and simulation caches. The local study runner reuses matching fingerprints.

```powershell
python scripts/build_capacity_copy.py --apart
python scripts/run_mix_confirmation.py --workers 6
python scripts/mix_transfer.py ../RESCO
python scripts/mix_transfer.py ../RESCO --no-timeout
python scripts/check_mix_tripinfo.py
python scripts/analyse_mix_confirmation.py
python scripts/analyse_mix_confirmation.py --check
```

The raw XML check independently reconstructed 1,005,204 scheduled cohort records across 1,024 runs on the study host. It verified route hashes, finished trips, unfinished trips, non-entry counts and all run means to their reported precision. These are repeated simulated records across treatments. Reproduction of this additional check needs the full simulation cache.

[Local runs](runs.csv) · [Trip and class metadata](routes.csv) · [External runs](external.csv) · [External replay](external_no_timeout.csv) · [Input digests](inputs.json). Digests of CSV and Markdown inputs use LF. Route digests refer to exact generated XML bytes. On the Windows test host libsumo warns that the installed PyArrow version differs from its build version. No Arrow interchange is used in these experiments. Check compatibility on an independent installation.
