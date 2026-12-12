# KE-003: isolated deterministic structured comparison

Tested after KE-001 baseline `cfe78274524122cc78a970ba6d940b69df57914f` and
KE-002 evidence audit `1d2e9d0d1c6d27f32686dbd268033db8fc464418`. RAG main
`93a42e1ddb91a7990fc5c05a866375bff4003fd4` and KE main
`67055d79293b50913148e991ac18a169bd7ce144` unchanged. This is not integrated
with LangExtract or the API; no inference, data mutation, extra library or
deployment.

The comparator uses existing [Python Unicode regular expressions](https://docs.python.org/3.14/library/re.html),
calendar and Decimal operations; explicit recognized field syntax, contiguous
page-local source slices and no correction of glyph confusables. [Official
eCourts documentation](https://services.ecourts.gov.in/ecourtindia_v6/)
describes a 16-character CNR; the comparator uses a narrower four-letter
prefix plus 12 ASCII digits profile based on [official ECMT examples](https://cdnbbsr.s3waas.gov.in/s3ec04de7f47e09c8e05e6021ababdf6bc/uploads/2023/11/2023113080.pdf#page=31),
not proof of all current CNR formats. This conservative profile rejects a
letter in the numeric suffix without converting it to a digit. The
[Central Public Procurement Portal](https://eprocure.gov.in/epublish/app?page=WebTenderStatusLists&service=page)
distinguishes Tender ID from tender reference; recognition of one narrow ID
format is not coverage of all references or portals.

Each observation carries the original value and quotation, independent value
and quotation code-point offsets, revision, page number, page-text hash and
extractor tag. Normalized date or amount is separate. Ambiguous date order
and impossible calendar dates stay unnormalized; no automatic approval,
layout promotion, current-versus-historical classification, inferred scope
or record ownership. Repeated occurrences remain distinct.

## Experimental results

Fictional control SHA before any tuning:
`f272bba25200043ea9d43591de443601f7c6c19878021e813f8d45c03f895206`.
The independently authored 22 cases covered English and Tamil, duplicate
references, invalid and ambiguous dates, blanks, decimal currency, Tamil
digits and confusables. First run **10/22** completely correct, one unexpected
CNR. Root causes included terminal sentence punctuation treated as an ID/date
continuation, narrow labels and units, and retention of invalid date source
mentions. After those bounded corrections **22/22** cases exactly matched
with no unexpected outputs. These became regression controls after inspection,
not an untouched holdout. Full KE pytest suite **95 passed, one skipped**.

All 22 input pages for the second comparison came from the unchanged RAG
canonical export. No normalized reference merging; exact same-page typed
value apart from folding whitespace, counted with multiplicity. Existing
current/prior/petition reference categories are pooled here only as a
generic case-number comparison, and identifier syntax does not assign case
scope. Precision counts unmatched predictions; they may be scope/format
disagreements rather than fabricated text.

| Category | Predicted | Reference | Exact | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Case-number mentions | 17 | 61 | 14 | 82.4% | 23.0% | 35.9% |
| CNR | 2 | 2 | 2 | 100% | 100% | 100% |
| Date | 5 | 53 | 5 | 100% | 9.4% | 17.2% |
| FIR/Crime references | 5 | 6 | 5 | 100% | 83.3% | 90.9% |
| Money | 3 | 6 | 3 | 100% | 50.0% | 66.7% |
| Quantity | 13 | 53 | 13 | 100% | 24.5% | 39.4% |
| Exhibit/document | 36 | 68 | 25 | 69.4% | 36.8% | 48.1% |
| Act/section | 28 | 43 | 2 | 7.1% | 4.7% | 5.6% |
| Vehicle/property bucket | 6 | 30 | 6 | 100% | 20.0% | 33.3% |

The sixth FIR reference contains no actual number. All five expressly
numbered source references were recovered as canonical mentions; this is not
permission to approve them on partial pages. Unlike the engine's zero
physical anchor matches for this numbered subset, the comparator can retain
the literal half of the evidence chain without emitting an actor or claim.
Statutory expressions often bundled multiple sections or included scope the
narrow single-section grammar did not preserve. Police designation, names,
most dates, and general language are not solved. No judgment positives for
government orders, tender, contract or survey identifiers; no quality claim
for those classes. Real cross-domain and unseen document coverage must be
measured before promotion. No requirement to use a weaker reference set.

Measured full-document normalization/score loop 17.04 ms, 21.81 MiB peak
process RSS, model-free. Every returned value/quote had exact verified
code-point offsets in the input page. This is not an extraction/serving
timing for the complete application.

**Disposition:** keep research-only. KE-003 is **not qualified for integration**:
strict date/quantity/section coverage is poor and several categories are
unmeasured on real documents. Require independently frozen additional court,
tender and government-order pages in English/Tamil, chunk/join and confusion
negatives, separate date recognition vs normalization, and materially better
statutory grouping precision before considering a rollout. Do not move
to KE-004 as if the sequential gate had already passed.
