# KE-002: physical evidence completeness and partial-page audit

## Scope, inputs and qualification

RAGPipeline `93a42e1ddb91a7990fc5c05a866375bff4003fd4`; KE published main
`67055d79293b50913148e991ac18a169bd7ce144`; KE-001 reference
`cfe78274524122cc78a970ba6d940b69df57914f`. Same 22-page original verified
against the archived source SHA-256. Existing Docling 2.112.0, original OCR and
physical single-page conversion, offline. No indexing, LLM, new dependency,
model acquisition, pipeline change or new service. The archived physical API
payload is the accepted comparison input.

## What made all 22 pages partial

Through the unmodified RAG physical converter, 22/22 succeeded with zero
conversion errors and correct independent physical page IDs. Every page
had a Docling picture and an image placeholder; 33 picture objects in total
(1–4/page). No page had any detected tables, form items or key-value items in
this test. Every page had valid archived PDF geometry. Every fresh page
Markdown hash matched the archived evidence API text exactly (22/22); none
of those pages was flagged redacted. This excludes failed conversion,
incorrect page numbering, unsupported geometry, and flagged redaction as
causes of the universal partial label for this run.

The trigger is the **picture/placeholder heuristic**, not a measurement
of native text coverage. A successful page can still lose content. The same
label covers omitted content and otherwise readable pages containing images.
See [RAG converter at the tested commit](https://github.com/soloworldsolo/ragpipeline/blob/93a42e1ddb91a7990fc5c05a866375bff4003fd4/src/ingestion/document_processor.py#L188-L210).

## Actual text coverage

Compared all 1,000 KE-001 occurrences to the text on the same canonical
physical page. Whitespace was folded for this diagnostic only, never stored
or used to change offsets/evidence. This check is presence, not a proven
owner/relation or unique occurrence assignment.

| Result | Count |
|---|---:|
| Full reference quotation present as a literal | 783 |
| Value present, full quote not present as a literal | 124 |
| Value not present as a literal | 93 |

Some losses are definite, others are rendering differences. The native
upload timestamp is present on all 22 PDF pages but on just one exported
page. The full running appeal header appears across 22 independently
extracted PDF pages, but literally in 4 exports. A native inspection on
physical page 1 shows both strings exist in Docling objects marked
`FURNITURE` (header/footer) and are omitted from the page's Markdown.
Do not globally restore furniture or treat repeated timestamps as multiple
different events. A wrapped exhibit reference on physical page 7 appears
in the canonical body with punctuation changed, so it is not a qualifying
exact identifier span. This shows a real serialization/representation defect,
not proof that every nonmatching value was dropped. In contrast, the source
phrases for the advocate's request (p12), appellate disposition (p19), and
release direction (p20) are present in both Docling BODY and canonical text.
Their survival does not establish correct model attribution or valid model
quotation. The KE-001 attribution and grounding failures cannot both be
fixed by relabeling a page.

Full conversion 12.32 s, peak process RSS 1,986.3 MiB. Host swapin/swapout
counters unchanged. This is not an inference latency or a production test.

## Safe future span witness (research, not enabled)

Require, rather than assume: (1) source original SHA and a rechecked active
revision/snapshot; (2) same physical page, verified offsets into exact
canonical text, exact Unicode slice (no normalization in the proof);
(3) an independently confirmed, unique original-PDF body-span match with
physical geometry where available, recording the original coordinate basis
and distinct canonical/PDF offsets; (4) no clipping, repeat ambiguity,
neighbor-owner merge, redaction bypass, or cross-page inference.
A span witness would establish the literal only, not an actor, date meaning,
record ownership, or legal truth. A witness cannot reclassify the page,
qualify all A candidates, or automatically allow Pass B. Picture/table/scan
spans or field continuations need evidence specific to that layout. If any
precondition fails, preserve existing unresolved behavior.

Role-aware spot checks: preserved p3, p12, p19 and p20 body phrases;
reject p1 furniture and the changed p7 exhibit literal as proposed exact-body
proofs. These checks were diagnostics, not a fully qualified span mechanism.
All page statuses and publication gates remain unchanged.

**Disposition:** accepted as a document-specific root-cause audit, not a
source extraction fix. KE-003 can now use this known source/canonical boundary
to measure a deterministic structured comparator without spending inference
on missing source text. No main changes or deployment.
