# KE-011: chunk-level failure recovery

**Research prototype, not an application change.** Starts from KE-010 commit 82ea4d152a4ac4abc9f4a1e4892192b8eb1b9161. It implements and tests Pass A chunk receipts, strict parsing per chunk, sibling retention, bounded retry and an honest incomplete state. No live inference, downloads, application data changes, benchmark edits, gate bypass, or KE-012.

## Result

The pinned LangExtract 1.7.2 control reproduced both old failure modes with an injected transport. Default suppression returned a successful-looking result with only the valid sibling; strict parsing aborted at the malformed chunk and did not request the later valid sibling. The research runner passed a byte-for-byte prompt comparison with the same pinned library, no-context discovery settings, and JSON/no-fence provider profile. This compares generated prompt text, not actual historical HTTP bytes or live provider behavior.

| Four-chunk fictional mixed-language panel | Mock requests | Retried | Retained provisional rows | Execution status |
|---|---:|---:|---:|---|
| Valid empty response on every chunk | 4 | 0 | 0 | Complete |
| One malformed reply succeeds on retry | 5 | 1 | 4 | Complete |
| One chunk stays malformed; another sends valid empty | 5 | 1 | 2 | Incomplete |

Only the failed chunk was retried, with the same chunk and prompt hashes and a distinct request ID. In the exhausted test, both successful siblings remained available. Separate tests covered parsing without valid groups, non-verbatim numeric text, duplicate JSON keys, malformed/oversize replies, structured empty, timeouts, wrong response correlation, known length stops, wrong page digests, canonical offset precision, private receipt permissions and torn writes. An unexpected implementation exception is not recast as an empty chunk; the unfinished receipt remains detectably incomplete.

The runner reproduced the **68 planned chunks** across the **22 archived partial pages** against the existing physical snapshots. This planning replay used 68 **synthetic empty replies**; none was a historical response. It neither repairs extraction on those pages nor retrospectively classifies the 709 historically unassigned failures. The original wire payloads and per-chunk results still do not exist. Aggregate measurements are in [results.json](results.json).

## Receipt and retry contract

- Validate the expected canonical page digest from an independently verified capture. Keep the original LangExtract chunk boundaries, verify exact Unicode code-point intervals against the page, and hash each chunk and its submitted prompt. Record page/scope digest, chunk ordinal/range, request ID and attempt number. Scope binds document, revision, page and canonical text digest.
- Journal an attempt before calling the injected transport. Record response digest/byte count when available, the digest of an opaque provider response ID when present, redacted error class, stop-status enum, duration, row count and whether retry is scheduled. A timeout records no response; a mismatched reply is rejected, never misattributed. Do not log prompt or response bodies, extracted quote text, filesystem paths, headers, credentials, or exception detail. Hash receipts remain private because hashes of short text can be guessable.
- Retry only that chunk on malformed/unparseable reply, known truncation or a modeled transient transport failure. Default one retry per chunk and sixteen extra attempts per page, hard limits of two and 128. Oversized replies, malformed transport contract, permanent errors and miscorrelation are terminal. No hidden model fallback, altered prompt, inferred missing token, or retry of a successful/valid-empty chunk.
- Require explicit JSON wrapper and valid group shape before applying the actual pinned strict LangExtract resolver. The stricter research envelope rejects numeric/nonverbatim response values, orphan attributes, duplicate keys and silent drops; it is not claimed to accept every historical permissive provider output. A successful parse is not evidence validation.
- Execution state and **source evidence status** are separate: all successful chunks means execution-complete, not page-evidence-complete. Retain unverified rows with exact canonical offsets only when their quote is unique on the same page and present inside the submitted chunk. Never rebind an off-chunk/repeated quote or relax partial-page eligibility.
- The optional single-page JSONL journal refuses overwrite, writes owner-only, synchronizes the receipt before proceeding, and detects missing terminal events or a torn line. It stores metadata, not a durable candidate checkpoint. There is no automatic crash replay or exactly-once claim across process restarts; unexpected errors leave the trace incomplete. The offline callback does not implement HTTP, enforce a real provider deadline or emulate provider billing/queueing. Any later live pilot needs a reviewed timeout taxonomy and a separately approved local provider bridge.

## Reproduction and recommendation

On the existing authorized checkout and dependencies, put the application src on PYTHONPATH, disable package telemetry, and use the installed LangExtract 1.7.2. The dry probe accepts the existing private archival directory explicitly and writes an aggregate; it only uses a scripted stub. Tests never invoke a live provider. Neither the application CLI nor service imports this directory.

Use [research_runner.py](research_runner.py), [journal.py](journal.py), [probe.py](probe.py), and [test_research_runner.py](test_research_runner.py). The 22-page benchmark, raw drafts, sensitive receipts, quotations and source text are not committed. Apply no production changes from this result. Review the parse-policy differences from the permissive historical API and retain the current source-evidence gates before any approved local replay. KE-012 is not started.

Test receipt: **178 passed** (139 existing application tests, 14 KE-010 recovery controls and 25 KE-011 checks), with one expected synthetic-stub schema warning. Pass A prototype only; Pass B and the production partial-page gates remain unchanged.
