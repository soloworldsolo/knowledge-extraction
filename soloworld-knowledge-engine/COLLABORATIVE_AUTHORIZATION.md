# Collaborative Knowledge Extraction (feature branch)

This opt-in local service does not change existing RAG or KE CLI defaults.
Upload stays at RagPipeline. The sole backend key can read the configured
RagPipeline evidence API; it is never accepted on the human API. The worker
polls the authenticated evidence document list, serially claims at most one
unseen exact ready revision per tick, then delegates to the existing pinned
page ingestion and extraction pipeline. This is polling, not a webhook.
Interrupted/failed revisions are retained and not automatically replayed.
Default limits: 60-second polling, 64 pages, 2 MiB UTF-8 source, 120-second
per-model-call timeout, and one process-wide discovery lease. No SQL or
Neo4j writes. The independent service key remains protected and is not
included in output. Keep the backend process bound to loopback.

## Trusted installation inputs

The standard-library entry point `knowledge-engine-collaborative` requires
an operator-owned 0700 `KE_WORKSPACE` (or a new directory under an existing
parent), an explicit local inference address `KE_LOCAL_MODEL_URL`, a
specific `KE_LOCAL_MODEL`, and unprivileged `KE_COLLABORATIVE_PORT`.
Configure `RAG_EVIDENCE_ORIGIN` and `RAG_EVIDENCE_API_KEY` separately.
`KE_POLL_SECONDS` optionally sets the bounded interval.

Provision a fixed HTTPS `KE_OIDC_INTROSPECTION_URL` and configure trusted
`KE_OIDC_ISSUER`, `KE_OIDC_AUDIENCE`, `KE_OIDC_CLIENT_ID`, and
`KE_OIDC_CLIENT_SECRET` via the process secret environment. It verifies
RFC 7662 active status, issuer, audience, subject, expiry, optional
not-before, and optional Bearer token type. No redirects or ambient proxy.
The private mode-0600 `KE_AUTH_SUBJECTS_FILE` contains a bootstrap
subject-to-`USER` or `ADMINISTRATOR` JSON object. A token role claim or
request role header has no authority. KE writes its own local roles into
the durable workspace on first use. Admin role changes at the KE API are
**KE-only**, checked on each request, and do not alter RagPipeline's
separate operator-managed mapping. Cross-service provisioning/deprovisioning
must update both surfaces; no global account-management API exists here.
Operator environment endpoints and credentials are not mutable through
the API. No browser cookies are consumed.

## Human API

All endpoints expect an OIDC Bearer token. Either role can read /v1/me,
current /v1/revisions and revision-pinned
/v1/revisions/{document}/{revision}/candidates?view=provisional|unresolved|approved.
Only ADMINISTRATOR can read /v1/admin/audit, submit a role decision at
/v1/admin/users, or review a current candidate at
/v1/admin/revisions/{document}/{revision}/candidates/{candidate}/review.
Review requests require action, exact version and reason. Edit only adds a
display_title or review_note; it cannot change a factual assertion or source
anchor. Approve requires unique literal anchor and intact page coverage +
explicit admin judgment; it is not an automatic verification claim. Reject
is a terminal local decision. Merge records a link to a second current
anchored candidate in the same revision (both versions required); it does
not merge global entities or promote either candidate. Review and candidate
reads recheck the current RagPipeline document/revision/source/snapshot
tuple; removed or replaced material is not silently served as current.
Local files retain historical decisions and private artifacts for audit.
The audit accessor returns the newest 500 decisions. There is no distributed
transaction spanning RAG state and KE decisions.

Exact source snapshots and raw/model output remain in private per-revision
folders. Candidate views never expose raw traces. The 0600 locked JSON state
commits review and audit together; file-backed state is bounded to 32 MiB.
There is no remote deployment, shared production model access or global
role synchronization from this branch.
