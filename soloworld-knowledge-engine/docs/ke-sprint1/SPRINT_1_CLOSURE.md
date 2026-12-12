# Knowledge Extraction Sprint 1 closure

Both main branches unchanged: RAGPipeline
`93a42e1ddb91a7990fc5c05a866375bff4003fd4` and Knowledge Extraction
`67055d79293b50913148e991ac18a169bd7ce144`. No deployment, production
data modifications, new download/install, SQL, RAG indexing, global
identity or graph work. Actual Gemma, Qwen, and spaCy model arms
ran one at a time on the Mac mini and resident model lists were empty after
each isolated Ollama arm.

## Checkpoint dispositions

| Checkpoint | Measured outcome and release disposition |
|---|---|
| KE-001 | [Original judgment reference and source audit](https://github.com/soloworldsolo/knowledge-extraction/tree/cfe78274524122cc78a970ba6d940b69df57914f/soloworld-knowledge-engine/docs/ke001). 135/1,000 strict exact reference occurrences; P 25.0%, R 13.5%, F1 17.5%. Baseline only. |
| KE-002 | [Physical evidence audit](https://github.com/soloworldsolo/knowledge-extraction/blob/1d2e9d0d1c6d27f32686dbd268033db8fc464418/soloworld-knowledge-engine/docs/ke002/physical-evidence-audit.md). 22/22 same hashes; picture placeholder triggered all partial flags. 783 intact reference quotes, 124 value-only and 93 without same-page literal value. No reclassification or eligibility bypass. |
| KE-003 | [Comparator v2 paired report](https://github.com/soloworldsolo/knowledge-extraction/blob/d5ea7c4f985a55a75a9f5f55555b5edeeea77bac/soloworld-knowledge-engine/docs/ke003/structured-comparator-v2.md). Held-out bilingual judgment/tender/order: 51→58/72 exact; six→four unmatched; EN 19→21/27, TA 13→16/20, mixed 19→21/25. V2 P 93.5%, R 80.6%, F1 86.6% on this panel. Government-order and survey syntax insufficient. Research; only FIR/CNR accepted for a narrow offline arm. |
| KE-004 | [NER assessment](ke004-ner-assessment.md). Existing English CPU spaCy 6/23 strict matches. Specialist Tamil, legal NER and GLiNER inference blocked: authenticated candidate artifacts/runtime not installed; disk observed ~130–200 MiB during screening. No downloads. No promotion. |
| KE-005 | [Parser and segmentation probe](https://github.com/soloworldsolo/knowledge-extraction/blob/39b71098f36af99a11b86481d53ad6496d63c11d/soloworld-knowledge-engine/docs/ke005-parser-probe.md). Confirmed silent malformed chunk loss; blanket strict mode rejected because it also loses valid siblings. Live tested hard-cap slice segmentation: no measured gain; no pipeline change. |
| KE-006 | Same 6 independent pages, 65 reference spans, real existing local Gemma 4 E2B and Qwen3.5 4B research artifacts, identical engine prompts, evidence and settings. Neither promotes; keep both research comparators. Detail below. |
| KE-007/008 | [Bounded combined benchmark](ke007-008-combination.md). Local model outputs unchanged; narrow FIR/CNR sidecar adds 7 exact/8 judgment references (one deliberately unnumbered) and 6/6 held-out typed fields, with zero approvals. Incomplete broad multilingual and real-domain coverage; full production eligibility blocked. No app integration. |

## Actual model comparison (KE-006)

Used LangExtract 1.7.2 and the existing KE main source. The evaluation pages
were fictional, complete text pages (not new PDF-ingestion measurements).
Same fixed source order, zero temperature and one worker; Pass A 600-character
chunking / 2,048 context, Pass B 3,000 / 8,192. Verified existing Ollama
manifests Gemma `b6f9c4998b9deaade3507ef8e232aa9eaaf0c14ffe8f8f3d30d78a24c8fbe16d`
and Qwen `556792343dbd2543cfc19ddde14c8f4bf7c6621008b548e3f07ad4b8358c3dda`
and their listed config/layers against their SHA-256 digests in isolated
research storage. Initial Qwen attempt never inferred: LangExtract's model
name router did not recognize the local alias. Explicitly selecting the same
Ollama provider class in the test adapter solved it without changes to
models, prompts, typed output, or production route. Those six initial
failed pages are not counted as zero-recall model inference.

| Metric | Gemma 4 E2B | Qwen3.5 4B |
|---|---:|---:|
| Executed A / B pages | 6 / 6 | 6 / 6 |
| A / B candidate rows | 47 / 24 | 27 / 25 |
| Literal output anchor rows | 57 / 71 | 44 / 52 |
| Visible exact reference literals | 17 / 65 | 14 / 65 |
| Exact literals including raw model attributes | 28 / 65 | 24 / 65 |
| Reference spans only needing quote-context inclusion (inclusive count, not extraction recall) | 56 / 65 | 47 / 65 |
| Visible exact EN, TA, mixed | 4/23, 1/20, 12/22 | 5/23, 4/20, 5/22 |
| Raw-inclusive names / dates / organizations | 2/11 · 6/7 · 5/6 | 2/11 · 4/7 · 3/6 |
| Raw-inclusive designations / current case IDs | 0/11 · 1/2 | 2/11 · 2/2 |
| Repeated candidate ID rows | 1 | 0 |
| A / B wall time | 39.45 s / 39.11 s | 91.31 s / 89.71 s |
| Peak sampled aggregate process RSS | 3,815.67 MiB | 3,927.09 MiB |
| Incremental swapouts | 0 | 0 |

The literal scorer checks exact field string *and* matched physical quote
covering the reference; simple presence in a quote is separated, and raw
attributes are not represented as app-visible typed facts. Precision or
hallucination frequency across all generated facts was **not** inferred from
literal recovery. In an independent blinded deterministic sample (first
anchored and unanchored candidate per page if present), Gemma supplied **7
correct / 10**, with three incomplete schema fragments, and Qwen **9
correct / 9**. Four sampled unanchored paraphrases across the arms preserved
the source meaning. Outside the fixed sample, a p5 Gemma Pass B candidate
misattributed an accountant's publishing action to the organization.
Neither sample is representative enough for a whole-population semantic or
hallucination claim. Gemma was faster and retained more literal spans;
Qwen produced cleaner sampled records and more visible Tamil literals on
these pages. Both missed both tender IDs as explicit literals. No overall
winner or model change is justified from six pages.

## Actual layout segmentation A/B (KE-005)

Separate two-page frozen English/Tamil source register with two target
action spans crossing the nominal character 600 point. Existing LangExtract
already prefers sentence boundaries. Both arms ran real local Gemma Pass A
only; Pass B deliberately not invoked for this comparison. Only
page segmentation mode varied; strict parsing stayed off. Each produced
18 rows (16 exact anchors; 1/2 target actions directly emitted; both target
phrases present in quote context), with identical source/quote/SPO candidate
records. 26.32 vs 26.27 s; 3,747.64 vs 3,746.03 MiB sampled peak, no new
swapouts. Hard exact slices are a useful containment experiment, not a
measured recall win; not merged. Future repair should localize malformed
chunk failures and preserve individually valid sibling chunks, rather than
toggle global strictness.

## Release gate and next work

The narrow deterministic arm is worth retaining as a reproducible
research tool. Broad integration did not qualify. Exact grounding was
80.3% and 84.6% in the fresh model arms, below the 95% target. Category
recall, representative semantic accuracy, and real English/Tamil transfer
were not qualified. Correct next step: inspect and score schema omissions,
augment the narrowly tested FIR/CNR coverage on independent real bilingual
examples, then evaluate a per-chunk failure sidecar and explicit field
retention against current exact offsets. Measure before considering
promotion. Full model-free combined branch regression: 138 passed, one
optional skip. No security or physical provenance relaxation.
