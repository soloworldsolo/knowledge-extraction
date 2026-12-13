# KE-010: deterministic knowledge recovery

**Research result, no release.** Isolated from both applications; based on accepted KE-009 `cecc2423c73dc77707cc2b088eb7a81fdba6a361`. The original 22-page judgment, 1,000-reference inventory and archived inference are unchanged. No provider was called, no model acquired, no app data or default changed, no partial-page item approved, and no KE-011 work began.

## Four model-free arms (frozen V3)

The main comparison uses the frozen KE-001 scoring rule: same page, category and occurrence, with whitespace-only equivalence for projection from canonical evidence back to the physical text. Evidence still has an **exact original canonical substring and code-point offsets**. The second view requires the value bytes at its physical source span to be literal; the third also requires the entire quote to be an exact substring of the native PDF projection.

| Arm | Frozen-rule matched / predictions | New vs. 135 | Precision | Recall | F1 | Strict literal values / 1,000 | Strict quote + value / 1,000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Historical baseline | 135 / 541 | 0 | 24.95% | 13.50% | 17.52% | 115 | 31 |
| Typed fields only | 145 / 637 | +10 | 22.76% | 14.50% | 17.72% | 125 | 31 |
| Exact canonical anchors only | 165 / 541 | +30 | 30.50% | 16.50% | 21.41% | 141 | 32 |
| Combined | **179 / 663** | **+44** | **27.00%** | **17.90%** | **21.53%** | **155** | **32** |

Combined kept all **135** historical frozen-rule matches (and all **115** old strict-value matches), adding **44** normalized matches and **40** strict-value matches. Only one additional result had a full quote byte-for-byte identical in the native PDF text projection, despite revision-bound canonical exact anchors. That low strict-quote gain is a constraint of the scoring boundary and canonical/native differences, not a justification for ignoring punctuation. Strict-value precision/recall/F1 by arm: 21.26%/11.50%/14.93%; 19.62%/12.50%/15.27%; 26.06%/14.10%/18.30%; 23.38%/15.50%/18.64%. The full three-way metrics and per-category counts are in [V3 results](results/v3).

The combined diagnostic category gains were dates +13; people and organizations +5 each; actions, designations, exhibits/documents, quantities and act/section references +3 each; times +2; FIR/Crime, locations, police stations and vehicle/property +1 each. No relationship recall is reported: the frozen corpus has no relationship reference inventory. See [category comparison CSV](results/v3/category-comparison.csv) for all categories and strict counts.

## Prespecified 61 leads and two holds

- **Typed lead set:** all 13 investigated; **10 recovered**, all 10 strict literal values. Three were held because the frozen guard did not retain a qualifying category/value. A generic identifier can stay generic; it cannot become a verified current or previous case number.
- **Anchor lead set:** all 48 investigated; **30 recovered**, of which **26** strict literal values. Of the 18 unresolved, 16 hit the record/actor guard; two yielded a canonical quote but still failed occurrence/category scoring. These were not imputed from the reference labels.
- The **two nonrecoverable anchors remained unresolved** in all four arms.
- The extra **four** normalized gains came from other already parsed/held observations in the benchmark-blind adapter, beyond the prespecified 61. They are not grounds to expand the application allowlist.
- The prior FIR/CNR deterministic sidecar was replayed without inference. It has **7** uniquely anchored historical reference occurrences, **1** already found by baseline, and **2** shared with combined KE-010 (only **1** overlaps the 44 newly matched references). Do not add seven to 44 without accounting for overlap.

The private occurrence trace records each lead, all candidate witness dispositions and both exactness views. Only aggregate data and the fictional panels are published here.

## Evidence and non-promotion

