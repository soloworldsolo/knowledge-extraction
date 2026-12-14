# SK-015: provisional numeric evidence safeguard

Opt-in for the existing shared-workspace worker only. The default remains unchanged;
enable with KE_NUMERIC_EVIDENCE_FIDELITY=1 when separately reviewed. No ingest,
evidence API, model, dependency, storage migration, or backfill is involved.

For a small explicit set of amount/price/fee/payment labels and amount predicates,
the worker annotates an already-discovered candidate. It does not discover fields,
assign owners or reinterpret record qualifiers. The existing evidence reader verifies
the revision, page and digest; the safeguard also requires the exact unique canonical
quote and original offsets before attaching any normalized value. Existing document,
revision, page, quote, offsets and contextual qualifiers stay intact.

The optional numeric_observation holds the original numeric literal, a lossless
Decimal string, an optional currency code, and currency_support. Only explicitly
printed INR, USD, EUR or GBP attached to an amount in a self-contained canonical
quotation is eligible for explicit_canonical_text support. This is a statement about
the text, not a verified visual glyph, denomination in fact, or an approved claim.
A bare symbol (including the Chinnamanur missing-glyph shape represented as native
₹), mixed units, a nearby currency or a model attribute cannot establish currency.
Unknown/invalid monetary observations use the existing unresolved view and cannot
be approved. Partial pages stay ineligible even with an exact quote and explicit
currency. No OCR output or native geometry is read or converted to a text anchor.

Scope is intentionally limited. Other extraction labels keep their current behavior;
this is not a general monitor for all natural-language monetary claims. Accounting
parentheses, abbreviated quantities, localized decimal commas, Unicode minus and
unstructured money inside a quote are not normalized by guesswork. For unsupported
forms the source quote is still retained. The flag does not alter standalone CLI
discovery or revise existing candidates.

## Validation

Mac mini, existing Python 3.14.6 / pytest 9.1.1:
- 32 focused cases passed, including 18 authored source controls (3 explicit
  canonical-code amounts, 6 exact literals with unresolved currency and 9 withheld
  normalizations), 8 evidence-binding negatives, and worker-level review controls.
- Full suite: 102 passed, 1 existing optional LangExtract test skipped; no models
  loaded, no inference, and no dependencies installed.
- Reproduce from project root with PYTHONPATH=src and python -m pytest -q tests.
  Fixtures mock both discovery passes; no historical benchmark was rescored or
  used as new qualification evidence.

## Rollback

Leave the flag unset, or unset it and restart only the reviewed worker using the
existing operational process. The flag affects new discovery, not candidates already
written; do not relabel or delete them on rollback. Older code reads the same
workspace layout, and the optional metadata does not replace any existing field.
Do not merge, deploy, or change evidence eligibility based on this test run.

## SK-015A: canonical token boundaries

The original guard only checked the chosen expression against its extracted quote.
A unique canonical substring was insufficient: for example, `INR 42` from
`INR 420` was published as provisional by the opt-in worker. Added controls
reproduced 16 unsafe normalizations and one corresponding worker failure before
the correction (17 failed, 39 passed in the focused suite).

The guard now locates the discovered expression within the already validated
quote and checks that exact span against the surrounding canonical page text.
It withholds normalized value and currency for chopped numbers, grouping,
decimal and percent continuations, omitted signs or accounting parentheses,
and adjacent ambiguous currency tokens. It neither expands nor repairs
quotations. Different physical lines are not joined. Code-like uppercase
three-letter neighbors are conservatively ambiguous, even outside the four
supported codes, and can cause abstention on a noncurrency label. This is
bounded lexical validation, not general interpretation of formatting or units.
The old quote, canonical offsets and unresolved review state are retained.

Mac validation after the correction: 56 focused passed; full suite 126 passed,
1 existing optional LangExtract skip. Standalone amounts, sentence punctuation,
the default-off path and the existing approval/rejection checks remain covered.

## SK-018 release review: monetary scale suffixes

A standalone-looking model quote can omit a multiplier printed right after it:
for example, INR 42 is an exact substring of INR 42 lakh but is not the complete
numeric token. On the pre-fix PR #3 head, the focused suite reproduced 24 unsafe
normalizations (64 passed, 24 failed), including omitted written and abbreviated
scales, an inner typed amount, Unicode spacing, Tamil scales and one line wrap.
Already rejected complete unsupported expressions and compact suffixes continued
to abstain.

The opt-in numeric guard now recognizes known scale tokens only as a reason to
withhold normalization, using the exact canonical offset and bounded following
context. It does not calculate multipliers, identify field ownership, repair a
quote, or promote an observation. The original source quotation and offsets
stay unchanged. A single possible line wrap can cause conservative abstention;
a paragraph break does not transfer a suffix. The finite scale vocabulary is
not a general parser for financial language and may abstain on an ambiguous
single-letter suffix. The default-off worker path is unchanged.

Final model-free Mac validation (Python 3.13.13, existing pinned LangExtract
1.7.2 and pytest 9.1.1): 90 focused tests passed, 236 full-suite tests passed
with no skips and one existing grpc deprecation warning. New worker controls
verify that the guarded truncated amount cannot be approved, while default-off
behavior is unchanged. No live inference, scoring changes, or deployment.
