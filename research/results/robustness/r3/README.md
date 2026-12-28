# R3. Do modelling shortcuts change the conclusions?

| Check | Finding | Effect on R1 and R2 |
|---|---|---|
| R3a queue discharge | Start-up lost time is 1.66 s for the assumed mix, near the 2 s manual default | No sign that short greens were unfairly cheap. R3b was not needed |
| R3d missed vehicles | Missing 10% or 20% of vehicles made max-pressure lose its lead in 2 and 3 of nine cases, all at 1,500 veh/h | Favoured actuated control by design. See R3h |
| R3h both controllers miss the same vehicles | At 10% two leaders change, at 20% four, at 40% all nine | **Actuated's low regret depends on good detection** |
| **R3k same lane counts, turns kept apart** | Passed its bar: no collision in 450 runs. Delays rise 1.6 to 8.3 times, five of nine leaders change, and max-pressure clearly overtakes actuated control in two of three cases at 2,500 veh/h | Changed the picture on its own range of settings. **Withdrawn by R3l**: the result came from a range too narrow for actuated control |
| **R3m lanes read from satellite imagery** | Passed. Actuated control leads all nine cases, every interval excludes zero. The three max-pressure leads at 1,500 veh/h disappear | **Diagnostic only** after a detector warning at Sama Marg |
| **R3l wider setting ranges on the R3k copy** | Passed. One of nine leaders changes and no gap reverses. Actuated control moves from g180/gap 5 to g300/gap 8, still on the edge | **R3k does not repeat.** No conclusion about lane counts is drawn from that copy |
| R3j lane counts matched to measured discharge | **Failed its collision bar** (8 of 450 runs). Delays rise 1.8 to 10.3 times and four of nine leaders change, all to max-pressure | No formal verdict. **Rankings are tied to the mapped lane counts** |
| R3e step length | At 0.5 s steps delay falls by 9 to 47%, and one of nine leaders changes | Rankings hold by the preset rule. Absolute delays do not |
| R3g lane widths | With lanes 3.0 to 3.5 m wide, two of nine leaders change, both toward the centre | Rankings hold by the preset rule |
| R3c motorcycle filtering | **Failed experiment.** Buses and trucks jam in lanes narrower than they are | None |
| R3f second attempt | **Failed its validity check.** The gridlock is gone, but a few collisions remain | None. The question stays open |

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

## R3h. Both controllers miss the same vehicles

360 new runs, none failed, no collisions. The other three controllers use no detectors.

| Missed by both | Leaders changed (of 9) | New leaders | To centre, 2,500 veh/h: actuated minus max-pressure | Reading rule |
|---|---:|---|---:|---|
| 0% (baseline) | – | – | −0.7 s | – |
| 10% | 2 | one each to actuated and max-pressure | +1.4 s (−8.8 to 16.9) | does not change the picture |
| 20% | 4 | two to Webster, one each to actuated and max-pressure | +35.6 s (18.1 to 54.5) | changes the picture |
| 40% (stress) | 9 | four to Webster, three to max-pressure, two to actuated ([cases](cases.csv)) | +132.1 s (90.8 to 175.2) | changes the picture |

- Missed vehicles cost actuated control most at 2,500 veh/h: up to 39.6 s at 20% missed, against 14.2 s for max-pressure.
- Actuated still beats max-pressure north–south at every level up to 20%.
- Regret under uncertain demand: see [R3i](../r2_missed/README.md).
- **Not tested:** settings retuned for missed vehicles, and clustered detector faults.

## R3j. Lane counts matched to measured discharge

