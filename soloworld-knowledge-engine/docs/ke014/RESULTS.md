# KE-014 measured decision record

**Neither model qualified.** Gemma did not meet the coverage target, and Qwen was stopped on the memory limit. Gemma produced real single-page coverage where KE-013 emitted no relationships, but coverage was too low, and adding model-discovered endpoints lowered precision. Do not activate the verifier, discovery arm, or graph integration. The Qwen and incumbent-parser diagnostics are reported separately below.

## Gemma 4 E2B, CPU, held-out all 30 pages

| Arm | Correct / predictions | Precision | Recall (of 66) | F1 |
|---|---:|---:|---:|---:|
| Frozen KE-013 relationships | 0 / 0 | Undefined | 0.0% | 0.0% |
| Valid-ID proposals, original registry | 7 / 13 | 53.8% | 10.6% | 17.7% |
| Original registry + evidence verifier | 2 / 2 | 100% on two | 3.0% | 5.9% |
| Valid-ID proposals, expanded registry | 5 / 19 | 26.3% | 7.6% | 11.8% |
| Expanded registry + evidence verifier | 1 / 2 | 50.0% | 1.5% | 2.9% |

The deterministic endpoints were 77 correct / 81 emitted, out of 155 gold. Discovery reached 98 correct / 171 emitted, or **57.3% precision, 63.2% recall, 60.1% F1**. That is 21 more correct among 90 net new endpoints, not 90 reliable new entities. More potential relations became reachable (21 to 33), but fewer correct pairs survived. Exact occurrence grounding does not protect type semantics or ensure that a selected pair means what the model claims.

With the original registry, both verified hits were government-order associations; the expanded registry retained one correct match and one association not present as a supported gold edge. No wrong binding, identity merge or automatic approval occurred. Zero known negative matches in the two admitted original-registry predictions is not meaningful negative-control qualification. The expanded raw arm included 14 unmatched proposals. Graceful holds were dominated by missing endpoints, invented IDs or enum values, incompatible pairs, and quotations that were not uniquely exact, rather than cross-page context.

| Metric | Gemma |
|---|---:|
| Cold server startup | 1.274 s |
| Requests (including synthetic canary) | 81 |
| Prompt / generated tokens | 33,850 / 26,964 |
| Parsed / parse-or-schema failure / truncation | 41 / 30 / 10 |
| Retried attempts | 20 |
| Median / max request | 6.556 s / 13.065 s |
| Measured total request time | 568.584 s |
| Peak model / aggregate research RSS | 4,435.7 / 4,481.5 MiB |
| Incremental host swapouts; model resident after | 0; no |

Use the [Gemma aggregate](gemma-e2b.json), [Gemma operations](gemma-e2b-operations.json) and [category breakdown](category-comparison.csv). Requests were bounded to independently verified model hashes and one process; parser/transport status was refined against terminal receipts before reporting. The canary returned parseable JSON but no grounded relation. The blind run was research-only and was not represented as a successful semantic canary.

## Limits and blockers

- The fixture has 66 same-page positives and no cross-page positive relationships. The frozen arm did not feed validated region IDs to the model itself; regions constrain the verifier. The separate direction of supplying audited bounds together with the allowed pair IDs was not evaluated. Do not claim cross-sentence, cross-page or table continuation qualification. Real public sources establish gating/provenance, not relationship recall.
- No scoring oracle marks independent role receipts or all monetary subtypes. An annotated `has_amount` match is not proof of distinguishing an estimate from an actual award. Unmatched outputs are not automatically contradicted. Negation and attribution filters are heuristic and cannot guarantee semantic safety within a real record.
- The new whole-page extraction contract is deliberately smaller than general LangExtract. Bounded attribute selection can reuse LangExtract prompt/parse tooling, but a normal extraction string does not map cleanly to a list of typed endpoint IDs. Don't reuse production blanket strict parsing or make the experimental runner part of application ingestion.
- Proposed next checks: stricter finite pair/type selection before generation, stronger independent exact endpoint coverage, positive and negative qualifiers and trusted structures from RAG, and a second blind panel. Treat cross-page joins as a separate design with evidence receipts from every page if single-page precision and coverage become useful.
- Both application mains and frozen benchmarks remain untouched. No downloads of models/dependencies, paid inference, production data changes, deployment, merge or KE-015. Regression: **262 passed**, one strict expected failure (the preserved statement-class regression), and one expected LangExtract stub warning.

## Qwen3.5 4B, CPU, stopped partway

