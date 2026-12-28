# Published evidence for the corridor

What other people have measured in Kathmandu that bears on this model. Collected 2026-12-22.
These are published sources and derived checks. We lack verified field observations matched to the simulated approaches.

## What we found

| Source | What it measured | Use here |
|---|---|---|
| [Yadav and Marsani (2019)](https://www.ijresm.com/Vol.2_2019/Vol2_Iss11_November19/IJRESM_V2_I11_26.pdf), IJRESM 2(11) | Stop-line width and saturation flow of 19 lane groups at other Kathmandu junctions ([values](kathmandu_saturation_flow.csv)) | Capacity check below |
| [Shrestha and Marsini (2014)](https://conference.ioe.edu.np/ioegc2014/papers/IOE-CONF-2014-51.pdf), IOE Graduate Conference | Saturation flow = 525.88 x width in metres (PCU/h), from Koteshwor, Tinkune and Jadibuti. PCU: car 1, truck 2.65, bus 2.19, two-wheeler 0.25, microbus 1.67, tempo 1.3 | PCU values |
| [JICA (2012)](https://openjicareport.jica.go.jp/pdf/12082459_01.pdf), Table 4.3.2 | Average pavement width and approximate lane count of whole roads: Durbar Marg 15.37 m and 4 lanes, Chabahil to Narayanhiti Path 7.75 m and 1.5 to 4 lanes, Narayanhiti Path to Uttar Dhoka 8.56 m and 2 lanes | Lane-count check below |
| [Photo of Durbar Marg by Kp217c](https://commons.wikimedia.org/wiki/File:Narayanhiti_Museum_%28Former_Royal_Palace%29_as_seen_from_from_Durbar_Marg.jpg), Wikimedia Commons, CC BY-SA 4.0, dated 1 November 2015 | One dashed lane line on the northbound side, west of the median, so at least two marked lanes. The left edge of the road is cropped | Lane-count check below. Only linked, not copied |
| Bajracharya and Dhungel (2023), already cited | Counts, geometry and phase times at **Keshar Mahal and Durbar Marg**. The paper prints only cycle lengths and results | Data request drafted for the owner to send |
| [Nepali, Bohara, Lama and Thapa (2024)](https://doi.org/10.46610/JOCCE.2024.v010i01.003), JOCCE 10(1), 22-31 | Three days of peak-hour volumes and geometry at **Kesharmahal and Narayanhiti**. Abstract says both run over capacity | [Public text reviewed](../results/robustness/information/fieldwork.md). Need direction and movement data before calibration |

## Capacity check

`python scripts/check_capacity.py` compares each signal approach with the measurements.

- Our through-origin fit to the 19 published lane groups gives 524 PCU/h per metre. Yadav and Marsani’s published width model includes an intercept.
- One model lane gives about 1,805 PCU/h under the original conversion. Using the JICA factors from the measurement paper with light truck and minibus proxies gives 1,728 PCU/h. This does not validate the vehicle settings.
- The [historical ratios](capacity_check.csv) span 0.49–1.53 times the fitted benchmark. Five approach edges exceed 1.50. With the JICA proxies, ratios span 0.47–1.47 and none exceed 1.50. See the [model and conversion checks](../paper/review/capacity.csv). Neither calculation measures the actual capacity of these approaches.
- OpenStreetMap tags Durbar Marg as 4 lanes in **each** direction. JICA's inventory gives about 4 in **total**.
  One 2015 photo shows a single dashed line northbound. That fits two lanes better than four, but it shows
  one spot, not the stop line, and part of the road is out of view. It does not settle the count.

Limits: the tagged widths are themselves unverified, JICA's figures are averages over whole roads from 2012, the
19 sites are other junctions, and the class mix behind the conversion is assumed. This is a plausibility
check. It does not calibrate anything.

## Lanes seen from above

[Satellite imagery](https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer) of 15 December 2025 (Esri World
Imagery, Vantor GeoEye-1, 0.46 m) was measured at all 14 stop lines. [Readings](corridor_lanes_imagery.csv). The images are not stored here.

- Durbar Marg northbound: two marked lanes in about 10 m. The map says four in 9 m.
- Durbar Marg eastbound and the road to Keshar Mahal: two lanes each way, about 7 m per direction. The map says two in 4.5 m.
- Sama Marg from the north: a 4.1 m stop line, so one lane. The map says two in 4.5 m.
- Keshar Mahal north and south: no lane lines, and at least two vehicles abreast in about 7 m. The map says one lane.
- Seven stop lines are hidden by shadow, trees or vehicles.

One reader, one image, widths to about 1 m. A site visit is still needed for the hidden approaches and for how traffic queues.

## What it means

Controller rankings were computed on these capacities. On a [copy with matched lane counts](../results/robustness/r3/README.md#r3j-lane-counts-matched-to-measured-discharge)
delays rise sharply and four of nine leaders change. On site, **count the marked lanes and measure the stop-line width of every
approach** before anything else: it takes minutes and settles the largest known error in the network.
