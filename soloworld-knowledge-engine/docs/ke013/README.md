# KE-013: contextual entity and field attribution

**Research disposition: do not qualify or integrate.** The deterministic literal arm improved coverage, but the frozen contextual arm abstained on both independent panels. Zero emitted links is not evidence of a qualified attribution system. Baseline: KE-012 c28f15079e18cd9ac0f87e03ad7e6498fb1c7cbe. Rules frozen at c2a51a17f14bd3b1b5e1b8ef5cefdb366a7c4142 before reading the first held-out annotations; unchanged for the second separately authored diagnostic.

## Regression investigation before implementation

[Independent replay](REGRESSION_ANALYSIS.md) confirmed that all ten strict V2 matches lost in KE-012 were real literal-quantity coverage regressions: five head counts and five durations. No wrong page, quote-alignment loss, or disputed ownership justified dropping them individually. The blanket stop did remove 15 other unmatched predictions, but those are not established errors. KE-013 uses bounded whole person-count phrases and explicit duration cues and recovered **3/10** of the prior strict matches; seven remain unresolved. The freeze did not restore the blanket legacy scope.

The seven old generic case identifiers matched their literal spans but had adjacent printed role cues (four current, three prior) that the rules did not support. They were deliberate **role abstentions**, not incorrect current/prior claims and not inherently ambiguous source text. Time errors were five one-character terminal-period overruns; one designation was only a suffix of a longer title; one compact quantity came from an identifier token, not a measurement. The development comparator addresses terminal sentence stops vs abbreviation punctuation, recognized longer titles, and conservative compact units. It was not tuned against the previous held-out oracle. Previously qualified FIR/CNR spans and quotations were unchanged across all 49 evaluated pages (seven existing occurrences).

## Separate evidence layers

1. **Literal:** exact value, canonical quote, Unicode code-point offsets, extractor version and rule, document/revision/physical-page/digest. Same-valued mentions stay distinct by offset; named people are not merged. FIR/CNR remains untouched. No OCR replacement, unsupported ID punctuation repair or cross-page search.
2. **Role:** only direct printed labels or explicit type forms. Current/previous/cited context, trial/appellate proceeding type and miscellaneous category are distinct. An appellate case is not automatically current; a trial case is not automatically prior. Bare identifiers remain generic. Filing, judgment, issue, upload and publication date labels are separate.
3. **Provisional association:** only complete, directly labelled same-line forms or delimited records with unique resolvable slots. Proposed relationships carry both occurrence IDs, exact supporting line and offsets, relationship type, value qualifier where relevant, provenance and attribution method. Repeated/conflicting record values, unknown or duplicate slots, indirect narration, uncertain text and cross-line adjacency are not promoted. A fee/deposit/estimate/tax/payment is never normalized to contract value. A property owner requires an explicit owner slot. Roles and relationships do not bypass partial-page eligibility or write any graph edge.

## Comparative evaluation

The primary, independently annotated panel has 15 narrative or report-style pages (five each English, Tamil and mixed; three per domain: judgment, government order, municipal, land and tender), 126 exact literals, 50 roles, 54 positive relationships, 29 explicit negative relationships and 13 ambiguity markers. Frozen SHA-256: dfe3c0c378d2c643c51bc369debfa977b9916d7bda410f5c74f40fa89e466e62. Literal scoring collapses case contextual roles to an identifier category so an exact case mention is not credited for semantic interpretation. Whitespace-diagnostic counts in this panel equal strict counts.

| Arm | Literal matches / predictions | Precision | Recall of 126 | F1 | Roles | Relationships |
|---|---:|---:|---:|---:|---:|---:|
| KE-003 V2 | 27 / 38 | 71.1% | 21.4% | 32.9% | 0 / 50 | 0 / 54 |
| Frozen KE-012 | 58 / 60 | 96.7% | 46.0% | 62.4% | 0 / 50 | 0 / 54 |
| KE-013 literal | 64 / 65 | 98.5% | 50.8% | 67.0% | 0 / 50 | 0 / 54 |
| KE-013 contextual | 64 / 65 | 98.5% | 50.8% | 67.0% | 0 / 50 | 0 / 54 |
| KE-013 + KE-010 anchor recovery | Not applicable: no archived model/anchor outputs for this panel | — | — | — | — | — |

The contextual arm emitted **no role or relationship proposal**: 100% semantic abstention and 0/104 coverage-adjusted correct, with precision **undefined**, not 100%. The exact held-out literal precision target passed, but literal recall and semantic attribution targets failed. Strict English 25/51, Tamil 22/41, mixed 17/34. See the [category, language and domain CSV](category-results.csv) and [full machine results](results.json).

