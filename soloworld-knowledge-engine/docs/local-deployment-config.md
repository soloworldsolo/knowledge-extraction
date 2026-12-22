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
Preserve owner-only 0700 directories, 0600 files and existing private-read checks.
Experimental durable root, case-authority CA and policy pins are separately
scoped; their fixed relative custody filenames are not deployment defaults and
must not be repointed. Ordinary OIDC/evidence HTTPS uses verified trust; the
actual deployed issuer and introspection origin/audience/client must be cleared
independently. The loopback-only collaborative listener/model path is intentional,
not an external deployment binding to widen. No database, native mount, Docker,
launchd, credential provisioning or service exposure changes occur here.
