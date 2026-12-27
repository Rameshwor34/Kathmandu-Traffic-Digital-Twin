# Can the latest quarter hour improve a detector forecast?

A forecast can beat another forecast without improving signal control. This check evaluates flow prediction alone. It uses stationary detectors outside Kathmandu and makes no assumptions about individual motorcycle misses.

**Repeating the previous quarter hour was the strongest average baseline.** Under the strict flag rule, the time-of-day adjustment beat repetition in six of 15 cities. It had the lowest error of all three methods in five. Repetition won seven and the historical profile won three. The adjustment increased the equally weighted mean error by 2.38 vehicles/hour/lane compared with repetition. This is a reason to keep the simple baseline when evaluating a more complex predictor.

## Held-out results

Mean absolute error in vehicles/hour/lane, lower is better. Each city contributes one equally weighted mean over its eligible detector windows. The final column counts cities where the adjusted forecast beats persistence. Empty fields in the CSV indicate unavailable results.

| Error treatment | Cities | Test detectors | Test windows | Historical | Persistence | Adjusted | Adjusted wins |
|---|---:|---:|---:|---:|---:|---:|---:|
| [utd19.csv](utd19.csv) | 15 | 3,113 | 567,201 | 91.82 | 58.06 | 60.45 | 6/15 |
| [utd19_zero.csv](utd19_zero.csv) | 17 | 7,056 | 2,214,216 | 94.94 | 57.56 | 60.49 | 6/17 |

The first row uses the manual's rule and rejects every nonempty error field. The second is a sensitivity check allowing an explicit zero. The eligible samples differ. Comparing the two averages cannot establish the effect of cleaning. Consecutive windows share information, so the window count is not a count of independent trials.

## Data audit

All four files match the byte lengths and MD5 values published by ETH. The August 2020 manual describes 169,032,955 measurements across 40 cities. The verified **utd19_u.csv** actually contains 134,380,371 observations with 39 distinct city labels. Tokyo appears in the location metadata only. The location file contains 23,626 records. One city–detector key is duplicated. To link Los Angeles, the location spelling *losanageles* is mapped to *losangeles* before requiring an exact detector ID. Its metadata coordinates fall within 34.00–34.08° N and 118.23–118.31° W. Every ambiguous or unmatched key is excluded from scoring.

Across all observations the error field is empty on 59,193,481 rows, zero on 29,074,904 and one on 46,111,986. Quality counts overlap. The eligible column counts individual observations before the cadence and forecast requirements. Neither a flagged record nor a missing reading measures the share of individual vehicles that passed undetected.

## Protocol

1. Within each city with at least five distinct recording dates, train on the earliest 80% of dates rounded down. Hold out the remainder. City membership and calendar coverage can vary.
2. Require a unique detector metadata match and a valid timestamp. Keep complete 15-minute windows with exactly three valid nonnegative flow rates starting 0, 300 and 600 seconds after the quarter hour. Average their rates. Other reporting intervals, missing data and duplicate readings are excluded.
3. For each detector and quarter of the day average at least three training dates to form a historical profile. Score all methods on the same test windows. Require the previous quarter of the same day, and training profiles for both quarters.
4. **Persistence** repeats the immediately preceding observed rate. **Historical** uses the training mean for the target quarter. **Adjusted** adds the previous observed rate minus its historical mean to the target historical mean, clipped at zero. This assumes the previous quarter has been received at forecast time. No current-quarter readings enter the prediction.
5. Do not use these data to set Kathmandu arrival rates. A controller experiment also needs a defensible mapping to the movements, a clock for when upstream information arrives and a signal action that can change.

## Reproduction and attribution

Obtain the four original files in one directory from the [ETH Research Collection](https://doi.org/10.3929/ethz-b-000437802). With Python 3.12 and DuckDB 2.0.1, run from the repository root.

~~~powershell
python scripts/audit_utd19.py "../KTDT Research Data/UTD19"
python -m pytest tests/test_robustness/test_utd19.py
~~~

The analysis writes **audit/cities.csv**, **audit/allow_zero.csv** and **audit/report.json** locally. The first two are published here under the names in the table. The raw files stay outside Git.

**Acknowledgement.** Data source [UTD19](https://utd19.ethz.ch/), Allister Loder, Lukas Ambühl, Monica Menendez and Kay W. Axhausen, Institute for Transport Planning and Systems, ETH Zürich (2020). See [Understanding traffic capacity of urban networks](https://doi.org/10.1038/s41598-019-51539-5), Scientific Reports (2019). The two derived aggregate CSVs transform the ETH measurements as described above and are shared under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). No endorsement by the authors is implied.
