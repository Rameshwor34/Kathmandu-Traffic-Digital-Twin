# Adding 30% to a traffic count did not measurably help

**Plans timed from a padded count had 0.69 s less delay per vehicle than plans timed from the plain count, with a 95% interval from 2.92 s less to 1.60 s more.** The test was fixed in [the plan](plan.md) before the runs and its bar was a 2 s gain with an interval that excludes zero. Neither part was met (sign-flip p = 0.58). Simulated traffic, synthetic demand, no Kathmandu counts.

![Delay against planned traffic, and the five comparisons on new schedules](margin.png)

*Left: development schedules. Planning for 60 or 70% of the true traffic is costly. Planning for too much costs almost nothing. The line is the mean difference from planning for the true traffic over nine demand cases, the band is a 95% bootstrap interval over 72 demand draws, and the orange strip is two standard deviations of the error that a city shares in one hour. Right: 144 new demand draws.*

## Results on new schedules

Mean delay was 117.78 s with the plain count, 117.09 s padded, 115.05 s with every cycle at its 90 s limit, 112.20 s with the true flows, 110.14 s with the true flows padded, and 79.01 s with actuated control and perfect detectors.

| First minus second | Mean (s) | 95% interval | Draws where the first is lower | If each open trip may gain up to 300 s |
|---|---:|---:|---:|---:|
| **Padded count − plain count (the test)** | **−0.69** | **−2.92 to 1.60** | 91 of 144 | −3.39 to 2.00 |
| Padded truth − truth | −2.06 | −4.30 to 0.24 | 84 | −4.29 to 0.07 |
| Plain count − truth | +5.58 | 1.81 to 9.43 | 56 | 3.35 to 8.27 |
| Longest cycle − padded count | −2.04 | −5.13 to 0.49 | 48 | −4.73 to 0.41 |
| Padded count − actuated | +38.08 | 28.74 to 48.09 | 2 | 37.24 to 40.77 |

Only the first row is a test. The others are descriptions. The means are pulled by a few congested draws: the median gap to actuated control is 11.21 s.

## Why padding fails here

* **The delay curve has a cliff on one side and a shelf on the other.** At 60% of the true traffic the plan costs 32 s more. From 130% to 320% it stays 2.7 to 4.0 s below the plan for the true traffic. Cycles stop growing at 90 s, so more planned traffic soon changes nothing. This explains the [earlier result](../information/signed.md) that planning 30% too low is worse than planning 30% too high.
* **Real counts seldom reach the cliff.** In 12 European cities, a weekday count compared with the same hour on a later weekday was off by 5% for the whole city and 13.5% for a single detector (median city standard deviations of the log ratio). Two cities, Augsburg and Madrid, had shared errors of 44% and 29%, so large errors do happen.
* **The likely harm is in the split, which padding cannot repair.** The simulated curve says that the shared 5% alone costs nothing measurable (105.01 against 105.48 s). The counted plans still lost 5.58 s to the true flows. What is left is the error of each movement, which changes the green shares. No arm isolates that part, so this is the best explanation and not a tested one.

**Correction, 2 January 2027.** The [next study](../open/) isolated the error between movements on 144 new draws and found no clear cost (+1.15 s, −2.57 to 4.46). Counting more days did not clearly help either. The explanation above and the advice that followed from it are withdrawn.

## Limits

* Multiplying every flow by 1.3 is the same as assuming a saturation flow of 923 instead of 1,200 vehicles per hour and lane. The tests check this. A different saturation flow would move the curve, so 1.3 is not a general number.
* One uncalibrated corridor, one fixed-time method, a 90 s cycle limit, and lognormal errors with lighter tails than Augsburg or Madrid show.
* The European detectors stand in for local counts that do not exist yet. Each city has one to four test weekdays.
* The plan cites a Florida thesis at an address that has since closed. It is now at [fau.isle.flvc.org](https://fau.isle.flvc.org/node/40461) (Ostojic 2015, catalogue page read, full text not).
* Every run is kept. Across the 1,728 test runs there were no collisions or signal violations. Of 288,599 vehicles per arm, 4,114 had not finished with the plain count and 1,404 with actuated control.

## Files and reproduction

[Plan](plan.md) · [Count errors by city](count_errors.csv) ([licence](NOTICE.md)) · [Development runs](development.csv) · [Chosen factor](choice.json) · [Test runs](confirmation.csv) · [Summary](summary.json)

```powershell
.\.venv\Scripts\python.exe scripts\analyse_margin.py      # checks every number above, no simulation
.\.venv\Scripts\python.exe scripts\run_margin.py develop  # 2,016 runs, 17 minutes with 4 processes
.\.venv\Scripts\python.exe scripts\run_margin.py choose
.\.venv\Scripts\python.exe scripts\run_margin.py confirm  # 1,728 runs, 19 minutes
.\.venv\Scripts\python.exe scripts\forecast_errors.py "..\KTDT Research Data\UTD19" count_errors.csv  # needs duckdb
```
