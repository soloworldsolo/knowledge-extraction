# SK-010 · Reusable financial table interpretation

**Not qualified. Stop adding layout-specific rules after this frozen comparison.** Fresh scores were identical in all four arms: 46 strict matches among 74 predictions, 46/190 end-to-end references (24.21% recall), 46/148 native-available references (31.08% recall), 23/95 complete two-period amount pairs. End-to-end denominator includes 42 scanned Manapparai observations. No OCR was used to shrink it.

| Frozen arm | Strict precision | End-to-end recall | Native-available recall | Complete amount pairs |
|--|--:|--:|--:|--:|
| A: SK-008 | 46/74 | 46/190 | 46/148 | 23/95 |
| B: SK-009 | 46/74 | 46/190 | 46/148 | 23/95 |
| C: printed column-role experiment | 46/74 | 46/190 | 46/148 | 23/95 |
| D: C + explicit summary roles | 46/74 | 46/190 | 46/148 | 23/95 |

The disclosed Tiruvarur six-summary regression was recovered, and the disclosed Panruti strict result improved from 0/76 to 66/76 in arm D. These are diagnostics only. All 28 strict errors in the fresh comparison were currency disagreements: in Chinnamanur the native text layer exposes the rupee symbol but both printed symbols map to glyph 0, the embedded font’s missing-glyph marker, and render as boxes. Exact numeric readings are reported separately from correctly qualified money. No inferred correction or promotion. Fresh references bound row/role and exact printed values, but lacked independent cell boxes; no claim of fresh geometry qualification.

See [municipal study and failure analysis](MUNICIPAL.md) and the [combined aggregate](fresh-combined-aggregate.json).

The actual experiment supports independently grounded printed account/code/description/Schedule No. and current/prior headings, including optional and reordered fields under its guarded native recipe. The [heading-role contract](heading_contract.py) is a separate synthetic design for grounded hierarchical headers, budget/revised/actual, debit/credit, receipts/payments and opening/closing balance; it is not wired into the frozen arms or proof of real-document support. Repeated or conflicting heads without independently adequate table section scope still abstain.

The [paired RAGPipeline branch](https://github.com/soloworldsolo/ragpipeline/tree/research/sk010-financial-table-interpretation-v1/research/sk010) holds the canary roster, digest replay, immutable source mapping, exact runtime authentication failure and no-run watchdog. Physical source receipts belong upstream; economic roles and typed provisional observations belong in KE. No production changes, deployment, OCR, model inference, dependency installations, eligibility bypass, automatic approvals or unsupported payment/ownership claims. No Gazette, procurement or judgment experiment reopened; historical judgment baseline remains 199 strict / 228 whitespace-equivalent. Both mains unchanged.
