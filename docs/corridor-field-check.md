# S6 corridor: field check and turning counts

Corridor `narayanhiti_north` (`configs/experiments/s6_corridor.yaml`), west to east:
Keshar Mahal, Durbar Marg, Narayanhiti Path/Hattisar Sadak, Sama Marg.

S9 flagged two approaches upstream of Keshar Mahal. At the approach on
`1053862210`, check whether lane index 1 is exclusively for U-turns and
whether through traffic can continue to `224839048#0` from either lane.
At `546736547`, check the lane markings for the turn into `1053862210`.
Record any queues that prevent lane changes. On the approaches in the
[lane sheet](corridor-lanes.csv), face along the direction of travel and
count from the **left**, starting at zero. This order was checked against
the frozen S8 lane geometry. See the [simulated movements](../research/results/s9/wrong_lane.csv).

Nothing here is observed yet. Police reported 61 signalised intersections operating
valley-wide in mid-2026 without listing them, so each signal needs a visit.

## 1. Signal check (about 15 minutes per junction)

For each junction, at one weekday peak and once off-peak, record:

- date, time, observer
- signal lit and cycling: yes / no / flashing
- traffic police directing by hand: yes / no / sometimes
- cycle length and green time of each approach, by stopwatch, over 5 cycles
- turns that are banned by sign or barrier
- number of lanes actually used per approach and which way each lane turns.
  At Durbar Marg northbound, the model links lane 0 to a left turn, lane 1
  to both a left turn and a short straight connector, lane 2 to a right turn
  and lane 3 to a U-turn. Check where traffic using the connector actually
  goes. Also check the assumed straight / right lanes eastbound at Durbar
  Marg and left / straight lanes westbound at Hattisar.

Then set `field_status` in `s6_corridor.yaml` to `operating` or `not_operating`, with the date
in a comment. A signal overridden by police all peak counts as `not_operating` for a controller
comparison, and that should be reported, not hidden.

If two or more junctions are not operating, the experiment still works as a what-if study, but
the paper must not describe the corridor as currently signal-controlled.

## 2. Turning counts

Follow the protocol in `docs/PLAN.md` ("Manual turning-count protocol"). Start with Keshar Mahal
and Durbar Marg, because the published study covers both.

Choose a typical weekday and visit each junction during the morning peak
(08:30–10:00), evening peak (16:30–18:00) and one off-peak hour. Use
Kathmandu local time. Confirm the physical approaches before making sheets.
Name them by the direction traffic **comes from**. At Durbar Marg, check
the short connector on site before treating it as another approach.

| Junction | ID for the count tool |
|---|---|
| Keshar Mahal | `313286659` |
| Durbar Marg | `durbar_marg` |
| Narayanhiti Path / Hattisar Sadak | `31151322` |
| Sama Marg | `296319783` |

From the repository root, set the actual date and approach names for the
visit. This example prepares all three visits for Durbar Marg. Replace the
example approaches and off-peak start with the ones chosen for the survey.
The tool refuses to overwrite an existing folder.

```powershell
$day = Read-Host "Visit date (YYYY-MM-DD)"
$survey = "data/observed/$day-durbar"
.\.venv\Scripts\python.exe scripts/corridor_counts.py create-day $survey --date $day --junction durbar_marg --offpeak 11:00 --approaches from_west from_east from_south
$visit = "$survey/morning"
```

Each of the three subfolders (`morning`, `offpeak`, `evening`) contains
its own sheets. Follow these steps for each visit, updating `$visit`.
For a standalone visit, use `create` with a fresh folder and
`--period morning`, `--period evening` or `--period offpeak --start 11:00`
in place of `--offpeak 11:00`.

1. Print `tally.html` on A4. Assign each approach to an observer. Synchronize
   watches and record the same five signal cycles across approaches.
2. Transfer each 15-minute total to `counts.csv`. Keep the six identifying
   columns unchanged. Enter a count and observer code in the last two
   columns. **Zero means the movement was watched and no vehicles passed.**
   Leave gaps blank, including missed intervals. A vehicle at exactly 08:45
   belongs in the interval starting at 08:45.
3. In `notes.json`, set `signal_cycling` and `police_override` to `true` or
   `false`. Leave unknown values as `null`. For each cycle record its length
   and the green duration for each approach in seconds. Record interruptions,
   unusual conditions and any movement-specific green splits in `notes`.
4. Run the check after transcription.

```powershell
.\.venv\Scripts\python.exe scripts/corridor_counts.py check $visit
```

The check reports missing counts and timing records. It withholds totals
for incomplete sessions, inactive signals and police overrides. A complete
session produces totals by interval, vehicle class and turning movement
per approach. Review the visit date, field conditions and notes before
using any totals in a study. Keep the session directory private. The tool
does not change the controller, demand or junction status.

### Review the three visits

