# SK-023A: watchdog exit race and private HTTP receipts

**Decision: dummy validation passed; original SK-023 remains interrupted and unscored. No model session, model request, rollout or application changes.** This is a research-only patch to the private pilot harness.

## What was reproduced

On the Apple Silicon Mac, a bounded dummy leader repeatedly spawned and reaped a short-lived child. The unmodified watchdog produced the exact `live process RSS missing` error in 49 of 249 observations, with 200 valid observations. In the first 16 captured transitions, the child was present with zero RSS and a non-zombie state in the original `ps` snapshot, absent from the next successful snapshot, and the independent zero-signal existence probe returned ESRCH. The combined process/status/RSS command had succeeded. This reproduces a process-exit race while the process table is being observed; it does not prove which PID or lifecycle event caused the original model pilot's failure, since that receipt did not capture the offending row. No kernel implementation or exact internal enumeration boundary is asserted. A separate failing-command control retained its own error and did not enter the exit-confirmation path.

## Small correction

Keep the previously reviewed watchdog, process custody and time/resource limits. Only its specific live-RSS failure for a descendant of the attested private leader can get a single fresh full snapshot within the existing observation deadline. Continue only when each suspect has a matching zombie row or has disappeared and independently returns ESRCH. A present non-zombie, unknown PID state, leader/supervisor RSS gap, additional unresolved RSS gap, failed command, inconsistent ownership, stale sample, pressure change or swap change stops the run. A fresh, fully measured tree total is required; no zero or previous RSS is substituted for unknown memory. The earlier subtotal of actually measured rows also remains a conservative floor for the ceiling check.

## Why the old HTTP result was lost

The server logged HTTP 200 in about 12.79 s; the original launcher held any returned body in a thread-local execution path/shared memory and wrote it only after a main-thread watchdog check. That check stopped the run before any body was saved. The HTTP status alone cannot reconstruct or establish the contents or show that the client fully read them. Now the request thread saves an atomic, owner-private audit record as soon as it reads the response, before parsing and separately from eligibility. At most 32,768 body bytes per request are retained; oversized bodies are explicitly marked and never scored. Interrupted responses with saved bytes and without an eligible launcher result are `private_http_not_scored`. A body never received or not committed isn't claimed as retained. There is no live retry or response reconstruction.

## Validation

| Control | Result |
|---|---|
| Native unmodified watchdog bounded churn | 49 exact errors; first 16 transitions independently confirmed absent; private group gone |
| First unrestricted corrected churn | Safely stopped when refresh still had an unmeasurable process; no unknown RSS admitted |
| Native controlled exit with real short-lived children | 143 normal samples, 28 confirmed-exit samples; leader paused only in the dummy to isolate the sampled child during confirmation |
| Normal dummy completion / controlled termination | Both groups independently absent; zero new swapouts |
| Deterministic telemetry controls | 12 passed, including live missing RSS, PID ambiguity, command failure, stale sample, swap change and private-group mismatch |
| Fake local HTTP/receipt controls | 5 passed, including exact bytes, malformed and oversized audit, no overwrite, and unscored response on interrupted launch |
| Frozen semantic evaluator mocked | All nine arm/excerpt cells passed evaluator controls; not semantic performance |

Original failed-run receipt SHA-256 `4ae131019c658eaab73a5f4d0edb4b2166db6a9b4d3a81d91c28ebc5bc344ac8`; original sealed package index `6a4ba1ac165a92b7818c2a595301d7da1d52be1ca940ee824104ff66f3faf408`; corrected sealed package index `e96410f24c5d41ce1fdbbc9a79a2756aba05da9e4b467f89bd4a76f81aabd4da`. Source panel and gold copied byte-for-byte. No private receipts, model output, documents, worktree paths or fixture labels are published here. Companion code and patch require the pre-existing private SK-023 harness; do not run generation to validate this correction.

Any retry requires fresh owner approval. Original limits remain: nine calls, CPU only, 30 seconds per request, 300 seconds total, fixed 6 GiB aggregate RSS, normal categorical memory pressure, zero new swapouts, one model, no retries, no application integration. A future unresolved monitor gap still stops the run.
