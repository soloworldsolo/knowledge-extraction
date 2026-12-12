# Research: preserve exact typed field mentions

Base: collaborative security merge `67055d79293b50913148e991ac18a169bd7ce144`.
This experiment is opt-in (`KE_TYPED_SOURCE_MENTIONS=1)), not qualified for
main or deployment. No change to retrieval, source text, approval rules, or
the rule preventing Pass B on partial pages.

Model-free analysis of the previously executed 22-page judgment: 328
candidate rows, 312 distinct candidate IDs, 59 free-text model labels,
231 rows with unique exact quotation anchors. Raw LangExtract records contain
16 `date` attributes, 5 `case_identifier` attributes, 7 `role` attributes
and 1 `name` attribute. The previous public candidate builder retained
subject/predicate/object and attribution but dropped these distinct attributes.
These are raw field outputs rather than validated factual or recall counts.

The prototype admits a field mention only if the candidate quotation uniquely
anchors to its exact physical-page evidence and the field value appears
verbatim exactly once inside that quotation, with safe lexical boundaries.
Offsets are Unicode code points in the exact page text; document revision and
page hash are inherited from the candidate. Values remain mention-only. The
model label does not prove the type, identity, ownership or factual truth.
Neither identifiers nor dates are silently normalized. Existing candidate
IDs are unchanged because mentions are attached after candidate hashing.

Offline replay joined raw rows to distinct candidates only by exact physical
page, class and quotation and independently verified revision and source
text hashes. 98/312 had no uniquely joined raw row or exact quote and were
held. Among the other 214, 202 yielded no supported literal attribute.
The other 12 yielded 14 mentions: 8 dates, 2 case-number-labelled mentions
and 4 generic identifiers. Zero targeted names, designations or FIR-number
mentions passed on this replay. All 22 pages remain partial; this produced
no factual approvals and no new model inference. Not an accuracy or recall claim.

11 additional fictional, model-free controls include English and Tamil
names/designations, dates, case and FIR numbers, truncated IDs, duplicates,
unsupported normalization, misplaced page evidence and malformed attributes.
Full suite: 81 passed, 1 optional dependency-based skip. Next independent
comparison should freeze bilingual verified truth and run actual extraction
to measure precision, recall, ownership and latency by field. The replay
alone cannot say whether absence came from document evidence, model omission
or a correct rejection. Do not enable this option on live work yet.
