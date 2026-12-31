# Offline canonical KE result adapter (#7 / #26 / #25)

The existing `knowledge_candidates.json` is a consolidated *eligible-only*
display export. Feeding it to the strict benchmark scorer drops duplicate,
quarantined and unsupported occurrences and biases the prediction
denominator. This narrow adapter preserves every raw pre-consolidation
Pass A/B occurrence (including malformed/quarantined/duplicate rows) and
maps exact canonical page UUID/UTF-8 witness coordinates to the already
reviewed #26 score format.

Inputs are the integrity-verified canonical #25 projection, exact raw candidate
list bytes with independently obtained SHA-256, and exact measured-run receipt
JSON bytes and SHA-256. The receipt must have schema KE_RAW_PRECONSOLIDATION_V2,
status COMPLETED, capture_stage before_any_dedup_or_eligibility_filter, one existing arm (semantic-only, deterministic-only,
combined), exact current publication scope (including integer point_count), candidate artifact digest/count,
measured wall_seconds and peak_rss_bytes, and explicit abstentions. A genuine
runner must supply this receipt before consolidation and independently record
the raw occurrence count/measurement. When the existing optional Pass A completeness
path suppresses duplicate chunk candidates, even ORDERED_A_COMMITTED may already
be deduplicated: neither that stage nor the consolidated display export suffices.
A genuine canonical runner must capture every raw occurrence before both internal
and display deduplication, or withhold the benchmark rather than claim the original
denominator. This source adapter does not create or
attest that run. NOT_RUN, FAILED, wrong scope, wrong pins and excessive
predictions are withheld, never silently converted into a successful zero
prediction result. Historical V1 receipts omitted the point count; they remain
historical nonqualifying evidence and are withheld rather than upgraded or
silently interpreted against a different publication. No real run is recreated.

Outputs are the existing #26 result/revisions/page-text shape plus a private
occurrence-to-scorer-ID mapping. UUIDv5 IDs are deterministic *benchmark-local*
identities keyed by receipt pin and raw occurrence ordinal; they are never
PostgreSQL document/revision/candidate IDs or execution authorization.
Duplicate occurrences therefore remain distinct rows for the one-to-one scorer.
The existing projector and candidate attribution verifier bind UTF-8 offsets;
source association digests use KE_CANONICAL_CANDIDATE_SOURCE_V2 framing with
all publication fields including point_count. Candidate producer IDs and literal
spans remain unchanged; historical association digests are not V2 proofs.
unbound, malformed, or partial-page rows are represented with empty evidence,
so they count as invalid predictions rather than disappearing. Exact anchor
integrity is explicitly not canonical eligibility, semantic support, or
accepted fact. No gold labels are read here. A page containing literal
form-feed cannot be serialized into the scorer's physical-page delimiter
format, so the adapter withholds rather than changing canonical bytes.

This is source/testing preparation only. No provider, network, DB, model,
private source, model output, or gold label has been accessed. The #25 current
authority/eligible canonical producer and delegated job proof are not yet
available, so the actual 13-page model run remains NOT_RUN. Use only the
independently pinned reference set matching exact canonical page bytes; do not
treat the historic #7 1,000-occurrence population and the separate 13-page
integration check as equivalent benchmark arms.

After separate approvals and source merges, use the existing #26 scorer,
not a new scorer or improvised labels. Store actual artifacts in protected
local custody, never in Git or public comments. Report strict/whitespace and
semantic adjudication separately, preserve all existing canonical authority
and workload gates.

## Benchmark-only raw occurrence capture placement

An explicit BenchmarkOccurrenceCapture keyword sink now exists for an enrolled
future benchmark runner; ordinary Pass A/B never construct it and CLI/server
startup do not expose an activation switch. It validates the complete exact
canonical page roster in an owner-private existing output directory. A captures
each constructed raw candidate immediately before optional completeness duplicate
suppression; B captures immediately before appending to the relationship output.
Serialization at capture time prevents later mutations/dedup from changing a
raw occurrence. Nothing is written by the sink (in-memory bounded JSON only). It captures
all constructed candidate occurrences before KE's duplicate suppression; it
does not observe any malformed provider rows suppressed inside the upstream
LangExtract parser. A separately verified runner must reconcile the exact raw
provider receipt/parse completeness before asserting the measured capture-stage
receipt or using these bytes. An explicit pipeline-completion artifact is not
by itself a claim that every model response row parsed.
Failed/partial/smoke, incomplete pass order/roster, scope drift, oversized capture
or unclassified attempted Pass B with completeness flag refuse the artifact,
never report a truncated complete result. The ordinary pipeline retains its
existing behavior, file set and provider call plan when the keyword is absent.

