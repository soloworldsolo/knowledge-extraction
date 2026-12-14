# SK-016 independent anchor comparison

This narrow comparison tests **exact canonical source grounding of saved-style candidate quotes**, not extraction, legal truth, admission, or relationship quality. The 25 independent authored controls use one immutable page per case and separate expected slices. Neither matcher receives gold. A runs the unchanged exact matcher. B preserves A and calls the new pure recovery helper for misses. All cases remain partial; there is no eligibility bypass. No OCR, inference, downloads or private inputs.

| Arm | Exact canonical slices | Strict precision | Strict recall | Original exact retained | Newly grounded | Wrong offsets / source bindings |
|---|---:|---:|---:|---:|---:|---:|
| A. Exact only | 2/7 | 2/2 (100%) | 2/7 (28.6%) | 2/2 | 0 | 0 / 0 |
| B. Exact + witness | 7/7 | 7/7 (100%) | 7/7 (100%) | 2/2 | 5 | 0 / 0 |

All 18 negative controls were withheld, including both duplicate cases (exact and whitespace-equivalent), altered punctuation/characters, cross-record or paragraph joins, truncated words/numbers, and stale or mismatched bindings. The five positive recoveries were single wraps, clustered non-breaking spaces, mixed Tamil/English, wrapped Tamil, and CRLF. These are small fictional controls, not estimates of corpus precision or recall.

At implementation commit `cea553862abcc78f0b2d8528c4eff8401a64b6d8`, A took **0.0026 ms** per panel and B **0.1155 ms**. Peak traced Python bytes were **256** and **5561**, respectively. Timing is the median of seven serial batches of 500 complete panel replays on the Apple-silicon Mac, using an existing Python environment, no I/O or inference. Peak bytes are tracked Python allocations during one panel execution, not RSS or a service-capacity guarantee. The panel calls the pure helper independently per case; production code can reuse a page index and is not timed here.

## Saved judgment status

The original PDF was identified and authenticated, but the editable research copies did not contain a verified full archive of the 328 candidates / 312 IDs, 541 prediction rows and the frozen 1,000-reference inventory. The tracked demonstration artifacts have no archived candidates and were not substituted. **SK-016 has no new retrospective score.** The [KE-010 replay](https://github.com/soloworldsolo/knowledge-extraction/blob/82ea4d152a4ac4abc9f4a1e4892192b8eb1b9161/soloworld-knowledge-engine/docs/ke010/README.md) previously measured 115 → 141 strict literal matches and 135 → 165 whitespace-equivalent matches on its unchanged denominator; the separate strict quote-plus-value count was 31 → 32. Those numbers apply to KE-010 only. The KE-015 historical 199 strict / 228 whitespace-equivalent baseline is unchanged.

## Reproduce

From `soloworld-knowledge-engine` with the existing Python:

```sh
PYTHONPATH=src python -B docs/sk016/compare_anchors.py
```

## Rollback and activation boundaries

Leave `KE_CANONICAL_ANCHOR_RECOVERY` unset to keep exact-only behavior. Unsetting it after an approved trial stops future witness creation; stored optional diagnostic metadata remains unresolved. No reindex, migration or automatic approval. SK-015's numeric safeguard also remains default-off, and its abbreviated monetary units and RAG live domain-routing validation remain open before activation. This branch does not change RAG table enrollment.