### Separate structured diagnostic (same frozen code)

The second panel has 12 pages (four English, four Tamil, four mixed), 82 literals, 38 roles, 36 positive associations, 23 explicit negative associations and seven ambiguity markers. It uses intentionally labelled rows, adjacent, conflicting and role-specific variants. SHA-256: 73649e7c394a220808bea72bea116493042ec67db587b7f9b3b6ed9482ece600. It is not a replacement for the primary held-out panel.

V2 matched 27/82; KE-012 matched 50/82; both KE-013 modes matched **70/82**, with **90.9% precision / 85.4% recall / 88.1% F1**. Contextual still emitted no role or edge: 0/74 correct and 100% abstention. In the narrative panel only five lines contained any recognized slot and one was explicitly untrusted; none provided sufficient recognized structure. In the structured diagnostic the detector withheld 22 untrusted or unrecognized rows and seven unresolved/repeated-field rows, plus one multiple-kind gate event. Recognized fields alone were insufficient to validate row boundaries and all endpoints. There were zero wrong actor assignments, reversals, neighboring-record leaks, unsupported ownership outputs or triggered negative controls across both panels, **because no semantic predictions were made**. This is a measured failure of schema coverage, not a successful safety–utility trade-off. See [diagnostic results](structured-diagnostic.json).

All admitted observations passed exact canonical grounding and source checks, with zero wrong source bindings, approvals, identity merges or partial-page bypasses. The two held-out fixtures and occurrence traces remain private. The 25 explicit development tests include positive structured associations and adversarial controls, but do not override the independent no-coverage result.

## Original frozen judgment, separate literal replay

| Arm | Strict matched / predictions | Whitespace diagnostic matched / predictions |
|---|---:|---:|
| KE-003 V2 | 113 / 189 | 127 / 189 |
| Frozen KE-012 | 110 / 178 | 125 / 178 |
| KE-013 literal | 115 / 193 | 130 / 193 |
| KE-013 contextual | 115 / 193 | 130 / 193 |
| KE-013 + frozen KE-010 anchor recovery | **199 / 657** | **228 / 657** |

There were 1,000 frozen references. The combined strict result preserved all 141 prior anchor-only matches and added 58; diagnostic preserved all 165 and added 63. The union suppressed 77 exact canonical occurrence overlaps before matching; it does not double count the arms. Combined strict precision/recall/F1 on the full original inventory: 30.3% / 19.9% / 24.0%. **No relationship recall is claimed for this judgment**: its inventory has no such labels. No original benchmark or archived prediction was rewritten.

Research execution only: narrative KE-013 contextual extraction 6.239 ms, peak shared scoring process RSS 66.09 MiB, combined historical adapter/scoring 43.756 ms. **236 tests passed**, with one expected synthetic LangExtract stub warning. No model inference, downloads, infrastructure changes, SQL, deployment, or changes to either application main.

## Rejected approaches and what to test later

- **Rejected as qualification:** expanding roles by docket shape, taking the nearest person/title, borrowing amount/owner across rows, or broad named-entity/relationship inference from a shared paragraph. These would exchange safe abstention for unsupported claims. Do not broaden a row grammar based on the two now-scored panels.
- **Deterministic work still available:** upstream validated table/record/header receipts with exact row/column bounds and field labels; separately test a finite, independently drafted bilingual schema for printed case cues, typed dates and amount qualifiers. Add a fresh real document panel; evaluate source completeness separately from attribution.
- **Where a later bounded LLM experiment may help:** reported speech vs. adjudicated finding; resolving the actor of a narrative verb when names recur or clauses reverse direction; identifying qualifier scope on dates/amounts; linking an action to its object or a procedural reference when not directly labelled. The model would propose typed occurrence-ID pairs, exact quotations and an explicit provenance label under a one-page input bound. Verify both endpoints and quote deterministically, use explicit “unknown” and out-of-scope states, retain human review and partial-page restrictions, and score wrong actors, role reversals and contradiction errors on fresh controls. This was not executed or authorized by this milestone.
- **Stop here:** research branch only, do not merge/deploy or begin KE-014 until review.

Reproduce with [benchmark.py](benchmark.py) and vetted local archive/fixture inputs, the already installed PDF reader, and the pinned KE-012 benchmark comparator. [Regression analysis](REGRESSION_ANALYSIS.md), [category-level CSV](category-results.csv), [aggregates](results.json), [diagnostic aggregates](structured-diagnostic.json) and [development tests](test_contextual.py) contain no private case source, occurrence traces or held-out texts.
