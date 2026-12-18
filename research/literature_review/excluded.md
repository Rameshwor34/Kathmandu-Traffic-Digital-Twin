# Papers considered and left out

These were relevant but failed one of the three tests: venue rank (Q1 or A*), an open PDF of that
paper, or a confirmed venue. They can still be cited in the paper where they help; they just do not
count toward the 40.

## Left out of the 40

| Paper | Why it was left out |
|---|---|
| Varaiya (2013), max pressure control of a network of signalized intersections, Transportation Research Part C | Foundational for the max-pressure baseline, but no open PDF of the paper was found. Cite it from the publisher |
| Webster (1958), traffic signal settings, Road Research Technical Paper 39 | The source of the Webster baseline, but a government technical paper, not a ranked venue. Cite it anyway, because S7's unit test checks against it |
| Lopez et al. (2018), Microscopic traffic simulation using SUMO, IEEE ITSC | The SUMO reference paper, but ITSC is not A*. Cite it anyway as the simulator reference |
| Codecà et al., Luxembourg SUMO Traffic (LuST) scenario, IEEE Intelligent Transportation Systems Magazine | The repository copy is not open access, so no open PDF |
| Antoniou et al. (2016), benchmarking OD estimation and prediction algorithms, Transportation Research Part C | Only the earlier TRB conference manuscript is open, not the journal paper |
| Ault, Hanna and Sharon (2020), learning an interpretable traffic signal control policy, AAMAS | AAMAS is ICORE A, not A* |
| Ni et al. (2023), two-wheeler multi-interaction simulation on mixed-traffic road segments, Physica A | Physica A is SJR 2025 Q2. Still worth citing for motorcycle modelling |
| Robbennolt, Chen and Levin (2022), cyclic and non-cyclic max-pressure microsimulation, Transportation Research Record | TRR is not Q1 |
| Gregoire et al., capacity-aware back-pressure signal control (arXiv 1309.6484) | The journal version and its rank could not be confirmed |
| Zang et al. (2020), MetaLight, AAAI | AAAI's proceedings site showed a bot check, so the PDF could not be confirmed |
| Boeing (2025), modelling urban networks and amenities with OSMnx, Geographical Analysis | The journal's 2025 quartile could not be confirmed |
| Punzo et al. (2015) and Ge, Ciuffo and Menendez (2014), sensitivity analysis of traffic simulation models, IEEE T-ITS | No open PDF found |
| Das and Maurya (2018), mixed traffic review, Transport Reviews | No open PDF found |

## Local Kathmandu studies (cited, not counted)

These are the studies of the actual corridor and valley. They are not in Q1 or A* venues, but the
paper needs them, because no Q1 or A* study covers these junctions.

| Study | Use in KTDT |
|---|---|
| Bajracharya, N. and Dhungel, S. (2023). Urban Intersection Modelling for Signal Coordination and Adaptive Traffic Control under Heterogeneous Traffic Condition: A Case study of Keshar Mahal and Durbar Marg Intersections. 2nd International Conference on Integrated Transport for Sustainable Mobility, Kathmandu. [PDF](https://soten.org.np/Uploads/Conference/6AWSEZ3TBR_Urban%20Intersection%20Modelling%20for%20Signal%20Coordination%20and%20Adaptive%20Traffic%20Control%20under%20Heterogeneous%20Traffic%20Condition.pdf) | Published cycles: 115 s with 5 phases at Keshar Mahal, 116 s with 3 phases at Durbar Marg, 225 m apart. Labelled `published`, not `observed`, in `configs/experiments/s6_corridor.yaml` |
| Online Khabar (2026), Kathmandu traffic police shift to technology-driven enforcement. [article](https://english.onlinekhabar.com/kathmandu-traffic-police-shift-to-technology-driven-enforcement.html) | Police report of 61 signalised intersections operating valley-wide in mid-2026, without a list. A news report, not research; used only to explain why each signal needs a site visit |