The existing legacy completeness parser still expects legacy 64hex document
and revision IDs. The synthetic mocked duplicate-capture test qualifies only
placement/denominator behavior, not actual canonical completeness/admission.
The full canonical producer, delegated job authority, exact page eligibility
and actual benchmark runner remain unavailable. Raw bytes may be handed to
the existing protected evidence writer and independently measured-run receipt
only after that runner rechecks authority; the sink itself does not create a
receipt, write a file, authorize or invoke a provider.

## Optional exact identity-roster coverage (#240)

The existing `tools/score_grounded_extraction.py` consumes the pinned reference
and the unchanged raw adapter result. To separately measure identity coverage,
the private reference may include an opt-in `roster` list. Each verified gold
fact must have exactly one roster row, with exactly four fields:

```json
{"gold_id":"fictional-fact-1","roster_id":"fictional-person-1","category":"advocate","aliases":["Zora","Z. Example"]}
```

Multiple gold facts may refer to the same explicitly curated identity on
different canonical pages; their category must agree. Aliases are whole
expected claim strings, not fuzzy matches, substrings or inferred names.
The existing gold attribution remains exact; the gold category is not a
predicted role classifier. Curate distinct role-qualified gold attribution
and exact expected statements for role evaluation. Every credited prediction
must still have a valid exact canonical page revision and UTF-8 witness that
belongs to that gold fact. Shared aliases that fit multiple distinct identities
on the same evidence/attribution are withheld. Multiple predictions for one
identity give at most one coverage credit; invalid/quarantined or ambiguous
rows stay in the raw prediction denominator. Fully witnessed means every
anchor of at least one matched gold fact, not every separately recorded
occurrence of that identity. Categories report reference coverage, not
predicted-category precision. Strict, whitespace and reviewed semantic
scores are unchanged and use the existing fact-level denominator.

No prediction, authority, or gold truth is inferred by this scorer. A roster
with only page numbers/names/roles is **not** exact-span gold. Before real
scoring, privately curate and independently pin the exact physical page
text hashes, literal quotes and character offsets, expected claims and
attributions, identity grouping and aliases; don't alter canonical bytes to
fit the gold labels. Keep private roster and model results outside Git.
The existing scorer CLI arguments and artifact pins are unchanged. Fictional
unit controls run with:

```sh
cd tools
python3 -B -m unittest -v test_score_grounded_extraction
```

## Closed canonical job packet wire (#240)

The new `verify_job_packet` source seam in `canonical_job_packet.py`
accepts the agreed V2 closed producer wire. Separate authenticated packet
and observe operations each identify the exact job UUID, attempt UUID and
fresh nonce; the packet response has the existing seven-field SQL45 source
packet, and the observe response has only metadata. The consumer compares
both to an independently expected immutable eleven-field V2 binding and
committed attempt/expiry, rejects mismatched or reused expected nonces, and
requires exact UTC six-digit fractional-second expiry and a supplied trusted
UTC clock observation before expiry. It reuses the existing complete
canonical page hash, order, UUID, snapshot and publication verifier. The
metadata-only observation cannot substitute itself for the packet.

The resulting object explicitly remains NOT_QUALIFIED_FOR_DISPATCH. The
pure parser does not issue a permit, attest authentication or require IAM
credentials. There is still no enrolled scoped runtime connector; a future
protected caller must independently verify full current authority and
commit/read responses before effects, not take binding, expiry, clock or
nonce from a client assertion. Two matching snapshots are not a guarantee
of wall-clock revocation order. No route, polling, workspace or provider
activation, retry or legacy hexadecimal digest fallback is exposed.

`BenchmarkOccurrenceCapture.prepare_canonical_job_packet` shares the already
reviewed integrity-only canonical page preparation, preserves each actual
native page revision UUID, and compares its publication back to the typed
job binding. The legacy Workspace/occurrence bundle still expects a single
legacy revision hash and must not accept this packet by fabricated digest.
The future durable handoff must support native page UUID scope and current
authority directly in the existing checkpoint/review lifecycle. Existing
read compatibility, stock A/B behavior and benchmark semantics are unchanged.


## Dispatch and transient capability characterization (#240)

The agreed separate dispatch metadata has exactly four keys: schema
`KE_PRIVATE_CANONICAL_DISPATCH_V2`, the existing V2 job binding, attemptId,
and leaseExpiresAt. The source-only `CanonicalDispatchFixture` checks this
against independently expected committed metadata; it accepts only an
explicit injected fictional transport and never opens an HTTP connection.
The future packet/observe request body has exact jobId, attemptId and a
separate fresh nonce for every operation. Its future protected transport must
authenticate the dedicated signed machine bearer and the exact scoped
capability header; a syntactically plausible bearer is not authentication,
and matching bytes are not a job grant.

