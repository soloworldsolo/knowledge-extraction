# KE-001: original-PDF recall baseline

**Scope:** archived unchanged baseline, one 22-page judgment. All 1,000 manually annotated original-PDF reference occurrences resolved to exact physical-page text and Unicode spans. 541 explicit prediction atoms classified across all 312 distinct candidate IDs (328 archived rows). Independent source annotators did not see predictions; independent prediction classifiers did not see the PDF. No new inference or extractor changes.

**Strict occurrence score:** 135 correct, 865 missed, five duplicate predictions, and 401 other unmatched/unmapped predictions. Overall precision **25.0%**, recall **13.5%**, F1 **17.5%** (135/541 predictions and 135/1,000 reference occurrences). Fundamental fields alone, excluding actions, statements and unmapped atoms: **128/754** recovered, **45.2% precision**, **17.0% recall**, **24.7% F1**. Repeated source occurrences count separately; these percentages do not represent percentages of unique people or cases.

| Category | Reference | Predicted | Correct | Duplicate | Missed | Other unmatched | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| person | 125 | 57 | 20 | 4 | 105 | 33 | 35.1% | 16.0% | 22.0% |
| designation | 146 | 36 | 8 | 0 | 138 | 28 | 22.2% | 5.5% | 8.8% |
| organization | 63 | 14 | 10 | 0 | 53 | 4 | 71.4% | 15.9% | 26.0% |
| date | 53 | 24 | 13 | 0 | 40 | 11 | 54.2% | 24.5% | 33.8% |
| time | 34 | 8 | 4 | 0 | 30 | 4 | 50.0% | 11.8% | 19.0% |
| address | 2 | 1 | 1 | 0 | 1 | 0 | 100.0% | 50.0% | 66.7% |
| location | 38 | 16 | 2 | 0 | 36 | 14 | 12.5% | 5.3% | 7.4% |
| fir crime | 6 | 3 | 0 | 0 | 6 | 3 | 0.0% | 0.0% | 0.0% |
| police station | 7 | 3 | 0 | 0 | 7 | 3 | 0.0% | 0.0% | 0.0% |
| current case | 47 | 7 | 4 | 0 | 43 | 3 | 57.1% | 8.5% | 14.8% |
| prior case | 13 | 4 | 3 | 0 | 10 | 1 | 75.0% | 23.1% | 35.3% |
| cnr | 2 | 2 | 1 | 0 | 1 | 1 | 50.0% | 50.0% | 50.0% |
| misc petition | 1 | 2 | 0 | 0 | 1 | 2 | 0.0% | 0.0% | 0.0% |
| precedent | 17 | 8 | 0 | 0 | 17 | 8 | 0.0% | 0.0% | 0.0% |
| government order | 0 | 0 | 0 | 0 | 0 | 0 | — | — | — |
| tender contract | 0 | 0 | 0 | 0 | 0 | 0 | — | — | — |
| money | 6 | 2 | 2 | 0 | 4 | 0 | 100.0% | 33.3% | 50.0% |
| quantity | 53 | 29 | 18 | 0 | 35 | 11 | 62.1% | 34.0% | 43.9% |
| exhibit document | 68 | 33 | 21 | 0 | 47 | 12 | 63.6% | 30.9% | 41.6% |
| act section | 43 | 22 | 15 | 0 | 28 | 7 | 68.2% | 34.9% | 46.2% |
| vehicle property | 30 | 12 | 6 | 1 | 24 | 5 | 50.0% | 20.0% | 28.6% |
| action | 173 | 135 | 6 | 0 | 167 | 129 | 4.4% | 3.5% | 3.9% |
| statement | 73 | 83 | 1 | 0 | 72 | 82 | 1.2% | 1.4% | 1.3% |
| unmapped | 0 | 40 | 0 | 0 | 0 | 40 | 0.0% | — | — |

## What the numbers mean

- The reference covers 321 current, 574 historical, 100 cited, and five ambiguous observations. Variants were preserved. No tender/contract or government-order examples were annotated in this judgment, so their recall and precision cannot be assessed here.
- 165 scored model atoms lacked the required exact physical anchor (aside from unmapped rows); 196 physically anchored atoms failed the strict category/value/occurrence join, and 40 could not be mapped to a requested category. This does not make all unmatched atoms invented. Formatting, source loss, paraphrase, attribution and category mismatches can have different causes. No blanket hallucination rate is defensible.
- FIR/Crime: zero of five explicitly numbered source occurrences anchored correctly; the six-row table also includes one unnumbered FIR reference. Three model predictions reproduced a Crime-number string but none had an accepted exact physical source quote. This is **an anchoring failure for those predictions**, not a claim that the number never appeared in model output.
- An appeal dismissal request on physical page 12 was incorrectly assigned the label judicial observation. The original attributes it to the State advocate. The actual appellate disposition allows both appeals on page 19 and continues on page 20. The engine did emit the allowance on page 19, but that prediction lacked an accepted literal anchor. These 2 inspected outputs illustrate different defects: semantic attribution and grounding.
- 360/541 prediction atoms (213/312 unique candidate IDs) retained a unique physical quote match under this strict scorer. This differs from the archived canonical anchor count (231/328), which certifies a literal in the RAG export, not in the original PDF.
- The full private ledger distinguishes correct, missed and duplicate observations by physical page, literal value and exact quote; unmatched/unmapped rows are separately labeled. Actions and statements are strictly span-scored, not full semantic equivalence; evidence legal status and attribution require manual adjudication. One document cannot establish cross-domain recall.
- Historical baseline kept separately: 13/24 semantically correct on a representative audit; historical Pass A 412.03 s, 5,119.11 MiB peak aggregate RSS, zero incremental swapouts; all 22 partial; no Pass B model calls. The offline score did not rerun inference.

**Disposition:** Accepted as a reproducible strict baseline only; not production extraction qualification. Next checkpoint KE-002 should quantify actual RAG physical-page text omissions and isolate the conservative layout flag. No completeness label should be changed or span admitted solely because the model or rank seems confident.
