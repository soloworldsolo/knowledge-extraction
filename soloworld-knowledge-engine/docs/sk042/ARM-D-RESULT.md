# SK-042 Arm D: authorized run, partial result

**One authorized attempt; fail-closed after OpenNyAI.** OpenNyAI completed **22/22 pages** with source-bound output. GLiNER initialized locally but its effective tokenizer did not match the 26-window frozen roster. It exited before any prediction call; the supervisor observed the loss of the live worker and stopped. The dependency-parser phase never started. **22/66 calls completed, 44 unprocessed**, not scored as model misses or malformed output. No retries, repacketization, new artifacts or model installation. The roster seal remains `9f316387cfd40091455abe3b6809e248cf3f668c792e9e4b215605a0823391d7`.

## Literal results on the original frozen reference inventory

| Arm | Contract | Correct / reference | Emitted | Unmatched | Duplicate matches | Missed | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| OpenNyAI person only | Strict and whitespace | 35/125 | 48 | 13 | 0 | 90 | 72.92% | 28.00% | 40.46% |
| C. Offline union | Strict | 246/1,000 | 767 | 521 | 0 | 754 | 32.07% | 24.60% | 27.84% |
| C. Offline union | Whitespace | 266/1,000 | 767 | 501 | 0 | 734 | 34.68% | 26.60% | 30.11% |
| C + OpenNyAI person only (partial D) | Strict | **268/1,000** | 802 | 534 | 0 | 732 | 33.42% | 26.80% | 29.74% |
| C + OpenNyAI person only (partial D) | Whitespace | **288/1,000** | 802 | 514 | 0 | 712 | 35.91% | 28.80% | 31.96% |

All 48 submitted name spans replayed exactly to the original source and page offsets. Thirteen correct OpenNyAI hits overlapped the offline union; **22 were additional** in both modes. Other entity labels were diagnostic only and are not additional scored categories; all scored non-person categories stay unchanged. The partial union matches 41/125 person occurrences strictly and 42/125 with whitespace equivalence. This is not a full Arm D score and OpenNyAI’s person precision is below the prior 95% qualification target. No roles, unique personal identities, or verified allegations were inferred from names.

## Graph and run integrity

Adding source-projected person-name mentions left the existing graph output identical: two nodes, no new bindings or edges, automatic **0/6** supported questions, the reviewed diagnostic **6/6**, and three negatives withheld. No relationship accuracy is inferred from literal gains.

Mac supervisor: **9.249 s** total and **1.67 GiB** peak sampled research RSS; swapouts **0 → 0**. Both worker groups were independently verified absent and workers reaped. GLiNER exited with code 1; the attempted cleanup signal returned EPERM after exit, and no live group remained to escalate. The worker traceback identifies the tokenizer gate before calls, distinct from the supervisor's liveness alert. Before any future GLiNER trial, reconcile static token counting with the effective processor without loading an inference model, seal a new scope, and obtain a new authorization. Do not rerun OpenNyAI to do this.

The [offline results](REPORT.md) and historical KE-015 **199 strict / 228 whitespace-equivalent** remain unchanged. No Gemma, LegalSeg, deployment, production writes, training, package changes or activation. Private prediction and incident archive SHA-256 `b6df9009fb0c39ec10013f6c8eddbf95c3cb64065a7e52d63a424858d81b2108`. [Aggregate measurements](partial-specialist-metrics.json).
