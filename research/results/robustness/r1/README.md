# R1. Does the controller ranking survive retuning?

**Mostly yes at high demand, but the leader at moderate demand depends on tuning.**
With both controllers retuned, actuated control still beat max-pressure in five of six
preregistered high-demand tests. The sixth is unresolved. Yet the leading controller
changed in five of 15 conditions when S8's settings were replaced by the retuned ones.

All demand is synthetic and uncalibrated. These results describe one simulated corridor,
not Kathmandu traffic. [Protocol and amendments](../../../methodology/robustness.md).

## Primary tests

Actuated minus max-pressure, mean delay in seconds, retuned settings, 20 fresh seeds (511 to
530). Negative favours actuated. Exact signed-rank tests with Holm correction over the six.

| Pattern | Vehicles/h | Difference | 95% interval | Holm p | Outcome |
|---|---:|---:|---:|---:|---|
| Balanced | 2,500 | −14.2 | −18.4 to −9.9 | 0.00008 | S8 order survives |
| Balanced | 3,000 | −91.6 | −121.4 to −63.1 | 0.00001 | S8 order survives |
| North-south | 2,500 | −10.1 | −13.2 to −6.6 | 0.00013 | S8 order survives |
| North-south | 3,000 | −71.0 | −88.2 to −53.9 | 0.00005 | S8 order survives |
| Toward centre | 2,500 | −1.9 | −4.0 to +0.5 | 0.062 | Unresolved |
| Toward centre | 3,000 | −99.7 | −127.2 to −69.2 | 0.00008 | S8 order survives |

In S8, max-pressure led the unresolved cell. Load was still growing for at least one seed
in all six cells, so these delays depend on the simulated horizon and are lower bounds
where trips did not finish.

## Selected settings

| Family | S8 | Retuned (development seeds) | Position in the tested range |
|---|---|---|---|
| Fixed | 70 s cycle | 170 s | upper edge, kept by amendment 2 |
| Coordinated | 70 s cycle | 130 s | interior |
| Webster | 1,600 veh/h/lane, cap 150 s | 1,200, cap 90 s | interior |
| Actuated | max green 60 s, gap 3 s | 180 s, gap 5 s | green on the upper edge, kept by amendment 2 |
| Max-pressure | 20 s interval | 30 s | interior |

**Beyond the two edges, delay stopped improving.** On the development seeds, cycles of 200
and 240 s gave 509.4 and 525.0 s against 502.1 s at 170 s. Maximum greens of 240 and 300 s
gave 107.1 and 106.2 s against 104.6 s at 180 s ([table](plateau.csv)). This check was for
disclosure and selected nothing.

## Who leads

Lowest mean delay on the confirmation seeds. A leader is a point estimate, and some margins
are far smaller than the seed-to-seed spread (0.2 s at toward centre, 2,000).

| Pattern | Vehicles/h | S8 settings | Retuned, one per family | Retuned per cell |
|---|---:|---|---|---|
| All three | 1,000 | max-pressure | max-pressure | not developed |
| All three | 1,500 | max-pressure | max-pressure | max-pressure |
| All three | 2,000 | max-pressure | **actuated** | not developed |
| Balanced | 2,500 | actuated | actuated | actuated |
| North-south | 2,500 | actuated | actuated | actuated |
| Toward centre | 2,500 | max-pressure | **actuated** | max-pressure |
| Balanced | 3,000 | Webster | **actuated** | actuated |
| North-south | 3,000 | actuated | actuated | actuated |
| Toward centre | 3,000 | actuated | actuated | Webster |

Bold marks a change from the S8 settings. The mean Kendall tau-b between conditions was 0.80
with S8 settings, 0.74 retuned and 0.72 per cell (nine conditions for the last).

- **At 2,000 veh/h the change comes from the selection rule.** The rule minimises average
  delay, so congested cells dominate. It chose a 30 s max-pressure interval, which cost
  max-pressure 7 to 8 s at that level. Actuated itself barely moved.
- **Retuning is not free at low demand.** Fixed-time lost 33 to 37 s at 1,000 veh/h with the
  long cycle. One setting for all demand is itself a source of ranking change.
- **Actuated against max-pressure is the setting-sensitive pair.** Across all pairs of initial
  settings, the order flips in 0% to 48% of pairs, depending on the cell. Fixed and
  coordinated control never beat Webster or max-pressure with any initial setting.

## Accounting

- 4,752 development runs (2,862 planned, the rest from extensions), 216 plateau runs and 3,540
  confirmation runs. None failed or was dropped.
- Confirmation: 0 signal violations, 0 collisions, 6,257 measured teleports, 131,804 unfinished
  and 65,226 never-inserted trips. Fixed and coordinated control at 2,500 veh/h and above
  account for much of this. [Per-condition counts](summary.csv).
- 36 of 75 retuned condition-controller cells had growing load in at least one seed.

## Limits

- SUMO's start-up lost time has not been measured here. If it is near zero, short greens
  are favoured and the retuned settings could differ on a real road (planned as R3).
- Lane-based motorcycles, assumed lane use and perfect detection are unchanged from S8.
- The reversal shares describe the chosen grid. They are not probabilities.

## Files and reproduction

[Development runs](development.csv) · [selection](selection.json) · [curves](curves.csv) ·
[reversal map](reversals.csv) · [confirmation runs](confirmation.csv) · [primary tests](primary.csv) ·
[gains](gains.csv) · [rank stability](stability.csv) · [runner equivalence](equivalence.json)

```powershell
python scripts/analyse_robustness.py          # rebuild and compare every table, no SUMO
python scripts/run_robustness.py check        # then pilot, development, plateau, confirmation
```