The synthetic canary grounded its one expected relationship. The live qualification halted at **6,176 MiB** sampled aggregate RSS (6,129.4 MiB model process), above the predeclared 6,144 MiB cap. Health pressure before the run was normal. The stop produced one interrupted HTTP error, the model process exited, and the host recorded **zero new swapouts**. No retry or resource-limit change was attempted.

The completed model arms scored **29 positive relationships** on the processed pages (do not divide by the full 66). The deterministic control covered 30 positive relationships because one extra page had already entered the baseline before the resource stop. See the [partial Qwen aggregate](qwen-4b-partial.json) and [operations breakdown](qwen-4b-operations.json). The partial, run-order-dependent slice is not a paired whole-panel model ranking.

| Arm | Correct / predictions | Recall on scored positives |
|---|---:|---:|
| Selected registered IDs | 0 / 12 | 0 / 29 |
| IDs + verifier | 0 / 1 | 0 / 29 |
| Extra discovery, selected IDs | 0 / 20 | 0 / 29 |
| Extra discovery + verifier | 0 / 1 | 0 / 29 |

Each verified candidate matched the span and passed the record/typing fence but disagreed with the gold statement classification. The expanded registry recovered 17 more exact endpoints on the scored subset, reaching 53 correct / 78 predicted (68.0% precision, 73.6% recall on 72 labels), without yielding a correct relationship on that subset. Six raw original-registry associations had the right span pair and relationship type but wrong statement classification. The runner counts class mismatches but does not retain raw traces for a complete allegation-to-finding confusion matrix or separate all wrong actors from other unmatched assignments. No unsupported ownership match or reversed pair was counted in the very small admitted set; this is not an endorsement.

39 actual requests including canary; 34 parsed, four terminal output parse/schema failures, one HTTP error at the RSS stop, two retries; 19,558 prompt tokens and 7,947 output tokens. Cold server startup was 2.852 s. Median request time was 8.857 s, max 25.879 s, total request time 393.677 s. These times include retries and distinct discovery calls, not only successful attribution. No p95 or extrapolated full Qwen runtime is claimed.

### Interrupted workload accounting and semantic regression

Qwen attempted **14 of 30 physical pages** across 7 of 15 documents. **16 pages were never attempted**. Of 39 starts including the synthetic canary, 38 calls reported a normal generation stop, 34 passed parsing (33 on held-out pages), and one was interrupted at the RSS limit. The interrupted page could enter the deterministic baseline before its model arms were scored. **37 of 66 supported labels are outside the 29-positive partial model denominator**, not 37 incorrect model predictions. See the [independent receipt audit](qwen-partial-failure-audit.json).

The fault dimension was **statement classification**, not the actor, edge direction or identifier binding. The original-registry admitted edge was an English government-order issue-date association; the discovery-arm admitted edge was a Tamil appeal-to-trial association. Both exact directed pairs and relationship types matched their gold association; both should be typed `record_fact`. The gate verified identity, quote and scope, but did not reliably derive the class from that scope. It only screens some literal negation and attribution cues, allowing a different permitted class to pass. Neither the exact erroneous enum nor the verbatim model payload was retained; it cannot be reconstructed from digests. The original checkpoint evidence slices, positive labels and receipt links were preserved privately. The public synthetic [strict expected-failure test](test_known_limits.py) shows this defect class without claiming what label Qwen actually used.

### Existing LangExtract comparison

On six pages covering all three languages in the fresh judgment subset, the live Gemma compatibility arm used the incumbent Pass B prompt, pinned LangExtract 1.7.2 resolver and KE-011 per-chunk receipts: **6 completed requests, 16/16 uniquely exact quotations, 15 rows with all three SPO string fields, 12 exact unique endpoint slots**, and no retries. That does not establish typed pair correctness: an anchored sentence can still misassign a class or role, and gross row counts are not comparative recall. Median request time **5.786 s**, total **33.841 s**, sampled aggregate peak **5,022.5 MiB**, zero new swapouts and no resident model afterward. The comparable historical KE-006 trial used a different six-page panel, prompt slots and profiles; its 3,815.7 MiB Gemma/3,927.1 MiB Qwen peaks and 28/65 vs. 24/65 raw-inclusive endpoint counts are reference points, not controlled memory or coverage improvements. Qwen was not reloaded for the LangExtract comparison.

The smallest defensible follow-up is to preserve the existing role facts and add independently grounded statement-status evidence (speaker/reporting role, status trigger, and scope), then reject unsupported status shifts. Keep tested claim status separate from valid quotations. Do not activate an inference path based on these results, and do not proceed to KE-015 before review.
