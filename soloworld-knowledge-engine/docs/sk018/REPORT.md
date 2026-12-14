# SK-018 combined model-free release readiness

**Hold release and all activation.** KE main `bb08ea5821e0593af32e37c2f0ce95dc2f100078` (owner-approved SK-017 merge of `236dcf489ab036012fcc51afb3d9eff87bb496f5`); RAGPipeline main `8e6042f59df3ad988f17fd882884ab1f197ebc11`. The monetary follow-up is review-only, based on this KE main. No deployed setting, canonical evidence, review roles, service data, historic benchmarks or RAG code changed.

## KE matrix

Mac mini, existing pinned LangExtract 1.7.2. The actual KE Workspace and discovery worker ran over identical authored bilingual source pages with verified fixture text hashes and a scripted Ollama transport. Network was blocked. The rows below count exact quotation bindings, not validated financial meaning; for example a short literal can have correct offsets but omit a scale qualifier. Partial, provisional and unresolved states are separate. No semantic accuracy or real-document recall claim.

| Numeric | Anchor | Completeness | Exact quote bindings | Eligible provisional | Unresolved | Recovered witnesses (subset of unresolved) | Good siblings kept on timed-out page |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| off | off | off | 5 | 4 | 2 | 0 | 0 |
| off | off | on | 7 | 6 | 4 | 0 | 2 |
| off | on | off | 5 | 4 | 2 | 1 | 0 |
| off | on | on | 7 | 6 | 4 | 1 | 2 |
| on | off | off | 5 | 2 | 4 | 0 | 0 |
| on | off | on | 7 | 4 | 6 | 0 | 2 |
| on | on | off | 5 | 2 | 4 | 1 | 0 |
| on | on | on | 7 | 4 | 6 | 1 | 2 |

All eight cells correctly reported incomplete and had **zero incorrect revision/digest/offset bindings and zero automatic approvals**. The unchanged default used no release flags and published no new safety metadata. Numeric opt-in withheld the symbol-only unknown currency and incomplete scaled amount without rewriting their quotes. Standalone amounts stayed grounded. Anchor opt-in added one unresolved witness, never an eligible candidate. Completeness kept both good chunks on either side of a timeout and correctly kept cross-chunk returned text unresolved, including its whitespace variant with anchor recovery on. The worker rejected a mismatched scheduled snapshot without writes or mock calls, and stale review was blocked in all eight cells. USER could not approve; ADMINISTRATOR could not approve a recovered witness or unsupported opt-in currency. Existing authorization and evidence tests were rerun separately. Pass B has no new isolation and may keep the overall opt-in report incomplete when it runs.

Reproduce using the existing Python with LangExtract 1.7.2, from `soloworld-knowledge-engine`:

```sh
PYTHONPATH=src python -B docs/sk018/flag_matrix.py
```

## Narrow scale-suffix defect

On the exact pre-fix tree, 24 unsafe controls incorrectly normalized a short quotation that omitted its scale. The application correction is `f9f43b64e0b8db1f2e35bfe3339dda8309288d84`: the opt-in lexical guard withholds normalization and approval if the adjacent bounded context suggests a monetary scale (lakh/crore/million/billion, covered short forms and Tamil forms, including a single line wrap). It does not multiply, infer INR, rewrite an anchor, or expand financial extraction. It may conservatively withhold some ambiguous adjacent unit labels; unrecognized notations and wider table/record scope are not qualified. **90 focused and 236 full KE tests passed**, no skips, using the pinned runtime with model responses mocked where applicable; eight additional matrix cells passed.


## RAGPipeline compatibility (model-free)

RAG main's tree matches the reviewed feature head `97ed5a013d37f368f032e554db2c401a961a8261` byte for byte. Mac Python 3.14.6 / PyMuPDF 1.28.0: **127 focused**, **1,214 service-independent passed, 2 skipped, 5 live integration deselected**. The in-process smoke ran real RAG FastAPI evidence routes and the current KE EvidenceClient through a TestClient-backed opener. The isolated fixture used in-memory Qdrant and mocked embeddings, converter and retrieval, no listening service. It verified wrong-key rejection, exact source/snapshot identity, single-page pagination across native/empty/partial states, original UTF-8 Tamil/rupee/non-BMP text digest, Unicode code-point offsets distinct from bytes, changed-text digest rejection, and rejection of a retired revision after replacing it under the same document ID. Existing explicit reviewed-table enrollment/revision/scope guards passed, including continuation marker conflicts. No new RAG feature or API contract.

## Representative real-source panel and comparison limit

The following fixed controls are appropriate for the real-document evaluation. Read-only native checks below establish **source availability or geometry**, not model extraction, evidence approval or semantic accuracy. There is no valid default-versus-opt-in real-document extraction score yet.

