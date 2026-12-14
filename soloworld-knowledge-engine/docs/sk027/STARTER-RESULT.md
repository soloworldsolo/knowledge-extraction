# SK-027 independent starter attempt

**Outcome: blocked before prediction; not a qualification result.** The one approved local CPU attempt used the unchanged sealed runner and frozen 73-reference starter panel. The package manifest and all seven listed files verified before execution. No downloads, model substitutions, retries, OpenNyAI calls, Gemma inference, or application changes.

| Measure | Outcome |
| --- | --- |
| Synthetic prediction calls completed | 0 of 1; not reached |
| Benchmark prediction calls completed | 0 of 10; not reached |
| Independent references scored | 0 of 73; all unexecuted |
| Elapsed supervisor time | 7.381 s |
| Peak sampled worker-tree RSS | 1,811,152,896 bytes (1.69 GiB) |
| Swapouts | 0 to 0 |
| Cleanup | Worker reaped with exit 1; private process group absent |

## Failure evidence

The worker log shows model initialization reached CPU scope validation. The validation runs across both paired arms before the synthetic canary. It raised `insufficient model scope capacity`: at least one scope exceeded the sealed guard (more than 384 split words, or token length plus its label/delimiter allowance above the configured positional maximum). The first failing scope and triggering predicate were not logged. This preflight limit is not evidence that the underlying model could not process a different, explicitly bounded scope. No excerpt was truncated and no inference output or score was produced.

The supervisor separately reported `worker custody or liveness not observed`. Cleanup logged a SIGTERM permission error, then confirmed the private group was absent and the worker reaped; no signal escalation was sent. The receipt does not resolve the precise process-transition timing. The tokenizer emitted a compatibility warning during initialization; its effect on prediction accuracy was not tested. Private logs and receipts remain outside GitHub.

## Decision

No held-out precision, recall, or designation-label comparison can be reported. The disclosed offline results in [REPORT.md](REPORT.md) remain unchanged. Do not retry this package. If a new attempt is wanted, first check exact input lengths without model initialization, then propose bounded, lossless scopes chosen without using the gold labels and preserving absolute source offsets. Disclose any change to evaluation context or call budget and seek separate approval before running. No integration recommended.
