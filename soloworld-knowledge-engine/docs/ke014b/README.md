# KE-014B: finite classification on verified pairs

**Does not qualify.** Oracle endpoint IDs and offsets remove discovery and candidate selection errors from this diagnostic. Gemma chooses direction, relationship family, statement class and date/amount qualifier. The application constructs the evidence record deterministically; no model-authored quotes or coordinates and no approval or consolidation.

Thirty independently authored and sealed fictional cases: 10 English, 10 Tamil, 10 mixed. Gold: 24 positive, four unrelated and two unknown. Physical endpoint order balanced 15/15. Prompt and enum code frozen at d0a960b; panel hash and size bound at f4d0ca7 before case scoring. The initial synthetic call parsed but was not semantically exact; the pre-scoring fixture-size gate prevented that first harness run from scoring any case. The same canary remained semantically incorrect on the sealed run. This is a diagnostic, not a successful semantic canary.

| Metric | Combined | Split direction/type + class/qualifier |
|---|---:|---:|
| Exact direction including unrelated/unknown | 14/30 | 14/30 |
| Exact relationship family | 22/30 | 22/30 |
| Exact statement class | 12/30 | 13/30 |
| Exact date/amount qualifier, including N/A | 19/30 | 20/30 |
| All four correct | 3/30 | 3/30 |
| Correct directed relationship family | 13/24 | 13/24 |
| Edge precision / recall / F1 before status and qualifiers | 43.3% / 54.2% / 48.1% | 43.3% / 54.2% / 48.1% |
| Reversed positive relationships | 10/24 | 10/24 |
| False links on unrelated/unknown controls | 6/6 | 6/6 |

Full positive accuracy adjusted for coverage: 3/24. Wrong statement class despite correct directed ordering: eight combined, seven split. Both profiles never abstained. These diagnostics do not isolate every wrong-actor subtype or give a full allegation-versus-finding confusion matrix; raw model labels were not retained. Both KE-014 private fault controls and the public strict expected-failure test are unchanged. No inferred Qwen error label.

**Operations:** 91/91 replies parsed including canary; no truncation, invalid enum, generated IDs, or retries. 31,212 input and 2,986 output tokens, 0.963 s median request, 95.36 s wall, 4,992.2 MiB sampled aggregate RSS, zero new swapouts, unloaded. The native JSON Schema experiment used the installed bundled CPU llama-server, not verification of the production Ollama API. The B dataset used a plural region field; no scope comparison ran here. D tests an independently sealed scope panel separately. See [aggregate breakdown](aggregate.json).

**Decision:** Parsing is no longer the main bottleneck. Exact endpoints, finite enums and smaller output do not fix wrong directions or status, and doubling calls did not improve full accuracy. Reject this model as a verifier; do not expand the same architecture without materially different verified evidence.