The synthetic fixture keeps the bearer and lowercase-hex capability in
transient memory only, exposes no serialization, sanitizes external transport/clock errors outside the exception handlers
(without retaining their original exception chain), and drops its references on close (Python does not guarantee memory
erasure). No raw header, bearer or capability enters the checkpoint binding,
file receipt, exception message or log. No packet replay or retry is
performed: packet preparation occurs once, fresh metadata observation
must match the independently expected binding/attempt/expiry, and any
failed preparation or subsequent checkpoint observation closes the fixture.
The existing DurableExtraction checkpoint reconcile phases use only fresh
metadata observations; its actual stage file/commit/deny behavior is tested
with fictional values and no provider invocation. These fixture-only binding
and callback are not an enrolled runtime checkpoint, and intentionally do
not supply active model/config pins.

`require_enrolled_dispatch()` explicitly refuses real execution. There is
still no reviewed actual BFF protected machine endpoint or issuer/connector
enrollment. The future current independently committed claim readback,
dedicated signed machine identity, capability custody, exact native job
checkpoint and review persistence must be established separately before
any real model/provider stage. No human JWT reuse, shared fallback, legacy
digest or active Workspace registration is introduced.


## Dedicated machine verifier and reserved dispatch receiver (#240)

The receiver's machine-only namespace is reserved before legacy human
introspection or any Workspace/body handling. Requests to
`/internal/private-ke/v2/dispatch`, related private-machine paths, or
requests carrying `X-KE-Job-Capability` never fall through to human or shared
routes. The actual active-startup switch `KE_CANONICAL_MACHINE_DISPATCH` is
default OFF; trying to set it to 1 fails before the credential-bearing
clients, Workspace or provider are constructed. Read-only startup remains
health-only. There is no route which acknowledges a real dispatch yet.

The independent dedicated `MachineJwtVerifier` verifies real RS256 via
the optional PyJWT/cryptography dependencies, not hand-rolled signature
verification, human introspection, or caller assertions. Its independently
configured exact HTTPS loopback realm/subject/client/audience and CA SHA
must be enrolled separately. It obtains fresh bounded JWKS only at that
realm's fixed `/protocol/openid-connect/certs`, sends no credentials there,
uses pinned CA/hostname strict TLS1.3 with proxies/redirects disabled, and
does not follow token-provided key locations. Exactly one matching public
RSA signing key and fixed RS256 are used. The signed issuer, subject,
client/azp, singleton dedicated audience, payload Bearer type and valid
integer expiry/iat/nbf are checked; human role, wrong scope, alternate
algorithm, stale or forged token, duplicate/malformed JSON or keys are
withheld. The verified identity is not a job grant or proof of current
database membership. This verifier is deliberately not wired into an
active dispatch or generic authentication path.

The existing KE runtime does not have these dependencies. Optional
`machine-auth` declares exactly PyJWT 2.15.1, cryptography 51.0.1,
cffi 2.0.0, pycparser 3.0. All exact versions must be present before
constructing the verifier, with no automatic install or fallback.
The supplied `requirements-machine-auth-macos-arm64.txt` pins the four
official CPython 3.14 macOS ARM64 wheels; other target platforms need
their own independently reviewed wheel hashes. Qualification used only
a separate private scratch target with those exact published wheel hashes,
not the application runtime environment. Ordinary offline suite can skip
the optional signed-verifier tests when those libraries are absent;
that skip is not signed JWT qualification.

