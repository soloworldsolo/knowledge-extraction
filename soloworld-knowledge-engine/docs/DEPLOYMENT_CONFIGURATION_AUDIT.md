# Knowledge Extraction deployment configuration audit

Base: merged main `4dda57ce9a88258e8e0d722b4214b503cf35721c` (PR #23).
Scope: executable package under `src/knowledge_engine`, package entry points,
environment example, tracked startup/deployment files and integration consumers.
This inventory is source evidence, not a runtime qualification. Actual
pre-index acceptance stops at Ready for Indexing; no KE model, collaborative
worker, private-case evidence, or guarded publication is activated.

Classification: **D** deployment input; **P** protected secret/reference;
**S** security/protocol/qualified execution invariant; **F** fixture/history
only. Line references below are to this audit branch (module names relative to
`src/knowledge_engine/`, unless noted).

## Deployment inputs and boundaries

| Class | Source/line | Current input and replacement | Status |
|---|---|---|---|
| D | `collaborative_http.py:325–333,425–438`; `pyproject.toml:14–16` | Explicit `KE_COLLABORATIVE_PORT` (canonical decimal 1024–65535); no inferred port. `main_read_only()` takes only this variable and uses GET /health; actual launcher selects this entry rather than the active console script. | Externalized; no credentials, workspace, provider or authority initialized. |
| S | `collaborative_http.py:63–76,154–165,412–436` | Fixed listener 127.0.0.1; health mode accepts only exact GET /health, returns read-only marker; private routes absent and mixed caller configuration rejected. | Keep loopback invariant. External HTTPS bind, certificate and relay ports belong to Investigations local stack, not KE. |
| D | `collaborative_http.py:335–370`; `collaborative.py:155–172`; `pipeline.py:125–141` | `KE_WORKSPACE` active-only canonical absolute private directory. `KE_POLL_SECONDS` optional bounded decimal 30–3600 (stock 60). Active `KE_DISCOVERY_TIMEOUT_SECONDS` now optionally shortens the existing 120-second per-provider-call budget (canonical integer 1–120, absent=120); read-only does not consume it. The workspace path itself is never defaulted; owner 0700 storage remains required at use. | Corrected relative, control-character and noncanonical/symlink workspace admission in this branch. Use separate actual/test roots. |
| D | `cli.py:25–65`; `collaborative_http.py:379–394`; `evidence_client.py:76–110,179–234,246–283,344–365` | `RAG_EVIDENCE_ORIGIN` or standalone `--evidence-origin`. Explicit HTTPS (or loopback HTTP for isolated consumers). Active deployment must match the enrolled RAG HTTPS origin. | Externalized; no ambient endpoint, HTTP redirect or proxy fallback. |
| P | `cli.py:65`; `collaborative_http.py:391–392`; `evidence_client.py:94–105` | `RAG_EVIDENCE_API_KEY` (bounded printable string) protected; launcher reads its approved `RAG_EVIDENCE_API_KEY_FILE` only for an authorized active consumer. | Never include value in template, reports or browser bundle. No access in readiness mode. |
| D | `collaborative_http.py:381–395`; `collaborative_auth.py:28–76,97–129` | `KE_OIDC_ISSUER` exact HTTPS, `KE_OIDC_INTROSPECTION_URL` exact issuer + /protocol/openid-connect/token/introspect, `KE_OIDC_AUDIENCE` equal to `KE_OIDC_CLIENT_ID` and distinct `KE_OIDC_HUMAN_CLIENT_ID`. | Externalized and verified at every active listener startup by #23. No default issuer, realm, user/client ID or anonymous USER fallback. |
| P | `collaborative_http.py:393–395`; `collaborative_auth.py:59–86` | `KE_OIDC_CLIENT_SECRET` protected introspection-only secret, launcher file reference `KE_OIDC_CLIENT_SECRET_FILE`. | Active only. Never use administrative/user password, human session or other pipeline secret. |
| S | `collaborative_auth.py:76–129`; `collaborative_http.py:99–108` | Verified HTTPS via standard-library trust; exact active issuer/audience, bearer token, subject/expiry/nbf, enrolled human azp/client and explicit USER or ADMINISTRATOR; deny workload/password/token-exchange grants. No token cache. | Preserve TLS; deployment supplies scoped trust (e.g. validated CA reference via launcher-provided SSL_CERT_FILE). No KE redirect URI, logout endpoint, password flow, JWT signer or token issuance; BFF/Keycloak own those. Actual signed-token acceptance still gated. |
| D | `cli.py:16–24,43–47`; `pipeline.py:15–48`; `collaborative.py:1675–1693`; `collaborative_http.py:379–380` | `KE_LOCAL_MODEL` explicit label and `KE_LOCAL_MODEL_URL` explicit origin; standalone --model/--model-url and --timeout. Standalone accepts explicit HTTPS or loopback HTTP; active collaborative requires explicit loopback HTTP with port. | Externalized; no bundled model name, auto-download, cloud-provider fallback, or implicit URL. Actual approved model remains deployment-selected; no model invoked. |
| P | `collaborative_http.py:365–370` | `KE_GUARDED_LIFECYCLE_API_KEY` only if lifecycle switch explicitly enabled and guarded admission enabled; distinct from RAG evidence and OIDC secrets. Central config reference `KE_GUARDED_LIFECYCLE_API_KEY_FILE`. | Absent/unused in current pre-index profile. |
| S | `collaborative_http.py:313–347,388–415` | Eight active feature gates: `KE_GUARDED_EVIDENCE_ADMISSION`, `KE_RAG_ACTIVATION_RECONCILIATION`, `KE_NUMERIC_EVIDENCE_FIDELITY`, `KE_CANONICAL_ANCHOR_RECOVERY`, `KE_EXTRACTION_COMPLETENESS`, `KE_GUARDED_RECEIPT_LIFECYCLE`, `KE_REVIEW_WORKSPACE_CATALOGUE`, `KE_APPROVED_CANDIDATE_RECEIPTS` each strict 0/1 default 0. | Retain security/qualification controls and active dependencies; no promotion by flag retirement. |
| S/D | `experimental_authority.py:9–48,75–91,127–181,217–229` | Default-off `KE_EXPERIMENTAL_DURABLE_EXTRACTION`, `KE_EXPERIMENTAL_EVIDENCE_RESOLUTION`, `KE_EXPERIMENTAL_COMPACT_EVIDENCE_RESOLUTION`; durable root `KE_EXPERIMENTAL_DURABLE_ROOT`, exact `KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256`, `KE_EXPERIMENTAL_PARSER_SHA256`, optional `KE_EXPERIMENTAL_EVIDENCE_RESOLUTION_POLICY_SHA256`. Canonical root, private permit marker, exact child workspace/checkpoints and digest checks. | Existing disposable-only qualification contract; not actual settings. Pins/markers/codec hashes are security invariants, not hardcoded machine values. |
| S/D/P | `case_authority.py:31,129–180,187–216,281–307` | `KE_EXPERIMENTAL_EXTRACTION_SCOPE` shared default or private-case only with durable checkpoint. Private-only `KE_EXPERIMENTAL_CASE_CA`, `..._CA_SHA256`, `..._AUTHORITY_ORIGIN` (explicit loopback HTTPS), `..._AUTHORITY_KEY`, `..._JOB_TOKEN`, private `case-job-binding.json`. No fallback to shared if private-case variables exist. | Raw malformed origin check corrected in this branch before transport creation; credentials remain absent while gated. Exact CA trust/pin and distinct key/token kept. This is disposable authority only. V2 private-case configuration digest binds the shared parser's effective timeout and rejects every ambiguous legacy V1 digest. New independently authorized V2 binding/observation is required; no automatic old checkpoint reuse. |

No source file directly opens PostgreSQL, Qdrant or Neo4j; no driver dependency,
database name/schema, bind mount, Compose/launchd script, collection or role
credential exists in this KE repository's executable/deployment surface.
Evidence arrives from RAG's authorized immutable evidence API. Its GET routes
are /v1/evidence/documents, /documents/{document}/revisions/{revision} and
that revision's /pages (bounded paging); POST /v1/evidence/reconcile,
/activation-state and /search, and experimental GET
/v2/poppler-evidence/{case}/{document}/{revision}/ke-admission are exact
protocol paths, not deployment origins. Private-case authority POST
/internal/ke/case-authority/v1/observe is an explicit separately authenticated
protocol path. No direct fallback retrieval, database reads or collection
discovery from KE. Route inventory shared with #76; runtime authorization and
every enabled endpoint acceptance are separate.

## Retained execution and security limits (not machine-specific defaults)

| Class | Exact source/line | Constraint and rationale |
|---|---|---|
| S | `collaborative_http.py:34,40–60,80,111–130,258–309` | 16,384-byte JSON/token ceiling, bounded URL/query/page parameters, 10s request socket timeout, eight request slots, 16 request backlog, no poll thread in readiness; fixed protocol/resource guards. No increase merely to externalize a constant. |
| S | `collaborative_auth.py:79–96` | Introspection 5s, 32 KiB exact JSON cap, no redirects or proxy; fresh query for each human authorization. |
| S | `evidence_client.py:14–16,76,96–135,205–234,358–382` | Evidence timeout stock 20s (caller max 60), at most three GET attempts with bounded backoff for transient failure, POST one attempt; 33 MiB response/cumulative page cap, 32 KiB authority cap, up to 10,000 pages in explicit general evidence reader; search query <=10,000 chars, top-k 1–20 (stock 5), exact source hashes/offsets. No retry of POST by this evidence HTTP helper; no inference-provider retry claim. |
| S | `collaborative.py:33–39,1150–1175,1685–1709`; `case_authority.py:144–159` | Collaborative discovery stock 64 pages, 2 MiB text, 120s call; engine validates max 128 pages, 2 MiB, 300s. Exact private job configuration digest pins 64/2MiB/120 and langextract 1.7.2. State 32 MiB, 10,000 candidate limit, bounded roster 12/scan 12/witness reads 80. Preserve exact qualified settings; tuning is future reviewed scope, not global environment knobs. |
| S | `pipeline.py:26–30,249–256,297–310,402–409,451–460`; `cli.py:47`; `extraction_completeness.py:9–27` | Standalone timeout explicit CLI override within 1–600s, smoke 600/run 300; model call A context 2048, B 8192, chunk buffers 600/3000, temperature 0, think false, batch length/max_workers/extraction passes 1. Separate completeness caps page/response/rows at 250,000/65,536/256. No independently configured `num_predict`/output token cap or provider retry limit in these stock calls: do not claim one; pin/qualify effective provider behavior before future active model promotion rather than silently changing extraction behavior. |
| S | `case_authority.py:230–276`; `durable_extraction.py:22–145,218–263`; `collaborative.py:165–190,1150–1175` | 4s authority observation, 16KiB response, fresh nonce, exact job scope, separate token and key; one poll/discovery lease via process lock and owner-private file lock, immutable checkpoint/intention, exact durable recovery only. No automatic replay of uncertain model result; no direct production authorization ledger introduced. |
| S/P | `pipeline.py:110–166,169–220,263–270`; `collaborative.py:80–106,155–190`; `case_authority.py:309–335` | Output path explicit private root, owner 0700 directory, owner 0600 private-read files, no-follow file custody, atomic temp adjacent to target, private state/revision/candidate/audit files, no request-path logs, bounded aggregate metrics only. Raw extracted output is inside private workspace; future approved active launch must preserve restrictive umask and no raw evidence/credentials in logs or export. No machine-specific temp path, audit storage, or named user directory is compiled. |
| S | `evidence_resolution.py:8–15`; `regional_admission.py:19`; `regional_preparation.py:15–16`; `extraction_completeness.py:9–11` | Algorithmic work/match/page/output and wire-size ceilings; keep experimental paths dormant until specifically qualified. They do not designate a deployment host/model. |
| F | `pipeline.py:74–102`, `tests/`, `data/`, `outputs/`, existing research and milestone docs | Synthetic prompt fixtures, mock URLs, fixture model labels, historical benchmark paths, receipts and expected identities are not runtime defaults. No deletion/recomputation of accepted evidence. |

## Environment ownership and isolation

The centralized Investigations launcher and its protected **actual/test**
profiles own URLs, ports, issuer, exact TLS trust reference, model selection and
distinct protected credential references. Do not copy any deployed value here
or mutate the frozen realm. Keep actual and test issuer, audiences, subject
bindings, service credentials, workspace, ports, CA/trust profile and
deployment artifact closure distinct. KE active startup does not infer its
environment from successful authentication; the launcher enrolls the exact
authorized issuer/clients, and verifier refuses alternate issuer/audience.
Never combine a test issuer with an actual evidence origin; the consolidated
launcher validates the environment and the current pre-index entry has no
authority client at all. Active credentials are not opened for the health-only
entry; explicit active path requires separate approval. Retain standard
certificate verification; do not use insecure flags, proxy ambient
credentials or global test-CA trust.

Sanitized readiness environment (per profile, actual values supplied from
central private configuration):

    KE_COLLABORATIVE_PORT=<profile-specific-port>

Active-only documented shape, not a command to activate:

    KE_WORKSPACE=<canonical-absolute-private-workspace>
    KE_POLL_SECONDS=60
    KE_DISCOVERY_TIMEOUT_SECONDS=120
    KE_LOCAL_MODEL=<approved-model-label>
    KE_LOCAL_MODEL_URL=<explicit-loopback-http-origin-and-port>
    RAG_EVIDENCE_ORIGIN=<approved-rag-https-origin>
    KE_OIDC_ISSUER=<enrolled-https-issuer>
    KE_OIDC_INTROSPECTION_URL=<same-issuer>/protocol/openid-connect/token/introspect
    KE_OIDC_AUDIENCE=<enrolled-ke-resource-client>
    KE_OIDC_CLIENT_ID=<same-ke-resource-client>
    KE_OIDC_HUMAN_CLIENT_ID=<enrolled-distinct-login-only-client>

The central launcher resolves protected RAG/KE secret-file references into
the corresponding active process environment only after approval. No raw
secret assignments in tracked examples. Private-case variables are deliberately
absent, **not present as empty values** in shared mode. Explicit experimental
gates remain off. No duplicate source defaults or automatic provider fallback.

This follow-up changes only malformed workspace/origin preflight validation and
tests. It does not modify accepted provider/prompt/parser hashes, resource
limits, Keycloak realm, service or workload gates, models, database, RAG
storage, or actual/test configuration. Runtime API acceptance, inference
dependency closure and live evidence admission remain separately unqualified.

## Exact transport authority correction

Configuration must also reject backslashes anywhere in a URL and percent
escapes in its authority, including encoded DNS host characters and scoped IPv6
zone syntax. URI parsers and HTTP provider libraries can interpret those forms
differently: a configuration-only reproduction with Python urllib and the
installed requests library showed an escaped authority normalizing to another
hostname and a backslash authority normalizing into a URL path. No request was
sent. Shared evidence, model, OIDC introspection/issuer and private case proof
clients now enforce the same unambiguous authority predicate while retaining
their existing scheme, HTTPS/loopback, port, path, TLS and credential rules.
Use plain DNS, IPv4, or ordinary bracketed IPv6; if necessary, use an explicitly
configured ordinary TLS hostname rather than percent-encoding a host.

## Pinned model transport proposal

The installed LangExtract 1.7.2 Ollama provider delegates to module-level
requests.post: defaults allow proxy/netrc environment discovery and redirect
following. Its normal factory also resolves a provider from the model name and
can inject ambient cloud API keys based on that name. KE stock Pass A/B,
completeness and durable checkpoint provider setup must share one explicit
OllamaLanguageModel selection with api_key=None, existing local model/URL
configuration and exact expected response model; no provider/model fallback.

The per-instance transport creates a fresh Requests Session for each POST,
trust_env=False, allow_redirects=False, response-hook refusal before Requests
can consume a redirect body to prepare a next request, explicit proxy-free
settings, immutable origin/model paths (only Ollama /api/generate or /api/chat)
and no auth-bearing headers. TLS verification is never disabled: configured
REQUESTS_CA_BUNDLE, CURL_CA_BUNDLE or existing launcher SSL_CERT_FILE retains
explicit trust for HTTPS; multiple nonempty settings must resolve to the same
absolute existing CA file. Conflicting or invalid references fail closed, never
silently replace the intended CA. Absent a configured file, Requests uses its
verified default CA bundle. The approved launcher remains responsible for CA
file custody/pins; a valid path alone does not prove this trust enrollment.
This does not make a global trust change or alter actual environment files.

The existing provider timeout bounds connect/read; monotonic checks additionally
withhold a late response before body parsing/release. Streaming is bounded by
the existing durable checkpoint 32 MiB size ceiling, identity content encoding,
and validated JSON/terminal exact model; no extra provider retry. This is not
a claim of an absolute asynchronous socket cancellation watchdog. Protected
native supervision and actual loaded-model acceptance remain separate gates.

Synthetic adapter tests use no model/network. A real installed library factory
construction and mocked adapter test confirm the exact class selection and
redirect-body refusal; actual provider readiness remains unqualified.

### Reviewed-draft delta: explicit shared TLS trust

Stacked on #28, this source-only correction consolidates the same CA-file
resolver across HTTPS evidence, OIDC introspection and the scoped Ollama
transport. `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE` and `CURL_CA_BUNDLE`, when
nonempty, must resolve to one existing absolute file. Invalid or conflicting
explicit files are rejected; the stdlib clients load the file explicitly
without adding default CA directories/trust. With no file configured, existing
verified system trust (stdlib) or verified Requests default trust (Ollama)
remains the compatibility policy, not an insecure fallback after a rejected
file. Active actual/test launch profiles must provide their independently
verified protected CA reference; source does not attest file custody or the
loaded deployment trust. The experimental private-case authority continues to
load only its independently SHA-256-pinned CA bytes, never a general bundle.

Explicit stdlib `PROTOCOL_TLS_CLIENT` contexts retain certificate and hostname
verification, including the standard Python 3.13+ strict X.509/partial-chain
flags, without opening `SSLKEYLOGFILE`. The Ollama provider path rejects
ambient nonempty `SSLKEYLOGFILE` before import/construction and again before a
request; the approved protected launcher must keep that variable absent from
process birth (including already-imported libraries). No global environment
mutation, certificate verification bypass, trust-store mutation, or key
material logging. Loopback HTTP evidence and read-only health startup do not
need these HTTPS CA files or credentials. Existing process/deadline/case
security fences and all workload activation holds remain unchanged.

Tests are synthetic/no-network. Actual TLS trust, protected process environment,
CA file custody, model admission and current private-case evidence authority
remain independent prerequisites; no actual or restored workload was run.

### Reviewed-draft delta: exact introspection response and release deadline

The existing five-second urllib socket inactivity timeout remains unchanged.
The approved URL (no redirects/proxy), HTTP 200, single JSON media type and
identity content encoding are required; optional Content-Length must match
bounded bytes and duplicate or oversized lengths are rejected. Raw response
reads use a bounded incremental `read1` loop with checks before/after each
read, and strict UTF-8 JSON (no BOM, duplicate keys, nonfinite values or implicit
UTF-16/32). An elapsed monotonic five-second window, including parsing, transport
closure and final expiry check, withholds authorization. This is **late-result
rejection, not independent hard wall-clock socket cancellation**: a stalled or
trickling stdlib transport may still occupy its request slot until it returns or
its inactivity timeout fires. Protected process supervision and verified
runtime deployment remain prerequisites; no real Keycloak calls were made.

## Active evidence transport configuration correction (#64)

The active collaborative listener previously reused the generic EvidenceClient
origin parser and therefore accepted explicit plaintext loopback RAG endpoints.
That compatibility is deliberately retained for standalone and disposable
direct consumers only, not for the credential-bearing active service. Active
startup now validates the configured `RAG_EVIDENCE_ORIGIN` as HTTPS before
workspace resolution, checkpoint and credential/client construction, and
passes that same validated string to both measured and ordinary evidence
clients. Both paths use the same strict origin parser as the standalone
consumer; no scheme or provider fallback, no new environment setting.

The centralized Investigations profile must still supply the separately
approved exact RAG HTTPS origin and matching TLS trust. This source guard
does not establish deployment identity, actual audience/case authority or
permit a workload. Existing no-proxy, no-redirect, certificate/hostname,
credential, evidence revision, response bounds and guarded runtime switches
are unchanged. Health-only startup does not consume or require the evidence
origin or credentials. The legacy direct test fixture is still usable without
a TLS dependency, but the active service no longer accepts it. No service
startup, real credentials, model/provider call or environment modification
is needed for the synthetic preflight regression.
