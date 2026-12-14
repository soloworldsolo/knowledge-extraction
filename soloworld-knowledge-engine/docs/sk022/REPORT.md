# SK-022 — Literal extraction coverage and semantic baseline

**Recommendation: retain the existing qualified FIR/CNR path; no global replacement.** The independent literal panel favors the frozen bilingual literal rules over both KE-003 arms, but low recall and the lack of a canonical evidence path preclude turning them on generally. RAG `8e6042f59df3ad988f17fd882884ab1f197ebc11` and KE `88e981d0f8fb36840e051aff282296434944e130` mains unchanged. No OCR, dependencies, data changes, new extraction rules, model loading, inference, feature activation, or deployment.

## Historical 1,000-reference inventory

Read [KE-009's frozen category ledger](https://github.com/soloworldsolo/knowledge-extraction/blob/cecc2423c73dc77707cc2b088eb7a81fdba6a361/soloworld-knowledge-engine/docs/ke009/stages-by-category.csv) against [KE-015's category breakdown](https://github.com/soloworldsolo/knowledge-extraction/blob/898fbd065c242f41c646b8bc7ed81e9ca807d931/soloworld-knowledge-engine/docs/ke015/categories.csv). KE-009 category denominators sum to exactly 1,000. These are observations, not distinct identities. Historical KE-015 combined score still 199 strict / 228 whitespace-equivalent. No reannotation or model replay of the original.

| Requested area | Authenticated historical denominator and interpretation |
|---|---|
| Explicit identifiers / references | 184 in the broad nonstatutory category grouping: 47 current-case, 13 prior-case, 1 miscellaneous petition, 17 precedent, 6 FIR/crime, 2 CNR, 68 exhibit/document, 30 vehicle/property. This groups labelled categories; it is not a claim that every item is a simple recoverable ID string. No separate survey denominator. No government order or tender/contract references in this inventory. |
| Statutory references | 43 act/section; kept separate from the 184 to avoid overlap. |
| Dates and money | 53 dates, separately 34 times; 6 monetary observations. |
| People / organizations | 125 people; 63 organizations plus 7 police-station observations; 146 designations are a separate category. |
| Locations | 38 locations plus 2 separately labelled addresses. |
| Proceeding roles | 47 current vs 13 prior *case-labelled observations*; not a standalone score or denominator for procedural roles. No separate role, speaker, cited/current ambiguity or event-of-proceeding inventory. |
| Events | 173 action-category references; no separately labelled event denominator. |
| Relationships | Zero annotations in the frozen 1,000; recall undefined. Separately, KE-015 selected 83 relationship quotations, not an exhaustive inventory or a relationship-extraction score. |
| Allegations and findings | 73 general statement references. No published disaggregation into allegation, finding or speaker categories. |
| Remaining frozen category | 53 quantities. |

Selected KE-015 combined strict counts for context: exhibits 34/68, statutes 24/43, dates 30/53, money 4/6, FIR 4/6, CNR 2/2; generic case values cannot be credited as correctly assigned current/prior roles without the required label. These figures are not measurements of the new independent panel. We did not estimate missing subcategories or load private historical occurrence gold.

## New judicial literal panel

Previously unseen official Supreme Court PDFs from separate decisions: [27 March 2025, Civil Appeal 1438/2016](https://api.sci.gov.in/supremecourt/2015/40397/40397_2015_6_102_60452_Judgement_27-Mar-2025.pdf), physical pp3 and 5, SHA-256 `c78426dee1531fa5040c9e30f59bb93b68548d71f42d7d7e2ae7abcdcdc99721`; [31 January 2022 decision](https://api.sci.gov.in/supremecourt/2018/46912/46912_2018_41_1501_32981_Judgement_31-Jan-2022.pdf), p2, SHA-256 `92230eed74137c6b5e6d20c5be9dfced215344b9dc83b28eb598dd57ae7e40ad`. Selected prose, a continuation of argument and judicial reasoning, and a table. Labelled all on-page occurrences in the six chosen categories from rendered pages before predictions, including repeated literal instances, table-cell values and grouped exhibit references. Reference JSON SHA-256 `d2d2c4afc9de0b83ef132cf2f259947532471e8edce5cd24c29afc8c7290e7f8`; no change after prediction.

Compared unmodified KE-003 V1/V2, KE-012 bilingual and KE-013 literal from [KE-013's freeze](https://github.com/soloworldsolo/knowledge-extraction/tree/c2a51a17f14bd3b1b5e1b8ef5cefdb366a7c4142). Git blob ids verified before executing offline. Give credit only for the correct category and complete annotated literal span at the same page offsets, not incidental overlap or equal values at other locations. Complete printed statutory qualifier matters when present (a bare section number is not wrong law by itself but is an incomplete span in this score). Table amounts include the printed amount token, with rupee context independently read from the header; the benchmark does not expect inferred currency on unlabelled figures or rewrite an unusual separator. Measured duplicate emissions as same category and same offsets; repeated printed instances at different offsets are distinct. Predictions outside the six labelled categories are not scored. Native extraction only, no canonical revision or app eligibility claim.

| Arm | Predicted | Exact | False positives | False negatives | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| KE-003 V1 | 9 | 5 | 4 | 43 | 55.6% | 10.4% | 17.5% |
| KE-003 V2 | 12 | 10 | 2 | 38 | 83.3% | 20.8% | 33.3% |
| KE-012 | 15 | 13 | 2 | 35 | 86.7% | 27.1% | 41.3% |
| KE-013 literal | 15 | 13 | 2 | 35 | 86.7% | 27.1% | 41.3% |

Native availability: 47/48 exact as visually transcribed; the remaining amount splits after its currency marker across a line break, yielding 48/48 under whitespace-only correspondence. Same prediction scores with that diagnostic tolerance; the line-break amount still was not emitted. Zero duplicate emissions, and every returned literal and quote reproduced its native Unicode slices with its offline source binding; none passed through the live canonical KE reader. Peak process RSS 63,406,080 bytes; replay/scoring 0.032 s (not retrieval time).

| Category | Gold | KE-003 V1 | KE-003 V2 | KE-012 | KE-013 |
|---|---:|---:|---:|---:|---:|
| Case ID | 2 | 0 | 2 | 2 | 2 |
| Dates | 9 | 2 | 3 | 3 | 3 |
| Money | 10 | 3 | 3 | 3 | 3 |
| Survey | 7 | 0 | 0 | 3 | 3 |
| Explicit exhibits | 16 | 0 | 0 | 0 | 0 |
| Statute/section | 4 | 0 | 2 | 2 | 2 |

KE-012's three gains over V2 were the labelled survey occurrences in prose, not the table's four survey occurrences. The six table amounts all remained undiscovered; their shared printed rupee header was not transferred into any KE candidate. Print-visible exhibit variants went undetected. KE-012/013's two extra unmatched predictions were shorter statute spans; no tested wrong page or duplicate. This is a small English-language, land-acquisition-heavy sample, not Tamil or judicial-wide qualification. The omission of 35 references despite their presence in native evidence separates literal rule coverage from input availability; no result here establishes role, ownership, disposition, or who spoke.

## Recommendation by field

* **Keep the narrow already-qualified FIR/CNR mechanism and existing canonical/approval contract.** No FIR/CNR positives in the new land sample; the historical controls remain the evidence for that existing scope.
* **Prioritize literal reuse, not blanket enabling.** KE-012/013 exact, explicitly labelled case and survey discovery are the strongest candidates for a separately qualified default-off comparison on a canonical page set. KE-013 adds no gain over KE-012 here. Statute and date matching remain candidates only where exact boundaries, a sufficient qualifier and correct date role can be separately established. A number without a supported unit or currency is not a verified monetary observation. For tables and exhibit references, reuse an already reviewed field/record binding if one exists; this panel does not justify automatic heading inheritance or claiming a new extractor. Investigate independent examples of printed exhibit forms and table labels before any rules change.
* **Use finite interpretation only for semantics:** proceeding type and current/previous/cited role, explicitly supported event, speaker and statement status (allegation, submission, judicial observation, finding or disposition). Person, organization and location literals are discoverable candidates, but identity, ownership, temporal role and truth do not follow from the string. Do not run generic entity/relationship generation again merely to fill those categories.
* **TASMAC unchanged:** SK-021 flat native text 19/20 after source adjudication remains the simpler diagnostic. No newly authenticated revision-pinned annexure, so no new comparison or enrollment. No observer or heading aliases implemented.

## Semantic comparison and artifact

Reuse the frozen existing unrestricted Pass A version as the baseline only when a matched, authenticated archive exists, or in a separately authorized bounded canary on the same eligible pages. Compare against a finite classifier supplied with exact source quotes and existing occurrence IDs, with explicit abstention. On the same prediction-blind gold, measure endpoint coverage separately from semantic precision, recall, speaker/role/status error and parse failure; score unresolved outcomes explicitly. Do not let either arm bypass the canonical page gate or approve anything. One model at a time, ≤6 GiB aggregate RSS, normal pressure, zero new swapouts, pinned CPU settings and guarded unload. Prior comparable E2B RAG replay was about 2.16 GiB for the Ollama process tree, not a guarantee for full KE.

Pinned publisher artifact: [Google Gemma 4 E2B QAT Q4_0, text only](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/675cff42a74c774d6cb76f76d8eacb49b48c9b93/gemma-4-E2B_q4_0-it.gguf), revision `675cff42a74c774d6cb76f76d8eacb49b48c9b93`, 3,349,516,256 bytes, SHA-256 `fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634` (verified publisher tree metadata). Owner approval is file-only: no projector, runtime installation, registration, loading or inference. The prior blocked live routing scope is unaffected; no service infrastructure created.
