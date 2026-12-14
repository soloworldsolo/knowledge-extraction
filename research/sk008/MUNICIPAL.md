# SK-008 municipal native financial witnesses

**Decision:** retain the narrow adapter in offline research. Neither statement family clears 95% strict recall across its independent panel. No canonical evidence, eligibility, application entry point or main changed. No OCR, Docling conversion, LLM, dependency installation, or financial reconciliation ran.

## Freeze and procedure

`native_finance.py` SHA-256 `73375294c7833084b8475c5090b9b543bd191343717da062afcc84e6612697d1` froze before visual annotation was opened. Inputs: existing PyMuPDF 1.26.6 on Linux, file SHA-256 and one-based physical PDF page. The default arm requires printed currency in both period headers; the explicit `--literal-only` arm also permits account-aligned numeric fields when currency is absent, preserving `null` with status `unknown`. This is not an inference of INR. Currency, financial year, printed bounds, fund, role, code and financial-statement type remain separate from the original text and exact decimal representation. No historical/prior date is fabricated from the current-year bounds. A supported printed currency qualifies the unit only, not audit status, period-specific settlement, a transaction, or a contractor payment.

The adapter keeps the proved rotation matrix and SK-007 evidence checks; requires one unambiguous matching grid and current/prior headings, full account-row anchoring and exact contained glyph alignment; abstains on unsupported or duplicate allocation, cross-edge contamination, unknown rows and unsupported amount strings. The separate RAGPipeline shared coordinate utility is covered under its own controls. This frozen consumer stays within the prior crop-origin gate rather than claiming rotated-crop table detector reliability from coordinate tests alone. Word, span and glyph witnesses were compared on identical inputs. Among the 190 emitted candidates, all three agreed in the corrected frame; the blind word clip failed all 52 on rotated Nagapattinam p11. These are evidence agreements, not independent source accuracy scores. Five synthetic tests were run, including rotated coordinates, neighboring glyphs, digest rejection, exact signed/decimal/grouped literals, integer zero/decimal zero, blank withholding, distinct subtotal/ordinary rows, and unknown-currency handling.

## Independent visual evaluation

Two independent reviewers annotated rendered physical pages without access to predictions. The comparison uses the same frozen pages and references in both arms. Strict match requires exact unnormalized numeric text, unique code/role or total label, reported currency status, year, fund, statement type, printed period bounds, physical page, source and revision pin, and, where the reviewer marked a cell, containment of the independent cell centre in the detected cell. Column role/row code were checked without pixel boxes for Nagapattinam. All predictions on the selected pages and every annotated numeric cell were scored. Repeated labels still belong in the gold denominator; missing structural disambiguation causes abstention rather than duplicate collapse. A complete row here means a complete **annotated two-period amount-and-scope slice**; it is not a claim that every field in an accounting record was extracted.

