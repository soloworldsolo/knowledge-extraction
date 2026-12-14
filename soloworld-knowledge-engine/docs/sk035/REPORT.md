# SK-035 — independent generalization and wrapped record ownership

Two separate results: **the frozen investigation workflow did not generalize**, while **native row ownership worked on the supported tender layout with a reviewed continuation scope**. Neither result alters SK-034.

## Frozen SK-034 transfer

An independent reviewer, without inspecting the candidate or predictions, supplied 14 questions on two other archived appellate judgments and two Andhra Pradesh Gazette issues. Eleven had source-backed answers (eight judicial and three Gazette); three required abstention. Nine source pages were pinned. The exact SK-034 candidate file (SHA-256 `820ba4097ae430531e472ffb039b7390bd91b9d7e578d5426d1d7e9afb4265eb`) ran unchanged. The harness supplied native pages or explicitly unavailable slots; it did not inject answers, replace strings, combine pages, or broaden any pattern. Reviewed scope also supplied the two independently located disposition pages.

| Input / arm | Correct / emitted | Precision | Recall | Unsupported deductions |
|---|---:|---:|---:|---:|
| Position-based pages, each of A/B/C | 0 / 0 | Undefined | 0/11 | 0 |
| Reviewed page locations, each of A/B/C | 0 / 0 | Undefined | 0/11 | 0 |
| Independent source review, answer availability | 11 available | Not a model score | — | — |

**SK-034’s 92.9% recall did not transfer.** There were no automatic answer paths to validate; the three correct safety holds do not qualify an empty output. All 11 available answers would still require review or different typed field mechanisms. Representative failures: one appeal header was extracted but its FIR could not be bound by the original respondent-caption pattern; a shared trial with multiple appeals failed the single-docket template; an exact final-page header did not recover differently phrased disposition text; and the Tamil Nadu government-order template could not consume Andhra Pradesh Revenue (Excise-II) orders or their policy period. A real printed trial-date discrepancy was independently identified but the frozen check covered a narrower clock-time form. These are template/representation and binding gaps, not proof that the underlying sources lacked the answers. No after-scoring fixes were applied.

## Wrapped tender rows

The existing product observer only supports tightly controlled stroked line grids and does not enroll this filled-strip tender. The [offline adapter](wrapped_row_diagnostic.py) reused the native coordinate transform and the unchanged closed-face coverage kernel. It examined opaque narrow black rectangles **inside** multi-item drawing paths, admitted a cell only when observed boundaries closed it, and required exactly one ordinal, shop number and numeric amount wholly inside their respective cells. It read the exact **Upset Price (Rs. per month)** header before assigning the amount role. Prices, shop numbers and expected values were not extraction inputs.

| Track | Exact owner and printed amount | Incorrect owners or amounts |
|---|---:|---:|
| Page 77 disclosed rows | 2/2 | 0 |
| Pages 79–80, blind fresh rows with reviewed continuation | 12/12 | 0 |
| Pages 79–80, standalone without reviewed scope | 0/12 emitted | 0 |

The reviewed scope identified one continuous page 77–80 annexure of the same pinned PDF. Grid alignment, exclusive cell membership and consecutive row ordinals were independently checked. The amount column role was **not** assigned from coordinates alone. Page 77 provided the header; pages 79–80 had no independent local header and correctly withheld when run standalone. The mechanism produced 38 candidates on the four-page panel; only the 14 separately annotated rows were scored. This is new-page evidence within one issuer/layout, not a new-document or general production qualification.

Four wrong-row, cross-page or wrong-column real-source alternatives all stayed un-emitted. The reviewer found no genuinely ambiguous **closed** row among the 12 selected positives. In a separately reported synthetic removed-divider check, merging the first two data bands withheld both candidate records and preserved the other five. It is a perturbation of the geometry input, not a claim that the archived PDF contains a damaged divider.

Each scored pair retained the exact source PDF digest, physical page, native word projection digest and offsets, word and row/column geometry and the header witness. A blind visual review and exact original-layout text replay independently confirmed the gold. The projection is not an application canonical revision. Review effort: one continuation-scope attestation and 12 newly supported review candidates, rather than manual pairing of those 12 cells in this layout. No human review time measured.

## Operations and decision

[Measured results](metrics.json). Mac-native supervised wall time **0.352 s**, peak sampled aggregate RSS **85.8 MiB**, zero new swapouts; worker reaped, private group absent. Timings exclude source/reference materialization. No existing disposable Neo4j fixture was verified; no Cypher comparison, service startup or graph write. No inference, installs, OCR, integration, migrations or feature activation. Private references and spans remain local; historical **199/1,000** strict extraction score (228 whitespace-equivalent) unchanged.

**Recommendation:** Retain the ownership adapter as a narrow research candidate for reviewed continuations. Do not integrate the SK-034 investigation workflow as a general extractor. Its scope and field assumptions need to be independently established for each document family before re-evaluation.
