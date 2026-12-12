# KE005: parser and exact submitted-slice experiment

Baseline checkpoint: `67055d7`. Dependency: installed LangExtract 1.7.2, Python 3.13. This isolated experiment does not alter the authenticated upstream evidence API, the Pass B gate for partial pages, physical pages, model/endpoint defaults, or production. It installs no dependency or model weights.

## What the real library did (stub provider, no inference)

- The default `RegexTokenizer` / `ChunkIterator` already pack whole sentences when possible. On a frozen series of English sentences it produced the two expected whole-sentence groups at a 600-character setting. A single 641-character non-space token was nevertheless passed as one 641-character native chunk. The setting is therefore not a hard bound on native inference input.
- Default `lx.extract` sets `suppress_parse_errors=True`. For two fixed outputs (truncated JSON, then one valid Tamil extraction) it made two stub provider calls and returned the Tamil extraction alone. The result looks like a normal successful document despite omission of the first chunk. Explicit `resolver_params={"suppress_parse_errors": False}` raised the actual `ResolverParsingError` after the first call; the second result was not collected. A clean explicit empty extraction remains a valid empty result under strict parsing.
- These were actual installed parser/chunker executions with synthetic provider outputs, **not model inference**. Strict parsing is a visibility–recall tradeoff: not acceptable as a production toggle without a policy for retaining and labeling independently valid siblings. No benchmark bytes were used by the frozen probe.

## Default-off candidate

Enable the single measured variation through `run_pass_a(..., segmentation="sentence_exact")`; use `segmentation="baseline"` for the original native behavior. The optional `strict_parsing=True` is independent and is **off** when measuring a segmentation-only pair. Both arms keep the same model, prompt examples, UTF-8 page content, temperature, timeout, native buffer, inference context, and serial parameters.

The candidate prefers punctuation/paragraph boundaries and limits submitted slices to 600 Unicode code points. It keeps every original character in the slice map, hard-splitting oversized unbroken content if necessary. Quote text must occur exactly and uniquely on the immutable whole page **and** in its submitted slice. Globally exact text from the wrong slice, ambiguous occurrences, and rewrites remain quarantined. The original page offsets are retained; neither fuzzy alignment nor provider offsets can replace exact slices. This length limit is not a model token guarantee. More slices may mean more calls, and sentence detection can differ on abbreviations or table rows; record measured changes in recall, malformed chunks, call count and elapsed time before any decision.

Five local controls use fictional data; mixed EN/TA/CRLF/long-text fixture SHA-256 `f01c496f2c9fe8e48c26cb9e1563db047e5339c0a785ecd0d4ae9539e85332b8`. In a scope-adversarial stub, baseline accepted the globally exact Tamil quote without knowing which internal chunk produced it; the candidate quarantined the same quote from the wrong slice and accepted the quote from its actual slice. A separate failure test confirmed strict segmented mode rolled back earlier provisional rows and emitted a failed receipt, not an empty success. All 76 Knowledge Engine tests passed (5 new controls), one warning from the stub provider lacking schema constraints.

No live model was dispatched by this probe. Live outcomes must be independently measured on the separate frozen cohort before accepting or rejecting this candidate.
