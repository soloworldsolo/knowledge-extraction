# SK-016: canonical quotation recovery (default off)

For future reviewed use only, set KE_CANONICAL_ANCHOR_RECOVERY=1 on the existing
collaborative worker. The default and the standalone CLI are unchanged. No
new service, inference calls, dependencies, migration or API endpoint.

Based on the anchor-only arm of KE-010, a failed Pass A quote can receive an
optional canonical_anchor_recovery record in the existing unresolved evidence
view. This carries the model quote, the exact original canonical substring, its
zero-based half-open Unicode offsets, one-based physical page, and the pinned
document/revision/page digest. Existing exact_quote, extracted_statement,
legacy offsets, anchor/validation status, provenance and candidate IDs do not
change. The optional witness is also available in the unresolved local report
JSON. The regular exact-match path always takes precedence and is unmodified.

The worker uses the already validated revision snapshot, then checks the exact
candidate/page identity, status and UTF-8 SHA-256 again. It folds only Unicode
whitespace, records offsets back to the original snapshot and requires a unique
same-page occurrence, including overlapping possibilities. It withholds new
anchors on a token fragment, cross-paragraph or visibly labelled cross-record
span, and where an explicitly named subject occurs on-page but not uniquely in
the recovered quotation. This is a conservative physical witness, not a
factual claim, record ownership proof, fuzzy match, or permission to infer
content absent from the canonical page. Both quotes are bounded to 8,192
code points and indexed page text to 2 MiB. Inference and Pass B run exactly as
before; annotation is applied only after discovery. No extra Pass B candidates
are enabled. Currency checks and the regular review path do not consume the
new witness; recovered rows remain unresolved and ineligible for approval
even on otherwise eligible pages.

## Validation and rollback

Mac mini, existing Python 3.14.6 / pytest 9.1.1: 53 focused tests passed; the full
suite returned 179 passed and 1 existing optional LangExtract skip. The worker
tests mock both discovery passes and verify default-off, immutable quote,
eligibility and approval outcomes. Fresh controls cover Unicode, CR/LF,
duplicate and overlapping possibilities, wrong binding, changed punctuation,
page digest and absent text. No live inference or database work.

Unmounting/disabling the opt-in is not necessary before review because it
defaults off. To roll back a future trial, unset KE_CANONICAL_ANCHOR_RECOVERY
and restart the existing worker under its normal operating process. Already
persisted optional witnesses remain non-promotable; older versions accept the
same file structure. No backfill, main merge or deployment is part of this PR.
