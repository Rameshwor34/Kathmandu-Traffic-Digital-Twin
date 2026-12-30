# Author review before submission

**Working candidate** — *Transportation Research Part C: Emerging Technologies*, research paper. This is a venue-fit assessment. No submission has been made. Consult the [current author guide](https://www.sciencedirect.com/science/journal/0968090X/publish/guide-for-authors) again at submission. The strongest contribution is a decision check for incomplete trips, applied to signal controllers under uncertain demand. The study offers no field performance guarantee or new controller algorithm.

**Current decision.** Hold for independent methodological and author review. The [critical review](review/critical_review.md) explains the imagery correction and the post hoc selection analysis in Tables 5–6. The [follow-up](../results/robustness/clearance/) tests the selection procedure on eight other signals and extends incomplete Kathmandu runs. A different team has yet to replicate either analysis. Treat the [supplement](information.pdf) as supporting material only.

## Current submission gate

Review the [adversarial study](../results/robustness/challenge/) and Sections 5.12–5.14. Check the shared-panel proof and [fresh-schedule decision log](../results/robustness/prospective/trace.csv). The prospective test used every extension and abstained. Keep the post hoc residual threshold separate from the planned endpoint. The independent scientific assessment remains open. Do not present the pressure reversal or the original actuation advantage as a calibrated recommendation.

The [journal guide](https://www.sciencedirect.com/science/journal/0968090X/publish/guide-for-authors) specifies a maximum 250-word abstract, one to seven keywords and three to five highlights of at most 85 characters apiece. The archive includes editable LaTeX, a separate highlights file and vector plots. Check author details and correspondence for single-anonymised review. Verify AI disclosure, figure provenance, acknowledgments, rights and declarations before submission. No external upload has been made to a journal.

## What an independent reviewer should challenge

1. **Decision loss.** Would a planner prefer maximum case-mean regret over an explicit distribution of future conditions? Nine synthetic cases recur in three uncertainty tiers. Verify the worst-case construction in equation (1), especially its single shared panel for both families. Check the accrued delay against the trip-level and draw-level bounds in Section 5.11. Account for trips still outside the network after extension. Provide a defensible distribution before interpreting a weighted mean as a local expectation.
2. **Tuning fairness.** The settings use development experiments. Separate the result of changing an algorithm from the result of extending its search range. Review the stability of the selected settings and inspect high-load non-completions.
3. **Confirmation.** Check whether each endpoint supports the actual claim. The published plan separates a relative shift from a switch. Inspect all six intervals, the two halves, the matched no-timeout subset, and the phase detector warnings on R3k and R3m. Inspect Sama Marg phase 9 on the imagery copy before making any geometry claim.
4. **Transfer.** The two fleet comparisons each cover one junction. The eight-signal study uses a different network, one source hour, retuning and jam-aware detection. Review its pressure stage omissions and intervention counts. None of the three tests supplies independent motorcycle counts. Evaluate the model's lack of filtering, the use of common fleet proportions across road types and the absence of western origins before considering generalisation.
5. **Reproduction.** Regenerate at least one matched pair from the pinned inputs on a second machine. Compare exact route hashes, cohorts, signal checks and delay. Seven pairs have matched on the study machine. The lightweight check verifies analysis from recorded outcomes only.
6. **Partial repair.** Recalculate [supplement page 6](../results/robustness/information/partial.md) without using the saved choices. Verify that each training half chooses a single action and that the evaluation half retains any losses. Inspect the high-uncertainty comparison at 40% misses. Decide whether retaining a common fallback is defensible when an investment may carry fixed costs. Treat the two residual caps as stress tests only. The 60 cells share data and do not measure the probability of a policy winning.
7. **Scope.** Assess the main stopping result separately from the data investment study. Check the novelty of the paired regret bound against existing robust optimisation methods. Evaluate whether the fresh abstention is sufficiently prominent, whether the lack of field calibration fits the target venue and whether the supplement belongs in a separate paper.

## Author-only decisions

* Confirm title-page names, order, affiliations, corresponding author, contact address and genuine contributions using the CRediT roles in the author guide. Confirm all authors have read, verified and approved the paper. No approval or authorship has been assumed.
* Confirm funding, competing interests, originality, related dissemination, permissions and institutional requirements. Check map attribution and all third-party reuse conditions. A DOI-backed archive of the exact public revision would improve durability. No third-party input data or private records belong in that archive without suitable rights.
* Review the disclosure below against actual use, including research code, synthetic simulations, writing and graphics. Check image and figure policies separately, especially any human or AI interpretation of aerial imagery. Verify scientific arguments and references directly. No certification of human review is included.
* Check the final editable sources and figures, highlights, data statement, abstract and keywords. Decide whether the decision supplement should accompany this submission. The repository links will continue to identify the public project.

## Disclosure draft for human verification

OpenAI ChatGPT and Codex assisted with project development, literature discovery, implementation and testing of simulation and analysis code, interpretation of results, and preparation and editing of the manuscript. The imagery-based sensitivity analysis used AI-assisted visual interpretation. The paper identifies which traffic inputs were synthetic. Authors must review the outputs against the original sources and accept responsibility for the finished work before submission.

## Data and code availability draft

Simulation tables, input provenance, settings, source code and replication instructions are available in the [KTDT repository](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin). The fleet plan was published at commit 8fca199 and the follow-up design at cf6f1f7. The accompanying package identifies the exact revision and provides an offline analysis check. The restricted or externally hosted source materials remain with their respective providers. The reported corridor study collected no new participant or vehicle-level field observations.