- Separately validated document, revision, physical page, page digest and exact canonical Unicode offsets against the read-only snapshot authority. Field-level provenance is the explicit parsed attribute key; original model text/value is carried separately from canonical quote/slice. Inputs and existing SPO/attribution records are not mutated. Repeated evidence occurrences have distinct physical offsets; this is not identity merging.
- Typed evidence uses an explicit key and a unique occurrence **inside the attributable quote**; it cannot be invented from just the surrounding literal text. Competing records or amounts and whitespace-equivalent second quotes block new typed outputs. No case, punctuation, OCR, digit or Unicode-character substitution is permitted. Cross-scope context saved as an exact quotation is not a verified field for either owner.
- All 44 newly matched observations were independently reviewed at the **literal-occurrence** level against the archived source: **53 witness paths** (30 anchor, 23 typed, with nine overlapping references). No wrong neighboring-record attribution or incorrect document/page/revision was found in those witnesses. Some source statements are party or prosecution accounts, not findings; naming or the presence of a value in a quote does not prove an actor relationship.
- **Do not generalize that audit to all 122 typed outputs.** 87 typed observations failed to match the frozen occurrence set even under its whitespace rule, including **4** without a unique native PDF yield. One contained an inserted list marker in a generic case identifier, three had distinct punctuation or serialization; these are unresolved and outside the audited literal gains. The other unmatched observations are neither adjudicated semantic falsehoods nor assumed supported. No new legal claims or ownership relationships were emitted, and **zero approvals/eligibility changes** occurred.
- Historical candidate rows **328**, unique IDs **312** (16 repeat rows). V3 anchor-only and combined produced **41** recovered anchor observations across 41 candidate IDs. Typed-only emitted **96** field observations at 96 canonical occurrence keys; combined **122** at 122 keys; no duplicate new field observation keys in either. Scorer duplicate reference hits were **5 / 17 / 5 / 26**, respectively. Unmatched prediction counts excluding duplicate reference hits were **401 / 475 / 371 / 458**: these are benchmark false positives, not established hallucination counts.

## Independent safety panel and engineering trace

1. V1 frozen at `f4d73be`: one independent English control recovered an amount over competing records with plain amount labels. Rejected.
2. V2 frozen at `fcd8b1f`: fail-closed competing-owner/amount guard fixed that case. A fresh mixed-language control still allowed a new typed field when an already-exact legacy quote also had a second whitespace-equivalent occurrence. Rejected for typed use.
3. V3 frozen at `a962a03`: require normalized uniqueness for **new typed observations**, preserving already-certified legacy exact anchors as history. It passed **11/11** brand-new controls (5 English, 3 Tamil, 3 mixed), **18/18** V2 regression controls, and **25/25** V1 regressions. Across these panels V3 recorded zero unsupported new fields, wrong source bindings, approvals and partial-page bypasses. Two independently bounded same-name occurrences remained separate. Each implementation was frozen before its fresh panel was evaluated; the oracle files were not used for recovery.
4. Existing application suite **138 passed / 1 optional skip**. Including 14 focused recovery cases, **152 passed / 1 skipped**. No tests launched inference. V3 judgment witness paths were byte-equivalent to the independently audited earlier output; no new judgment gain was introduced merely to pass the fictional controls.

| V3 arm | Median recovery only, 7 repeats | Max of 7 | Peak scorer process RSS |
|---|---:|---:|---:|
| Baseline adapter | 14.587 ms | 24.366 ms | 66.83 MiB |
| Typed | 33.573 ms | 44.155 ms | 67.16 MiB |
| Anchor | 24.923 ms | 35.067 ms | 68.42 MiB |
| Combined | 47.246 ms | 58.832 ms | 68.45 MiB |

Mac mini ARM64, already installed Python 3.13. Recovery-only timers exclude disk input, adjudication and inference; RSS is maximum process memory including scoring, not whole-host memory. Separate fresh panels contain synthetic data only. Historical variants' aggregates are retained for review.

## Separate RAG defect inventory and recommendation

[RAG source defect inventory](RAG_SOURCE_DEFECT_INVENTORY.md) traces the 93 missing source literals: 2 directly confirmed furniture exclusions, 72 corroborated repeated furniture templates, 2 other footer omissions and 17 serialization differences. Priority: 27 current-case IDs, 21 dates and 21 times. No uncontrolled OCR or token-reordering claims, and no RAGPipeline code changes.

**Review the anchor-only arm first.** It had the best precision and added 30 matches without adding prediction rows. Keep typed fields research-only until unmatched outputs and source serialization cases have independent semantic review. The combined arm has a small F1 advantage but many more unmatched observations. Preserve existing application/approval and partial-page boundaries; do not promote or deploy either arm. No broader run or KE-011 without review.

## Reproduction

`recovery.py` has no benchmark import, app hookup or model dependency. `benchmark.py` verifies the original pinned PDF, frozen ledgers and original page snapshot, runs recovery on page/parsed inputs, then loads annotations to score. `target_review.py` maps the prespecified KE-009 private stage ledger after scoring. Pass authorized artifact locations externally using `--help`; the actual document, values, API logs and per-occurrence trace are not in Git. Use the audited existing KE source on `PYTHONPATH` for the prior sidecar and installed PDF reader for scoring. Run each arm separately for comparable process peak RSS. The JSON results include thresholds, denominators, test outcomes, and sealed fixture digests.
