# SK-026 — Complementary extraction result

**Completed one authorized GLiNER run on the disclosed SK-025 panel.** Complementary recall is meaningful, but do not integrate the model or the unfiltered union. The evaluation is native-text diagnostic only, not independent qualification or a canonical-evidence admission. OpenNyAI was read from its saved predictions; never rerun or tuned. Threshold was 0.5 with exactly the three sealed label strings and original 26 scopes. No post-hoc filtering, role claims, category repair or identity merging.

| Category | Arm | Correct / gold | Predicted | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|
| People | Saved OpenNyAI | 41/108 | 45 | 91.1% | 38.0% | 53.6% |
| | GLiNER | 77/108 | 122 | 63.1% | 71.3% | 67.0% |
| | Exact labelled union | 88/108 | 136 | 64.7% | 81.5% | 72.1% |
| Organizations | Saved OpenNyAI | 7/35 | 11 | 63.6% | 20.0% | 30.4% |
| | GLiNER | 20/35 | 33 | 60.6% | 57.1% | 58.8% |
| | Exact labelled union | 26/35 | 43 | 60.5% | 74.3% | 66.7% |
| Designations | All three arms | 0/39 | 0 | Undefined | 0.0% | 0.0% |
| Micro | Saved OpenNyAI | 48/182 | 56 | 85.7% | 26.4% | 40.3% |
| | GLiNER | 97/182 | 155 | 62.6% | 53.3% | 57.6% |
| | Exact labelled union | 114/182 | 179 | 63.7% | 62.6% | 63.2% |

GLiNER found **47 of 67** previous person-name misses (70.1%). There were 31 shared person predictions (30 correct); 11 correct names unique to OpenNyAI and 47 unique to GLiNER. Organizations had one shared correct prediction, six correct unique to OpenNyAI, 19 unique to GLiNER. Across all categories: 32 shared predictions, 31 correct agreements, 17/66 correct unique to A/B respectively. The name union still missed 20 references and emitted 48 false positives; it did not approach the prior SK-025 research precision or recall targets.

Error attribution under the frozen scorer, with all three categories active: A had 7 same-category boundary errors and 1 no-reference-overlap prediction; B had 22 boundary errors, 34 no-reference-overlap, and 2 overlaps of another gold category; the union had 28, 35, and 2 respectively. For the name-only view, B had 17 boundary and 28 no-person-reference-overlap predictions; the union had 20 and 28. There were no exact same-span conflicting labels from the two arms and no duplicate emitted keys within either arm. Overlaps that are not exact were not reconciled. Zero designation predictions at this label and threshold is a measured failure, not an instruction to change the panel or threshold. No relationship or role claims were measured. All 140 retained A native outputs and all 155 B bindings replayed against the frozen source slices; zero incorrect native source bindings, no RAG canonical eligibility claim.

## Execution

All seven pinned publisher files verified on the Mac (614,679,410 bytes); no backbone weights and no application environment modifications. A small-config HTTP redirect failed a pre-transfer size bound, so the same pinned bytes were staged via their already-verified raw routes; no model launch had occurred before that staging correction. One strict weight-only offline CPU model load and one synthetic check (four valid grounded spans), then 26 complete scopes; maximum 348 upstream word pieces, maximum conservative positional budget 419, no truncation accepted. Total 9.014 s, approximately 1.528 s summed excerpt inference after load. Peak sampled aggregate RSS 2,083,356,672 B (1.94 GiB), swapouts 0 to 0; worker reaped and private process group independently absent. No rerun, no OCR or Gemma. Raw output and reference rows remain local.

Integrity: sealed comparison index `9ed9e43fe8eebb84400fcd66490e7fd407eb0f69073acb28920ea8684ee74bf9`; resource receipt `d53a9bbb9f68d6d34921845a6af39607c2d0347dfe1d00f5a9e1be59ff745ce9`; aggregate score `9bf2f4c1a907d741c80fa533bdc60b8c47cc3548faf91203e9ca205fe9af1c2a`. The historical SK-025 scores were not changed.

**Decision:** investigate the coverage gain on a separately sealed, prediction-blind panel before considering any candidate path. Do not deploy. Use fresh case families and exact role-neutral person spans and validate organization/document-label negatives. Test the same sealed mapping/threshold first rather than retuning on this disclosed set. No fresh-panel inference authorized by this run.
