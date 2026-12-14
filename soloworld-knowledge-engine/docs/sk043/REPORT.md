# SK-043: review consolidation and contextual binding

**Use the filtered queue to prioritize human review, not to replace discovery or to approve facts.** No fresh inference ran. The [completed SK-042B discovery benchmark](https://github.com/soloworldsolo/knowledge-extraction/blob/f86985f7547b3e7b2fcbc600ace6b493980efbfa/soloworld-knowledge-engine/docs/sk042b/RESULT.md) remains **293 strict / 312 whitespace-equivalent**. The separate historical **KE-015 199/228** is unchanged.

## Literal consolidation

All arms were scored on the unchanged 1,000-reference inventory. The filter had no access to the references when choosing rows. It requires an exact source span and no competing same-span category. It prioritizes established deterministic methods for structured literals and holds person spans for review only when both saved specialist paths agree with the exact boundary and category. Historical outputs and grammar outputs remain in broad discovery with provenance; they do not bypass the witness gate or turn observations into full events. This is a queue operator, not an evidence-eligibility change.

| Arm | Mode | Correct | Predictions | Unmatched | Missed | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Deterministic-only | Strict / whitespace | 185 | 294 | 109 | 815 | 62.93% | 18.50% | 28.59% |
| Cumulative discovery union | Strict | 293 | 855 | 562 | 707 | 34.27% | 29.30% | 31.59% |
| Cumulative discovery union | Whitespace | 312 | 855 | 543 | 688 | 36.49% | 31.20% | 33.64% |
| Evidence-filtered review | Strict / whitespace | **188** | **211** | **23** | **812** | **89.10%** | **18.80%** | **31.05%** |

The review queue has **644 fewer rows** (75.3% less review workload by row count) but retains only **188/293 strict hits**. The remaining **105 strict hits** were not deleted; they are still in discovery. No arm produced duplicate reference matches. Among the 644 deferred rows, 344 lacked an exact value witness under the strict contract, 18 had competing exact-span categories, and 282 remained discovery-only. The 23 double-supported person spans all matched on this one disclosed judgment, but that covers only **23/125** person references and does not establish identities. The strongest residual source of error in the review queue is legal-section spans (**16 unmatched of 39**). No category is independently qualified. See [category counts](categories.csv) and [consolidation metrics](consolidation.json).

## Disclosed graph regression: original six questions plus three holds

Using saved atomic observations, the candidate projects narrow printed bindings into the existing graph data shape. The resolver, traversal and proof-validation rules are unchanged. It requires explicit relation cues or a closed caption field; a shared pronouncement/set of trial-to-appeal links additionally requires a complete matching docket group and an explicit common-judgment scope. A printed respondent/FIR block licenses a scoped reference, not an independently established registration act. A bare case/CNR mention, actor name, requested remedy or attributed submission never establishes ownership, outcome, truth or identity.

| Arm | Supported questions | Unsupported outputs | Negative controls held | Complete evidence paths |
|---|---:|---:|---:|---|
| Incumbent binding | 0/6 | 0 | 3/3 | 0 |
| Explicit-binding candidate | **2/6** | **0** | **3/3** | **2**, using 2 and 5 exact native anchors |
| Previously reviewed inputs | 6/6 | 0 | 3/3 | 6 |

The two verified regressions recovered were the **scoped FIR reference** and the **common pronouncement date**. The candidate also pinned two printed CNR ownership pairs, two trial-to-appeal links, a dated trial reference and separate first-order appeal dispositions. But it found no explicit FIR-to-trial path, so it withheld both FIR-seeded traversal answers. The narrow disposition rule supplies a printed status, not the combined full merits-and-set-aside answer or the ancillary orders; those remain unresolved. Conditional refund is not a completed payment, and counsel submissions are not findings. The saved parser contributed 18 actor, 29 object, 6 date and 3 speaker spans to the overlap audit; **none corroborated a full actor/action/object or speaker/proposition binding** under this candidate. Argument availability is not relation accuracy.

## Fresh independent fictional controls

A separate author created and annotated **14 unseen fictional excerpts**, with **12 gold bindings** across nine positive excerpts and five all-negative controls. Source and labels were sealed separately. Candidate code and outputs were frozen before opening labels. This is a source-only test of explicit clause/caption intake, not fresh trained-model extraction or real-document transfer qualification. Every admitted witness is replayable at exact Unicode offsets within its physical source.

- **4/6 emitted bindings correct, 4/12 gold found** (66.7% precision, 33.3% recall, 44.4% F1); **2/9** positive excerpts completely matched and **4/5** all-negative excerpts held. Two unmatched outputs were incidental administrative acts rather than target events; one came from a negative excerpt. They were not silently removed from precision, and are not alleged false factual acts.
- Correct: one trial-to-appeal link, two pronouncement dates, one disposition. Misses included explicit active-voice registration, inverted CNR assignment, present-role wording, a trial reference introduced by “arising from,” reported statements, the target seizure, and a reserved date. These expose poor coverage and weak event-scope discrimination, not a graph-search bottleneck. No tuning was done on this panel.
- The unchanged resolver answered **3/8** independently enumerated fresh field/traversal queries with complete source proof. The positive trial edge did not suffice to answer its query because the required target field was not supplied. This denominator excludes actor/speaker and reserved-date fields not supported by that exact query contract; it is not general investigation recall.

[Binding and investigative metrics](bindings.json). The candidate is a research projection, not ready for integration. No new graph algorithms, model runs, dependencies, service writes or feature activation. The model-free prediction/scoring process peaked below 20 MiB with no new Linux swapouts; the run used a 6-GiB address-space cap. Private replay SHA-256 `05a33d8f9097349c1f901f267b38c001b5fbad6df5588827f0401b6e08f1afd9`.
