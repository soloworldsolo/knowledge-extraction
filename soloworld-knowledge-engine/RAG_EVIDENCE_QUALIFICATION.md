# RAG evidence client: joint qualification

Consumer implementation tested at `bbeb604b9f0f2898cde13bccbb0b83edac5e870c`.
Compatible RAG main: [e0b8590 and its isolated qualification](https://github.com/soloworldsolo/ragpipeline/blob/e0b8590fb61881725f5c9bb637636f19006204dd/docs/physical-evidence-v1-integration-qualification.md).
After the RAG merge, a new isolated app at that exact commit exported the same
22 authenticated physical pages byte-for-byte to the final KE client.

Before that merge both exact originals were tested end to end in isolated
storage: the 22-page judgment and six-page public CBSE tender. Complete page
inventories, original hashes, authenticated pagination and supplementary
Gemma ranked search bound to the same revision/snapshot. Live replacement
and deletion revoked previous page/search/original access. Deterministic
tests covered transport retries, integrity and interruption.

Real LangExtract first-page smoke succeeded on both. It deliberately reports
incomplete job coverage: no full-document model run or Pass B model accuracy
was qualified, and no graph writes or accepted facts occurred. Exact slice
matches are anchoring, not fact certification. Partial pages are quarantined
from relationship input. The tender's two sketch labels are now on physical
page 6; the clipped cable object remains omitted and flagged partial.
Service-independent consumer tests: 58 passed, one optional LangExtract test
skipped in that test environment; actual LangExtract ran separately.

## Rollback and limits

Keep the selected RAG revision/snapshot and output manifest together if
pausing or rolling back. To stop the integration, stop KE API consumers,
retain their private JSON/JSONL, and explicitly select the prior reviewed
KE release if needed. RAG may leave its default-off API unconfigured; there
is no silent PDF parser fallback in the new client. Do not delete source
files, evidence bundles, previous outputs or graph data on rollback.
The newer API is current-revision only and has no historical backfill or
production authorization; use explicit isolated model URLs for evaluation.

No new SQL, direct Qdrant access from KE, deployment, or production changes.
