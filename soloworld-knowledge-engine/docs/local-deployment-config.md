# Explicit local Knowledge Extraction configuration

Companion to [Investigations #64](https://github.com/soloworldsolo/investigations/issues/64). Load scoped values from a local gitignored profile with mode 0600. The supplied `.env.example` contains no secrets and is not a runnable deployment profile. Keep existing protected credentials out of committed files, command-line arguments, browser and logs.

The standalone `run` and `smoke` commands now take the same `KE_LOCAL_MODEL` and `KE_LOCAL_MODEL_URL` settings as the collaborative launcher. Explicit `--model` and `--model-url` still override environment values. The model tag must be deliberately selected (for example the already installed Gemma tag); no fallback or download is triggered. Invalid or missing inference configuration fails before evidence access. Model-free commands do not require these settings.

The collaborative HTTP host is intentionally fixed to loopback for safety. Its port, workspace, evidence URL and OIDC values already come from the local profile. The collaborative model endpoint remains explicitly loopback-only under existing guard rules. Production data, network exposure, TLS, role custody and feature defaults do not change. Existing approved storage and workspace paths should be reused.

## Local dev readiness (no provider, poller, or workspace)

The existing application-first dev launcher can invoke
`from knowledge_engine.collaborative_http import main_read_only; raise SystemExit(main_read_only())`
with only an explicit `KE_COLLABORATIVE_PORT`. It needs neither OIDC
credentials nor a model, workspace, or polling configuration. The existing
verified external HTTPS relay continues to own TLS; this listener binds only
loopback. Keep scoped OIDC configuration only for ordinary collaborative
startup. Only exact `GET /health`
is served, as `{"status":"ok","mode":"read-only"}`; workspace reads,
writes, inference, lifecycle, and polling are not available in this mode.
Health confirms transport readiness, not a successful OIDC sign-in.
No provider or evidence client is initialized and no workspace is opened.
Ordinary collaborative startup exposes the same exact `GET /health` route with `{"status":"ok","mode":"active","scope":"process-only"}`. This is process liveness only, not identity, authorized case, evidence, storage or model readiness; it does not perform authority or provider checks. The isolated gate-off readiness check still requires `mode=read-only`. No protected route is made public.

## Active configuration validation and custody

Active `knowledge-engine-collaborative` startup validates the eight existing
ordinary switches as absent (unchanged `0`) or explicitly `0`/`1`; a misspelled,
empty or malformed value is a startup error, never an implicit disabled security
gate. Guarded admission still requires activation reconciliation. The existing
receipt lifecycle key must be distinct from the evidence and OIDC credentials
and is checked before workspace state is opened. Port and polling interval
(30–3600 seconds, default 60 when absent), explicit local inference model/origin,
scoped evidence and HTTPS issuer/introspection configuration are validated before
case-authority observation or workspace setup. Readiness-only startup remains
provider-free and consumes only its explicit port.

The eight ordinary switches retain their separate semantics: guarded evidence
admission, activation reconciliation, numeric fidelity, canonical anchor recovery,
extraction completeness, workspace catalogue, approved receipts, and guarded
receipt lifecycle. Do not retire any on the basis of source-only readiness. The
three experimental switches (durable extraction, evidence resolution, compact
evidence resolution) and the extraction-scope selector remain subject to their
existing disposable gates. See the exact existing qualification/review docs;
there is no automatic promotion here.

The workspace and CLI output paths are operator-supplied private locations.
Standalone `--output` requires an explicit canonical absolute path, without
symlinked ancestors/final directory, malformed spelling or controls. Parents
must exist; the final leaf may be new or an empty owner-owned 0700 directory.
CLI validates before constructing the evidence client or invoking a provider.
This path preflight supplements existing final-directory custody checks, not
FD-pinned protection against concurrent path replacement: the operator must
retain trusted filesystem custody throughout an authorized run.
Preserve owner-only 0700 directories, 0600 files and existing private-read checks.
Experimental durable root, case-authority CA and policy pins are separately
scoped; their fixed relative custody filenames are not deployment defaults and
must not be repointed. Ordinary OIDC/evidence HTTPS uses verified trust; the
actual deployed issuer and introspection origin/audience/client must be cleared
independently. The loopback-only collaborative listener/model path is intentional,
not an external deployment binding to widen. No database, native mount, Docker,
launchd, credential provisioning or service exposure changes occur here.

## Sanitized configuration inventory

Only deployment values enter the authoritative private actual/test profile;
Keycloak roles, groups, scope and realm policies stay server-side. Existing
launcher secret-file references may supply the following runtime credentials;
KE does not independently read or write a project's central profile. Optional
security switches retain their default-off behavior and must not be set to 1
without the applicable activation review.

| Setting | Used when | Meaning / custody |
|---|---|---|
| `KE_COLLABORATIVE_PORT` | readiness and active | explicit nonprivileged port, fixed loopback host |
| `KE_WORKSPACE` | active | explicit canonical absolute owner-private directory |
| `KE_POLL_SECONDS` | active | optional 30–3600 seconds, stock absent=60 |
| `RAG_EVIDENCE_ORIGIN` | authorized evidence consumer | explicit exact HTTPS or local-loopback HTTP origin, no path/query/fragment or embedded credentials |
| `RAG_EVIDENCE_API_KEY` | authorized legacy evidence consumer | protected key; no default, do not commit or include in command arguments |
| `KE_LOCAL_MODEL`, `KE_LOCAL_MODEL_URL` | model operation / active collaborative | explicit approved model tag and exact origin; collaborative requires explicit loopback HTTP; standalone permits verified HTTPS; no fallback |
| `KE_OIDC_ISSUER`, `KE_OIDC_INTROSPECTION_URL` | active | exact HTTPS issuer and exact issuer-relative introspection path |
| `KE_OIDC_AUDIENCE`, `KE_OIDC_CLIENT_ID`, `KE_OIDC_HUMAN_CLIENT_ID` | active | exact enrolled KE audience/client; distinct human BFF login client |
| `KE_OIDC_CLIENT_SECRET` | active | protected introspection secret; never a human password or another workload credential |
| `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE` | active HTTPS | approved external CA file; nonempty references must resolve identically; explicit erroneous trust denies rather than falling back |
| `SSLKEYLOGFILE` | protected process | prohibited from process birth; provider import/construction/request rejects configured key logging |
| `KE_GUARDED_LIFECYCLE_API_KEY` | approved guarded lifecycle | distinct protected service credential, not evidence/OIDC secret |
| `KE_GUARDED_EVIDENCE_ADMISSION`, `KE_RAG_ACTIVATION_RECONCILIATION`, `KE_GUARDED_RECEIPT_LIFECYCLE`, `KE_REVIEW_WORKSPACE_CATALOGUE`, `KE_APPROVED_CANDIDATE_RECEIPTS`, `KE_NUMERIC_EVIDENCE_FIDELITY`, `KE_CANONICAL_ANCHOR_RECOVERY`, `KE_EXTRACTION_COMPLETENESS` | active optional features | eight strict default-off security/qualification gates, not globally retired |
| `KE_EXPERIMENTAL_DURABLE_EXTRACTION`, `KE_EXPERIMENTAL_EVIDENCE_RESOLUTION`, `KE_EXPERIMENTAL_COMPACT_EVIDENCE_RESOLUTION` | disposable approved experiments | three strict default-off switches, dependency guarded |
| `KE_EXPERIMENTAL_DURABLE_ROOT`, `KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256`, `KE_EXPERIMENTAL_PARSER_SHA256` | durable experiment only | explicit existing private disposable root, exact approved runtime/parser pins |
| `KE_EXPERIMENTAL_EVIDENCE_RESOLUTION_POLICY_SHA256` | evidence-resolution policy only | optional independently approved policy pin, private fixed relative policy file |
| `KE_EXPERIMENTAL_EXTRACTION_SCOPE` | disposable case scope | explicit private-case only under durable authorization; absent shared does not authorize private case |
| `KE_EXPERIMENTAL_CASE_CA`, `KE_EXPERIMENTAL_CASE_CA_SHA256`, `KE_EXPERIMENTAL_CASE_AUTHORITY_ORIGIN` | private-case experiment only | protected exact CA bytes/pin, exact loopback HTTPS authority endpoint |
| `KE_EXPERIMENTAL_CASE_AUTHORITY_KEY`, `KE_EXPERIMENTAL_CASE_JOB_TOKEN` | private-case experiment only | distinct protected key and purpose-specific job token; no fallback to shared or query/index credentials |

Fixed loopback bind, request/response size ceilings, bounded retries, guarded
model and parser policy, fixed relative private custody files, and source
identity/authorization invariants are intentionally not arbitrary tuning
knobs. Explicit standalone `--timeout` remains bounded 1–600 seconds;
collaborative qualified stock timeout, context and concurrency stay pinned.
The OIDC introspection response guard uses the existing five-second socket
inactivity timeout plus monotonic late-result denial, not a hard socket
cancellation guarantee. See the source audit for exact active references and
retained limits. Actual protected profile admission, current authority
producer and native model/runtime evidence remain separate release gates.
