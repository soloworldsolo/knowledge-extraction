# SK-027 — Offline span precision audit

**No inference, acquisition, integration or new infrastructure.** Read only saved SK-025/SK-026 predictions and disclosed reference labels. Neither model was rerun. The original SK-025/026 results remain unchanged. The independent 73-reference starter packet stayed at its prior digest `681e7875807c8e181ddadc55b44b5335bddcb6d6e1fd3dfec59993cd91c5864e`; no predictions exist for it. Its labels were not used to select the filter.

## Confidence, agreement and error audit

GLiNER person confidences are ranking scores, not calibrated probabilities. Among the already emitted scores at threshold 0.5, bins below show exact correct / emitted: [0.50,0.60) 10/23; [0.60,0.70) 10/24; [0.70,0.80) 24/37; [0.80,0.90) 29/34; >=0.90 4/4. Nothing below 0.5 can be reconstructed and no threshold sweep is a fresh model run.

| Minimum GLiNER person score (otherwise unchanged) | Correct / predictions | Precision | Recall vs 108 |
|---|---:|---:|---:|
| 0.50 | 77/122 | 63.1% | 71.3% |
| 0.60 | 67/99 | 67.7% | 62.0% |
| 0.70 | 57/75 | 76.0% | 52.8% |
| 0.75 | 47/56 | 83.9% | 43.5% |
| 0.80 | 33/38 | 86.8% | 30.6% |
| 0.85 | 18/18 | 100% | 16.7% |
| 0.90 | 4/4 | 100% | 3.7% |
| 0.95 | 0/0 | Undefined | 0% |

Organization scores did not transfer: at 0.80 it was 10/16 correct (62.5% precision, 28.6% recall). At 0.90 it was 3/3 with only 8.6% recall. There was no designation candidate at 0.50 or above to rescore.

Exact occurrence-and-label agreement: 30/31 person predictions correct (96.8% precision, 27.8% recall), including one shared boundary error; one shared organization was correct, zero shared titles. Across scored categories 31/32 agreements correct. No competing labels at the identical source span; overlapping boundaries are not agreements. Agreement-only discards 58 of the 88 exact names in the union and depends on a model already closed for qualification; it is not today's proposed filter.

All 48 strict person false positives in the unfiltered union were audited: **20 boundary errors** (19 overlap one reference name, one spans two); **28 were not name spans** (9 witness markers, 16 generic party/complainant roles, 2 unnamed judicial titles, 1 status). These are all actually printed substrings; text grounding was not name correctness. The selected audit does not publish private occurrence traces.

## Frozen precision-first candidate

The source-anchored **abstention** guard checks valid offsets, adjacent Unicode letter/mark/number boundaries, generic roles, scripted witness references, attached honorifics/roles, kinship material, digits and clear delimiters. It never edits boundaries, infers a role, repairs a name or joins identities. Preserve original candidates as unresolved when held. Open-ended name grammar would not be justified; names that genuinely begin with honorific-like tokens or include numeric characters can be withheld.

- Boundary guard alone: GLiNER **77/81** (95.1% precision, 71.3% recall, 81.5% F1); union **88/94** (93.6%, 81.5%, 87.1%). It held 42/48 union false positives on this disclosed panel and none of the 88 union exact matches. Six errors remained, including fused party-name text/punctuation and status. These are development results, not performance guarantees.
- **Single frozen promotion-for-review candidate:** GLiNER person score >= **0.80** AND source boundary guard; no dependence on OpenNyAI. On the disclosed set, threshold-only 33/38 became **33/33** after source guard (30.6% recall, 46.8% F1), withholding **44** correct GLiNER names relative to its raw 77. Thus high-precision suggestion lane only, not a replacement or approval path. The fixed cut was selected on disclosed results and is unqualified. Report raw and guard-only as fixed ablations on new data, not as flexible production policies.
- Frozen guard SHA-256 `7dde08a2f93327082aaf21e9340fd341aa0c7071958e691a8164c8b8a6a73f95`; sealed execution index `da5b5d810aa3ad7ba74072d8daa8c568056f5fa4fee52eee81132c95dad79256`. Model-free checks covered whole-source offsets, standalone role/id holds and threshold equality.

## Next exact bounded execution request (not run)

Use **only existing** verified GLiNER files and private CPU dependencies. One synthetic exact-offset check, then two paired arms on the five original, unmodified starter scopes: old third label `official title or occupational designation` vs shorter `job title`. Keep `person name` and `organization`, order, threshold 0.5, flat NER, same native inputs and exact gold, no reruns or role inference. Record full-input coverage, exact-span counts, designation misses and confusions, effect of label swap on names/orgs, and the frozen person-filter ablations. Saved outputs have no emitted title scores, so simpler-label gain **cannot** be estimated offline. The short label is a single prespecified hypothesis, not a result. Five passages per arm (10 total), 120 seconds overall, 6 GiB aggregate ceiling, one offline CPU model, zero new swapouts and unchanged fail-closed watchdog. No acquisition or OpenNyAI/Gemma. Five passages are diagnostic only; separate broader held-out qualification needed before integration. No inference without explicit owner approval.

## Rhetorical roles (parallel research, not part of GLiNER approval)

[LegalEval Task A](https://aclanthology.org/2023.semeval-1.318/) and [LegalSeg](https://aclanthology.org/2025.findings-naacl.63/) treat rhetorical function as sentence classification, separate from entity recognition or decision extraction. A sentence labelled “facts,” “reasoning,” or “decision” can quote an allegation or a lower court; never use the label as speaker attribution or evidence that the current court adopted a claim. Keep three independent gold fields: sentence function; attributed speaker/source with an explicit anchor or unknown; claim status (alleged, denied, recounted, found, ordered, mixed/unknown). No automatic fact or relationship issuance.

Small next design: about 36 target sentences across at least six unseen English Indian judgments, seven LegalSeg role classes and at least 12 adversarial allegation/finding contrasts. Freeze sentence and quote scopes, original offsets, source and annotations independently. Compare a deterministic heading/explicit speech-and-order cue baseline with one local non-generative LegalSeg InLegalBERT ±1 sentence classifier; context clipped to physical source/speaker-quote boundaries, no oracle prior labels. Use macro-F1, per-class P/R, abstentions, party flips, quoted-source errors and any allegation-to-current-finding escalation separately. A deterministic gate may abstain; zero escalation alone without coverage is not sufficient. Publisher reports 0.58 vs 0.49 macro-F1 for ±1 versus sentence-only on its own data, not a SoloWorld result.

Identified [publisher checkpoint](https://huggingface.co/L-NLProc/LegalSeg_InLegalBERT/tree/44d7925e5ab422ecf04acd5dcbb0b62a6f8d8f53) at `44d7925e5ab422ecf04acd5dcbb0b62a6f8d8f53`, three-sentence InLegalBERT safetensors, 437,974,028 bytes, SHA-256 `19cd593e269b1a57ffa500014d99b2fd9a76d2f76cf315d239a8fda205fc122f`. Bare state dictionary: exact head/label ordering, context packing, base config and tokenizer pins must be verified before asking for artifact authorization; no fallback, separate backbone weights or deployment. Do not bundle this with today's GLiNER approval. No rhetorical artifact downloaded and no inference run.
