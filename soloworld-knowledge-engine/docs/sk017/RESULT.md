# SK-017 independent mock-transport comparison

Run against the installed **LangExtract 1.7.2** and actual Pass A and report entry points, with the Ollama transport scripted, the Requests network path blocked, and temporary output per case. Each exact same input and scripted response schedule runs in default and opt-in mode. The three-chunk fixture is independently authored; the pinned chunker's output is checked before scoring. This measures reporting and recovery from mock responses, not live accuracy or throughput.

Reproduce from `soloworld-knowledge-engine` using the existing pinned runtime:

```sh
PYTHONPATH=src python -B docs/sk017/compare_completeness.py
```

The stale direct-submission control deliberately bypasses the normal revision-pinned loader to exercise defense in depth; it is **not** evidence of a production stale-revision incident. Partial-page results stay ineligible under existing rules. This comparison measures Pass A only; it does not infer Pass B coverage. No OCR, real inference, archived score replay, or private source data was used.

## Results

Tested application commit `66f01b19fb60855466d2fc07c0023f88339e7bb3` on the Mac mini's existing Python 3.13 and LangExtract 1.7.2. The 12 paired cases use default versus opt-in behavior. A separate unsupported-scope check is not pooled into the paired counts.

| Measure | Legacy | SK-017 opt-in |
| --- | ---: | ---: |
| False-complete reports / 12 cases | 6 | 0 |
| Retained distinct candidate IDs, summed per case | 9 | 12 |
| Duplicate candidate rows | 1 | 0 |
| Incorrect digest/offset bindings in direct controls | 1 | 0 |
| Median complete panel, including local report output | 25.1 ms | 28.24 ms |
| Peak traced Python allocations per panel | 86,683 bytes | 334,655 bytes |

- Both modes retained the expected candidate on a valid reply and completed a legitimate empty reply.
- Legacy either suppressed malformed content or stopped at timeout/provider failure. The opt-in classified malformed, timeout and failed chunks separately. On each of the timeout and provider-failure pages, it kept **both** good siblings versus zero before. It completed the untouched third chunk, not a retry.
- A response quoting another chunk got no exact anchor; its raw candidate stays unresolved. Duplicate candidate IDs were counted and published once. The stale direct-submission control made no provider call in opt-in mode.
- Missing and unprocessed pages stayed incomplete even after a successful page. The impossible chunk plan with a skipped non-whitespace prefix was withheld as unprocessed, with **no call and no invented interval**.
- Timing is a five-panel median including Python, mock transport, temporary directories and report writes. Memory is traced Python allocations, not process RSS, provider memory or live model overhead. Tests on the pinned runtime: **22 focused, 202 full passed**.

[Implementation scope and rollback](../../EXTRACTION_COMPLETENESS.md). Keep `KE_EXTRACTION_COMPLETENESS` unset outside separately approved evaluation. Pass B's own completeness is unclassified when attempted; the opt-in overall report remains incomplete in that case. Live RAG routing validation, abbreviated monetary units and real-document SK-016 anchor recovery evaluation remain outstanding activation considerations.
