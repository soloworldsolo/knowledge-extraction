# SK-011 · Native Unicode and rendered-glyph integrity

No financial layout or canonical evidence changes. The historical 199 strict / 228 whitespace-equivalent judgment result is unchanged and was not rerun. The previously frozen native financial results are also unchanged. The independent guard is an offline research prototype, not a production gate.

- [Diagnostic, evidence contract, seven fresh tests and limits](NATIVE_GLYPH.md). On Chinnamanur physical page 1 both ToUnicode rupee symbols use embedded GID 0 and render as missing-glyph boxes. Preserve original native text and numeric literal; do not verify INR. Valid independently reviewed symbols can pass; missing, invisible, covered, conflicting and unreviewed cases cannot.
- [RAGPipeline OCR baseline and stop conditions](https://github.com/soloworldsolo/ragpipeline/tree/research/sk011-ocr-baseline-authentication-v1/research/sk011). No OCR, model initialization, historical benchmark replay or new parser expansion.
