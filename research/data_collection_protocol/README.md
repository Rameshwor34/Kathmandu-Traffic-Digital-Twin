# Field data collection protocol

Status: **planned. No field data has been collected yet.** Every signal programme and every
demand file in the repository is synthetic or published until a session under this protocol
has been run and its files are labelled `observed`.

For the first three-hour visit, use the [Narayanhiti pilot guide](narayanhiti.md).
It has a dedicated two-peak review, coverage log and independent recount.
The full corridor day below also includes an off-peak hour.

This folder turns the draft protocol in `docs/PLAN.md` ("Manual turning-count protocol") and
the checklist in `docs/corridor-field-check.md` into one procedure with fixed file formats, so
that the counts can be loaded by a script without hand edits. Where this file and those two
disagree, `docs/PLAN.md` wins and this file should be corrected.

## 1. Why the counts are needed

The S6–S8 study ranks signal controllers (fixed-time, Webster, actuated, max-pressure) on a
four-junction corridor under synthetic demand. Field data serves three narrow purposes:

1. **Signal status.** Confirm which corridor signals actually run without police override.
   OSM `highway=traffic_signals` tags are not proof of operation (47 tagged nodes = 26 junction
   groups in the valley network; police reported 61 operating valley-wide in mid-2026 without
   listing them).
2. **Signal timing.** Replace published cycle lengths (115 s Keshar Mahal, 116 s Durbar Marg,
   Bajracharya and Dhungel 2023) with observed cycles and green splits.
3. **Turning proportions and class mix.** Replace the assumed mix (motorcycle 0.45, car 0.25,
   tempo 0.10, bus 0.10, truck 0.10 in `configs/demand/`) and give at least one observed demand
   pattern for the sweep.

