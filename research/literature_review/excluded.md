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

## Recent closest work (2025-2026), cited but not counted

Found after the 40 were fixed. None has a confirmed Q1 or A* venue, so they stay out of
`papers.csv`, and their PDFs are not committed. Records and relevant passages were checked
online on 2026-12-22. Re-read a paper in full before citing a detail not listed here.

| Paper | Status | Relevance | Difference from KTDT |
|---|---|---|---|
| Aharoni, N. (2026). Timing Sensitivity in Actuated Traffic Signal Control: A simulation study on one urban network. [arXiv:2609.38280](https://arxiv.org/abs/2609.38280) | Preprint | 240 runs on a central Tel Aviv network. At the top load, actuation with maximum green at twice the planned split was 57.4% worse than the original fixed plan, and at 1.25 times it was 70.7% better. Neither timing sweep brackets an optimum | Own TypeScript simulator. No Webster, coordination or max-pressure, and one demand pattern. The outcome is time per offered trip, not our delay measure. The author names matched replication in SUMO and field calibration as needed |
| Riehl, K., Kouvelas, A. and Makridis, M. A. (2026). sumoITScontrol: Traffic Controller Collection for SUMO Traffic Simulations. SUMO Conference Proceedings 7, 197-243. [doi:10.52825/scp.v7i.3284](https://doi.org/10.52825/scp.v7i.3284), [arXiv:2604.23240](https://arxiv.org/abs/2604.23240) | Published, no Q1 or A* rank found | Controller library with replicated, tested comparisons. Supports the S8 statistics | A toolkit, not a demand study. Its max-pressure counts vehicles waiting on incoming links. Ours also subtracts downstream vehicles. The code is GPL-3.0: do not copy or vendor it |
| Kwesiga, D., Guin, A., Abdelghany, K. and Hunter, M. (2026). Evaluating the Robustness of Reinforcement Learning based Adaptive Traffic Signal Control. [arXiv:2603.15283](https://arxiv.org/abs/2603.15283) | Preprint | Relates performance to O-D dissimilarity (1 − SSIM). RL trained on one pattern degrades on dissimilar demand, and training on several is robust | One SUMO intersection, RL against actuated control optimised for each test pattern. No ranking across classical families. Demand robustness of a controller is therefore not new by itself |
| Tan, C., Hu, Q. and Wang, M. (2026). Regret-Based Max-Pressure Traffic Signal Control under Uncertain Traffic States. [arXiv:2610.32290](https://arxiv.org/abs/2610.32290) | Preprint | Scores uncertainty by phase-selection regret. 28-intersection SUMO network with detector undercount and failure | Uncertainty in the measured state inside one controller family. R2 studies uncertainty in demand across families. It challenges our perfect-detection assumption |
| Nandakumar, A., Banerjee, C. and Vanajakshi, L. D. (2025, v2 2026). Reinforcement Learning based Traffic Signal Control for Queue Minimization: From Lane-based to Laneless Traffic. [arXiv:2509.21745](https://arxiv.org/abs/2509.21745) | Preprint | Laneless mixed traffic (64% two-wheelers) at a junction near Chennai airport. SL2015 with 0.8 m lateral resolution and 0.5 m lateral gap, left-hand traffic. Tests +35% and random +10 to 60% demand | Single junction, RL focus. Queues barely changed under the surges, and the authors draw no robustness conclusion from them. Its parameters would be labelled `published, Chennai` in any ablation. Do not copy code: its licence has not been checked |

One web search for further work on controller rankings under uncertain demand (2026-12-22)
found nothing closer. That is not a systematic search, so the paper must not say "first" or
"novel" on this basis.
