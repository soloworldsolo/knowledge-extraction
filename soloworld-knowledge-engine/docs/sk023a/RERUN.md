# SK-023A: approved single rerun disposition

**Stopped; no accuracy comparison or qualification.** The approved nine-call pilot dispatched once. Before dispatch a read-only store check found an empty legacy manifest directory created by the incumbent in the previous run. No daemon started or request was sent by that preflight. The sealed launcher was kept unchanged; a private clone of the exact registered store was prepared without that empty directory. Its original pinned manifest and all blobs were verified again. The original model store, failed-run receipts, panel and scores were not changed.

| Measure | Observed |
|---|---|
| Planned / attempted / unexecuted | 9 / 1 / 8 |
| HTTP / scoring | First open-discovery call returned HTTP 200 in 12.59 s. All 8,034 response bytes were retained privately and verified by digest. Zero results admitted to scoring. |
| Stop reason | A missing-RSS process was not confirmed exited at the bounded recheck. The monitor refused to treat its RSS as zero. No finding about the specific PID or why its exit could not be confirmed. |
| Peak sampled aggregate RSS | 2,989,867,008 bytes (2.78 GiB), observed before the telemetry gap |
| Elapsed / swapouts | 13.75 s total; 0 to 0 swapouts |
| Cleanup | Response thread settled; private daemon reaped; process group independently verified absent |
| Research disposition | No second model dispatch, no metrics from the interrupted output, no activation or production changes |

This live result demonstrates private receipt retention, not that the watchdog correction resolves the Ollama lifecycle gap. Eight cases are unexecuted, not incorrect predictions or abstentions. Precision, recall and semantic comparison remain unmeasured.

Rerun receipt SHA-256 `73dd2a8e042178d1492667004485484e9d9e3f3a114bd68ce38a4694ff4d73bf`. Source artifacts and the raw response remain private. No more inference is authorized. A next diagnostic, if requested, should be model-free: distinguish same-identity live, changed-parent zombie, and confirmed absence using bounded transition telemetry while keeping the same fail-closed rule.