OpenStreetMap gives junction approaches 0.49 to 1.53 times the capacity that Kathmandu measurements imply
([check](../../../evidence/README.md#capacity-check)). The [lane-count copy](capacity_copy.json) changes 96 of 813 roads and brings that to
0.77 to 1.25. The same rebuild without lane changes reproduced the published delays exactly.

**Settings changed.** Retuned on development seeds ([values](capacity_settings.json), 1,944 runs): fixed time 110 s,
coordinated 130 s (unchanged), Webster s1600/m90, actuated g180/gap 5 (unchanged, on the edge of both ranges),
max-pressure 10 s instead of 30 s.

Mean delay in seconds, retuned, ten seeds:

| Demand | Volume | Actuated | Max-pressure | Leader before | Leader now | Actuated minus max-pressure (95%) |
|---|---:|---:|---:|---|---|---:|
| Balanced | 1,500 | 79 | 77 | max-pressure | max-pressure | 3 (−18 to 31) |
| | 2,000 | 285 | 239 | actuated | **max-pressure** | 46 (−21 to 116) |
| | 2,500 | 561 | 702 | actuated | actuated | −141 (−222 to −62) |
| North–south | 1,500 | 232 | 120 | max-pressure | max-pressure | 112 (69 to 158) |
| | 2,000 | 547 | 423 | actuated | **max-pressure** | 123 (18 to 211) |
| | 2,500 | 833 | 907 | actuated | actuated | −75 (−252 to 103) |
| To centre | 1,500 | 220 | 111 | max-pressure | max-pressure | 108 (82 to 140) |
| | 2,000 | 461 | 427 | actuated | **max-pressure** | 34 (−29 to 112) |
| | 2,500 | 812 | 772 | actuated | **max-pressure** | 41 (−84 to 163) |

- **The validity bar failed.** It allowed no collisions. 8 of 450 runs had one, nearly all on one 80 m road that gained a
  lane. The reading rule is therefore not applied.
- Leaving out every affected seed gives the [same leaders](retuned_without_collisions.csv). That check was chosen after
  seeing the results.
- With the R1 settings, four leaders also change, but not the same four ([cases](cases.csv), condition `capacity`).
- At 2,500 veh/h, 18% of trips under actuated control and 25% under max-pressure do not finish, so
  those delays are lower bounds.
- A 4.5 m road becomes one lane, and a waiting right-turner blocks it. Real traffic would filter past, so this copy is
  pessimistic where the published network is optimistic.

**What to do with this.** Neither network is right until someone counts the lanes. Until then, the claim that
actuated control wins at high demand holds on the mapped network only.

## R3m. Lanes read from satellite imagery

**Correction after replay.** The nominal actuation run with seed 511 and the uncertainty run with seed 601 both reproduced the recorded metrics and reported no controlling detector at Sama Marg phase 9. See the [paired replays](../../../paper/review/replays.csv). The bar below tested collisions and timing. Geometry, tuning and detector coverage are confounded.

[Readings](../../../evidence/corridor_lanes_imagery.csv) from an image of 15 December 2025 set [30 roads](../../../evidence/imagery_network.csv),
and [26 change their lane count](imagery_copy.json). Durbar Marg goes from four lanes to two each way. The
[protocol](../../../methodology/realism.md) was public at `28d23be` before any run.

- **Bar passed.** No collision and no signal violation in 2,736 development and 450 main runs. Two computers gave identical files.
- **Settings** ([values](imagery_settings.json)): fixed time 170 s, coordinated 130 s, Webster s1400/m150, actuated g90/gap 4, max-pressure 30 s.
  Only Webster's cycle cap sits on an edge.

Mean delay in seconds, retuned, ten seeds:

| Demand | Volume | Actuated | Max-pressure | Leader before | Leader now | Actuated minus max-pressure (95%) |
|---|---:|---:|---:|---|---|---:|
| Balanced | 1,500 | 45 | 51 | max-pressure | **actuated** | −6 (−9 to −3) |
| | 2,000 | 55 | 73 | actuated | actuated | −18 (−23 to −13) |
| | 2,500 | 90 | 186 | actuated | actuated | −95 (−121 to −67) |
| North–south | 1,500 | 46 | 52 | max-pressure | **actuated** | −6 (−9 to −3) |
| | 2,000 | 58 | 86 | actuated | actuated | −28 (−53 to −13) |
| | 2,500 | 87 | 194 | actuated | actuated | −107 (−142 to −78) |
| To centre | 1,500 | 48 | 57 | max-pressure | **actuated** | −9 (−18 to −2) |
| | 2,000 | 57 | 143 | actuated | actuated | −87 (−117 to −58) |
| | 2,500 | 91 | 193 | actuated | actuated | −101 (−116 to −87) |

- By the preset rule this **changes the picture**: three leaders change, all from max-pressure to actuated control.
- Webster timing is second in five cases, all at 2,000 veh/h or more. Against whichever controller is second, all nine intervals also exclude zero.
  That comparison was not planned.
- Delays under actuated control stay close to the mapped network (1.0 to 1.3 times). Under max-pressure they rise up to 2.5 times.
- Seven of 14 stop lines could not be read and keep the map's lanes. The other side of Durbar Marg is assumed. One reader.

## R3l. Wider setting ranges on the R3k copy

22 further settings were tried because three R3k choices sat on an edge. The nine cases then ran again on the same copy and seeds.

- No collision and no signal violation in 792 development and 450 main runs.
- **R3k does not repeat.** One leader changes instead of five and no gap reverses. Actuated control leads five of nine cases, as in
  R1 except north–south 2,500, where the gap is 26 s with an interval from −65 to 113.
- So the max-pressure lead reported in R3k came from holding actuated control to a maximum green of 180 s and a gap of 5 s. The
  protocol said beforehand that in this event no conclusion about lane counts is drawn.
- Actuated control chose the new edge (300 s, 8 s), so a still wider range might help it further.
- Part 2 moved to the R3m network before any of its runs (amendment 6).

## R3k. The same lane counts with turns kept apart

**Withdrawn as evidence about lane counts, see R3l.** Kept as reported on 23 December.

R3j failed because of how its copy was built. Replayed collisions were all at Keshar Mahal: turns could leave from either
new lane, or fan out over both, so vehicles cut across each other. The [repaired copy](apart_copy.json) keeps left turns
in the kerb lane and right turns in the inner lane wherever a road gains lanes. Crossing paths fall from 83 to 0, as in the published network.
The [protocol](../../../methodology/realism.md) was public at `0fdfddc` before any run.

- **Bar passed.** No collision and no signal violation in 1,944 development and 450 main runs.
- **Settings** ([values](apart_settings.json)): fixed time 170 s, coordinated 110 s, Webster s1800/m90, actuated g180/gap 5,
  max-pressure 15 s. Fixed time, Webster and actuated sit on an edge of the range tried, so a wider range could lower their delay.

Mean delay in seconds, retuned, ten seeds:

| Demand | Volume | Actuated | Max-pressure | Leader before | Leader now | Actuated minus max-pressure (95%) |
|---|---:|---:|---:|---|---|---:|
| Balanced | 1,500 | 68 | 70 | max-pressure | **actuated** | −2 (−13 to 8) |
| | 2,000 | 221 | 207 | actuated | **max-pressure** | 14 (−17 to 51) |
| | 2,500 | 459 | 395 | actuated | **max-pressure** | 65 (23 to 108) |
| North–south | 1,500 | 171 | 126 | max-pressure | max-pressure | 45 (25 to 63) |
| | 2,000 | 373 | 401 | actuated | actuated | −27 (−67 to 8) |
| | 2,500 | 665 | 604 | actuated | **max-pressure** | 61 (12 to 115) |
| To centre | 1,500 | 199 | 109 | max-pressure | max-pressure | 90 (60 to 121) |
| | 2,000 | 427 | 400 | actuated | **max-pressure** | 28 (−34 to 83) |
| | 2,500 | 602 | 657 | actuated | actuated | −55 (−80 to −34) |

- By the preset rule this **changes the picture**: at least three leaders change, and two gaps at 2,500 veh/h reverse with
  intervals that exclude zero.
- R3j and R3k have the same lane counts and disagree on the leader in five cases. Which turns each lane may take
  therefore matters as well as how many lanes there are. R3j failed its bar, so this comparison is only descriptive.
- At 2,500 veh/h about 14% of trips under actuated control and 16% under max-pressure do not finish. Those delays are lower bounds.
- Seeds 511 to 520 were already used in R3j. The lane use is assumed. Neither network is calibrated.

## R3e. Simulation step length

Validity check passed: no collisions, no signal violations, and every trip in the checked runs finished.
450 runs at 0.5 s, same seeds and routes as the baseline.

| Controller | Delay change over nine cases |
|---|---:|
| Fixed time | −9% to −42% |
| Coordinated | −11% to −47% |
| Webster | −13% to −42% |
| Actuated | −12% to −26% |
| Max-pressure | −13% to −27% |

- The leader is the same in eight of nine cases. Toward the centre at 2,000 veh/h it moves from actuated
  to max-pressure, 1.8 s apart (95% interval 0.2 to 3.3 s). Mean tau-b is 0.93.
- Every delay in this study is tied to its one-second step. **Compare controllers, and do not read the delays as
  predictions.** Which step is closer to Kathmandu is unknown without field data.

## R3g. Lane widths

OpenStreetMap width and lane tags disagree on this corridor. One road is tagged 9 m with four
lanes (2.25 m each), another 14 m with two (7 m each). The [copy](width_copy.json) sets tagged lanes
to between 3.0 and 3.5 m, an assumption and not a survey. Roads, movements and signals are unchanged.

- Validity check passed. 450 runs, no collisions.
- Two leaders change from actuated to max-pressure, both toward the centre: at 2,000 veh/h (0.4 s apart) and
  2,500 veh/h (7.1 s apart). Both intervals include zero. Mean tau-b is 0.93.
- Delay changes range from −7% to +63%. The largest is Webster north–south at 2,500 veh/h, 99 s more.
- Leaving out seed 511, which was used in the diagnosis, gives the same leaders.

R1 already left actuated against max-pressure unresolved toward the centre at 2,500 veh/h. This is
the same weak spot, so surveyed lane widths matter most there.

## R3f. Second attempt at filtering

Development seeds 501 to 506 at 1,500 veh/h, 54 runs and 40,515 trips per setting, on the lane-width copy:

| Setting | Collision involvements | Teleports | Unfinished trips |
|---|---:|---:|---:|
| All types free to move sideways | 14 | 22 | 0 |
| Only motorcycles free | 8 | 30 | 0 |
| All types keep to the lane centre | 40 | 31 | 0 |

The check allowed no collisions, so no setting was accepted and the 450 confirmation runs were **not
run**. Lanes at least as wide as the vehicles remove the gridlock (44 s against 1,223 s), which confirms the cause. A
further attempt needs a tolerance justified and fixed in advance, and new development seeds.
[Runs](runs_choose.csv).

## R3c. Why the first filtering result is not used

By the reading rule R3c "changes the picture", with seven of nine leaders different. **We do not
accept that as evidence.** Mean delay rose from 41 to 56 s to more than 1,100 s for the better
controllers at 1,500 veh/h, with 21,778 collision involvements and 59,725 teleports in 450 runs. The
baseline had no collisions. That is a broken simulation, not filtering traffic.

[Diagnosis](sublane_diagnosis.csv) on one case and three seeds:

- Turning on 0.8 m lateral resolution alone causes the gridlock. The Chennai values are not the
  cause, and limiting them to motorcycles does not help.
- One seed at 0.5 s and at 0.25 s steps still gridlocked (1,178 and 1,171 s).
- The first vehicle to stop is a 2.5 m bus at the end of a 2.25 m turning lane at Durbar Marg, with a clear
  road ahead. **Vehicles wider than their lane cause the gridlock.** Narrowing only buses and trucks to
  2.2 m cut mean delay from 1,223 to 73 s over three seeds.
- An earlier version of this page suspected the junction's merged geometry. That was wrong. Removing any
  one of its turning movements did not clear the gridlock.

The runs are kept: [`runs_sublane.csv`](runs_sublane.csv). `python scripts/analyse_r3.py` rebuilds
the tables.