After transcription, compare the visits at one junction on one date.
The order of the folders does not matter. Approach names must match.

```powershell
.\.venv\Scripts\python.exe scripts/corridor_counts.py review "$survey/morning" "$survey/offpeak" "$survey/evening" --output "$survey/review.json"
```

Omit `--output` to preview the report. An incomplete review lists the
issues and writes nothing. A successful export requires a new filename.
Check the command result before relying on any previously saved report.

The report covers **four surveyed hours**. It sums vehicle passages across
those windows only. It gives mean vehicles per hour for each session so
the 90-minute peaks can be compared with the one-hour off-peak visit.
The busiest hour is the largest sum of four consecutive 15-minute bins
within one session. Ties use the earliest start. Mean cycle and green
times use the five recorded cycles. Approach greens may overlap.

Observer codes and free-text notes stay out of the JSON. Review the notes
privately for unusual conditions before sharing any summary. These counts
alone cannot establish daily traffic or calibrate a corridor demand matrix.

## Do this first: lanes and widths

The [capacity check](../research/evidence/README.md#capacity-check) shows that OpenStreetMap's lane counts and
widths disagree at most approaches. For each approach at Keshar Mahal and Durbar Marg, write down:

- number of marked lanes at the stop line, and how many queues actually form
- kerb-to-kerb width at the stop line in metres (tape or a laser measure, from the footpath, never in traffic)
- whether the road has a median, and the width on each side

On Durbar Marg, check whether each direction has two lanes or four.

Use the [approach sheet](corridor-approaches.csv). It has one row for each of the 14 stop lines, with the side traffic
comes from and the coordinates. Copy it to `data/observed/` and leave the first seven columns unchanged. Fill in only
what you saw. `width_m` is the width used by traffic heading to that stop line, not the whole road. `queues_formed` is
the number of vehicle queues side by side at red. `median` is `yes` or `no`.

```powershell
Copy-Item docs/corridor-approaches.csv data/observed/approaches.csv
.\.venv\Scripts\python.exe scripts/approach_survey.py --check data/observed/approaches.csv
.\.venv\Scripts\python.exe scripts/approach_survey.py --build data/observed/approaches.csv .ktdt_cache/surveyed/corridor.net.xml
```

The last command makes a separate network from every row with both a width and a lane count. It never changes the
published one. Only the road just before each stop line is rebuilt.

## 3. Lane lengths and queues

The [blank sheet](corridor-lanes.csv) contains 12 model lanes at six sites.
The first eight columns come from the frozen S8 subnet. Coordinates are
latitude and longitude in degrees, ordered from the start of travel to the
downstream end. They locate the model segment approximately. Use visible
landmarks to identify lanes. The model length alone does not establish how
much queue storage is available.

Prioritize three checks from the [overload investigation](../research/results/movement/README.md).

| Model lane | Field question |
|---|---|
| `546736547_1` into `1053862210_1` | Can turning traffic enter the through lane directly? If it must change lanes, how much of the modeled 18.95 m is usable? |
| `171215516#0_1` | When the upstream queue forms, where is its downstream end and are vehicles able to change lanes? |
| `169442477_2` into `165226102#1_0` | When right turns stop, is the receiving lane occupied or are drivers yielding to other traffic? |

Use a separate file for each visit. With the S8 subnet available, run the
first command from the repository root. Choose a new filename for each visit.
The second command checks the completed file. Both commands verify the subnet
hash against the frozen study configuration.

```powershell
.\.venv\Scripts\python.exe scripts\corridor_lane_survey.py --create data\observed\visit-01.csv
.\.venv\Scripts\python.exe scripts\corridor_lane_survey.py --check data\observed\visit-01.csv
```

Keep the column headings and all model rows. Leave unvisited lanes blank.
For each visited lane, enter the local start time as `YYYY-MM-DD HH:MM` and
an observer code. Fill only the fields supported by the visit.

- **length_m** measures the same segment as the model in metres. The check
  reports measured length minus model length. Record usable queue space
  separately in **notes**, including any obstructions or uncertain endpoints.
- **turns_seen** accepts `left`, `through`, `right` and `u-turn`, separated by
  `|`. Record movements directly observed. An unseen turn may still be legal.
  The check flags observed directions absent from the model's outgoing links.
- **lane_change_blocked** accepts `yes` or `no`. Leave it blank if unknown.
- **notes** can also record the observation duration, signs, lane-count
  differences and cases where the modeled lane cannot be matched on site.

The check never changes the network or signal status. Keep completed sheets
in the ignored `data/observed/` directory. Use the separate 15-minute counts
protocol for movement volumes.

## What the published study gives us

Bajracharya and Dhungel (2023) report cycles of 115 s (Keshar Mahal, 5 phases) and 116 s (Durbar
Marg, 3 phases). They do not report phase splits or turning counts. The cycles may have changed
since, so use them only as a starting value and label them `published`, not `observed`.
