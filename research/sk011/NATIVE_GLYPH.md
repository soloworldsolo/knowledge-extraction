# SK-011 · Rendered glyph integrity (model-free)

**Decision:** Preserve native text and the original numeric literal as separate observations; withhold verified currency when a glyph is missing, hidden, mismatched or unreviewed. Keep the safeguard offline and separate from the financial layout extractor. No generalization claim.

## Disclosed Chinnamanur diagnostic

On physical page 1, the PDF ToUnicode table of the embedded subset Calibri Bold maps code `0x24` to `U+20B9` (₹). Both trace occurrences of that code use GID 0, confirmed as `.notdef` by the embedded TrueType glyph table. On the final rendered page both display a boxed missing-glyph mark, not a rupee symbol. Physical page 2 had no native currency-symbol trace. This establishes a text-versus-paint discrepancy, not that the currency is INR, nor that the numeric amounts are wrong. The prior 28 Chinnamanur strict failures are the already reported SK-010 result; this diagnostic did not rescore them.

The receipt preserves source SHA-256, physical one-based page, native Unicode, native trace indices and origin/bounding box in the unrotated PyMuPDF frame, paint type and opacity, PDF font reference, embedded font hash, and glyph ID/name. A separate rendered region captures final page pixels (including possible occlusion) and its decoded-pixel digest. The exact numeric literal is passed through without change; the safeguard neither discovers nor associates it with a row.

## Fresh controls

Seven executable tests with fresh fictional source PDFs, declared paint and text-layer manipulations, and separate visual inspection of the final regions:

- Valid printed rupee and a rotated euro. Each accepts the matching separately supplied visual readback; a mapped outline alone leaves the rupee unreviewed.
- Invisible native rupee and an opaque overpaint that hides an otherwise valid rupee. Both hold.
- Paint a dollar glyph while the ToUnicode data supplies ₹. Native trace and font cmap disagree; pixels match the original dollar exactly. Hold.
- ToUnicode supplies ₹ for GID 0; preserve both the literal native observation and the numeric operand without emitting a verified currency.
- Conflicting rendered review and source/page/trace/character/raster replay failures all hold.

Ran all seven in 2.40 s with peak Linux RSS 81,024 KiB, using already installed PyMuPDF 1.26.6 and fontTools 4.61.1. Run with `python -m unittest -v` from this directory. Synthetic controls use existing DejaVu Sans; if not at the default path set `SK011_TEST_TTF` to that font. No dependency installation or OCR. No financial benchmark or judgment replay.

## Limits

This is a fail-closed source-fidelity witness, not a visual classifier. Supported positive path is a uniquely identified embedded TrueType font with a matching Unicode cmap and nonempty outline, non-invisible paint, plus independently reviewed matching final raster on the exact source occurrence. Font metadata by itself cannot establish visibility or correct visual shape. A source can paint a glyph and then cover it; outline checks cannot see the final composition. The caller must authenticate the independent visual review and separately verify numeric/source ownership; the research helper does not grant authority. Nonembedded/unsupported/uncertain font mappings stay unresolved; this coverage limitation was not attacked with heuristic aliases. Scope is a literal currency symbol in a supplied source and visual region, not currency inference from issuer, locale, narrative, or table scope. No canonical offsets or page completeness, no new extractor path, no production or eligibility changes. Original fixture and rendered review snippets are not published.
