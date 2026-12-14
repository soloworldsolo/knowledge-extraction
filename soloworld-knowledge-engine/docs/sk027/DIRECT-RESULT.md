# SK-027A — direct, windowed extraction

Exploratory only. The frozen starter has 73 references (17 names, 32 organizations, 24 designations), five excerpts across four judgments. The packet, original model artifacts, score threshold (0.5), and name filters were unchanged. No production qualification or semantic role scoring.

## Exact native-source results

| Arm | Category | Correct / predicted / references | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: |
| OpenNyAI | Names | 10 / 12 / 17 | 83.3% | 58.8% | 69.0% |
| OpenNyAI | Organizations | 5 / 6 / 32 | 83.3% | 15.6% | 26.3% |
| OpenNyAI | Designations | Not mapped | — | — | — |
| GLiNER original | Names | 8 / 18 / 17 | 44.4% | 47.1% | 45.7% |
| GLiNER original | Organizations | 19 / 25 / 32 | 76.0% | 59.4% | 66.7% |
| GLiNER original | Designations | 0 / 0 / 24 | Undefined | 0% | 0% |
| GLiNER “job title” | Names | 8 / 20 / 17 | 40.0% | 47.1% | 43.2% |
| GLiNER “job title” | Organizations | 20 / 26 / 32 | 76.9% | 62.5% | 69.0% |
| GLiNER “job title” | Designations | 2 / 2 / 24 | 100% | 8.3% | 15.4% |

The frozen boundary checks alone took the original GLiNER arm from 8/18 to 8/8 exact name predictions without losing a hit (47.1% recall). They took the short-label arm from 8/20 to 8/9. Combining the checks with the frozen 0.80 confidence cutoff kept 4/4 in each arm (23.5% recall). Do not generalize either perfect precision observation from this sample. The short label found two titles versus none, but missed 22. OpenNyAI native party/role labels are not promoted to names or treated as full printed designations; its version-compatibility warning remains.

## Coverage, failures and operation

- Verified GLiNER word cap: 384; DeBERTa positional cap: 512 subwords. The tokenizer reports an unbounded sentinel, not a larger effective model limit. Counted split-word tokenizer inputs with the model's label prompt plus an eight-position reserve. Cut only at source whitespace boundaries, with up to 24-token overlap. OpenNyAI's character cap was 1,000,000; whole excerpts fit.
- OpenNyAI completed 5/5 excerpt calls in its existing private CPU environment. GLiNER completed 6/6 window calls in each arm: one excerpt split into two, four stayed intact. Predictions were persisted per window. Exact source-key deduplication removed one repeated span in the original arm and two in the short-label arm, retaining the highest observed confidence on exact duplicate keys. All scored spans replayed to their original Unicode text and native source key; no canonical RAG grounding or application eligibility is claimed.
- No failed inputs in the inference run. Zero of 73 references were outside processed windows in either GLiNER arm. OpenNyAI covered all 49 references in its mapped categories; its 24 designation references are unscored by design, not failed excerpts or missed predictions.
- One launcher setup failed before either model loaded (the GLiNER interpreter did not have spaCy). Its receipt is preserved separately. The actual inference run used the original respective private interpreters sequentially; no inference call was retried. The [previous SK-027 attempt](STARTER-RESULT.md) remains unchanged.
- Native watchdog: 7.337 s wall time, peak sampled research RSS 2,020,098,048 bytes (1.88 GiB), zero new swapouts, worker reaped and private group absent. No downloads, installs, Gemma or application integration. Run source SHA-256: `3c5605b2480368e4b77e4f429c048933ceb68992c1972e73157690e566ddc368`. Raw predictions and per-window receipts remain private.

**Decision:** Boundary checks are more useful for exploratory name review than the strict confidence gate on this sample. Neither arm has adequate recall for automatic extraction, and the designation label comparison does not justify integration.
