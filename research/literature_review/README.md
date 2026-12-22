# Literature review

This folder holds the reading list behind the Kathmandu Traffic Digital Twin (KTDT) paper:
40 papers from Q1 journals (SJR 2025) or A* conferences (ICORE), each with an open PDF link,
plus a short synthesis of what each group of papers means for this project.

| File | What it holds |
|---|---|
| [`papers.csv`](papers.csv) | The 40 papers: theme, authors, venue, rank, rank evidence link, DOI, PDF link, PDF version, licence, and whether the PDF may be committed |
| [`rank_evidence.md`](rank_evidence.md) | How each venue's Q1 or A* rank was checked on 2026-12-18, with the source for each |
| [`excluded.md`](excluded.md) | Papers that were considered and left out, with the reason, plus local Kathmandu studies that are cited but do not count toward the 40 |
| [`search_2026-12-22.md`](search_2026-12-22.md) | Structured search behind the paper's novelty statement: queries, counts and closest work |
| [`fetch_papers.ps1`](fetch_papers.ps1) | Downloads all 40 PDFs into `papers/` on your machine and writes a SHA-256 manifest |
| [`papers/`](papers/) | The PDFs. Seven tracked PDFs out of eight approved for redistribution |

## How the list was built

1. **Scope.** A paper had to bear on something this repository does or plans to do: an OSM-derived
   SUMO network, synthetic and later observed demand, fixed-time / Webster / actuated / max-pressure
   control, RL control later, robustness of controller rankings to demand uncertainty, the statistics
   used to compare controllers, and (later, and only with observed data) traffic forecasting and
   video-based counting.
2. **Venue rank.** Journals had to be Q1 in at least one subject category in SCImago SJR 2025, the
   latest edition (Scopus data as of March 2026). Conferences had to be A* in the ICORE (CORE)
   conference ranking. AAMAS was dropped because ICORE ranks it A, not A*. Details and sources are in
   [`rank_evidence.md`](rank_evidence.md).
3. **Open PDF.** Each title links to a free PDF of that paper: the publisher's open-access file, a
   proceedings file (CVF, ECVA, PMLR, NeurIPS, IJCAI), an institutional repository copy, an author
   copy, or the arXiv version of the same paper. Every link was opened on 2026-12-18 and its title,
   authors and venue checked against the PDF text. The `pdf_version` column says which version it is.
   Where the arXiv title differs from the published title, both are recorded.
4. **Licence.** A PDF is committed to this public repository only when its licence allows
   redistribution (CC BY or CC BY-NC-ND). The other 32 are linked, not committed.

Nothing in this folder reports a KTDT result. The project has no observed counts and no controller
comparison yet, so the synthesis below says what each paper means for the planned work, not what
KTDT found.

## Synthesis by theme

### 1. Digital twins and simulation testbeds (5 papers)

Kušić et al. (2023) build a motorway digital twin that keeps a SUMO model synchronised with live
detector data. It is the closest published definition of what "digital twin" should mean for this
repository: a simulation that is continuously fed by observed data. KTDT does not meet that bar yet,
because its demand is synthetic and no live feed exists, so the paper should describe KTDT as a
reproducible testbed that is twin-ready, not as a twin.

Flow (Wu et al., 2022), CityFlow (Zhang et al., 2019), LibSignal (Mei et al., 2023) and RESCO
(Ault and Sharon, 2021) are the standard open environments and benchmarks for learning-based traffic
control. Flow and RESCO run on SUMO, as KTDT does. RESCO argues for shared, documented benchmark
scenarios, and LibSignal runs the same algorithms on more than one simulator. Together they support
two KTDT design rules: pin the simulator version (SUMO 1.29.0) and publish the exact scenario files and seeds.

**Gap for KTDT.** These benchmarks use lane-disciplined road networks in North America, Europe and
China. None models a motorcycle-dominant South Asian city built from OpenStreetMap with its data
provenance recorded.

### 2. Network data from OpenStreetMap (2 papers)

Boeing (2017) introduces OSMnx, which KTDT uses to download and simplify the valley's street network.
Barrington-Leigh and Millard-Ball (2017) estimate that OpenStreetMap's road map was more than 80%
complete worldwide and that completeness varies by country. For KTDT this means OSM attributes that
matter to simulation, such as lane counts (tagged on only 8.2% of edges in the v2 network) and signal
locations, must be treated as uncertain. That is why the corridor junctions carry
`field_status: unverified` until someone checks them on site.

### 3. Demand estimation and urban travel patterns (4 papers)