Synthetic optional tests use real RSA keys/signatures with the exact
libraries, current/foreign identity/time, signature/algorithm and key
negatives; one disposable TLS1.3 loopback JWKS server exercises the
actual fixed pinned-CA TLS1.3 client, wrong CA, a sequential TLS1.2-only
server refused before HTTP, wrong Content-Type and redirect refusal and
clean shutdown. The dedicated verifier now shares the actual optional
`ProtectedHttps` client with the fixed packet/observe POST paths. The former
urllib inactivity-only timeout was insufficient. Existing aiohttp 3.14.1
(`protected-transport` extra, separate from the four-wheel JOSE lock) uses
a single numeric loopback connection with the exact configured Host and TLS
certificate identity, TLS1.3 pinned CA, no DNS, proxies, redirects, cookies,
decompression or second connection attempt. A four-second monotonic
absolute request cancellation covers TCP, TLS handshake, headers and streamed
bounded body; connection abort is local cleanup, not an unbounded remote
shutdown handshake. A late result after cleanup is withheld. This is a
network deadline in an executing event loop, not a process scheduling
real-time guarantee. Header parser field/line/count caps and a 32 KiB
aggregate check, explicit length or chunk framing, per-operation byte caps,
wrong status/type and partial/oversized data withhold. Synthetic slow-drip
header/body and stalled TLS handshake controls shorten the same deadline,
observe denial and peer close; GET/POST disconnect cannot retry. No live
transport enrollment or provider admission follows from this test. Runtime
dependency closure must be separately qualified before enrollment (the
existing four-wheel JOSE lock does not claim to cover aiohttp). No actual Keycloak, private source,
machine credentials or provider/DB access. The initial combined test
run exposed two test-fixture failures because the old positive fixture
enabled every listed flag; the old affirmative flag roster was retained,
while the new not-qualified switch gets separate malformed and enabled
denial controls. No production guard was relaxed.

Remaining true activation requirements include independently enrolled
BFF sender and KE packet-machine profiles, exact committed scoped job
and native page UUID multi-job checkpoint/Workspace/review custody, shared
exact issuer/native extraction configuration digest, and end-to-end
verification using the dedicated protected transport. No legacy digest,
human credential, mocked transport or synthetic identity qualifies.


## Native UUID same-ledger synthetic Workspace (#240)

An explicitly prepared `NativeWorkspaceFixture`, bound to an already open
existing `DurableExtraction` checkpoint and the exact synthetic dispatch
observation callback, exercises the existing schema2 Workspace state and
audit. It cannot be constructed with legacy evidence, discovery, guard,
case or regional authority; it cannot be exposed by HTTP or polled. Reopen
without explicit exact native scope fails even if its native marker is
stripped. Native scope key is
`native-v2:<case UUID>:<document UUID>:<snapshot SHA>:<job UUID>:<attempt UUID>`
with the complete typed job binding, exact synthetic config/model pins
and canonical physical page UUID roster. It is not a synthetic legacy
revision hash. The Workspace writes the same locked state/audit, never a
second candidate or approval ledger.

The shared stock occurrence projection uses each actual physical page
revision UUID for native rows, explicitly revalidates raw stock IDs and
raw group/field/ordinal/character/UTF8 identity, and preserves every
occurrence and quarantined duplicate. The existing guarded run-scoped
candidate record function supplies review-local IDs; the original stock
ID remains unchanged in each private raw occurrence. The native fixture
requires complete captured stock A/B ordered stage pins including A raw
group digests and the checkpoint's B_OUTPUTS. A new NATIVE_FINAL_PREPARED
stage pins the exact full private frame, review projection, status and
durations under the existing checkpoint lineage, not an altered
Workspace self-hash. The existing Workspace FINAL_PREPARED CAS /
WORKSPACE_COMMITTED / ACK functions then commit, resume and rederive the
initial exact projection against the checkpoint pin, with a fresh
synthetic scope observation before commit/release. No parser or provider
is replayed during this recovery. All synthetic results remain incomplete
with provisional, fact-not-verified review rows and complete private
quarantine; there is no claim of full extraction.

The private fixture-only current review path uses existing candidate
version, display-edit/reject rules and existing state audit, with exact
synthetic reviewer identity and rederived initial evidence plus audit
history. It rejects stale versions, foreign identity, approve/merge,
legacy access and changed source/initial committed frame. It does not
provide a real review grant, accepted assertion receipt or graph
publication. A lease-bound machine capability is not sufficient for
actual independent human review after extraction. That requires separate
current real human/publication authorization and proper native receipt
integration. Coherent rollback of all local checkpoints and Workspace
storage is not independently detected by this fixture.

The synthetic test executes actual stock A/B using only fictional parser
responses, exact raw groups and existing DurableExtraction stage
operations: two physical UUID pages, four raw rows, three raw groups,
two provisional candidates, two repeated ambiguous unanchored rows
retained privately; exact Tamil character/UTF8 provenance. Independent
fresh fixture sessions reopen after FINAL_PREPARED and before ACK,
without parser replay, then edit/reject and reopen the same audit.
A changed persisted frame with a recomputed self-hash, and a changed
committed raw group, are withheld by the exact checkpoint pin; foreign
attempt, legacy reopen, HTTP and current revoked observation deny.
The initial macOS temporary /var path alias failed exact custody and was
corrected only by resolving the synthetic fixture path; guard unchanged.
No authentic provider or actual human/job/DB/graph authority is exercised.
