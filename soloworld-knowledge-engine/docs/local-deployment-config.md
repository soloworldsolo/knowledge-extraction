# Explicit local Knowledge Extraction configuration

Companion to [Investigations #64](https://github.com/soloworldsolo/investigations/issues/64). Load scoped values from a local gitignored profile with mode 0600. The supplied `.env.example` contains no secrets and is not a runnable deployment profile. Keep existing protected credentials out of committed files, command-line arguments, browser and logs.

The standalone `run` and `smoke` commands now take the same `KE_LOCAL_MODEL` and `KE_LOCAL_MODEL_URL` settings as the collaborative launcher. Explicit `--model` and `--model-url` still override environment values. The model tag must be deliberately selected (for example the already installed Gemma tag); no fallback or download is triggered. Invalid or missing inference configuration fails before evidence access. `run` and `smoke` also reject the existing forbidden `SSLKEYLOGFILE` configuration and malformed/conflicting explicit HTTPS model CA references (including unreadable or invalid CA content) before constructing an evidence client or opening the output path. An explicitly configured loopback HTTP model does not require a CA file. When no CA override is configured, the existing provider default verified trust remains unchanged. Model-free commands do not require or validate unrelated model settings. This is a configuration preflight, not a network handshake, certificate/endpoint attestation or a replacement for the provider's own transport validation; no flag or environment migration is required.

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
(30–3600 seconds, default 60 when absent), optional collaborative discovery
per-provider-call timeout (canonical integer 1–120 seconds, absent=120),
explicit local inference model/origin, scoped evidence and HTTPS issuer/introspection configuration are validated before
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
| `KE_DISCOVERY_TIMEOUT_SECONDS` | active | optional canonical 1–120 seconds per provider call; stock absent=120, may only shorten established budget; validated before credentials/clients |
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
collaborative configured timeout can only shorten the stock 120-second
per-provider-call budget. It is passed unchanged to both extraction passes;
it is not a total job, poll, authority or hard process-cancellation deadline.
Context and concurrency stay pinned. Existing provider/authority/recovery
guards and timeout failure behavior remain unchanged.
The OIDC introspection response guard uses the existing five-second socket
inactivity timeout plus monotonic late-result denial, not a hard socket
cancellation guarantee. See the source audit for exact active references and
retained limits. Actual protected profile admission, current authority
producer and native model/runtime evidence remain separate release gates.

## Explicit selected deployment profiles: prod, local, dev

This source contract accompanies the Investigations #64/#84 launcher work.
`SWI_PROFILE` and the selected private `.env.prod`, `.env.local` or `.env.dev`
file are **launcher-only** configuration; KE must not independently load a
second dotenv file, infer a profile from an endpoint, or reinterpret a profile
label as authorization. The launcher keeps the existing deployment security
classification and independently reviewed target identity separate from the
friendly profile name. Profiles use the same source/build process. A selected
profile is not proof of enrollment, runtime readiness or permission to execute
models.

| Selected profile | Target decision | KE behavior and remaining prerequisites |
|---|---|---|
| `local` | Existing real local `swi_investigations`, actual canonical realm and BFF, exact existing restricted target pins | Preserve the current authorized BFF-only pre-index boundary. The deterministic intake path does not invoke KE. Future KE activation requires the missing purpose-bound workload/database/eligible canonical evidence producer and exact profile authorization; never promote from a profile label. |
| `dev` | Existing real `soloworld_test`, its independently reviewed target identity and existing test realm | Product development should be functional with the same application and approved existing infrastructure once its exact role/session, certificate and profile authorization gates are independently qualified. Current legacy health-only compatibility is not functional KE acceptance. A specialized disposable restore remains a separate qualification environment, not a mandatory product database substitute or enrollment shortcut. |
| `prod` | Explicit independently reviewed deployment target; no default target, realm or identity assumed | Withhold unqualified runtime. Do not copy `local`/`dev` credentials or infer acceptance because infrastructure is shared. |

### One authoritative service allowlist

The existing central launcher owns filesystem custody and selects only the
reviewed profile's values. `KE_PROJECT` and `KE_PYTHON` are launcher source and
interpreter paths, `KE_HTTPS_ORIGIN` is the external verified endpoint, and
`KE_COLLABORATIVE_PORT` is its distinct KE loopback listener. The read-only
entrypoint accepts only its listener port (plus platform process necessities):
no Keycloak, CA, workspace, model or evidence credentials are needed for that
health route. The relay, not this health process, owns inbound HTTPS. No
additional KE environment loader or profile gate is required.

For a future authorized active KE service, keep the existing exact setting
contracts, forwarded by an explicit per-service allowlist rather than by the
parent process's complete environment:

| Configuration group | Existing KE runtime keys / launcher references | Required profile boundary |
|---|---|---|
| Human authentication | `KE_OIDC_ISSUER`, `KE_OIDC_INTROSPECTION_URL`, `KE_OIDC_AUDIENCE`, `KE_OIDC_CLIENT_ID`, `KE_OIDC_HUMAN_CLIENT_ID`; `KE_OIDC_CLIENT_SECRET_FILE` resolved by launcher into `KE_OIDC_CLIENT_SECRET` only for authorized active process | Exact HTTPS issuer and its introspection URL; audience equals resource client and differs from human BFF client; explicit role and enrolled human `azp`, no workload-as-human or alternate issuer fallback. |
| Evidence | `RAG_EVIDENCE_ORIGIN`, `RAG_EVIDENCE_API_KEY_FILE` resolved only into approved `RAG_EVIDENCE_API_KEY` | Exact same-profile approved RAG HTTPS origin; legacy shared evidence key is not a private-case authorization fallback. Current canonical KE producer and independent eligible source/workload proof remain missing. |
| Transport trust | launcher-protected CA reference, explicit `SSL_CERT_FILE` / `REQUESTS_CA_BUNDLE` / `CURL_CA_BUNDLE` referring to one verified file where needed | Each selected profile trusts the exact reviewed endpoint/issuer and CA reference; shared trust root or Keycloak server alone does not establish same realm/scope. Do not forward `SSLKEYLOGFILE`, proxy, ambient provider credentials or unrelated protected service secrets. |
| Workspace and results | `KE_WORKSPACE`, canonical absolute standalone CLI output only when explicitly authorized | Distinct selected-profile private directories, no symlink or alias to another profile's workspace/output, no evidence sharing simply because application/model source is shared. Existing ownership and mode checks remain. |
| Model and bounds | `KE_LOCAL_MODEL`, `KE_LOCAL_MODEL_URL`, optional `KE_POLL_SECONDS` and `KE_DISCOVERY_TIMEOUT_SECONDS`, existing reviewed artifact/model digest and execution constraints | Shared approved Ollama daemon and installed model bytes may be reused when independently bound; model name/origin explicit, no implicit provider/download, no shared workload authorization or result custody. Existing experimental parser/model pins are qualification-specific, not grants. |
| Existing guarded capabilities | eleven default-off boolean gates, distinct lifecycle key, experimental private-case/disposable scope and exact authority-specific proof | Do not activate a guard, workload or model by changing profile. Preserve independently reviewed current authority and credential separation. |

**Isolation is not a name comparison.** Sharing one Keycloak instance or CA
can be safe only with independently verified exact issuer/audience/client and
human `azp` per profile, source case authorization and existing workload
identity/SQL-session mapping. If two profiles use the same issuer, resource
client/audience and human client tuple, KE cannot distinguish their tokens from
those fields alone. Do not assert cross-profile denial in that case: require
independently approved distinct enrolled identities/authorization scope or keep
protected activation withheld. A new realm, client or database role is not
assumed or approved by this documentation. KE has no direct PostgreSQL or
vector-store connection; a shared PostgreSQL server/physical model store does
not supply source evidence eligibility or current case/job authority.

### Required verification before active integration

- The launcher selects exactly one owner-private profile and checks its
  reviewed target/issuer, component listener/relay origins, trust and artifact
  references, separate output paths, credential file custody, database identity
  and restricted role proofs. Wrong profile, missing settings, duplicate
  listener/path/credential aliases and unapproved target are denied without a
  fallback. The selected-file name is never permission to start a service.
- KE's existing exact issuer/audience/azp and scoped evidence/current case
  proofs must deny genuine other-profile issuer/audience/identity, stale
  authority, cross-case/document/revision, and malformed or unavailable
  observation. Prove the real independently bound workload-to-database
  identity and committed KE-purpose execution before any source release or
  extraction, rather than using query/indexing UUIDs or shared evidence keys.
- Verify workspace/output storage and authenticated source selection are not
  mixed when multiple profiles share approved executable/model bytes. Model,
  provider, PostgreSQL, Keycloak and vector data access are not exercised by
  profile-source or health-only checks. No experiment or benchmark activation
  is implied.

These are source-level integration requirements and retained security
invariants, not a report of actual config values or tested live profiles.
The separately reviewed launcher selection, current-purpose authorization,
artifact repinning and actual application acceptance remain distinct gates.

### Private-case timeout binding (configuration digest V2)

The active collaborative timeout is parsed by the same strict 1–120 second
configuration contract used in the private-case digest. Startup captures the
effective timeout, validates it against the current environment before private
binding/authority observation, and binds it to the checkpoint and both
extraction passes. Every checkpoint phase rechecks the captured value and
current configuration. Read-only and shared startup retain their existing
operational behavior.

The private-case configuration digest now includes
`configuration_protocol=KE_PRIVATE_CASE_EXTRACTION_CONFIG_V2` and the exact
effective integer timeout. Omitted and explicit canonical `120` are equal
within V2; other effective values are distinct. V1 used a literal 120 despite
allowing shorter calls. Therefore even a V1 default-looking digest cannot
establish its historical effective timeout. V1 bindings/checkpoints are
withheld, not reinterpreted, rewritten, replayed, or migrated. The authority
observe wire remains v1 with the existing opaque digest field; a future
independently qualified binding producer must issue and observe a fresh
authorized V2 digest for exact scope/configuration. No automatic rebinding,
new credential, workload permission, model execution or live activation is
authorized by this source correction. Existing private-case execution and
trust-binding qualification remain HOLD.
