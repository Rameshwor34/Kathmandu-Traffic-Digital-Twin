# Narayanhiti North field pilot

Provisional date Tuesday 12 January 2027, pending site access, holiday and weather checks. Blank templates only. No observations have been made.

1. Confirm junction 31151322 and inbound E, S and W legs against the streets and map. Check turn restrictions, marked versus usable lanes and signal operation. Regenerate the templates if this changes. Observe from a safe public location. Use anonymous observer codes.
2. Assign one counter per approach and a separate signal recorder. Synchronize to Nepal time. Count 08:30–10:00 and 16:30–18:00 in six 15-minute bins per visit. Record each movement and vehicle class once at the stop line. Enter 0 for verified absence and leave missing observations blank. Preserve the labels in counts.csv.
3. Use signal_observations.csv for at least five complete cycles per visit. Record green, amber, red, phase order, lanes, police control and interruptions. Repeat an independent count for at least one bin each visit. Investigate disagreements above 10% against the independent count and all zero/nonzero disagreements. Preserve originals.
4. Separately observe two junctions one hour each. Record takeover start/end, approach served and handback. Log exposure even if zero events. For camera loss, use permitted short clips only, avoid identifying people or plates, double-label motorcycles and other classes, and report missed/true counts by class. Keep recordings private.
5. Check the repository data collection protocol and scripts/corridor_counts.py before importing. Keep raw and reconciled sheets separate. Use one session to estimate turning shares and the other as a first transfer check. Collect additional weekdays before generalizing. Single-junction totals cannot determine corridor OD demand.

## Align the site before comparing published counts

Use these links to identify the modelled junctions. They point to network centres, not observation positions. Confirm the legs at the site. The local SUMO coordinates include a translation of −326888.94 m east and −3053273.29 m north from UTM zone 45N. Subtract the translation before using the repository’s projected-to-geographic conversion.

| Modelled junction | Local x, y (m) | Approximate latitude, longitude | Inbound legs |
|---|---:|---|---|
| Narayanhiti Path / Hattisar Sadak | 7672.90, 13338.39 | [27.713670, 85.321945](https://www.openstreetmap.org/?mlat=27.713670&mlon=85.321945#map=19/27.713670/85.321945) | E, S, W |
| Keshar Mahal | 7026.96, 13345.09 | [27.713651, 85.315395](https://www.openstreetmap.org/?mlat=27.713651&mlon=85.315395#map=19/27.713651/85.315395) | E, N, S, W |

Network geometry © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The coordinate test checks conversions, not present-day lane use.

[Nepali et al. (2024), pp. 25–29](https://www.researchgate.net/publication/378204692_Assessment_of_Traffic_Characteristics_at_Major_Urban_Road_Intersection_of_Kathmandu_Valley_A_Case_Study_of_Khanivivag_Kesarmahal_and_Narayanhiti_Intersections) · [Journal record](https://doi.org/10.46610/JOCCE.2024.v010i01.003)

The authors describe three days of camera counts in quarter-hour bins. Compare only 09:30–10:00 and 16:30–17:30 NPT with the current sessions. Keep the remaining field bins for local analysis. The authors discuss police direction. Record actual control during each visit.

The paper's Table 6 lists east, west and north for Narayanhiti. The model's incoming edges at 31151322 originate east, west and south. Whether the labels indicate origin or heading is unresolved. Confirm the exact junction and direction convention on the ground before any comparison. Do not substitute Table 2's conversion example, Table 3's Kesharmahal turns or Table 6's hypothetical replacement delays for observed local demand. The flow diagram in Figure 3 was unavailable as numeric data in the accessible text. No raw counts were imported.

## Anonymous field records for the follow-ups

Run `python scripts/field_follow.py create NEW_FOLDER` once, then `python scripts/field_follow.py review NEW_FOLDER` after observation. The two suggested junctions are Narayanhiti Path / Hattisar and Keshar Mahal. Synchronize clocks before recording. Keep working copies and any video outside Git.

* **visits.csv** requires a full uninterrupted 3,600 seconds per site, local start HH:MM, date YYYY-MM-DD, anonymous observer code and a confirmed count of episodes overlapping the visit. A verified zero is valid. A blank or interrupted visit cannot be treated as zero. Count one continuous episode across changes of directed approach.
* **events.csv** records offsets in seconds from the visit start. Clip ongoing interventions to the visit boundary. Mark left_censored as 1 for a takeover already underway at entry, and right_censored as 1 if still underway at exit. Use 0 otherwise. Approach codes describe where vehicles came from. Use mixed if several approaches were served. The checker excludes partial episodes from duration estimates and left-censored starts from incidence.
* **detection.csv** is optional until a permitted, independently reviewed clip is available. Each row covers one visit, starting offset of a full 15-minute bin (0, 900, 1800 or 2700), approach and class. Use motorcycle, car/taxi, microbus/van, bus, truck or other. Count distinct manual crossings, one-to-one matched detections, unmatched positive detections and the independent second manual tally. Review any disagreement over 10% of the second tally or any zero/nonzero mismatch. For a shorter labelled clip, retain a separate record of its exact duration. Do not fill a full bin with partial observations. A missing row supplies no evidence. A class with no true crossings has an undefined miss rate.
* Preserve the spellings in the desktop tally files. The general repository protocol uses L/T/R/U, car_taxi and microbus_van for left/through/right/u-turn, car/taxi and microbus/van respectively. Translate explicitly before using the alternate format.
