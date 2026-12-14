# SK-039 — cumulative extraction and graph benchmark

**The original PDF is verified. The frozen 1,000-reference benchmark is not currently rescorable.** A new cumulative **native-text diagnostic** did run across all 22 physical pages, and a separate reviewed graph panel ran on the same edition. Neither is a substitute frozen score.

## What could and could not be replayed

- The original PDF matched the KE-010/015 SHA-256, `601defbb8b389fafde01b02a375ea2d23f55940cd0a32b9b61a61fde1148c595`. Its native text was read directly with existing tools, no OCR. All 22 pages supplied text.
- No verified copy was found of the immutable 1,000-reference CSV, archived prediction CSV, or complete canonical-page/candidate/raw-extraction bundle in the checked Mac archives, Dot cloud workspace, or saved files. The matching local demo outputs contained 22 PyPDF pages, one failed extraction receipt, and **zero candidates**; they are not the canonical archive from the historical scorer. The review's original 83 relationship annotations were also not available for row-level reuse. No substitute labels or predictions were reconstructed from aggregates.
- Saved OpenNyAI, GLiNER and grammatical-argument outputs were checked by original source identity; none matched this PDF. They contribute **no measured original-judgment coverage** in this run. Unavailable predictions are not model errors. The published SK-028 title rules and SK-029 trigger literals are deterministic diagnostics, not substitutes for names, organizations, complete actions, semantic arguments, or established roles. No corresponding reviewed financial-table record was identified for this case.
- **No inference has been dispatched.** New inference would not recover the missing historical gold, canonical archive or past predictions and is not proposed as a workaround. If the frozen comparison assets are restored and specialist/argument coverage is still missing, the additional scope is the exact 22 physical pages of this one digest, using only the previously verified CPU OpenNyAI person-name pass, pinned original-label GLiNER at its frozen threshold/boundary policy, and the installed English dependency parser with NER disabled on the argument excerpts selected in advance. Freeze and disclose the exact page/window roster and call budget before dispatch; keep one model resident at a time, 6 GiB, zero new swapouts, no retries, and no application eligibility bypass. Gemma and LegalSeg remain suspended. No live scope is authorized or started here.

## Historical score, preserved rather than recomputed

The [published KE-015 score](https://github.com/soloworldsolo/knowledge-extraction/blob/898fbd065c242f41c646b8bc7ed81e9ca807d931/soloworld-knowledge-engine/docs/ke015/README.md) is **199/1,000 strict and 228/1,000 whitespace-equivalent**, from the same 657 historical predictions in both views. The corresponding historical counts are 801/772 missed and 458/429 unmatched predictions. Unmatched is not a blanket claim that every observation was false; the historical scorer separately detected 12 exact-span category mismatches among generic case predictions. The [historical category table](historical-categories.csv) distinguishes matched, unmatched and missed and leaves historical per-category duplicate counts unmeasured, because the row-level evidence is absent. No current correctness, precision, recall or category delta against the 1,000 references is asserted.

Examples of published historical strict/whitespace matches: people 23/24 of 125, organizations 8/11 of 63, designations 14/17 of 146, dates 30/30 of 53, amounts 4/5 of six, actions 4/8 of 173. Historical provisional matches are not approved facts. This frozen inventory has no relationship recall denominator.

## New native diagnostic, not historical precision or recall

The pinned KE-013 deterministic engine plus exact date/trigger cues produced **320** unique native observations. Adding the previously published lexical designation diagnostic and the SK-038 identifier shadow produced **359** unique native candidates. The designation layer contributed 39 distinct additional candidate spans and 19 same-page/same-offset/type collisions that were collapsed. The identifier shadow added no distinct spans on this PDF. Counts retain repeated values at different offsets and pages; they are not identity merges.

| Native category | Candidate occurrences |
|---|---:|
| Case literals, CNR, FIR | 36, 2, 4 |
| Dates, times, money | 53, 22, 4 |
| Designation spans | 63 |
| Event triggers only | 65 |
| Statute sections and exhibit references | 39, 43 |
| Property identifiers and quantities | 6, 22 |

These are observed outputs, **not numbers of correct or recovered references**. Native pages, code-point offsets and exact source slices were validated; they are not an authenticated canonical revision. The previously documented partial-page restrictions were not changed. [Measured aggregate inventory](metrics.json).

## Separate graph diagnostic on the same edition

An independent source reviewer froze six supported questions and three no-answer controls before graph dispatch. The automatic native stack retained two appellate nodes but no supported edges. It returned **0/6**; no precision was measurable. With reviewed typed inputs, the unchanged graph returned **6/6**, zero unsupported, with **2–7 exact native spans per proof**. Both arms held all three controls.

Reviewed proofs covered the scoped FIR, common trial and its printed date, two appeal/CNR correspondences, printed pronouncement, common operative result, and immediate-release/conditional-refund/connected-petition orders. They did not equate different FIRs, treat conditional refund as paid, or turn counsel’s submission into a finding. The automatic gaps were missing FIR-to-authority and current-to-trial bindings, no CNR-to-docket ownership, and no safely supported group date or disposition edge. The atomic registry contained several of the literals but that could not supply missing relations. The 6/6 is a reviewed-input reasoning diagnostic, not recall on the unavailable 83 relationships or an addition to the 1,000-reference score.

Existing Mac watchdog: **0.279 s** supervised wall time (excluding native page materialization), **50.8 MiB** peak sampled aggregate RSS, zero new swapouts, worker reaped and private group absent. No models, new dependencies, OCR, graph writes, production integration, or feature changes. Private paths and spans were not published.

**Decision:** Retain the verified historical score. Recover the exact frozen CSVs and canonical replay bundle before computing any cumulative accuracy delta. Do not spend an inference run merely to replace an unavailable benchmark.
