# KE-009: extraction-loss audit

**Disposition:** Research only, awaiting review. Based on Sprint 1 closure `72dcbd91eb5798456816bfa71623c396040a56df`. There were no model calls, model downloads, application or production data changes, benchmark edits, or KE-010 work. The result is a forensic trace of one historical run, not a new accuracy score.

## What happened to the 1,000 frozen occurrences?

The original 22 physical pages, frozen inventory and retained benchmark record agree on the population. The **865 occurrences not matched in provisional output** fall into mutually exclusive buckets:

| Earliest localized stage or telemetry limit | Count | What the archive actually establishes |
|---|---:|---|
| RAG source export: no same-page literal value | 93 | The characterized PDF text contains the occurrence but the same-page canonical export does not contain its literal value, allowing whitespace changes only. This does not establish semantic absence or distinguish every upstream OCR, layout, or redaction mechanism. |
| Chunk exposure: value split in reconstructed packetization | 41 | The intact same-page reference quote binds a unique value span, and no single replayed Pass A chunk contains the whole span. No attributable parsed witness survived. The historical wire payload was not retained, so the first confirmed historical failure remains **unknown** for these 41. |
| KE schema conversion: explicit attribute discarded | 13 | A category-compatible field contains the exact value, the parsed quote uniquely covers the occurrence in physical source, and the candidate has an existing exact canonical anchor. The field is absent from retained schema and from the corresponding classified provisional prediction. |
| KE anchor rejection: typed parsed witness not accepted | 50 | An explicit, independently classified prediction survives parsing and its quotation covers one reference occurrence on the original physical page, but the canonical exact-unique check rejected it. Thus the rejection is observed rather than inferred from a missing answer. |
| Unknown by the parsed-row checkpoint | 658 | No exact attributable typed witness in the retained parsed rows. The original prompt/response and per-chunk parser outcomes are unavailable; cannot separate model omission, malformed responses, parser loss, or unobserved/ambiguous attribution. |
| Unknown after a parsed witness | 10 | An exact attributable typed/dedicated witness appears in a parsed row, but is not enough under the pinned rules to establish a definite first conversion/anchor loss. Do not assign one. |
| **Total missed in provisional output** | **865** | 156 with a localized confirmed first loss; 709 without a confirmed first loss, including the 41 reconstructed split exposures. |

The other **135/1,000** are exact matches in the retained **unverified/provisional artifact**, as in KE-001. All 135 were independently withheld from the consolidated output by the partial-page eligibility gate. This is separate from the 865 misses. It is not a claim of 135 approved facts.

## Requested category view

Counts are exact **occurrences**, not unique people, organizations, or normalized values. “Unresolved” below combines the two unknown buckets, leaving reconstructed splits in their own column. Organizations include the explicitly typed police-station category; identifiers include case/proceeding, FIR, CNR, precedent, exhibit/document, statute/section, and vehicle/property identifiers. The machine-readable file preserves each narrower category.

| Category | Frozen refs | Provisional matches | RAG loss | Reconstructed splits | Schema loss | Anchor rejection | Unknown excluding splits |
|---|---:|---:|---:|---:|---:|---:|---:|
| People | 125 | 20 | 1 | 0 | 3 | 13 | 88 |
| Organizations | 70 | 10 | 4 | 1 | 3 | 2 | 50 |
| Designations | 146 | 8 | 0 | 1 | 0 | 7 | 130 |
| Dates | 53 | 13 | 21 | 1 | 3 | 9 | 6 |
| Amounts | 6 | 2 | 0 | 2 | 0 | 0 | 2 |
| Identifiers | 227 | 50 | 29 | 5 | 1 | 11 | 131 |
| Actions | 173 | 6 | 12 | 20 | 1 | 2 | 132 |
| Relationships | **Not annotated** | — | — | — | — | — | — |

The frozen inventory has no relationship reference category. Do not treat zero annotated references as measured relationship recall. There were five Pass A rows labeled `relationship` by the model after parsing, zero Pass B calls, and zero consolidated relationship rows. The full 1,000-reference denominator also includes statements, times, quantities and other categories shown in the detail CSV.

## Trace through the actual entry points

