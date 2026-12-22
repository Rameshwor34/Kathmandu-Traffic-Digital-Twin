# R3. Do modelling shortcuts change the conclusions?

| Check | Finding | Effect on R1 and R2 |
|---|---|---|
| R3a queue discharge | Start-up lost time is 1.66 s for the assumed mix, near the 2 s manual default | No sign that short greens were unfairly cheap. R3b was not needed |
| R3d missed vehicles | Missing 10% or 20% of vehicles made max-pressure lose its lead in 2 and 3 of nine cases, all at 1,500 veh/h | Strengthens the case for actuated control |
| R3c motorcycle filtering | **Failed experiment.** The sublane model gridlocks this network | None. The question stays open |

Exploratory, synthetic demand. [Protocol](../../../methodology/realism.md).

## R3a. Queue discharge

| Fleet | Saturation headway (s) | Saturation flow (veh/h/lane) | Start-up lost time (s) |
|---|---:|---:|---:|
| Motorcycle | 1.70 | 2,121 | 1.09 |
| Car | 1.88 | 1,913 | 1.66 |
| Tempo | 1.77 | 2,034 | 1.72 |
| Bus | 2.50 | 1,441 | 2.79 |
| Truck | 2.22 | 1,619 | 2.86 |
| Assumed mix | 1.95 | 1,848 | 1.66 |

100 cycles per fleet on an isolated straight lane. The protocol runs R3b only below 1 s, so it was
skipped. These are properties of the vehicle settings, not measurements from Kathmandu. A lane-based
motorcycle queue is single file, which likely understates real motorcycle discharge.
[Table](discharge.csv).

## R3d. Imperfect detection for max-pressure

| Missed vehicles | Leader changes (of 9) | Added max-pressure delay (s) | Reading rule |
|---|---:|---:|---|
| 10% | 2 | −4.4 to +4.9 | does not change the picture |
| 20% | 3 | +2.3 to +14.2 | changes the picture |

Every change is from max-pressure to actuated at 1,500 veh/h. So max-pressure's advantage at
low demand depends on detecting nearly all vehicles. Actuated detectors stayed perfect in this
check, which favours actuated by design. 180 runs, none failed. [Cases](cases.csv).

## R3c. Why the filtering result is not used

By the reading rule R3c "changes the picture", with seven of nine leaders different. **We do not
accept that as evidence.** Mean delay rose from 41 to 56 s to more than 1,100 s for the better
controllers at 1,500 veh/h, with 21,778 collision involvements and 59,725 teleports in 450 runs. The
baseline had no collisions. That is a broken simulation, not filtering traffic.

[Diagnosis](sublane_diagnosis.csv) on one case and three seeds:

- Turning on 0.8 m lateral resolution alone causes the gridlock. The Chennai values are not the
  cause, and limiting them to motorcycles does not help.
- One seed at 0.5 s and at 0.25 s steps still gridlocked (1,178 and 1,171 s).
- The first blocked vehicles were inside the Durbar Marg junction, about two minutes into the run.
  Its merged geometry is the first place to look.

In that probe the lane-based model gave 45.2, 37.9 and 36.0 s at 1.0, 0.5 and 0.25 s steps for one
seed. Absolute delay therefore depends on the step length. Whether rankings do is untested.

The runs are kept: [`runs_sublane.csv`](runs_sublane.csv). `python scripts/analyse_r3.py` rebuilds
the tables.
