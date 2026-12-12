# KE-003 v2: exact deterministic mentions, research only

Historical comparator 7d6127b87b198b2f1ac8bf3511e23c698848022c. Candidate
grammar and development controls frozen **before** reading independent
controls at 4e1a096d8ade84f2dc456c6c739d8c6201638249. No changes after scoring.
22/22 existing fictional controls retain exact rosters and date
normalization. No model calls, installations, API changes, or deployment.

V2 extends explicit bilingual case labels/groups, contextual dates and
ordinals, number/unit expressions, exhibit ranges and joined statutes. Each
output preserves exact Unicode value and quotation offsets, physical page,
revision and text hash. It does not expand ranges, stitch pages, repair glyphs,
infer numeric date order, declare legal applicability, or assign roles.

## Independent fictional cohort

Nine independently frozen pages: English, Tamil, and mixed-language for each
of judgment, tender, and government order. SHA-256:
ee2f88b8367644362827087746b8fa2eae98514058e293b47a3ea89033da7adf.
Strict typed literal and exact start/end, with separate overlap mismatch
statistics. Scorer validates all exact quotes, offsets, hashes and revision
bindings. Input and per-field outputs are not tracked.

| Category | Truth | V1 exact / predicted | V2 exact / predicted |
|---|---:|---:|---:|
| Date | 13 | 13 / 13 | 13 / 13 |
| Quantity | 13 | 4 / 4 | 8 / 8 |
| Money | 12 | 12 / 12 | 12 / 12 |
| Case number | 5 | 5 / 5 | 5 / 5 |
| Survey ID | 5 | 0 / 0 | 0 / 0 |
| FIR/Crime number | 4 | 4 / 4 | 4 / 4 |
| Tender ID | 4 | 4 / 4 | 4 / 4 |
| Government order | 4 | 0 / 4 | 0 / 4 |
| Exhibit/document | 3 | 3 / 3 | 3 / 3 |
| Statutory section | 3 | 0 / 2 | 3 / 3 |
| CNR | 2 | 2 / 2 | 2 / 2 |
| Vehicle ID | 2 | 2 / 2 | 2 / 2 |
| Contract ID | 2 | 2 / 2 | 2 / 2 |
| **Total** | **72** | **51 / 57** | **58 / 62** |

Exact recall 70.8% → 80.6%; precision 89.5% → 93.5%; perfect page rosters
0/9 → 4/9; unmatched predictions 6 → 4 (three of the four overlap same-type
missing order spans: possible segmentation errors, not counted as exact or
automatically as fabrication). Date normalization matched 13/13 with both
arms. No fresh gains in case-number, date, or exhibit categories.

| Slice | V1 exact | V2 exact |
|---|---:|---:|
| English | 19/27 | 21/27 |
| Tamil | 13/20 | 16/20 |
| Mixed | 19/25 | 21/25 |
| Judgment | 25/30 | 29/30 |
| Tender | 18/21 | 20/21 |
| Government order | 8/21 | 9/21 |

Nine-page parser-only time 1.16 → 1.82 ms; process peak RSS 23.91 → 23.66 MiB
from separate processes, not app performance or a causal memory gain.

## Historical 22-page canonical replay

Frozen earlier scorer: exact type and same-page literal except whitespace
folding, retaining multiplicity. This is development material, not blind.

| Category | Truth | V1 exact / predicted | V2 exact / predicted |
|---|---:|---:|---:|
| Case number | 61 | 14 / 17 | 14 / 18 |
| CNR | 2 | 2 / 2 | 2 / 2 |
| Date | 53 | 5 / 5 | 27 / 27 |
| FIR/Crime | 6 | 5 / 5 | 5 / 5 |
| Money | 6 | 3 / 3 | 3 / 3 |
| Quantity | 53 | 13 / 13 | 37 / 49 |
| Exhibit/document | 68 | 25 / 36 | 32 / 40 |
| Statute/section | 43 | 2 / 28 | 36 / 39 |
| Vehicle/property bucket | 30 | 6 / 6 | 6 / 6 |

The sixth FIR reference has no actual number. Case misses include bare
references, differences between reference labels and canonical surface text,
reported-case citations and repeated running headers. Quantity precision
regressed to 75.5% in the historical bucket. No historical positives for
government orders, surveys, tenders or contracts. Historical score loop
18.86 → 25.97 ms and separate process peak RSS 17.80 → 18.42 MiB.
Full KE tests 135 passed, 1 skipped; focused comparator tests 65 passed.

## Disposition

Research only. In an **offline evidence-preserving combined benchmark**, test
only exact explicit numbered FIR/Crime and CNR mentions in the narrow existing
syntax, with date literals as a separately scored arm. Require current
document/revision/page digest, exact substring and unique occurrence identity
by offset, full printed identifier, no OCR correction, no title/actor/event
assignment, and no modification of incumbent outputs. For date keep invalid
or ambiguous normalization unset. Partial/redacted page hits are inspect-only
and not approval evidence. Keep statutory bundles in a separate research
ablation and hold case groups, quantities, exhibits, government orders and
surveys from combined candidate surfacing until stronger independent evidence.
The benchmark whitelist is not application activation or automatic approval.
