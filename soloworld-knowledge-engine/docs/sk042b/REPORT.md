# SK-042B: launcher discrepancy resolved, remaining arms frozen

**Model-free preflight complete; no specialist inference dispatched.** The [authorized SK-042 partial run](https://github.com/soloworldsolo/knowledge-extraction/blob/88a1731dd4fb2cfc9d3ad933eb752020573c70d8/soloworld-knowledge-engine/docs/sk042/ARM-D-RESULT.md) and its saved OpenNyAI predictions are unchanged. Current measured partial union remains **268/1,000 strict and 288/1,000 whitespace-equivalent**. The separate KE-015 **199/228** checkpoint is unchanged.

## Exact failure cause

A copied dependency-version loop in the SK-042 GLiNER launcher used the local name `p`. The name also held the PDF page dictionary. On exiting the loop, `p` held the last package name, `tqdm`, so the first page/window expression sliced a one-character string, not the verified page. The safety gate correctly prevented inference. A model-free replay of the archived loop and first window reproduced **1 word / 15 subwords** instead of **272 words / 346 subwords**. This was a launcher variable-shadowing defect, not an overlong page, checkpoint incompatibility, or the observed third-party warning. That warning was retained; tokenizer behavior was not altered.

## Effective tokenizer and source checks

- On the original 26 windows, the old static counter and the exact pinned GLiNER 0.2.30 processor agree on **26/26 lengths**. The prompt IDs are not the same: the static counter created its own `[ENT]`/`[SEP]` representation. The effective processor registers `[FLERT]`, `<<ENT>>`, and `<<SEP>>` as 128001–128003, inserts the native entity markers and separator, and encodes the unchanged three label strings. Both checked sequences include two wrapper positions; runtime BOS/EOS IDs are 1 and 2. As a negative control, feeding the static marker spellings to the runtime tokenizer adds six pieces. The corrected gate compares **native input IDs**, not just lengths.
- Loaded only the pinned tokenizer, processor and collator, with model construction, loading and inference blocked. For each of the **26/26 windows**, no-truncation input IDs matched the actual pre-forward collator's IDs exactly, with matching source token offsets and no padding/masking surprises on single-window batches. Maximum **383 words and 460 subwords**, within the original 384-word and 512-position limits with eight reserved positions. All 22 pages are covered; **every window boundary is unchanged**.
- Preserved all **18 dependency-parser pages and 65 saved trigger spans**. Source digests and trigger offsets match, including through the incumbent parser's whitespace-to-source mapping. The parser input contract did not need correction. No action, role or relationship inference was made in this preflight.
- The prepared launcher now uses a dedicated page variable and checks page/window digests, lengths and the exact effective input-ID digest for **all 26** windows before the first GLiNER call. A mismatch remains a hard stop. A command without the explicit execution switch was rejected without creating an attempt receipt or loading any model.

## Revised execution request

One attempt on the same SHA-pinned judgment: **26 GLiNER windows + 18 dependency-parser inputs = up to 44 calls; zero OpenNyAI calls**. Keep the existing GLiNER artifact, three labels, 0.50 flat/single-label decoding, prior person boundary policy and 0.80 sensitivity analysis from the same saved outputs. Keep the existing dependency parser with NER off. CPU only, sequential workers, one model resident, normal categorical memory pressure, **6 GiB aggregate RSS**, **zero new swapouts**, 180 s overall including cleanup, 40 s per initialization, 20 s per call. Stop on failed telemetry, drift or timeout; no retries, downloads, installs, Gemma, LegalSeg, production or graph writes.

- Frozen roster SHA-256: `acffe75c1ab5c2a05d0a5af444fdb6e8c8b14a403f54bab16e82a2fd04d93b50`
- Prepared launcher SHA-256: `1ecaab434111c4185d0647cee68fdb70cb88708d51924c832dadfbf2450dc728`
- Private preparation ZIP SHA-256: `f835eaad11f7ebbd731ea9808b34e513c93b3f52dfd9c458405eec4153d07a16`
- Weights-free confirmed probe: 3.988 s, 749.2 MiB peak RSS, zero new swapouts.

After authorization and actual execution, evaluate incremental GLiNER, dependency and combined outputs using the frozen literal inventory and unchanged graph rules. Dependency argument coverage is separate from complete-action accuracy; a missing relationship reference inventory cannot measure semantic recall. No cumulative score or graph gain is claimed for these unexecuted arms.
