# ARCH-006: read-only KE approval and evidence receipt

Default off behind `KE_APPROVED_CANDIDATE_RECEIPTS=1`. This receipt is not admission, acceptance, an activation token, or an independent source-evidence authority. It does not write any candidate, review, publication or graph state.

`GET /v1/workspace/revisions/{document_id}/{revision_id}/candidates/{candidate_id}/approved-receipt?version=N` uses incumbent human OIDC and role checks. Caller identity is reverified before returning. An exact incumbent-mode result needs:

1. The ledger revision's source and canonical snapshot still agree with RAG authority.
2. The requested candidate and version currently have `approved` status and the existing eligible, exact-source-anchor condition.
3. The latest matching decision in the existing administrator-only audit is a unique approval for the same revision, candidate and version. Review sequence and timestamp are taken from that recorded decision; they are not inferred from the current requester. The reviewer is represented by a within-workspace SHA-256 subject pseudonym, not raw audit subject/reason or transferable proof of identity.
4. The active RAG binding and local approved snapshot remain unchanged at their final checks. These are bounded observations, not atomicity through HTTP delivery or a claim about uninterrupted activation.

Successful results carry the typed candidate/source tuple, audited approval metadata and exact page witness. The consumer must separately verify the RAG canonical original, revision, snapshot, page digest, eligibility, and unique literal at its recorded Unicode-codepoint offsets. It must never derive a revision from filenames, use this endpoint to authorize Investigations acceptance, or publish an edge. No positive guarded publication is implemented.

**Mandatory withholding:** when KE activation reconciliation is enabled, this API always returns HTTP 409 without reading or exposing existing approval/evidence, including a previous valid synthetic approval. A stale/rejected/provisional/wrong-version/malformed or unmatched receipt also returns a generic 409. If RAG or identity authority fails, no receipt is returned. Approval history is not lost. An incumbent-mode positive receipt is not qualification of same-byte re-enrollment continuity or the guarded lifecycle.