1. **PDF → canonical RAG page.** `src/ingestion/document_processor.py` converts the PDF, `physical_evidence_store.py` binds page bytes and hashes, and KE’s `evidence_client.py` / `pipeline.py` load the revision. The audit checked the original PDF digest; reproduced all 1,000 physical span values against the original; and checked same-page SHA-256 against 22 archived canonical pages. It reproduced KE-002: **783 complete reference quotes, 124 value-only, 93 no same-page literal**. Do not mark all 124 as lost: the value exists and may be recoverable, but part of its context is missing or rearranged.
2. **Page → chunk.** Run record: 22/22 Pass A pages succeeded as defined at this point in `run_pass_a`. This is not proof that every chunk returned parseable output. Replayed only the input splitter, using the historical LangExtract 1.7.2 RegexTokenizer, 600-character buffer, page-local text and recorded one-pass settings. Found **68 reconstructed chunks** without making model requests: 141 of the 783 full canonical quotes do not fit in one reconstructed chunk, including 41 with the exact target value itself split. Longer-context misses are exposure indicators, not a reason to credit an untested overlap strategy. A prior hard-slice comparison did not improve the tested samples.
3. **Provider raw output → LangExtract parse.** Despite its filename, `raw_extractions.jsonl` is written **after** `lx.extract` returns parsed/aligned objects in `pipeline.py:run_pass_a`; it is not provider raw JSON. The retained 350 rows are 328 extraction objects plus 22 page attempt summaries. No archived per-call request/response capture, parser outcome, or stop-reason/length telemetry was found for this run. The model-versus-parser split cannot be recovered retrospectively, and no count is assigned to truncation or malformed responses. KE-005’s synthetic parser failure mechanism is not a frequency estimate for this cohort.
4. **Parsed → KE projection → exact anchor.** Reconciled **328/328** parsed rows in order against the 328 archived candidates on page, type, quote, revision, hash and copied attributes; there are 312 distinct candidate IDs. The historical code computes the anchor while constructing the candidate; the audit treats typed projection and textual acceptance as separate gates, not as an assumption about runtime order. Only explicit typed fields or the frozen independently classified prediction count as discovery. Text incidentally included in a quotation is not a discovered fact. Canonical exact anchoring succeeded on **231 candidate rows**, and **97** were unresolved. Candidate counts and reference counts are different populations.
5. **Anchor → eligibility → consolidation.** All 22 pages were marked partial. Pass B and the CLI consolidated writer require a non-partial `extracted_unverified` page with exact anchor, so **none of the 328** entered CLI deduplication. All 328 remain in the unresolved/unverified artifact; it is not correct to say dedupe removed them. Duplicate candidate IDs (16 excess rows) were observed before consolidation, not treated as missing reference occurrences. No production collaborative API replay was performed in this audit.

These checks inspect the authorized archival run's code and artifacts. They do not alter either app, call the model endpoint, or reinterpret source text semantically. A whitespace match is used for attribution and offline diagnostics, not for silently accepting a new factual claim, modifying the original page, or assigning an entity's identity.

## What can be recovered without going back to the model?

- **13 schema losses** already have explicit typed values within source-anchored parsed rows. Preserve typed values with their field provenance and separate exact offsets. The previously published FIR/CNR sidecar is a separate benchmark arm: its gains must not be added to these 13 without an occurrence-ID overlap check.
- **48 of the 50 anchor rejections** support a unique, whitespace-aligned slice of the same canonical page that contains the uniquely bound reference value. A deterministic **exact canonical reslice** can be proposed offline without re-running the model; the other two do not meet this bounded criterion. Never use normalized text as the cited source. Require unique mapping, exact original slice, same revision and no added or missing non-whitespace characters; hold ambiguity rather than guessing.
- Together these are **61 distinct structural recovery candidates**, not 61 released facts, newly scored production successes, or passes of the partial-page decision. They are auditable without inference. The 135 already found matches are not new recoveries.
- The **93 RAG-side rows** need upstream evidence repair or an independently validated alternative extraction of the same physical pages. They cannot be reliably recovered from the archived KE inputs alone. The 41 reconstructed split cases need separate bounded packet-exposure/retention tests; fixing a boundary does not establish that the original model would emit the field.

## Recommended order, after review

1. **Recover model-free first:** preserve explicit typed fields and implement a fail-closed, exact-reslice research comparator. Verify frozen matched positives, repeated/ambiguous quotes, OCR changes, contradictory neighboring records, and exact page/revision offsets. Report candidate deltas, not automatic promotion. Keep the existing partial-page gate.
2. **Assign telemetry locally and privately:** with explicit review for any later replay, record source revision/page, tokenizer version, chunk/code-point interval and digest, request ID, outcome, response schema status, stop reason, and projection/anchor/eligibility dispositions. Use size limits, restricted storage and retention; do not publish text or raw model responses. Localize parse failures to a chunk so valid siblings remain. Test redacted synthetic stubs first.
3. **File a separate RAG defect list:** prioritize missing date/identifier literals, then distinguish page furniture, clipped text, layout reorder and security redaction. Retain all current evidence gates and keep untouched source originals. Do not rerun or alter Sprint 1 to make the audit look complete.
4. **Defer KE-010 and any model comparisons.** If a genuine fresh replay is later authorized, use a distinct run ID and compare to this historical audit rather than replacing missing historical telemetry. Use a separate appropriately annotated relationship inventory before estimating recall.

## Reproducibility and scope

- [Machine-readable totals and group definitions by outcome](aggregate.json) and [all frozen category counts](stages-by-category.csv).
- [Read-only tracer](audit.py) and [focused model-free controls](test_audit.py). The trace uses byte-verified frozen reference and prediction CSVs (also matched against the retained Sprint 1 ZIP), canonical page receipt digests, and pinned library version. The original 1,000-row stage ledger with opaque reference IDs stays private alongside the research input; no PDF, quotation, names, source value strings, provider payloads, credentials or local paths are committed.
- Historical archived invocation: KE `4fb891f`, RAG `e0b8590`. Research parent `72dcbd91`. Remote application mains at audit start: KE `67055d79293b50913148e991ac18a169bd7ce144`, RAG `93a42e1ddb91a7990fc5c05a866375bff4003fd4`. Publication is on the isolated research branch only.
- Related Sprint 1 artifacts: [KE-001 audit](../ke001/KE001_source_audit.md), [KE-002 physical evidence](../ke002/physical-evidence-audit.md), [Sprint 1 closure](../ke-sprint1/SPRINT_1_CLOSURE.md).

## Test receipt

12 focused model-free tests passed. Two independent executions of the frozen tracer produced byte-identical public JSON/CSV and private occurrence ledger. The second execution also reproduced each historical exact-anchor decision directly against the retained canonical text.
