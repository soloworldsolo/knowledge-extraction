# #196 socket-free handler-to-source-contract qualification

Dependent source test only, on exact Knowledge Extraction #196 producer
`9ae4564a58c3c89dcd8c4f16940ce241b63a8831`, tree
`fb7274552ec863113ce9c0b0dafd7d2067879826`. The generated source
contracts, incumbent application implementation and authority switches are
unchanged. Existing prior 108/108 model-free source checkpoint is historical;
this addition is a separate six-control direct comparison, not a re-run.

The exact source code of `collaborative_http.create_server` constructs its
existing nested Handler. During the new test, the listening server base
is replaced with an inert capture constructor; creation of a socket,
background thread, actual workspace, provider, evidence client and
introspection verifier is denied by test sentinels. The real handler's
`do_GET/do_POST`, dispatch, response serializer and stdlib response-header
methods operate on in-memory buffers. No HTTP client, HTTP parser, real
socket, endpoint, service startup, credentials, model, data, DB or actual KE
activation occurs. Requests contain no Authorization header and a sentinel
body denies any attempt to read it.

Six controls compare actual serialized JSON/media/length/no-store/nosniff/
WWW-Authenticate fields against the existing generated literal health/Error
schemas and stable operation IDs. All twelve active source pairs are
accounted for; read-only exposes one identical health operation ID and
denies the other eleven source pairs with 404 before body/authority/workspace.
Active no-provider fixture health remains "process-only"; the ten human
operations deny missing authentication with 401 and the disabled machine
lifecycle route returns 404, never proving positive access. Health aliases/
query/trailing slash/percent spelling and POST are denied in read-only.
Exactly twelve unique source pairs, not thirteen, even though health has
two profile-specific response shapes.

Actual new source-only observation: CPython 3.13.5 isolated stdlib,
32 exact source input blobs independently verified against the existing
source spec, active/read-only artifact SHA256 exact. The six named controls
executed from the exact in-memory test bytes (no workspace write):
**6/6 PASS**, 0.038 s, zero failures/skips, process exit 0.
Test source SHA256 `2d2a39d372c011cee65d6709a4afda5155da541f0e87dacf9da89dd312fa746a`. This is separate from previous Python
3.12.16 source checkpoint; hosted Python3.14 remains NOT_RUN. Source suite
has an additive exact six-name test discovery and no-skip gate in the
existing model-free workflow (no paid CI retry). No new Python dependency,
new service route, source-contract artifact or fake acceptance.

This is actual source handler dispatch/serialization in an inert fixture,
**not** an actual listener/HTTP parser, normative JSON Schema validation,
actual effective-profile installation, positive protected response fixture,
Keycloak authentication, live authorization or worker/model readiness.
Those gates remain pending. Do not increase executable Postman coverage.
