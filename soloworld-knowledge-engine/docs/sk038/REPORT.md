# SK-038 — identifier coverage and contextual binding

**The known failure was repaired. It did not yield an improvement on fresh real excerpts.** Extraction, source binding and graph projection were scored separately. The graph kernel and SK-037 reviewed financial ownership path were unchanged.

## Exact atomic validation

| Panel | Existing deterministic | Revised overlay | Change |
|---|---:|---:|---|
| Fresh archive: 17 selected-window references, four pages across two archived judgments | 13/13 emitted correct; 76.5% recall | 13/13 emitted correct; 76.5% recall | None |
| Independent fictional controls: 14 references, six excerpts | 10/13 correct (76.9% precision, 71.4% recall) | 12/15 correct (80.0% precision, 85.7% recall) | Two more exact hits |
| Disclosed SK-037 regression: appellate identifier and agency-file literal | 0/2 | 2/2 | Both exact; no date emitted from the agency-file code |

The four fresh native misses persisted: two occurrences of a printed SLP range, a wrapped High Court bench identifier with no standard `No.` cue, and one signature-date format. No fresh real agency-file instance was authenticated in the bounded archive scan. The 2/2 disclosed result does not qualify agency-file coverage.

On the fictional controls, the overlay recovered both members of the printed shared-year appeal group. Each member retains its exact source span plus the full printed list as witness, not a fabricated contiguous docket quotation. The incumbent list observation was retained, so it counted as an extra prediction in the exact member inventory. The date embedded in a labeled file was suppressed, but the agency-file span omitted the leading word “Agency” and failed strict scoring. A standalone RC style and a date-shaped inward code were still missed or misclassified, respectively. This is a bounded precision/recall comparison, not evidence that identifier-family boundaries are solved.

## Contextual binding and graph effect

The same source-binding diagnostic and unchanged graph projection were used for both atomic arms. Bindings require a printed authority clause or respondent block, an explicit directed prayer or challenge clause, or a visible judicial role and matching operative reference in the same edition. A regional marker alone supplies no global identity scope. Extracted literals stay available when attribution is withheld.

- **Disclosed failure, two targeted pages:** recovering the appellate docket unlocked **3/3** previously blocked answers, compared with **0/3** using the saved baseline atoms. The pronouncement date and trial target were printed-field bindings. The final disposition used the scoped merits edge with a matching trial reference in the operative text; no new graph algorithm. The date and procedural outcome are separate fields. The agency-file observation did not become an FIR.
- **Fresh archived binding/answer probes:** the printed pronouncement was correctly bound in both arms; both missed the challenged trial reference (**1/2**, no unsupported outputs, **zero additional fresh deductions**). A caption-associated office without an admissible FIR-to-registration statement was not promoted to independently verified registration authority.
- **Independent fictional binding controls:** both arms produced zero bindings on the six excerpts. They withheld unsupported cited/clerical transfers, but also missed explicit supported examples: registration beginning with the FIR form rather than the implemented Crime No. cue, multiple appeals in an inline clause without a court caption, and inline pronouncement tied to a writ docket. Empty output is not successful binding qualification.

## Evidence and operations

Two native-text archived documents with new identifier annotations (the underlying PDFs had prior NER/provenance uses, not new downloads). Scored whole native lines surrounding predeclared target spans, not whole-document recall. Fictional controls were separately authored prediction-blind. The known SK-037 case reused only saved observations and two source pages for a bounded regression; no full previous benchmark, NER, or grammatical rerun. All emitted proof paths replayed to file digest, physical page, native text digest and exact Unicode offsets. Private spans remain local. Native coordinates do not imply application canonical eligibility.

[Identifier overlay](identifier_overlay.py) · [Binding diagnostic](binding_diagnostic.py) · [Measured aggregates](metrics.json). Existing Mac watchdog: **0.136 s** supervised wall time, **51.1 MiB** peak sampled aggregate RSS, zero new swapouts, worker reaped and private group absent. No new dependencies, services, inference, Neo4j writes or production changes. Gemma and LegalSeg remain suspended. Historical **199/1,000** strict and 228 whitespace-equivalent matches unchanged.

**Decision:** Keep the disclosed fix as a regression candidate, not a general extractor. Obtain independent real examples of agency-file and range/bench formatting before qualifying wider use. Do not treat the restored three answers as a fresh-document gain.
