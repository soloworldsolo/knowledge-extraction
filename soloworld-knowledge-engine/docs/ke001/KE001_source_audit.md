# KE-001: source audit of the unchanged baseline

**Pinned application code.** RAGPipeline `93a42e1ddb91a7990fc5c05a866375bff4003fd4`;
Knowledge Extraction `67055d79293b50913148e991ac18a169bd7ce144`. Both
local objects and GitHub main refs verified. Knowledge Extraction's current
worktree has a separate earlier research branch; the scorer does not import it.
The retained inference ran on RAG `e0b8590` and KE `4fb891f`; the audited
physical converter/store and KE core client, pipeline, and outputs have no
changes between those and the respective new mains. Collaborative publication
was traced separately; the archived CLI output is not a measurement of a
second live run through that API.

**Pinned library.** Inspected installed LangExtract 1.7.2, also pinned by the
project. Upstream source and release references:
[Google LangExtract repository](https://github.com/google/langextract) and
[releases](https://github.com/google/langextract/releases).
No dependency install, model acquisition, inference, security change, production
operation, or alteration of application code occurred in this checkpoint.

## Execution and proven findings

| Stage | Exact source | Finding and evidence |
|---|---|---|
| Isolated physical page conversion | [RAG document_processor.py:188–221](https://github.com/soloworldsolo/ragpipeline/blob/93a42e1ddb91a7990fc5c05a866375bff4003fd4/src/ingestion/document_processor.py#L188-L221) | Converter errors or partial conversion reject the strict snapshot. Published per-page `partial` is different: layout features and exporter sentinels trigger it even when some text exists. `empty` is empty export, not independent proof of a physically blank page. All 22 stored pages were partial. How much actual text is missing per page is **KE-002**, not established here. |
| Hash-bound evidence | [RAG physical_evidence_store.py:95–125](https://github.com/soloworldsolo/ragpipeline/blob/93a42e1ddb91a7990fc5c05a866375bff4003fd4/src/ingestion/physical_evidence_store.py#L95-L125), [ingestion_service.py:238–307](https://github.com/soloworldsolo/ragpipeline/blob/93a42e1ddb91a7990fc5c05a866375bff4003fd4/src/ingestion/ingestion_service.py#L238-L307), [evidence_client.py:158–201](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/evidence_client.py#L158-L201) | Snapshot hashes bind sanitized canonical page text, not a claim of lossless text relative to the PDF. KE validates physical page sequence, lengths/geometry, hashes and stable revision, then persists exact UTF-8 pages. No direct retrieval-store access. Deliberate security redaction must be separated from extraction loss. |
| Page and chunk context | [KE pipeline.py:223–259](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/pipeline.py#L223-L259); installed LangExtract `chunking.py:441–499`, `extraction.py:65,172,430` | Pass A sends each page separately; 600-character buffer, 2,048 configured context, no previous-chunk context. Library chunks meet at token boundaries without source overlap. Synthetic control: full relation at [570,602], split into chunk intervals [0,592] and [593,603]. Neither input contained the full relation. This proves a mechanism, not a measured proportion of benchmark misses. |
| Open-ended prompt / output schema | [KE pipeline.py:35–47,260–296](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/pipeline.py#L35-L47) | Prompt permits free-text classes and asks for many types, not guaranteed fields. Observed 59 labels; raw date, names and case-identifier attributes can appear but public candidate assembly copies selected SPO/attribution fields only, discarding those dedicated typed attributes. The existing research comparator is not promoted. |
| Malformed output | Installed LangExtract `extraction.py:394–398`, `resolver.py:329–350`, `annotation.py:398–435`; [KE pipeline.py:245–307](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/pipeline.py#L245-L307) | With deterministic stub and pinned library, invalid JSON and valid empty JSON both returned an empty extraction by default. Mixed malformed + valid chunks kept the valid event without a failed-chunk signal. Strict parsing raised `ResolverParsingError`. KE currently counts an empty returned page as successful. A bubbled exception removes that page's partial candidates; raw logs can differ from accepted candidate count. The provider does not forward enough stop/token metadata to infer how many real calls truncated. No frequency is assumed. |
| Offsets and repeated evidence | [KE pipeline.py:198–217,260–295](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/pipeline.py#L198-L217) | Source recheck requires a unique literal on the whole canonical page; library interval is diagnostic only. Stub identified repeated exact spans [0,23] and [634,657]; KE discarded both. Archived rows: 231 unique literal anchor matches, 21 repeated-quote quarantines, 76 not exact on canonical page. Original physical-source comparison is stricter than canonical page anchoring. An exact quotation does not corroborate all model-supplied attributes. |
| Pass B | [KE pipeline.py:314–392](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/pipeline.py#L314-L392) | Requires same-page exact-anchored Pass A and `extracted_unverified`; none of the 22 pages was eligible. The gate took 0.76 ms, not model latency. Eligible pages would send their text plus up to 40 A strings, in 3,000-character chunks at 8,192 configured context. Output is re-anchored to original canonical page, not accepted merely because an example/context string exists. No cross-page relationships or supporting-candidate proof assumed. |
| Consolidation and UI publishing | [KE outputs.py:14–51](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/outputs.py#L14-L51), [collaborative.py:368–395](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/collaborative.py#L368-L395) | CLI grouping can collapse identical class + attributes + normalized statement across physical pages into first representative plus supporting IDs. Not equivalent to full occurrence export. API stores by candidate ID, separately from CLI consolidation, so byte-equivalent ID repeats collapse; partial/unmatched items are readable as unresolved. These do not become automatically approved. |
| Job completeness and failures | [KE collaborative.py:329–421](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/collaborative.py#L329-L421), [outputs.py:42–51](https://github.com/soloworldsolo/knowledge-extraction/blob/67055d79293b50913148e991ac18a169bd7ce144/soloworld-knowledge-engine/src/knowledge_engine/outputs.py#L42-L51) | Default worker coverage caps fail the job rather than run partial input silently; failures/interrupted status is not automatically replayed. Roster limit also needs future observability. A “complete” report rules out specified failures only; it does not establish semantic accuracy, all calls well-formed, coverage or Pass B completeness. |

## Retained historical runtime and semantic baseline

22 physical pages, 328 observations, 312 distinct IDs, 231 canonical exact
anchors and 219 distinct quotation anchors. Historical form counts: 38 people,
16 organizations, 16 immediate-case dates and 9 immediate-case proceeding,
registry and FIR identifiers. These form counts are prediction-side tallies,
not reference denominators. Historical representative semantic audit: 13/24
correct as extracted. Pass A 412.03 s, peak aggregate sampled RSS 5,119.11 MiB,
zero new swapouts; Pass B had zero model calls. No new native inference ran.

## Scoring protocol

Reference annotations were authored by independent readers of physical PDF
pages with no access to model predictions or the canonical evidence export.
Reference quotes are verified back against native page text. Multiple literal
name variants and separate appearances are retained. The ledger distinguishes
current, historical, cited and ambiguous source passages; no identity was
merged or retrospectively inferred. A reference occurrence is counted once
per page, category and value span.

Separate readers annotated explicit predictions from the archived model
candidate ledger without access to the original or reference. Incidental facts
in the pasted quotation do not count as model predictions. The archived
candidate ledger (not hidden attributes dropped earlier) represents the
measured engine surface. Strict matching requires same physical page,
same assigned category, identical value except whitespace changes, and a
verified candidate quotation covering one unique reference occurrence.
Unmatched predictions are not automatically called hallucinations. Repeated
predictions for one supported occurrence are counted separately as duplicates.

Precision uses all classified prediction occurrences in a category, including
duplicates and unmatched predictions; recall uses all uniquely anchored
reference occurrences in the category. Undefined denominators are shown as
not applicable. Neither long legal paraphrases nor facts appearing only as
untyped context count as exact literal matches. Report this as strict
occurrence-level extraction accuracy, not adjudicated semantic equivalence.
Semantic accuracy for the retained manually audited sample is a separate
measure.
