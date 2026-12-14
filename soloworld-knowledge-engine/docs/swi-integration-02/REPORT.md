# SWI-Integration-02: Knowledge Extraction release qualification

**Review state.** Knowledge Extraction [draft PR #5](https://github.com/soloworldsolo/knowledge-extraction/pull/5) at `45e430aa39724e19d86986cc39e62b7af4819dd0`, base `88e981d0f8fb36840e051aff282296434944e130`. KE main is unchanged and this qualification made no merge, deployment, or feature activation. At the first check RAGPipeline [PR #15](https://github.com/soloworldsolo/ragpipeline/pull/15) was open as a draft; GitHub subsequently recorded a separate merge at 18:02:10 UTC to main `ae6ff85106be8198d407b9729aa8574665ed3f0f`. The merged source still requires explicitly setting `RAG_STRUCTURED_IDENTIFIER_HINTS=1`; deployment/runtime state was not changed or tested in this work. The approved local export used the pinned pre-merge RAG worktree, with the existing evidence path. No further RAG retrieval experiments or edits. [SWI-Integration-01 metrics remain frozen](https://github.com/soloworldsolo/knowledge-extraction/blob/9963dc748d1278829376cb804242366a01a661b0/soloworld-knowledge-engine/docs/swi-integration-01/REPORT.md).

## Fresh eligible canonical document

Existing eligible real exports could not be identified. The authenticated historical judgment has 22 partial pages and the other actual archived text is native-text replay, not a revision-pinned canonical export. Neither synthetic isolated controls nor native diagnostics substitute for this release check.

With explicit authorization for one local export, the unchanged RAG main loader and immutable physical-evidence store were selected for an archived official Supreme Court judgment dated 4 March 2025. The runner was set to OCR off, offline, one worker, no indexing or production writes; output was restricted to a private location. Before any export was produced, the Mac supervisor stopped at 2.974 s because live process RSS was unavailable. The highest sampled aggregate RSS before the stop was 384,598,016 B (366.8 MiB); actual peak is unknown because telemetry was interrupted. Swapouts were 0 at start and at the independent post-stop check, which also showed normal memory pressure. SIGTERM reaped the worker; its private process group was absent. There was no retry, no claim that the conversion completed, no fresh canonical gold opened, and no discovery predictions or score on this specimen.

The remaining qualification input is one existing authorized RAG evidence export with an immutable document/revision and source/snapshot hashes, all original physical pages and at least one nonempty page already labeled `extracted_unverified` under the current policy. Annotate from the sealed source before running the frozen discovery command. A failed run or partial page must not be reclassified.

## Feature boundary

`knowledge-engine discover` is explicit opt-in and makes no model requests. Default ingest/run behavior does not call it. Standalone output contains a broad discovery inventory and a separate priority ID list, not an approval queue or relationship store. A valid owner-supplied receipt is checked against exact canonical source identity and Unicode spans; the supplied method/confidence records provenance claims, not proof the specialist model ran. OpenNyAI and GLiNER are not launched by the command, and grammar receipts do not become verified actions. Skipped/deferred entries are not approved or merged into identities or relationships. The already accepted isolated contract and existing regression controls enforce revision/digest/offset binding, partial/empty withholding, and provisional output; they do not establish real-document acceptance for this milestone.

## Authenticated regression runtime: passed

The owner authorized one disposable install. CPython 3.12.16 Linux x86-64; exact official LangExtract 1.7.2 wheel SHA-256 `058454beaeeba8a77b65ea84511250b59e7b08e3cac6149bd403bddc03327f8d`, attested publisher source commit `0640af37701754545a7649ebc14cf79d05639d23`. Pytest 9.0.2. All 27 approved official wheels (4,525,495 bytes) matched the hash lock `6060418c8f2591697232c8430921c6b2f2bc88da5c65aa5dacd7b08a6635ceea`; installed offline to a private disposable venv only. Reused base packages were not modified. Test runner blocked external/service egress and subprocesses; existing ephemeral fixture loopback remained allowed. No fresh specialist or LLM inference and no rejected egress attempts.

| Run | Passed | Skips | Pytest elapsed | Supervised elapsed | Peak RSS | New swapouts |
|---|---:|---:|---:|---:|---:|---:|
| Previously skipped mocked regressions | 23/23 | 0 | 2.91 s | 3.895 s | 150,454,272 B | 0 |
| Full frozen PR #5 suite | 241/241 | 0 | 6.41 s | 7.223 s | 151,764,992 B | 0 |

The earlier Mac run (218 passes plus 23 skips) is preserved as a distinct result. The pinned-runtime blocker is now closed for the isolated Linux regression gate.

**Recommendation: keep KE PR #5 unmerged.** Regression gate passed; the fresh real eligible canonical document gate is still open. The remaining work is source-only independent annotation followed by the existing opt-in command on an authenticated export, not new extraction research, provider execution, or changes to either application. 
