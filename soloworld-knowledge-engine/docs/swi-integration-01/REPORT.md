# SWI-Integration-01: final validation and merge assessment

**Decision scope.** Two independent PRs, neither merged or deployed. No feature activation, new inference, dependency installation, or production data access. The RAG→KE isolated contract already accepted by the owner is preserved; it is not a live service qualification.

## Knowledge Extraction — PR #5

Baseline/main: `88e981d0f8fb36840e051aff282296434944e130`. [Review PR #5](https://github.com/soloworldsolo/knowledge-extraction/pull/5). Benchmark used the exact candidate consolidation implementation in `521170222664ed4fc6cba31805c59beea9ab469b`; code blob `00e73bd1537d3eea3651f0200b766523d12f8b2c`. No dependency on the proposed RAG ranker.

Two results must not be conflated. The live eligibility path withheld **22/22 partial pages**, with **0 observations admitted**; that is an eligibility result, not a model accuracy result. For the frozen reference comparison, an offline native-text shadow of the exact consolidation code used the authenticated PDF and native-text contract with independent exact span checks. This does not create canonical anchors, change document revisions, promote physical offsets, or bypass application eligibility. The 1,000 references were used for scoring, not selection.

| Arm | Correct / predictions | Precision | Recall | F1 | Unmatched | Missed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Integrated deterministic only | 173 / 250 | 69.20% | 17.30% | 27.68% | 77 | 827 |
| Validated saved receipts only (ablation) | 143 / 196 | 72.96% | 14.30% | 23.91% | 53 | 857 |
| Integrated broad discovery | 265 / 393 | 67.43% | 26.50% | 38.05% | 128 | 735 |
| Integrated priority review | 185 / 208 | 88.94% | 18.50% | 30.63% | 23 | 815 |

Strict and whitespace-equivalent counts were identical on these exact-span inputs; zero scored duplicate occurrences. Historical checkpoints stay separate: Sprint 1 reproduced 115 strict / 135 whitespace; KE-015's 199/228 was not independently reproduced; SK-042B broader exploration 293/312; SK-043 priority 188/211 (89.10% precision). The integrated guardrails give up discovery recall compared with SK-042B. They do not improve on SK-043's disclosed priority precision.

**Not just an import.** The integrated deterministic extractor ran on all 22 authentic native pages. Suppressing its generation as an ablation removed 122 correct occurrences from the integrated result. Saved receipts alone contributed 92 correct occurrences beyond deterministic discovery, with 51 correct shared occurrences. Of 503 exact checked typed observations, 197 are deterministic-only, 253 from admitted saved receipts only, and 53 supported by both. OpenNyAI, GLiNER, grammatical and historical outputs were replayed, not regenerated; this does not validate fresh model execution or train/load a provider. The 110 grammar slots and event triggers were not scored as complete actions; no semantic ground truth, approval or identity merge was promoted. Priority queue held 208; the other 295 broad observations were retained, and 353 unavailable or uncertain source mappings stayed out of scored admission. No incorrect source binding was found on the admitted exact spans. The score process was 0.228 s, 25.3 MiB peak RSS, zero new swapouts; not an online inference cost.

**Regression coverage.** Mac: 218 passed, 23 skipped; 4.45 s and 108.5 MiB peak RSS, no new swapouts. Neither the Mac nor the existing cloud environment had an authenticated installed or cached LangExtract 1.7.2. Twenty-two skipped tests in `test_extraction_completeness.py` cover response classifications and unusable pages, unsupported/partial runtime, timeout and sibling retention, strict/legacy outcome parity, incomplete scope and Pass B, deduplication, and cross-chunk anchor rejection. One skip, `test_pipeline.py::test_synthetic_examples_are_cross_domain`, checks prompt-example coverage. All need the pinned runtime with mocked transport; none needs live inference. These are not failures, but were not executed against this branch. Current recommendation: keep this PR separate and open; do not merge as validated until the pinned mocked suite passes. The offline judgment benchmark does not qualify canonical eligibility or specialist provider execution.

**Isolated contract (already accepted).** Exact main pair 6/6; candidate pair 7/7. FastAPI evidence API to real KE reader/discovery route using an isolated in-memory store. Verified auth rejection, revision and snapshot pinning, Unicode scalar offsets, page digests, tamper detection, partial/empty holds, and mixed-revision rejection. No service deployment or state mutation. Peak ~579 MiB, zero new swapouts.

## RAGPipeline — PR #15

Baseline/main `8e6042f59df3ad988f17fd882884ab1f197ebc11`; [PR #15](https://github.com/soloworldsolo/ragpipeline/pull/15) frozen candidate `cb6836b2464e1f75149f1fdce1dc351112956d22`. The proposed search hint is default-off, and neither creates evidence nor changes reviewed-table enrollment.

The earlier fictional qualification control remains separate: A/B/D tied at 10/15 relevant pages at rank 1 and 15/15 by K=3; precision@3 15/30; no measured retrieval lift. C unavailable, no matched eligible observations; no answer model was run. RAG model-free regression: 1,219 passed, two skipped, five live routing tests excluded; ~9.96 s, 675 MiB peak RSS and no new swapouts.

### Final archived-document paired comparison

An independent author froze 10 questions, 18 relevant page references, and two explicit answer-abstention controls before ranking. The shared corpus was 12 digest-replayed **native archive** pages (13 production chunks), using the incumbent Chunker, lexical BM25, reranker, routing and in-process `/search` harness. Ranked outputs were sealed before opening gold. Material included exact identifiers, police-station scope, trial/appeal and admission versus final order, tender shop/amount ownership, and a tender citation to a Gazette government order. Where a real same-number scoped collision or standalone financial statement was not available in this frozen slice, do not infer an evaluated positive. Neither a dense embedding arm nor a generator ran; no pre-existing isolated matching model/service input was available for a valid paired comparison.

| Arm | Recall@1 | Recall@3 | Precision@1 | Precision@3 | MRR@3 | All required pages | Full cross-doc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A: current main | 8/18 (44.44%) | 15/18 (83.33%) | 8/10 | 15/29 (51.72%) | .85 | 8/10 | 3/4 |
| B: default-off structured identifier hint | 9/18 (50.00%) | 15/18 (83.33%) | 9/10 | 15/29 (51.72%) | .90 | 8/10 | 3/4 |
| C: knowledge-assisted | Not run | Not run | Not run | Not run | Not run | Not run | Not run |
| D: B + reviewed one-hop expansion | 9/18 (50.00%) | 15/18 (83.33%) | 9/10 | 15/29 (51.72%) | .90 | 8/10 | 3/4 |

Pooled page-reference recall and retrieved-slot precision are shown; MRR uses first relevant page per question. D replayed three exact, digest-checked reviewed archive links as a diagnostic and did not improve aggregate retrieval over B. C was ineligible: these native archive pages do not provide matching canonical KE observations. No answer correctness, citation accuracy or unsupported-claim rates are available. Retrieval hit and digest replay are not substitutes for generated-answer or citation quality.

The other A/B rank change substituted one nonrelevant page for another on a judicial abstention question. D's offline post-ranking changed two lists without adding relevant pages and was not separately timed as an application route.

Search median 1.897 ms (A) → 2.144 ms (B); total supervised elapsed 8.022 s, aggregate peak 604,733,440 bytes (~577 MiB), zero new swapouts, both process groups gone. These are offline lexical evaluation measurements, not production latencies.

**Recommendation.** The actual archive panel is not tied at rank 1: one supported judicial page moved from second to first. Top-three recall, multi-page completeness and cross-document breadth did not improve; the previous separate synthetic benchmark remains tied, and end-to-end answer/generation regressions are unmeasured. Retain the existing RAGPipeline implementation. Keep the proposal unmerged and default-off (not closed as a tie, since the archive showed a measurable top-rank gain). No production acceptance or further benchmark cycle is claimed.

**Rollback and release state.** Both mains remain at the tested baseline SHAs. No migrations, persistent writes, merge, deployment or feature activation. Leaving both draft changes unused is the current safe state. If later approved and merged, retain the default-disabled RAG hint and KE opt-in discovery path; reverting either PR is independent. Unqualified contextual bindings remain disabled. Do not rerun historical predictions or publish private sources or occurrence traces.

## KE appendix: strict native-text category counts

| Category | References | Broad correct / emitted | Priority correct / emitted |
|---|---:|---:|---:|
| act_section | 43 | 24 / 40 | 23 / 39 |
| action | 173 | 0 / 0 | 0 / 0 |
| address | 2 | 0 / 0 | 0 / 0 |
| case_identifier | 0 | 0 / 36 | 0 / 0 |
| cnr | 2 | 2 / 2 | 2 / 2 |
| current_case | 47 | 0 / 0 | 0 / 0 |
| date | 53 | 49 / 49 | 41 / 41 |
| designation | 146 | 12 / 34 | 0 / 0 |
| exhibit_document | 68 | 41 / 49 | 37 / 43 |
| fir_crime | 6 | 4 / 4 | 4 / 4 |
| location | 38 | 0 / 0 | 0 / 0 |
| misc_petition | 1 | 0 / 0 | 0 / 0 |
| money | 6 | 4 / 4 | 4 / 4 |
| organization | 63 | 19 / 41 | 0 / 0 |
| person | 125 | 54 / 73 | 23 / 23 |
| police_station | 7 | 0 / 0 | 0 / 0 |
| precedent | 17 | 0 / 0 | 0 / 0 |
| prior_case | 13 | 0 / 0 | 0 / 0 |
| quantity | 53 | 26 / 31 | 23 / 24 |
| statement | 73 | 0 / 0 | 0 / 0 |
| time | 34 | 24 / 24 | 22 / 22 |
| vehicle_property | 30 | 6 / 6 | 6 / 6 |