Osorio (2019) calibrates high-dimensional OD demand for a stochastic simulator of a large network.
Krishnakumari et al. (2020) estimate OD matrices from data for large networks. Both rely on traffic
counts that KTDT does not have yet. Wang et al. (2012) use phone data to show that the traffic on a
congested road comes mostly from a few source areas, and Çolak et al. (2016) show that cutting a
targeted small share of trips relieves congestion far more than cutting trips at random. Both say
that which trips are in the demand matters, not only how many.

**Meaning for KTDT.** Calibrating demand needs the turning counts in
[`../data_collection_protocol/`](../data_collection_protocol/). Until then, the honest design is the
one already planned: treat demand as a controlled, uncertain input and test whether controller
rankings survive across demand levels and OD patterns.

### 4. Max-pressure control (4 papers)

Levin et al. (2020) make max-pressure work with a fixed cyclical phase order, which matters wherever
drivers expect phases in a set sequence, as at Kathmandu's signals. Tsitsokas et al. (2023) combine
max-pressure with perimeter control on a large congested network. PressLight (Wei et al., 2019) learns
a policy with a pressure-based reward, and Zhang et al. (2022) show that a max-pressure controller with
a better state representation is competitive with recent RL methods.

**Meaning for KTDT.** Max-pressure is one of the four planned S7 baselines. Levin et al. give the
cyclic variant to implement if the acyclic one produces phase orders that are not realistic for the
corridor. Zhang et al. are a reason to tune the classical baselines carefully before claiming any RL
gain.

### 5. Reinforcement learning for signal control (9 papers)

IntelliLight (Wei et al., 2018), MPLight (Chen et al., 2020), AttendLight (Oroojlooy et al., 2020)
and MA2C (Chu et al., 2019) are the main single- and multi-agent deep RL designs. Mei et al. (2023)
study control when some detector data is missing, and Da et al. (2024) address the gap between
simulated and real dynamics. Savithramma and Sumathi (2023) apply RL to heterogeneous traffic, the
setting closest to Kathmandu among the Q1/A* papers found. The surveys by Haydari and Yilmaz (2022)
and Noaeen et al. (2022) review the state, action and reward designs used across the field.

**Meaning for KTDT.** RL stays disabled (`configs/control/control.yaml`) until the four classical
baselines are implemented and compared, as `docs/PLAN.md` requires. Missing data and the
sim-to-real gap are real risks here, because Kathmandu has no public detector feed.

### 6. Evaluation and statistics (4 papers)

Henderson et al. (2018) show that deep RL results change with random seeds and implementation
details. Agarwal et al. (2021) recommend interval estimates and robust aggregate metrics over point
estimates from a few runs. Demšar (2006) sets out non-parametric tests for comparing methods over
many conditions, such as the Wilcoxon signed-rank test, and Benavoli et al. (2017) give a Bayesian
alternative.

**Meaning for KTDT.** These papers back the S8 plan: at least 10 seeds per condition, 95% confidence
intervals, paired Wilcoxon signed-rank tests on shared seeds with Holm correction, and Kendall's tau
for ranking stability across scenarios. The control config lists 3 seeds today (42, 123, 2026);
S8 must raise that to at least 10.

### 7. Traffic forecasting (9 papers)

DCRNN (Li et al., 2018), STGCN (Yu et al., 2018), ASTGCN (Guo et al., 2019), Graph WaveNet (Wu et
al., 2019), GMAN (Zheng et al., 2020) and AGCRN (Bai et al., 2020) are the main graph-based
spatio-temporal forecasting models. Jiang and Luo (2022) survey them. LargeST (Liu et al., 2023) and
BasicTS (Shao et al., 2025) show that results depend heavily on the dataset and that simple baselines
are often competitive on fair benchmarks.

**Meaning for KTDT.** `docs/PLAN.md` rules out any forecasting claim on synthetic demand, because a
model would only learn the generator. These papers are cited for future work, once observed counts or
a public feed exist, and BasicTS is the reason to compare against simple baselines first.

### 8. Measurement (3 papers)

pNEUMA (Barmpounakis and Geroliminis, 2020) shows how drone video can record every vehicle in a dense
city, including many motorcycles (in Athens). YOLO (Redmon et al., 2016) and ByteTrack (Zhang et al.,
2022) are the detection and tracking methods behind most video counting tools.

**Meaning for KTDT.** Manual turning counts come first. Video counting is optional, and if used, the
privacy rules in the data collection protocol apply (no faces or plates published, raw video private).

## Local Kathmandu studies

Studies of Kathmandu itself are published in local venues that are not Q1 or A*. They are essential
context, so they are cited but listed separately in [`excluded.md`](excluded.md) and do not count
toward the 40. The main one is Bajracharya and Dhungel (2023), which reports signal cycles at Keshar
Mahal and Durbar Marg.

## References

The full list with links is in the main [README](../../README.md#references) and in
[`papers.csv`](papers.csv).
