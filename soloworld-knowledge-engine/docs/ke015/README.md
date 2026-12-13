# KE-015: full judgment, model-free evidence audit

**Literal replay complete. Semantic execution ineligible. KE-016 not started.** Ran the frozen scorer against the original 22-page judgment, immutable 1,000-reference inventory, archived predictions, and canonical page export. Separately, an independent annotator read the original only and selected 83 explicit relationships spanning all 22 physical pages. The new inventory is not edited into the 1,000 frozen references and is not represented as exhaustive.

| Historical arm | Strict literal matches / 1,000 | Whitespace diagnostic / 1,000 |
|---|---:|---:|
| Original Sprint 1 archived predictions | 115 | 135 |
| KE-010 anchor recovery only | 141 | 165 |
| KE-003 V2 deterministic comparator | 113 | 127 |
| KE-012 bilingual comparator | 110 | 125 |
| KE-013 literal comparator | 115 | 130 |
| Retained KE-013 + frozen KE-010 anchors | **199** | **228** |

Whitespace-equivalent text is a separate diagnostic, not exact quote equality. All 141 original anchor-only strict matches survive in the 199 count. The benchmark's historical 93 absent same-page literal occurrences were not fabricated or treated as recovered. The [category CSV](categories.csv) includes the counts available from the respective scorer versions; older aggregate categories missing a denominator are left blank, not filled from another schema.

The independent relationship inventory has **73 affirmed, nine negated and one conditional** annotation. A second replay verified every original Unicode quote slice and checked archived canonical text: **9 unique byte-exact**, **67 additional uniquely whitespace-equivalent**, **2 whitespace-equivalent but ambiguous**, and **5 absent**. These are source-availability counts, not relationship precision or recall. All 22 archived pages remain **partial**, so zero pages were eligible for semantic execution. Do not interpret zero model requests as zero-error accuracy. KE-014, B, C and D do not alter the historical literal result. No rejected configuration was rerun on the original; the best defensible configuration remains the previously retained model-free literal union.

## Cumulative research decision ledger

| Milestone | Isolated checkpoint | Disposition and reason |
|---|---|---|
| KE-014 | [2f64f95](https://github.com/soloworldsolo/knowledge-extraction/tree/2f64f9562e145a33c20422cea4e34cb88f3312ff/soloworld-knowledge-engine/docs/ke014) | Free generation of registered pair claims yielded little coverage; exact evidence allowed wrong statement classes. Qwen stopped and was not retried. |
| KE-014B | [0834337](https://github.com/soloworldsolo/knowledge-extraction/tree/0834337b27591d0edd967e1c517dd620741d7579/soloworld-knowledge-engine/docs/ke014b) | Oracle IDs plus finite JSON enums removed response parsing errors but produced only 3/30 fully correct cases. Going from one to two calls did not solve interpretation, direction, or unsupported links. |
| KE-014C | [dbc7ac9](https://github.com/soloworldsolo/knowledge-extraction/tree/dbc7ac9e48dfe299a0c7049a34c2b30f40b30a2c/soloworld-knowledge-engine/docs/ke014c) | Narrow deterministic expansion did not improve the model-free comparator. Bounded LangExtract moved 7/76→26/76 exact but produced 12 unmatched proposals (68.4% precision). No activation. |
| KE-014D | [6e6a0b3](https://github.com/soloworldsolo/knowledge-extraction/tree/6e6a0b3b496f48945f6a0a32b300e6f349b6a14a/soloworld-knowledge-engine/docs/ke014d) | Independent scope gate withheld all three false cross-record/ambiguous proposals, but comparable positive direction/type dropped 4/6→2/6, and complete positives dropped 2/6→0/6. Keep the structural hold principle, not this generator. |
| KE-015 | This branch | Model-free 199 strict / 228 whitespace retained; private new original-source relationship inventory validated independently; no semantic experiment on partial evidence. |
| KE-016 | Not run | No semantic candidate cleared synthetic qualification, and the current physical-page API does not supply independently attested record/field/speaker ownership for a real-world qualification. New public documents alone would not establish these receipts, and marking pages complete would bypass the evidence gate. |

## Review point

Stop repeating the same Gemma classifier. The technically different next step is a narrow, model-free, revision-pinned RAG evidence-receipt experiment: independently attest original source ranges and row/paragraph or printed speaker ownership, prove exact canonical correspondence, and hold conflicts and partial pages. Validate its availability and fidelity on a genuinely fresh, independently annotated digital/scanned bilingual corpus before any further model qualification. It is not a release recommendation for a new metadata endpoint or a production change.

**Regression and resources:** 268 tests passed, one expected semantic-defect failure, one expected LangExtract stub warning. The historical replay used 71.36 MiB peak process RSS and no model inference. B–D ran only the existing Gemma E2B artifact, one model at a time, fixed 6 GiB ceiling, zero new swapouts and unloaded after each run. No models or dependencies downloaded, no approval/identity merge, no applications deployed, no main branches modified. Private annotated spans, raw data and model receipts are not committed.

[Aggregate JSON](results.json) · [historical category breakdown](categories.csv) · [read-only audit](audit.py).
