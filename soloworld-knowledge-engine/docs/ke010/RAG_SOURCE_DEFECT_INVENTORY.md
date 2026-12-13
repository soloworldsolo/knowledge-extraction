# KE-010 companion: RAG source defect inventory

**Scope.** Exactly the 93 KE-009 reference occurrences absent as same-page canonical literals, out of the unchanged 1,000-reference inventory for the 22-page judgment. This is not a second recovery benchmark or a proposal to relax the exact-evidence rule. This pass read the original PDF text layer, archived canonical pages, and prior Docling artifacts only; there were no new model calls, extractor replays, or application changes. No private identifiers, quotations, record annotations or source paths are published here.

| Evidence class | Occurrences | What is established |
|---|---:|---|
| Confirmed Docling furniture exclusion | 2 | Retained native sample labels the sampled running header and footer items `FURNITURE`; both reference spans lie in the individually witnessed text, and neither value is in the corresponding Markdown. |
| Corroborated repeated furniture templates | 72 | Exact complete PDF text line, same page geometry, and bounding coordinates within 1 point of the sampled header/footer lines. Each missing span is inside one such line. On two pages, the same date digits in a separately sourced non-footer date do not rescue the footer occurrence. This is strong template evidence, **not** a retained native label on every page. |
| Additional footer material genuinely omitted as an occurrence | 2 | One footer field label has no same-page counterpart. One footer date has the same digits as a date in the body, but the source role differs: an upload date cannot be sourced from a pronouncement date. Both source spans are physically inside the same footer line as the sampled timestamp; their own native item mapping was not logged. |
| Same letters/digits in the same order, changed punctuation/format | 15 | One unique same-page alphanumeric sequence in the PDF and one in the canonical export, ignoring non-alphanumeric characters for the diagnostic only. Thirteen counterparts are on one serialized line and two cross a serialized line break. Changes include punctuation, typography or line formatting. This is not an approved quote or authority to ignore punctuation in an identifier. |
| HTML escaping | 1 | A unique original phrase appears after interpreting a single HTML-escaped ampersand in the same canonical page. |
| Inserted numeric list marker at a physical line wrap | 1 | Removing the inserted line-start marker **only in diagnostic comparison** restores the otherwise exact same-page phrase. This is a serialization boundary defect, not evidence of a native OCR substitution or token reorder. |
| **Total** | **93** | **76** have no faithful same-role canonical counterpart. The remaining **17** have a plausible same-page serialization counterpart and still fail the archived literal test. |

## Priority fields

| Frozen category | Literal misses | Breakdown |
|---|---:|---|
| Current-case identifiers | 27 | 1 directly labelled running header; 26 corroborated copies of that exact line template. |
| Dates | 21 | 20 corroborated footer templates; 1 additional footer date with an otherwise identical numeric value found only in a different role. |
| Times | 21 | 1 directly labelled footer item; 20 corroborated copies of that exact line template. |
| Other categories | 24 | 6 corroborated template copies, 1 additional omitted footer label, and 17 serialization counterparts. |

These are occurrence counts, not distinct cases, events, or timestamps. The other categories comprise actions (12), statements (4), organizations (3), and one each for police station, location, exhibit/document, precedent and person. The JSON retains narrower groups and evidence classes.

## Evidence ceiling and defect-routing recommendations

- **Source integrity:** matched all 93 opaque IDs to KE-009 and all 22 canonical page hashes to the archived source receipts. Bound every missing occurrence to its native PDF Unicode offsets. Concatenating the geometry-bearing PDF text lines reproduced native page text exactly on 22/22 pages. The archived KE-002 converter pass reproduced all 22 canonical pages byte-for-byte, with no conversion errors or redaction flags and with image placeholders on every page. That explains the partial-page classification, not each local omission.
- **Distinguish furniture from body:** do not globally restore headers/footers. After review, investigate preserving explicit physical metadata for confirmed furniture, separately from legal body evidence, and retain page-local occurrence and field role. Require per-page native provenance on an independent series before promoting a repeated-line heuristic. Preserve the upload-date/decision-date negative control.
- **Preserve serialization fidelity:** investigate lossless export paths for list insertion, glyph typography, escaped characters and wrapped identifiers, with exact source-to-canonical offsets and revision-bound receipts. Do not repair model quotations by decoding punctuation or HTML or reconstructing a list line in KE; the near form is diagnostic evidence only. The page-7 exhibit is a previously retained sample of punctuation loss.
- **OCR and layout:** no confirmed OCR character substitution or token reordering among the 93. Retained receipts do not identify the source transform for every changed punctuation mark, and a changed presentation character alone cannot establish OCR causality. The two collateral footer cases lack individual converter-layer evidence; do not silently mark them as verified native furniture items.
- No change to the current partial-page gate, RAGPipeline, production extraction, or publication thresholds. This inventory is independent of KE-010 typed-field and exact-anchor results and must not be added to those recoveries.
