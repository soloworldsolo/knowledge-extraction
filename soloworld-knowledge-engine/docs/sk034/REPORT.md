# SK-034 — end-to-end graph investigation benchmark

On **18 frozen archive questions**, 14 had supported answers or grounded missing-document leads; four required abstention. Targeted recovery raised coverage from **5/14 to 13/14**. Manual review supplied the remaining wrapped tender rows.

| Arm | Correct / emitted | Precision | Recall (14 supported) | Unsupported | Positive unresolved | Exact complete paths |
|---|---:|---:|---:|---:|---:|---:|
| A — ordinary literal observations | 2 / 2 | 100% | 14.3% | 0 | 12 | 2/2 |
| B — add scoped graph links | 5 / 5 | 100% | 35.7% | 0 | 9 | 5/5 |
| C — add source-bounded recovery | 13 / 13 | 100% | 92.9% | 0 | 1 | 13/13 |
| D — add reviewed field inputs | 14 / 14 | 100% | 100% | 0 | 0 | 14/14 |

Review queue sizes were 2, 5, 13 and 14 proposed answers, not measured review times. The separate exact-span audit replayed upstream links for all outputs (1–2, 1–3, 1–7, and 1–10 source spans, respectively). It did not re-execute any prediction. The four safety holds in every arm were selecting the true clock time, treating a property-order appeal as reversing acquittal, asserting an award, and assigning a CNR.

## What each stage added

- **A:** Literal station in a respondent caption bound to the FIR and the printed tender identifier. Other identifiers can appear in the source without answering a relationship question.
- **B (+3):** Scoped FIR-to-appeal link, explicit interlocutory property-order target, and government-order reference as printed in the tender. The property-order target is not the underlying trial acquittal.
- **C (+8):** The trial case cited by the appeal; the appellate disposition; **621 days** between the two dated judgment observations (one is a recital of the trial judgment, not independently acquired primary trial evidence); an explicit lead to obtain the missing trial judgment; the separate acquittal reference in the property proceeding; the primary Gazette matched to the tender’s reference by exact order number, department and date; the cited Gazette's Rule 9-B text; and a printed timing discrepancy. The two descriptions print **12:30 a.m.** and **12:30 hours** in the arrival-and-registration narrative. One is in submissions and the other in the court’s discussion. The path retains both and their context; the benchmark does not decide the actual registration time or treat the two passages as independent corroboration. The original FIR and trial judgment remain missing from this dossier.
- **D (+1):** Reviewed two wrapped shop row groups and the column header, retaining the printed amounts **₹2,38,600** and **₹2,93,500**. Their subtotal is **₹5,32,100 per month in listed minima**, not an award, payment, or annual figure. The automatic row rule withheld these because the IDs and amounts were not on the same line. The title/header and exact group membership were audited separately from the arithmetic.

## Scope and reproducibility

Four archived PDF editions: two appeal documents not used in the SK-031–033 graph panels, the Chennai North tender (its cover was previously used as a negative comparator; this legal and row evaluation is new), and the published Gazette. Fourteen native pages for the experiment plus two extra for citation-context audit. No new independent primary trial/admission order or FIR scan was located for these cases. This is four specific archival editions with reviewed paths, not a representative fresh-document qualification.

Question/answer inventory was byte-frozen before dispatch; automatic stages never read reference values. The reviewer saw the source before building the bounded, document-family-specific templates, so this is prediction-blind on the panel but not a separately authored held-out generalization test. Scope selection and role-aware query templates are research inputs. The result does not establish unattended entity linking, open-ended investigative recall, or production eligibility. Judicial and procurement paths were separate; Gazette identity was not inferred from a matching number alone.

Native source bytes and exact physical-page text digests were pinned; every evidence path was independently replayed for original Unicode slices. Private questions, entity occurrences and verbatim sources stay local. [Aggregate results and citation audit](metrics.json). Frozen question/answer SHA-256: `8147b76d0b5b7e828869d664875a98aa127dbc5f5c84bf3a15aeca0aa5a817e1`.

Mac watchdog: **0.141 s** benchmark and **0.136 s** citation audit, excluding pre-materialization; peak sampled process-tree RSS **49.2 MiB** and **48.7 MiB** respectively, zero new swapouts, workers reaped and process groups absent. No downloads, model inference, OCR, service changes, graph writes or production integration. All historical results remain unchanged, including **199/1,000** strict extraction matches.

**Decision:** Keep bounded evidence requests and citation paths as research tools. The practical next coverage gap is validated row ownership in wrapped annexures, not a broader graph traversal rule.
