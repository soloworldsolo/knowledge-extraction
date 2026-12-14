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
