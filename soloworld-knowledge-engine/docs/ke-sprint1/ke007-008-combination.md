# KE-007 / KE-008: bounded combination benchmark

This is an isolated research output adapter, not an application integration.
Based on KE-003 held-out and archive results, the only deterministic
categories admitted to this test are explicit numbered FIR/Crime and
profile-valid CNR. Neither date normalization, case identity assignment,
statutory scope, NER or the segmentation experiment is enabled here. Original
LangExtract sequences, source references and exact literal coordinates are
retained. Repeated source occurrences are not reconciled as identities.
All adapter rows are unresolved, even when literally matched. The adapter
has no application/production entry point and cannot approve records.

| Input | Model rows retained | Added exact structured / references | Added unmatched | Approved |
|---|---:|---:|---:|---:|
| Actual 22-page judgment, existing immutable RAG export and archived local model output | 328 | 7/8 | 0 | 0 |
| Nine independently frozen English, Tamil and mixed synthetic pages across judgment/tender/order | none in this arm | 6/6 | 0 | 0 |
| Existing six-page public CBSE tender, transfer negative-risk scan without structured gold | none in this arm | 0; no certified gold | not scored | 0 |
| Six fresh independently frozen pages, actual local Gemma Pass A and B | 71 | no target-category examples; 0 additions | 0 | 0 |

In the judgment, seven literal mentions are five explicitly numbered
FIR/Crime references and two CNRs. The eighth reference is an unnumbered FIR
mention, out of scope. Full original 328 model rows and 231 model canonical
anchors survive unchanged. This is a material recovery of literal evidence
in those two narrow categories, not validation of who filed a report,
which proceeding applies, or whether any allegation is true. Original
judgment measurement was replay, not a fresh LLM call. The synthetic evidence
was independently authored and never used to tune this whitelist. The real
tender scan does not establish recall/precision and is not reported as such.
The actual Gemma outputs on fresh pages are a provenance-preservation
control; that panel cannot measure added FIR/CNR recall.

Offline judgment combination took 5.59 ms; max process RSS across all
offline combined arms 23.17 MiB. This is not the application's latency.
Three focused controls verify independent occurrences, the original model
row remains unchanged, wrong revision or altered text is refused, and
unsupported quotes remain unresolved. Full regression **138 passed / one
skipped**, without inference in tests. Actual local model measurements are
reported separately.

**Disposition:** retain combination for research. Do not promote a general
hybrid production extractor: model and combination work did not satisfy the
prior 95% recall / 95% evidence / 90% semantic targets across domains and
languages. Real Tamil orders/tenders with independent full mention-level
proof and promoted user-facing review need separate qualification. Current
authentication, local inference architecture and approval gates unchanged.