Counts from 2–3 junctions over a few hours support a *plausibility check* of the corridor
demand. They do not support claims of calibration or real-world accuracy at valley scale, and
the paper must say so (CLAUDE.md: "No calibration or real-world accuracy claims without
observed counts").

## 2. Sites

Corridor `narayanhiti_north` (`configs/experiments/s6_corridor.yaml`), west to east:

| `junction_id` | Name | Signal evidence | Published timing | Priority |
|---|---|---|---|---|
| `313286659` | Keshar Mahal (Kanti Path / Tridevi Sadak) | OSM signal node; published study | 115 s, 5 phases | 1 |
| `durbar_marg` | Durbar Marg | published study only | 116 s, 3 phases | 1 |
| `31151322` | Narayanhiti Path / Hattisar Sadak | OSM signal node | none | 2 |
| `296319783` | Sama Marg | OSM signal node | none | 3 |

Use the `junction_id` strings exactly as written; they join the field files to the SUMO network
and the corridor config.

**Approach codes.** Name each approach by the direction traffic comes *from*: `N`, `S`, `E`,
`W` (use `NE`, `SW` and so on only where a leg is clearly diagonal). Before the first session,
draw each junction once on paper with its approach codes and photograph the sketch (no people
in frame); keep the sketch with the session notes so every later session uses the same codes.

**Movement codes.** `L` left, `T` through, `R` right, `U` U-turn. Nepal drives on the left, so a
left turn is the short turn and a right turn crosses opposing traffic.

**Vehicle classes** (fixed list; do not add classes during a session):

| Code | Includes | Maps to SUMO vType (planned) |
|---|---|---|
| `motorcycle` | motorcycles, scooters | `motorcycle` |
| `car_taxi` | cars, taxis, jeeps, SUVs | `car` |
| `microbus_van` | microbuses, vans, tempos, e-rickshaws | `tempo` |
| `bus` | minibuses, buses | `bus` |
| `truck` | trucks, tippers, tractors, pickups carrying goods | `truck` |
| `other` | bicycles, carts, anything not above | not simulated; reported |

The SUMO mapping is a modelling choice to be made in S6 and recorded in `docs/DECISIONS.md`;
the field codes do not change if the mapping does.

## 3. Session plan

Per junction, on weekdays (Sunday–Friday in Nepal; avoid public holidays, strikes, festival
weeks and days with announced road closures):

| Session | Time (NPT, UTC+05:45) | Contents |
|---|---|---|
| Morning peak | 08:30–10:00 | signal check, then turning counts |
| Evening peak | 16:30–18:00 | signal check, then turning counts |
| Off-peak | one hour between 11:00 and 15:00 | signal check, then turning counts |

Counts are recorded in **15-minute bins** (`bin_start` = 08:30, 08:45, ...). A 90-minute peak
gives 6 bins per approach × movement × class.

**Staffing.** One observer can count one approach reliably at a busy junction. With fewer
observers than approaches, count approaches in rotation (one bin each) and record that in the
notes; the analysis then treats it as a sample, not a full count. Video (below) removes this
limit because the counts can be made later.

**Order of work.** Do Keshar Mahal and Durbar Marg first (the published study covers both, so
timings can be compared). Do the signal check at each junction before any counting: if the
signal is not operating, the session still records that, and the counts are still useful as
demand data but must be flagged.

## 4. Signal check

At the start of each session, and again if anything changes during it:

1. Record date, time, observer.
2. `signal_state`: `cycling` (lit and changing), `flashing`, `dark`.
3. `police_directing`: `yes` (whole period), `sometimes`, `no`.
4. Time **5 consecutive cycles** with a stopwatch or phone timer. For each phase record green,
   amber and red-clearance seconds as seen by one reference approach, and the full cycle. Name
   phases by the approaches that get green (for example `N+S` or `E_only`).
5. Note turns banned by sign or barrier, and the number of lanes actually used per approach
   (motorcycles filtering between lanes counts as lane use only if a separate stream forms).

**Rule for `field_status`.** After all sessions at a junction, set `field_status` in
`configs/experiments/s6_corridor.yaml` to `operating` or `not_operating` with the dates in a
comment. A signal overridden by police for the whole of a peak counts as `not_operating` for a
controller comparison, and that is reported, not hidden. If two or more corridor junctions are
`not_operating`, the corridor experiment is reported as a what-if study, and the paper must not
describe the corridor as currently signal-controlled (`docs/corridor-field-check.md`).

## 5. Turning counts

- Tally with paper sheets or a tally app; transfer to CSV the same day.
- Count a vehicle when its front crosses the stop line of its approach, and assign the movement
  by the exit leg it takes.
- Motorcycles dominate; if one observer cannot keep up, count motorcycles on that approach in
  alternate 5-minute periods and say so in the notes (the analysis scales the count and widens
  its uncertainty). Never estimate a bin from memory afterwards.
- A bin interrupted by an incident (crash, VIP movement, procession, police closure) is still
  recorded, with `flag = incident` and a note.

### Optional video

Video lets one person count several approaches later and lets a second person recount a sample.

- Film from a public footpath or a building with the owner's permission. Do not film inside
  private property, police posts or military/palace grounds, and comply with any instruction
  from traffic police.
- Frame the stop lines, not the footpath. Raw video stays private (never committed, never
  uploaded to a public service).
- Any frame or clip that is published, including in the paper or the viewer, must have faces and
  licence plates blurred. Prefer publishing derived counts only.
- Automated counting from video (YOLO + ByteTrack, see `research/literature_review/`) is a
  possible later step. Any automated count must be validated against a manual recount of at
  least one bin per approach before it is used, and labelled as `observed_automated`.

## 6. File formats

Templates with the exact headers are in `templates/`. Keep one file per junction per session,
named `YYYYMMDD_<junction_id>_<session>_<kind>.csv`, for example
`20270112_313286659_am_counts.csv` and `20270112_313286659_am_signal.csv`, plus
`20270112_313286659_am_notes.md`.

### `templates/turning_counts.csv`

The first eight columns are the schema fixed in `docs/PLAN.md`; do not rename or reorder them.

| Column | Type | Allowed values |
|---|---|---|
| `date` | ISO date | `2027-01-12` |
| `junction_id` | string | one of the four ids in section 2 |
| `approach` | string | `N`, `S`, `E`, `W`, ... as drawn on the site sketch |
| `movement` | string | `L`, `T`, `R`, `U` |
| `class` | string | the six class codes in section 2 |
| `bin_start` | local time `HH:MM` | start of the 15-minute bin, NPT |
| `count` | integer ≥ 0 | vehicles in the bin; `0` is a real zero, an empty cell means not counted |
| `observer` | string | initials |

One row per date × junction × approach × movement × class × bin. Extra columns, if ever needed
(for example `flag`, `sampled`), go *after* `observer` so the PLAN schema stays a prefix.

### `templates/signal_observations.csv`

| Column | Meaning |
|---|---|
| `date`, `junction_id`, `observer` | as above |
| `session` | `am`, `pm`, `off` |
| `check_time` | local time `HH:MM` when the check started |
| `signal_state` | `cycling`, `flashing`, `dark` |
| `police_directing` | `yes`, `sometimes`, `no` |
| `cycle_index` | 1–5 |
| `phase_label` | approaches with green, for example `N+S` |
| `green_s`, `amber_s`, `red_s` | seconds, one decimal |
| `cycle_s` | full cycle in seconds (repeat on each row of that cycle) |
| `banned_turns` | for example `W:R;N:U`, empty if none |
| `lanes_used` | for example `N:2;S:2;E:3`, empty if not recorded |
| `notes` | free text, no names of members of the public |

### Notes file

A short Markdown file per session: weather, anything unusual (closures, events, police
operations), how many observers and which approaches each covered, any sampling used, and
whether video was taken (yes/no only; not where it is stored).

## 7. Storage and provenance

- Store field files under `data/observed/`, which `.gitignore` excludes, so private raw files
  (counts, notes, video) cannot be committed by accident.
- What is tracked in git: a summary per session (totals per approach × movement × class and
  observed cycle/greens) and a row in `data/registry.yaml` with the source labelled `observed`,
  the dates, and the sha256 of each raw file.
- Published values from Bajracharya and Dhungel (2023) are labelled `published`, never
  `observed`.

## 8. Quality checks before use

Run these on every session's files before they enter a scenario. Use
[`corridor_counts.py`](../../scripts/corridor_counts.py) for the full day or
[`narayanhiti_pilot.py`](../../scripts/narayanhiti_pilot.py) for the paired peaks.
Review site sketches, interruptions and phase records manually.

1. Header matches the template exactly; ids and codes are in the allowed lists.
2. No duplicate key (date, junction, approach, movement, class, bin).
3. Every approach × movement that exists on the site sketch has a row for every bin, or the
   missing bins are explained in the notes.
4. Cycle length over the 5 timed cycles varies by no more than about 10 %; if it varies more,
   the signal is probably actuated or manually overridden, and that is recorded.
5. Recount: for at least one bin per junction per session, a second count (from video or a
   second observer) is compared. Report the absolute difference; investigate any bin where the
   two differ by more than 10 % of the larger count.
6. Bin totals look plausible against the neighbouring bins (a sudden zero or a doubling gets a
   note or a flag).

## 9. Ethics and permissions

- Counting vehicles from a public footpath records no personal data. Video can, which is why
  raw video stays private and published frames are blurred.
- Ask the college supervisor whether institutional approval or a letter is needed before
  filming, and carry it if issued. If traffic police ask the observer to stop, stop.
- Never stand in the carriageway, never obstruct traffic or pedestrians, and use a reflective
  vest at the evening peak.

## 10. What is done with the data (planned, S6–S8)

1. Observed cycles and greens become the `fixed_time` baseline for operating junctions.
2. Turning proportions and the class mix become one observed demand pattern among the ≥5
   patterns in the sweep; the synthetic patterns remain and stay labelled synthetic.
3. Simulated vs observed movement counts on the counted junctions are compared with the GEH
   statistic (see `../methodology/README.md`), reported as a plausibility check only.