| Independent official PDF and physical page | Currency required matches | Literal-only enabled matches | Numeric references | Exact full amount-row slices / refs |
|---|---:|---:|---:|---:|
| [Dharmapuri FY22–23 Balance Sheet p8](https://www.tnurbantree.tn.gov.in/dharmapuri/wp-content/uploads/sites/93/2023/04/Unaudited-EE-2022-2023.pdf#page=8) | 30 | 30 | 30 | 15/15 |
| [Nagapattinam FY23–24 Balance Sheet p11](https://www.tnurbantree.tn.gov.in/nagapattinam/wp-content/uploads/sites/148/2024/07/rf2324.pdf#page=11) | 51 | 51 | 52 | 25/26 |
| [Nagapattinam FY23–24 continuation p12](https://www.tnurbantree.tn.gov.in/nagapattinam/wp-content/uploads/sites/148/2024/07/rf2324.pdf#page=12) | 0 | 0 | 44 | 0/22 |
| [Manapparai FY24–25 Income & Expenditure p19](https://www.tnurbantree.tn.gov.in/manapparai/wp-content/uploads/sites/64/2025/04/UNAUDIT-2024-2025-RF.pdf#page=19) | 0 | 30 | 34 | 15/17 |
| [Gobichettipalayam FY24–25 Income & Expenditure p19](https://www.tnurbantree.tn.gov.in/gobichettipalayam/wp-content/uploads/sites/79/2025/08/RF-2024-25-.pdf#page=19) | 36 | 36 | 42 | 18/21 |
| [Gobichettipalayam FY24–25 Income & Expenditure detail p21](https://www.tnurbantree.tn.gov.in/gobichettipalayam/wp-content/uploads/sites/79/2025/08/RF-2024-25-.pdf#page=21) | 0 | 42 | 42 | 21/21 |

| Strict blinded score | Exact / emitted / reference | P / R / F1 | Amount rows complete |
|---|---|---|---|
| Currency-required arm, all numeric references | 117 / 118 / 244 | 99.15% / 47.95% / 64.64% | 58/122 |
| Literal-only enabled, all numeric references | 189 / 190 / 244 | 99.47% / 77.46% / 87.10% | 94/122 |
| Known-currency subset, either arm | 117 / 118 / 124 | 99.15% / 94.35% / 96.69% | separately tabulated per page |
| Balance sheets, literal-only enabled | 81 / 82 / 126 | 98.78% / 64.29% / 77.88% | 40/63 |
| Income & expenditure, literal-only enabled | 108 / 108 / 118 | 100% / 91.53% / 95.58% | 54/59 |

The improvement was **72 exact original literals with currency unknown**, not 72 monetary admissions. All 54 non-emitting cells were withheld: 44 continuation cells lack same-page headings; ten are summary or net-result cells whose labels/ownership are not proved by the frozen rules. Repeated totals in different sections cannot use the same label as a row key. The printed continuation is visible to the reviewers and is not a native-text availability failure. No incorrect numeric roles or source/revision assignments were observed, but 52 emitted Nagapattinam cells had visual gold by row/role, not separate independent coordinate boxes. No unsupported payments or approvals were emitted. No whitespace improvement: each relevant gold value is a single native/run numeric literal. The six literal-only page executions totaled 1.50s; peak Linux process RSS was 51,496 KiB. Measurements reflect this fixture/environment only.

One frozen Nagapattinam gold cell differed by a digit. Two humans rechecked the original PDF render and agreed the frozen extractor's exact value was correct. The original blind aggregates retain the disagreement. A separate source-adjudicated sensitivity result (same extractor, only one reviewed reference transcription changed) was **190/190/244, 100% P / 77.87% R / 87.56% F1; 95/122 complete slices**. The 95% per-family gate still fails. Public JSON contains aggregate scores only; gold, renders and occurrence traces remain private.

## Applicability checks and future design

- The previously scored Namakkal and Rajapalayam documents stayed disclosed diagnostics. The Namakkal income/expenditure diagnostic yields 42 unknown-currency source witnesses with all three layers agreeing; it does not contribute independent examples.
- [Bodinayakanur budget p1](https://www.tnurbantree.tn.gov.in/wp-content/uploads/sites/24/2019/09/Budget-15-16.pdf#page=1) has native text, actual/estimated/revised/next-year estimate columns and a printed thousand-unit scale. The frozen current/prior adapter correctly abstains; no real budget accuracy assigned. An explicit budget schema must preserve fiscal year, qualifiers, units and separate repeated account keys by section.
- [Arakkonam report p55](https://www.tnurbantree.tn.gov.in/arakkonam/wp-content/uploads/sites/111/2019/09/1516rf.pdf#page=55) has an image with no native text. No receipts/payments accuracy was assigned, and no OCR was run. Real blank-cell negatives, budget and receipts/payments need separate independent coverage. The controlled blank test is synthetic and is not part of the 244 real numeric references.
- Next research candidate: bind table continuations to separately witnessed repeated document/fund/period, layout and page continuity rather than borrowing headers by adjacency. Bind totals to unique printed section ownership; never infer budget, actual, audit status or payment semantics from numeric formatting.
- Frozen KE-013 cannot lawfully consume these native-only receipts as canonical RAG text. No score is imputed for inapplicable arms. This is a same-engine currency require/allow ablation, not a four-arm canonical comparison and not a comparison to previously disclosed SK-007 results.

### Replay interface

`python native_finance.py source.pdf SHA256 PAGE --literal-only` outputs diagnostics only. `score_finance.py source.pdf independent-gold.json GOLD_SHA256` validates the frozen extractor and sealed gold, then produces aggregate results for both arms. Gold JSON scope: source SHA, physical page, statement, financial year, fund, printed period bounds and rows. Each row uses the printed account code, or a literal total label and null code; current and prior objects record status (number, blank or unscorable), exact literal, currency as printed or null, optional separately annotated exact decimal, and optional display-frame value box. The score emits no source literals. `build_aggregate.py` combines the aggregate-only page data.