| Family and bounded scope | Verified source-side observation | Gate for paired extraction evaluation |
| --- | --- | --- |
| Rajkumar/Jeyakumar judgment, 22 physical pages; judicial English | Authenticated original, native text and images on all 22; historical pages were partial. | No complete authenticated original canonical/candidate/reference archive. Older diagnostic Markdown lacked revision/snapshot bindings and was not substituted. Historic **199 strict / 228 whitespace-equivalent** remains unchanged. |
| Rajapalayam municipal accounts p47, rotated native English table | 0/42 untransformed clips vs 42/42 projected word geometry on merged RAG tree; no ownership or eligibility change. | Need independently reviewed revision-pinned canonical pages and corresponding immutable output/reference panel. |
| Chinnamanur financial statement p1, rotated bilingual native | Both displayed rupee trace regions flagged for missing glyphs; original Unicode retained; Tamil native text exists. | Verify visual currency and row scope independently; exact marks alone do not establish monetary meaning. |
| Chennai balance sheet p23, scanned partial source | Verified original PDF and frozen raster. Zero native text, glyph trace unavailable, 48 frozen corners with zero residual. | No native extraction score; no reconstruction, OCR or eligibility bypass authorized. |
| TASMAC tender annexure p76–81, existing cross-page table | 76/76 native shop/minimum pairs matched existing transcription, no extras, same observed column edges; no reviewed continuation markers. On p36, 26 distinct Tamil positions had paint traces but no verified visibility. | Structural availability only, not audited semantic extraction or a new independent gold set. Keep explicit continuation/review restrictions. |

Freeze a source/revision/page digest plus independent references **before** comparing default and all-on over identical saved outputs. Report exact source bindings, eligible and unresolved candidates separately, failed-scope sibling retention, completeness and separately adjudicated semantic accuracy. Never treat additional whitespace witnesses as eligible recall. If an authenticated archive does not exist, the alternatives are to obtain a verified pre-existing archive or ask separately for the minimum authorized real-document acquisition and local inference scope. Do not fill empty cells with assumed results.

## Release gates and safe sequencing

1. Review this PR with all flags unset; do not deploy or merge the monetary follow-up without a separate review decision. No settings were changed.
2. Resolve the real-document evaluation gate and separately requalify live RAG routing before any live activation. In a verified isolated environment, evaluate numeric abstention by itself first (known-currency handling and withholding rates); then Pass A completeness (timeouts, marked gaps, receipt disk/visibility and operators' interpretation of incomplete Pass B). Last, pilot canonical recovery as unresolved-only once the real archive/holdout can be independently scored. Re-run the combined configuration before considering activation. Do not enable a flag to compensate for missing upstream evidence or change reviewed-table enrollment defaults.
3. Remaining risks: insufficient real-source comparison; limited unit lexicon and conservative abstention; unclassified Pass B completeness; longer opt-in runs can reach later chunks rather than aborting, so budgets still matter; unavailable image-native evidence; experimental recovery does not attest semantic correctness.
4. Rollback for a future authorized trial: leave/unset `KE_NUMERIC_EVIDENCE_FIDELITY`, `KE_CANONICAL_ANCHOR_RECOVERY`, and `KE_EXTRACTION_COMPLETENESS` in the isolated runtime before its next approved start. Do not change RAG reviewed-table defaults or version guards. Stop isolated writes; retain existing candidate, audit and receipt files and the exact revision snapshot. Do not bulk promote, delete receipts, backfill, or reindex. Revert the follow-up code commit on the reviewed branch if needed; no migration.
5. Separate approvals are required before live service reads/model requests, document conversion/OCR (not needed for the five routing tests), any newly built evaluation corpus/index, or production change. A deployment or live flag activation is a separate owner decision, not part of readiness validation.

### Five excluded live RAG routing checks

`tests/test_domain_resolution.py::test_domain_resolution` checks “What is a bean?”, “What is configuration?”, dependency injection, quantum computing, and the Roman Empire. These are **unexecuted**, not failing controls. The fixture can create a missing collection; do not point it at incumbent defaults (localhost:6333/`pdf_documents`). Before any run, obtain separate approval for exactly these five cases and the local embedding calls they make. Verify already-running non-incumbent loopback Qdrant and Ollama endpoints, a **preseeded, nonempty, disposable and appropriately domain-tagged collection**, exact matching vector dimension/model metadata, a pinned existing local embedding artifact digest, and no production mounts/aliases. Preflight the existing 6 GiB research ceiling, normal memory pressure and zero-new-swapout stop. No isolated service pair suitable for this live run was verified; do not create one in this milestone. If services are verified and approved, run from exact RAG main using its existing environment and explicit values:

```sh
QDRANT_HOST=127.0.0.1 QDRANT_PORT="$ISOLATED_QDRANT_PORT" \
QDRANT_COLLECTION="$PRESEEDED_ISOLATED_COLLECTION" \
OLLAMA_URL="$ISOLATED_OLLAMA_URL" EMBEDDING_MODEL="$PINNED_LOCAL_EMBED_MODEL" \
EMBEDDING_SIZE="$MATCHING_DIM" ENABLE_OCR=false \
<existing-python> -m pytest -q -m integration tests/test_domain_resolution.py
```

This command is a plan only. Before execution recheck actual configured endpoints and collection identity and halt on missing evidence rather than allowing initialization to create anything.
