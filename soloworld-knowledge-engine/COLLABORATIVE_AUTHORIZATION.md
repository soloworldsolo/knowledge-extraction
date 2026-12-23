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

Configure one enrolled Keycloak issuer and the exact resource audience
for KE. For every active collaborative listener, set the exact HTTPS
`KE_OIDC_ISSUER` and `KE_OIDC_INTROSPECTION_URL` (the issuer plus
`/protocol/openid-connect/token/introspect`), an explicit
`KE_OIDC_AUDIENCE` matching `KE_OIDC_CLIENT_ID`, the backend
`KE_OIDC_CLIENT_SECRET` via protected process configuration, and the
distinct login-only `KE_OIDC_HUMAN_CLIENT_ID`. These are mandatory even
when guarded evidence admission is disabled. Never send human tokens or
introspection credentials to another origin or realm. KE verifies RFC 7662
active status, issuer, audience, subject, expiry, optional not-before,
Bearer token type, and the enrolled human client. No redirects or ambient
proxy. A trusted IdP introspection attribute `soloworld_role` must be
exactly `ADMINISTRATOR` to elevate or exact `USER` for ordinary access.
Absent, malformed or unknown roles are rejected. The IdP must prevent
user self-assignment of this attribute. A role request header or generic
claims cannot grant privilege. No token cache or manual per-app subject
roster exists. Health-only startup remains credential-free and does not
activate these routes or any extraction workload.

Identity and role provisioning/revocation remain in the common IdP under
its administrative controls. Neither app's review interface can create
IdP accounts or grant a user role. The service backend credential cannot
authenticate on human routes. Operator environment endpoints and
credentials are not mutable through the API. No browser cookies are
consumed. Files written by the earlier unpublished local-role prototype
are not accepted by the new state schema.

## Human API

All endpoints expect an OIDC Bearer token. Either role can read /v1/me,
current /v1/revisions and revision-pinned
/v1/revisions/{document}/{revision}/candidates?view=provisional|unresolved|approved.
Only ADMINISTRATOR can read /v1/admin/audit or review a current candidate at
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
identity-provider mutation from this branch.

The enrolled human client must be login-only and distinct from the KE
resource/introspection client. Do not mint service grants for the human
audience or configure direct password grants/token exchange on the
login-only client. RagPipeline evidence uses its separately scoped read
key. Actual provider, private-case and runtime acceptance remain separately
gated.

## Timing and manually confirmed names

Current revision rows expose `discovered_at`, `started_at` and
`completed_at` as UTC Unix seconds, and `engine_durations_ms` for
evidence input, extraction Pass A, relationship Pass B, report generation,
and total worker time. Total includes orchestration and current-revision
recheck; it is not model-only time. A failure without stage receipts only
shows its measured total. Older state has null timing fields; interrupted
work is not labeled complete.

Admins can record an explicit identity link with POST
`/v1/admin/revisions/{document}/{revision}/identity-links`.
Supply `left` and `right` (each exact candidate_id, candidate_version and
field, subject or object) and a `reason`. Both names must occur literally
as complete unique strings in their anchored quotations on eligible
current-revision candidates. Both USER and ADMINISTRATOR can read the
current links at the analogous non-admin GET route. Removed, stale,
rejected, merged or changed endpoints do not appear as current. The audit
retains the decision. A link does not change either claim, auto-merge a
graph, imply transitive resolution, or link different revisions.

Candidate records preserve Pass A's source-grounded model label
`knowledge_type` (for example named people/organizations, role, date,
event, FIR/case identifier or attributed statement) and Pass B's
`relationship` candidates (`pass: "B"` and subject/predicate/object).
Private output preserves separate provisional entity, claims, timeline,
and relationships JSON reports; those categories are not proof of recall,
correct role ownership, or actual identity. No unsupported mention is
automatically promoted, and this API makes no completeness claim.
