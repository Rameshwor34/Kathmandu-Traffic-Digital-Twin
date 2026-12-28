# Narayanhiti pilot | field and transcription guide

**Status — blank planning materials.** The first research question is how the observed vehicle mix and exit choices differ between two peaks on one day. The pilot covers three hours at one junction. The [full corridor protocol](README.md) adds other junctions and an off-peak hour. Keep the two designs separate.

## Before departure

**Working alone?** Open the [offline one-camera checklist](solo-video.html) in a browser. Check a two-minute sample first. Run `python scripts/clip_check.py "path/to/test.mp4"` with FFprobe available for technical metadata and a storage estimate. This utility does no tracking or counting. Use private local storage. Record clip ID, start and end to the second in Nepal time, gaps, visible origins, exits and signal groups, obstructions and control changes. Start at 08:27 and 16:27 and finish at 10:02 and 18:02 for recording margins. Analyze only the prescribed bins.

The paired manual review below expects distinct simultaneous counters and an independent repeat. A recording can be reviewed later in separate passes. Keep the same reviewer ID across their passes. Preserve the resulting flags if a solo reviewer handled every leg or if no independent reviewer is available. Do not invent separate observers. Keep automated proposals and human corrections separate and verify counts against blinded manual samples before reporting accuracy.

* Select an ordinary weekday, check access, weather, holiday and disruption notices. The proposed Tuesday 12 January 2027 is provisional. Use the actual date on the forms. Use local Nepal time (UTC+05:45) throughout.
* Find [Narayanhiti Path / Hattisar Sadak, 31151322](https://www.openstreetmap.org/?mlat=27.713670&mlon=85.321945#map=19/27.713670/85.321945). The map pin is the model centre. Confirm street names and draw north, entry roads, exits, stop lines, pedestrian crossings, signal heads, signs, barriers, sight lines and turning restrictions. Label the side traffic **comes from**. The published north label remains unresolved. If the T layout differs, preserve your sketch and remap before using these sheets.
* Stand only where the entire observation can be done safely without blocking the footpath. Use reflective clothing in low light. Stop if requested or visibility becomes inadequate. Keep notes anonymous. [Nepal Traffic Police pedestrian guidance](https://traffic.nepalpolice.gov.np/notices/45/).
* Arrive at 08:10 and 16:10. Use one counter per approach, a separate signal recorder and a fifth observer for the two independent repeat intervals. Bring synchronized clocks, spare pens, tally pads, clipboards and power. Do a short practice count, discard it and start together on the quarter hour. If alone, a site sketch, signal check, separate takeover watch or one-leg sample is useful. Keep rotated or sampled counts explicitly partial.

| Origin | Vehicle heading | Left exits | Through exits | Right exits | U-turn exits |
|---|---|---|---|---|---|
| E | west | S | W | check layout | E |
| S | north | W | check layout | E | S |
| W | east | check layout | E | S | W |

## Count and check

1. Count 08:30–10:00 and 16:30–18:00. Start bins at 08:30, 08:45, 09:00, 09:15, 09:30, 09:45 and 16:30, 16:45, 17:00, 17:15, 17:30, 17:45. Record the instant the vehicle front crosses the stop line. If absent, draw one fixed reference line on the sketch. Follow the vehicle to identify the exit. A crossing exactly on a boundary goes in the new bin. End times are excluded.
2. Use driver-relative left, through, right or u-turn. Use motorcycle (including scooters), car/taxi (cars, taxis, jeeps, SUVs), microbus/van (also tempos and e-rickshaws), bus (including minibuses), truck (including tippers, tractors and pickups carrying goods) or other (including bicycles and carts). Count each vehicle once. Exclude pedestrians. Keep raw vehicle counts without passenger-car conversion.
3. Record 15-minute totals, including verified zeros, by approach × turn × class. A crossing in a prohibited direction is still a crossing. Flag it. Leave incomplete cells blank and retain the evidence of gaps separately. Never infer a zero from the map. If overwhelmed, record exact time and affected classes, preserve partial tallies and arrange more counters for a repeat.
4. Observer Q counts **E 09:30–09:45** and **S 17:00–17:15** independently of the main counters. These slots are design choices set before observation. Keep originals separate and compare all 24 cells per slot. Review zero/nonzero mismatches and absolute differences over 10% of the second count, a stricter screen than the general protocol. Correct a documented transcription error only on a copy. Leave unresolved disagreements flagged. Do not average to pass a check.
5. During each peak record signal state (cycling, flashing or dark), manual direction (yes, sometimes or no), change times, turns banned and usable lanes. Start with a reference green onset and record six successive onsets for five complete cycles. Record each phase's green, amber, red onset and next conflicting green on one stopwatch. Green and amber durations are differences of adjacent times. Red clearance runs from amber end to the next conflicting green. Do not use the whole red period. Keep separate arrows, overlap and hand control in the raw chronology. Repeat a check if control changes.
6. For every bin record weather and surface, unusual events, interruptions, diversions, spillback and the exact time/leg affected. Note whether traffic is still queued after green. A stop-line total under congestion measures discharge. A study of arrivals requires another observer at a fixed upstream line and records of queue change, spillback and intermediate entries/exits.

## Digital records

Keep originals in a private folder outside version control. Work on copies. For a new date, run from the repository root in PowerShell. Set the date to the actual visit. Creation never overwrites a folder.

```powershell
$python = ".\.venv\Scripts\python.exe"
$day = "2027-01-12"
$pilot = "data/observed/narayanhiti-$day"
& $python scripts/narayanhiti_pilot.py create $pilot --date $day
```

For each of morning and evening, preserve headers and import keys as text. Keep leading zeros in HH:MM. Use one local date throughout.

| File | Input |
|---|---|
| counts.csv | Only fill count and anonymous observer. There are 432 rows per peak. Use the printed spellings, including slashes and u-turn. |
| coverage.csv | For each approach use full, partial or missed. Record conditions for every bin, using normal if uneventful. Include exact gaps, affected cells and causes. |
| recount.csv | Enter the independent count and code in all 24 cells. |
| signal_observations.csv | One row per phase with am or pm, check start HH:MM, state, manual control, cycle index 1–5, green group such as E+W, green, amber, red clearance and repeated full cycle length in seconds to one decimal. Record restrictions and actual lane use. Keep additional checks in separate logs. For inactive control log status and leave unavailable timings empty. |
| notes.json | Set signal_cycling and police_override to true, false or null if unknown. Any takeover counts as an override. Enter length_s and each origin's total green_s for each complete cycle. Leave unknowns null. Include site confirmation, observer assignments, weather, visibility, sampling, incidents, video yes/no and discrepancies in notes. |

```powershell
& $python scripts/narayanhiti_pilot.py review $pilot
```

A nonzero exit means review is needed. Count issues withhold the affected session's summaries and the paired comparison. Timing flags, including a cycle range above 10% of the mean, are separate. Flashing, dark or manually directed traffic can still supply descriptive counts. Review original phase records and manual periods before interpreting any timing. A recorded zero on an entire leg or a twofold change between adjacent bins prompts review. The checks cannot establish actual independence, permissions, visibility or physically valid phase order.

Preserve the input hashes and original and reconciled versions. Use the morning as the reference and reserve evening for a descriptive transfer check. For each origin the report computes half the sum of absolute differences between morning and evening turn shares. Zero means identical shares and one means disjoint movements. Zero crossings in either peak make the comparison undefined. Report the raw totals alongside this distance. One day cannot establish normal variation, identify origin–destination demand or validate controller performance.

## Two additional research questions

* **Officer intervention.** Observe [Narayanhiti](https://www.openstreetmap.org/?mlat=27.713670&mlon=85.321945#map=19/27.713670/85.321945) and [Keshar Mahal](https://www.openstreetmap.org/?mlat=27.713651&mlon=85.315395#map=19/27.713651/85.315395) for one continuous hour each. Use comparable weekday times such as 08:30–09:30. Assign a dedicated observer or schedule separate visits. Start when direction replaces normal signal control and stop on handback. Record presence without intervention separately. One continuous episode can serve several approaches. Count overlapping episodes in visits.csv, including a confirmed zero after a full watch. In events.csv use seconds from visit start, approach of origin or mixed, and censor flags. Already underway means start 0 and left flag 1. Still underway means end 3600 and right flag 1. Otherwise flags are 0. Preserve interrupted watches and repeat. Two hours cannot establish a population rate.
* **Camera misses.** Only use permitted, privacy-protected footage. Record exact times, view, occlusion, lighting, detector version and settings. Two reviewers independently label crossings by class, time and origin. Preserve disagreements. Predefine a time tolerance, match each crossing and detection at most once with the same class and direction, audit ambiguous pairs and retain unmatched predictions. A wrong class contributes a miss and a false positive. For detection.csv use one full 15-minute bin inside a visit, offset 0, 900, 1800 or 2700 seconds. Report manual, matched, false_positive and second_manual for each class. Leave shorter clips separate. With no detector or no permission, leave the file header only.

```powershell
& $python scripts/field_follow.py review "$pilot/observations"
```

## Later corridor work

First survey Keshar Mahal and Durbar Marg, then complete Hattisar and Sama Marg as resources permit. Confirm each signal at a weekday peak and off-peak. For a full counted day use both peaks and a distinct hour between 11:00 and 15:00 at each selected site, for example 12:00–13:00. Repeat comparable weekdays before claiming stability. The pilot alone cannot replace these observations.

Use [the lane and width instructions](../../docs/corridor-field-check.md) and private copies of corridor-approaches.csv and corridor-lanes.csv. Preserve model columns. Record local date/time, observer, marked lanes, side-by-side queues at red, median, usable width in metres for that inbound direction, method and uncertainty. Leave unsafe or unavailable measurements blank. Number lanes from the driver's left starting at 0. Record turn arrows, actual exits and lane-change blockage. Follow the Durbar Marg northbound connector, check two versus four lanes per direction, verify westbound Hattisar lane use and examine Keshar Mahal's short link. These are model assumptions to check.

Map references and model geometry © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
