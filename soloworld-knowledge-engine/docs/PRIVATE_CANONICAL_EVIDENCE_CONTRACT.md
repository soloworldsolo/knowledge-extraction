# Protected canonical evidence projection — source contract only

KE and RAG retain existing shared and protected execution lanes, without enabling or
altering either. The private RAG enrolled OWNER API excludes the shared evidence
router. Its existing 15f PostgreSQL reader returns a current publication manifest,
not whole-page text or a delegated extraction job. Search invokes separate protected
query authorization and native embedding and is not an evidence reader.

The independent KE validator verifies the RAG-side proposed inert projection:
- exact current 15f manifest before and after canonical packet read, including case,
  document, index job, source/native packet/snapshot/selection/point set/receipt
  digests, route generation and point count;
- UUID document and per-page revision identifiers, contiguous physical pages, exact
  UTF-8 SHA-256, existing SW-PG-PAGES-v1 digest; code-point and UTF-8 span offsets
  independently verified without replacing canonical UUIDs with legacy 64hex IDs;
- existing guarded KE 32-page/2 MiB inference bounds and exact RAG 65,536-byte per-page bound, no truncation or broadened
  limits. This integrity projection is explicitly not admission, redaction review,
  PDF completeness, live authorization, provider permission or acceptance.

Strict wire entrypoint additionally rejects duplicate keys at all nesting
levels, malformed UTF-8/JSON, floats/nonfinite values and bodies beyond the
existing 4096-byte 15f descriptor bound or the packet's 6×2 MiB worst-case JSON
text escaping plus exact 32-page framing. This prepares a transport boundary
without opening a route or asserting producer identity.

This module is intentionally not mounted or imported by startup. The legacy
EvidenceClient still expects global X-API-Key catalogue paths and a 64hex revision
identifier; do not route a private case through it. CaseAuthorityGate.observe
expects legacy guarded_original_id/guarded_activation_lineage and a current
nonce-bound binding response from /internal/ke/case-authority/v1/observe, absent in
the approved producer. Do not synthesize these identities using UUIDs or a digest,
and do not feed this projection into existing legacy checkpoints or model calls.

The canonical candidate source mapper now binds existing Pass A/B raw candidate
output to exact UUID page and publication provenance, using the current
pipeline's unique-literal validation and both offset systems. Its deterministic
attribution digest is a replay/matching aid only, not a permit or substitute for
an authenticated current job. The mapper also recomputes the existing raw
Pass A/B row ID with the original blank-ID JSON framing; a copied candidate
ID from a changed attribution or relationship is withheld. A valid ID only
establishes producer-row consistency, not a signature or semantic proof.
It does not trust model anchor offsets or create
a legacy revision ID, accept a fact, persist an output or execute inference.

Remaining implementation dependency:
1. Existing PostgreSQL case authorization must issue/observe an exact delegated
   human one-job scope (actor/issuer/subject, case/document/revision snapshot and
   index publication, identity/enrollment/recovery epochs, extraction config,
   expiry). No query UUID spend or shared evidence key substitutes for it.
2. Existing canonical evidence authority must provide current and eligible
   physical-page revisions with exact verified bytes, source provenance and
   redaction/completeness policy; existing RAG protected storage verification
   independently confirms publication identity. Bind observations before and
   after the release to the exact same job scope and nonce; no cache/replay.
3. Adapt KE's pipeline/candidates/durable checkpoints to preserve explicit
   canonical UUID and page revision provenance rather than legacy replacements.
   Every extraction/commit/recovery/release requires fresh scope and eligibility,
   bounded one-job execution with no retry of uncertain inference.
4. Verify real authenticated positive and negative producer contracts: wrong
   issuer/audience/workload, crossed case, modified/stale revision/publication,
   withdrawn and revoke/regrant authority, missing or ineligible page, mismatched
   span offsets/digest, expired or replayed proof. No provider call on denial.
   Then a separately approved isolated one-document model acceptance. Static
   integrity tests alone cannot demonstrate any of this.

No new endpoint, grant, ledger, account, model call or production activation is
included here. Keep KE health-only startup until producer and job scope are verified.

### Necessary publication cardinality relation

The protected canonical page-anchored chunker emits at least one segment for
every nonempty physical page. Consequently an independently observed complete
publication descriptor cannot have `pointCount < len(pages)` for a verified
nonempty page roster. The consumer now rejects that internally inconsistent
projection even if its before/after metadata and page snapshot digests match.
More than one point per page is valid and expected; do not require equality
or fix the count to 17. Keep the existing 512 wire descriptor ceiling and
32-page/65,536-byte-per-page/2MiB whole text bounds. This does not change
native execution limits, independently prove materialized point identity,
or authorize evidence admission, storage verification, extraction or release.
The exact typed KE-purpose workload/database/observer mapping and independent
eligibility source remain HOLD; no route or grant is implemented.


## Closed protected dispatch admission source successor

The separately configured typed protected mode of the existing collaborative
HTTP server exposes exactly the BFF v2 dispatch POST and a liveness-only
health route over isolated loopback TLS1.3. Existing default read-only and
legacy Workspace routes are unchanged; the usual CLI still rejects
`KE_CANONICAL_MACHINE_DISPATCH=1` until actual owner enrollment and the
native worker are composed. The admission mode cannot be combined with
legacy human Workspace, polling or approved receipt APIs.

The protected receiver independently verifies the fixed BFF sender JWT and
uses a separately configured KE client-credential grant (fixed pinned
issuer token endpoint and independently signed KE JWT; never forwards the
sender bearer). It validates exact dispatch/publication/config/lease, creates
one exclusive durable nonsecret job intent before packet consumption, fetches
the one exact packet and fresh nonce-bound observe via the existing protected
transport, and uses the existing native DurableExtraction binding and immutable
EVIDENCE_BOUND/DISPATCH_ADMITTED stages before returning the four-field 202 ACK.
All acknowledgement activity is within a 3.5-second monotonic receiver budget;
each outbound call is capped by the remaining deadline. The job's own current
lease and machine scope govern a subsequent single in-memory handoff. A
duplicate, uncertain packet, interrupted or expired admission retains its
intent without automatic dispatch, replay, secret persistence or fallback.
The source handoff does not execute inference, expose native candidate
review, publish assertions, or claim completion. Actual worker scheduling,
enrollment, supported model and canonical human review/publication remain
separate prerequisites.

Actual isolated source qualification at `5e91d06929002865d8d4d0d59be199ebb0fc1646`
used existing pinned PyJWT/cryptography and aiohttp3.14.1 with real synthetic
RS256 and loopback TLS issuer/BFF/receiver servers. Exact authenticated grant,
one packet, independent observe, durable ACK-before-handoff, wrong sender,
malformed capability, stale observation, interrupted/slow observation and
duplicate/no replay controls passed. Existing 15 named unittest groups:
147 tests total, 146 passed, one optional LangExtract-dependent native
provider test skipped. Prior focused actual TLS test 1/1 passed.
Full aggregate log SHA-256 `c19aa9eb43bbe6095df96c3bc274f3942a0924801375749ddcd51f45dc3edbd8`;
focused log SHA-256 `faf653375f311b3f4d0692c03e1c5461b9d9a91f8a4573cf02b468e1979295bd`.
No actual credential, protected model, database, live document or production
activation was used.


Independent review additionally required the receiver deadline to start at
socket acceptance, not after TLS and header parsing. The exact correction
`7afd8b0cfe1cefb61e9b9f0ec6010afafed48a24` applies that same monotonic
budget to accepted TLS handshake, each header/body read, authenticated
admission and ACK. Real synthetic loopback controls confirmed an incomplete
TCP/TLS handshake and dripped HTTPS request header both expire, a third
valid HTTPS health connection remains available, and a subsequent full
admission succeeds with unchanged stale/interrupted/no-replay controls.
Actual corrected focused test 1/1 and all 15 named relevant unittest
groups: 147 total, 146 passed, one expected optional LangExtract-dependent
provider test skipped. Actual TLS tests did not skip. Corrected focused
log SHA-256 `9c86bfcee1b3bddcfac8fd8a54ca90c7da090ed571b4b1a8991ee18ea754edb7`;
full relevant log SHA-256 `79cafb59b49acdb15025906bab34df9adc7a1022912914e6037d846ec0a3ce67`.
The earlier receipts are retained; no provider or actual runtime enrollment
was inferred from any of these tests.


Ordinary source review also identified a race between completed durable
admission and the handler's final pre-ACK budget check. Pending handoffs now
remain unavailable to the worker until the exact same job/attempt and
deadline are revalidated by the handler. An expiry before ACK starts closes
and withdraws the pending handoff, preserving the durable no-replay intent.
A lost/partial ACK after authorized start remains ambiguous and never
replayed. The actual synthetic TLS fixture forces that interleaving,
observes HTTP 503 and durable intent, and proves take/duplicate denial.

The corrected focused test (source `815dbca0cce9d5fbf2f785b27a6c57db6c14dd79`)
passed; log SHA-256
`a3de04403565ce6478e91b7ac06d38462ce2cbce674310536600f88c64f875ca`.
Its first full relevant run retained a genuinely failing existing
signed-token test when the +31-second iat negative crossed a wall-clock
second and became +30, the allowed policy boundary. Full failed log
SHA-256 `27736b18af7738b6737675c2f74f10d156d8423104486bed7c9f73e93bc05ca0`.
No production validation was weakened: the test clock was made exact.
At final source `8030137a02e253d8b4d4ce7253dd276c5f024225` the affected
33-test group passed in full, including the actual TLS P2 interleaving and
frozen negative. Log SHA-256
`7839a1be0429d0f8dd79a58cba53d84e58fe47ad88a34377cb1acaa0a4549826`.
The other 14 unchanged groups previously passed (one optional
LangExtract-dependent test skipped). Combined current applicable evidence:
147 tests, 146 passed, one expected optional skip. Intermittent asyncio
transport-finalization ResourceWarnings appeared in both earlier and final
TLS fixture logs; the fixture server threads and owned listeners terminated
and the stalled peer closure control passed. This does not establish zero
transport warnings or a persistent production leak. No speculative manual
socket lifecycle change accompanies the P2 fix.

### Explicit native worker composition (default off)

The protected admission handoff may now be taken by the exact typed
CanonicalNativeWorker. Its per-job durable checkpoint is kept beneath the
exclusive job workspace. The worker validates the bound native configuration,
reopens the existing admitted checkpoint and uses the incumbent Pass A/Pass B
capture and provisional Workspace ledger. It checks the current native
authority and the externally provided runtime witness before each provider
dispatch, including sufficient remaining lease for the configured timeout.
An interrupted or withheld job is not replayed, and the transient handoff
is always released. This neither accepts facts nor exposes a protected
human-review or graph-publication route.

The runtime witness callback is a prerequisite, not an enrolled owner
attester. The normal launcher remains unarmed. Provider timeout may be
inactivity-based; this does not establish a total provider-completion
deadline. Late or stale outcomes remain withheld.

At source a9f9313f33a68d42200ebf99f7c2e2c6c8984287 (current receiver main
312197f912d2b15df93702a36be47b08a980fce9), the actual fictional loopback
TLS admission plus worker regression passed 1/1; all 15 relevant existing
unittest groups passed 146/147, with one expected optional
LangExtract-dependent test skipped. The worker regression uses explicitly
synthetic stock extraction outputs through the existing A/B pipeline and
provisional ledger; actual model, runtime attestation and real extraction
quality were not tested. The existing intermittent asyncio ResourceWarning
also occurred. Focused log SHA-256
add20ec7599b0cde7396d68e42fdcea1447a871e1e1f3f4384e50cacb5ff9784;
full relevant log SHA-256
139349b5bc226484818478812317df1ec010bddeafa9f2ee69e95d2ff675ace9.


### Closed pending-literal wire compatibility

The pure `pending_native_literal_proposals` adapter recomputes the existing
complete admitted-native final private frame against the supplied exact
current binding, validated selected page roster and stock A/B occurrence
association. It derives only the seventeen fields of Investigations SQL50
(`50_ke_closed_pending_result.review.sql`, SHA-256
`dff87e830a16477c48d857b5142b92762cceb3ca1ead9ce39698568d7b70e366`),
with its reviewed literal categories, counts, duplicate and quote bounds.
The original native output remains unchanged. No relation or accepted fact
is represented by this projection.

The adapter is not an enrollment or result verifier. An independently
enrolled result-purpose verifier must first prove the original sealed
checkpoint/admission custody and independently current exact job binding;
SQL50 remains NOLOGIN-owner-only, with independent SQL readback and
authority checks required. There is no machine invocation, new route,
grant, automatic review or graph publication. The ordinary launcher
remains disabled.

### Internal acknowledged native final custody

The existing live `NativeAdmittedWorkspace` can internally derive a
`KE_NATIVE_FINAL_CUSTODY_V1` digest of the exact binding, ordered stage
record bytes (both admission and stock branches, including per-page B
input plans), and acknowledged committed Workspace item. The existing
private checkpoint lock and live packet/lease/runtime checks are required
before and after the read. The stage payloads must match the admitted
canonical pages, observed stock association, original A/B plan and output,
and the recomputed sealed final. Prepared-only, ACK-pending, modified,
missing or stale material is withheld. The digest alone is not independently
verified result-purpose authority or proof of stock model accuracy. It is
available only internally while the current admission remains open; file-only
reopening after worker finish is not supported. No public method, result
transport, default worker behavior, grant or graph publication is added.

### Internal pending final result material

The explicit private worker opt-in captures one bounded canonical-encoded
`KE_NATIVE_PENDING_RESULT_MATERIAL_V1` object before the existing admission
closes. The default worker continues to return only its prior status.
The immutable bytes are reconstructed under the same active Workspace and
checkpoint locks, bind the exact job/attempt/lease and currently verified
machine identity metadata, the existing custody digest, full admission
and final-prepared stage-record byte digests, and the independently
recomputed pending-only literal proposal list. Current scope is observed
again after the entire material is formed. No bearer, capability, result
nonce, SQL authorization, or result digest is included. Failure, stale
scope, or missing/tampered evidence yields no material; the job is not
replayed. The material itself does not confer RESULT-purpose authority.

There is no result endpoint, persistence or network export in this slice.
A future separate authenticated RESULT exchange must bind the exact bytes
and independently fresh nonce to enrolled result-purpose workload and
sender authority, recheck current job scope, independently verify custody,
and invoke SQL51's closed issuer/consume/observe sequence. Packet/observe
bearer/capability may not be retained, reused or widened for that purpose.
No graph acceptance or live runtime activation occurs.


### Explicit private RESULT pull configuration

The existing isolated TLS 1.3 dispatch listener can optionally be composed
with a separate verified RESULT pull sender and fresh RESULT response grant.
They retain the exact existing BFF/KE issuer, subject and client identities,
but require distinct singleton signed audiences from both packet and dispatch
profiles and from each other. The ordinary launcher has no such enrollment.
The existing issuer token endpoint is unchanged; only the standard OAuth
scope parameter selects ke-result-pull or ke-result-response. The verifier
requires the exact signed scope and singleton audience. Keycloak 26.8.2
supports requested scopes in its client-credentials grant; actual optional
client scope/audience enrollment must be independently verified before use.
No new account or actual issuer change is performed.

The protected private POST /internal/private-ke/v2/result request contains
exactly schema (KE_PRIVATE_CANONICAL_RESULT_PULL_V1), jobId, attemptId,
leaseExpiresAt and a fresh nonce UUID. No packet capability or packet bearer
is accepted. The taken worker's bounded immutable material can occupy one
in-memory slot, unreadable until its packet session closes. A matching
unexpired pull consumes the slot before fresh RESULT response grant or
network delivery; any failure/ambiguity is withheld without replay. Success
is a bounded TLS response with schema (KE_PRIVATE_CANONICAL_RESULT_RESPONSE_V1),
jobId, attemptId, nonce and material, plus one separate signed RESULT
response bearer header. The lease is inside material. No packet token is
retained or reused, no public API or new service, no automatic SQL invocation.

The BFF must independently reobserve its existing committed issuer binding
and current authority before and after the single pull and verify the separate
signed RESULT response subject/audience and exact material against those
observations. TLS and capture alone do not confer SQL51 RESULT authority.
Actual distinct issuer audience enrollment, independently verified custody and
the SQL51 closed issue/consume/observe and human review remain prerequisites.

### Signed result readiness (source-only #240)

Existing protected RESULT endpoint accepts the distinct bounded
`KE_PRIVATE_CANONICAL_RESULT_READY_V1` request using the same separately
signed RESULT-only audience/scope, exact job/attempt/lease and nonce. The
response is a separately signed `KE_PRIVATE_CANONICAL_RESULT_READY_RESPONSE_V1`
metadata object: exact job/attempt/lease/nonce and PENDING or READY, never
material or packet credentials. PENDING exists only for an exact acknowledged
current live job; READY only for its exact unconsumed completed slot. Expired,
unknown, stale or wrong signed scopes are withheld. This does not clear,
consume or transfer result material; the existing one-shot RESULT pull still
consumes exclusively before response. No actual enrollment or runtime change.

Paired existing signed loopback TLS fixture passed Python 1/1 + 12 subtests,
Java 1/1 no skips. PENDING before worker release, READY after final, one exact
6383-byte seven-proposal result (SHA-256
`cf3310edcf5a118d3b6f60d1b2e8ae21bd59c337a3835e1f3b787749767b9bef`), eight
expected signed grants and denied second take. Exact paired log SHA-256
`fac9d59b33ddb34799cf5475e7a9dbac0b10ae34263df84234916f11f999e728`.
Initial ambient Python dependency preflight withheld before receiver
construction; zero test credit, log
`7a12903ba264e393d42c4c40d2fdad1b4c3030b5cb69254b630d261c23c78b24`.
Corrected run reused existing pinned PyJWT2.15.1, cryptography51.0.1,
aiohttp3.14.1, cffi2.0.0, pycparser3.0. No actual database, model, human
authority or SQL51 custody in this paired run.

### Explicit provider-free canonical literal mode (#240)

The separately typed `KE_PRIVATE_NATIVE_LITERAL_CONFIG_V1` /
`DETERMINISTIC_LITERAL_ONLY` configuration binds the packet origin, the existing
page/byte bounds, deterministic rule/parser identity and runtime closure digest.
It does not claim a stock model, provider response, selected provider row,
relationship, or model-quality result. Its distinct checkpoint requires the
existing authoritative packet and current signed dispatch/session proof, then
seals and independently reconstructs the four-stage literal chain before using
the existing pending-result material contract. The stock configuration and
provider path remain separate. The actual launcher's enrollment remains held;
the new mode is not an automatically enabled feature or a production role grant.

Source qualification: commit 637cf321f9b73f4acc91b2d5dacb56cefaa1b160
(tree f4009d1d5159c8024678dfbac8c97ff790d8f2b7), based on
adfe2dfb426fcf93d728488ceeabd34d83db7d1f. The synthetic signed loopback TLS
fixture exercised PENDING, READY without consumption, then one consuming result
in Python and the unchanged Java decoder independently; each passed one test.
Seven fictional literal proposals carried exact source revision, physical page,
Unicode character and UTF-8 byte offsets. Provider/stock calls were zero.
Wrong configuration digest, wrong attempt/current runtime proof, a coherently
rehashed admission stage with the wrong page count and duplicate consumption
were denied. The V2 paired result was 6383 bytes,
SHA-256 719958b9439e2b5839ccf31242aab9944c01bc99695d25d91587b1a957061e74;
V2 direct result SHA-256
2205b4d856bf80f0d4e99762edc2b617df90bb61b6dfb713d3fc216b08dadee8.
V1 and V2 log SHA-256:
46afaf4f6124f255beba0afa4f429c64e8fcda2559bd6331a404eb38f898f71c and
639442eb926b8c241b0f76fe0bff1a21622657e77b8653204289670ed20d9688.

The additional stock-focused suite in the existing Python 3.14 environment
reported 13 passed, 12 skipped, 42 passing subtests, and three failures due to
missing LangExtract 1.7.2 (two child-exit failures followed that missing import).
Its log SHA-256 is
d4932c91f37f69470e6ed9f4711c5fc44f26cc0eba79e8d8b7c8b7929f5975a0.
The only located LangExtract installation was a separate Python 3.13 benchmark
environment without pytest. No packages were installed or mixed; the three stock
tests remain held, not credited. The synthetic TLS qualification is not a live
database/Keycloak/model/human-review or graph publication qualification.

Independent-review correction: exact ordered four-stage roster now also rejects
all extra stage-prefixed records, including canonically encoded stock INPUT_BOUND
and an unrecognized stage with a valid binding, predecessor and payload digest.
V3 reran the same signed TLS Python and Java pair (one pass each, no skip);
seven proposals and zero provider calls, 6383 bytes. Paired SHA-256
7ba1f117708fa37d42ebe4029d5c0058d52dd10c1d33c4b7fd8f43eb7c9280ec,
direct SHA-256
40f5f3625c2754e389421faf15d1e29c8db99e5459b8edcd2f1cd1e7b9e6027a.
Exact V3 executed source commit 84bf326169049ad972fced2840ccd647204cac6c, tree 55e119182e576f67964ebbbaa097e584b875abb3,
log SHA-256 8dfd0b6facb43b5dcd7d9e635afa62ecf99fa8954bdd1789bd789478173ddf56.
V1/V2 and the stock-environment hold remain separately preserved.

### Existing CLI literal launcher

The existing `knowledge-engine-collaborative` command may explicitly select
the already reserved `KE_CANONICAL_MACHINE_DISPATCH=1` mode with a private
`KE_LITERAL_LAUNCH_FILE` and independently pinned `KE_LITERAL_LAUNCH_SHA256`.
The existing explicit `KE_COLLABORATIVE_PORT` is required. The manifest
`KE_PRIVATE_LITERAL_LAUNCH_V1` contains exactly: schema, configSha256,
packetOrigin, issuer, sender, worker, issuerCa, packetCa, tlsCert, tlsKey,
workerSecretFile, checkpointRoot. Sender/worker each contain subject, client,
audience and distinct resultAudience. TLS file entries contain path and SHA-256;
the worker secret remains in its separate owner-private file. No legacy
workspace, model, evidence API credential, polling or human introspection
is initialized in this mode; mixed legacy feature switches are refused.
The previous active and read-only launcher paths are unchanged.

The independently reviewed BFF extraction configuration digest must equal
the digest calculated by `observe_literal_config(packetOrigin)` on the
selected installed package and interpreter. It covers the deterministic
rules, parser, package Python source bytes, executable bytes/version and
installed signed HTTPS dependency RECORD byte hashes and module origins.
The proof is observed again during each literal worker phase. This is a
bounded local package/interpreter/transport observation, not full OS
attestation or independent proof of actual role/machine enrollment.
The existing one-time ACK authorization wakes exactly one worker; stopping
prevents another take and joins in-flight work before closing admission.
A restart preserves the existing durable job directory and never replays it.
No provider or stock model path is used.

Exact executed source 681e89b5061d34b47b6b8e5db81c0dde4f291133 (tree 2e0fbd7308017680589048677fd0a131f2f33a8c), base
00e592f0cf63af4f8b88099141f3696f5a192cdd. Actual synthetic child process
called the existing CLI main and used real TLS/signed fixture JWT and actual
packet transport; seven fictional exact evidence-linked proposals, zero
provider calls (forbidden sentinel), PENDING then READY, one consuming pull,
six bad-manifest/config/CA/identity/root/mixed-mode startup denials before
listener, graceful stop and fresh-process durable replay refusal without
additional packet requests. V3: 25 tests and 268 subtests passed; result
SHA-256 bfd02a9f50bfb22c621317fcc7918ef89691e846e3914cf3ef30354c74dad68a,
6383 bytes, log SHA-256 e4deb4c718b455f72015f01d330dac33981637c0f4e74ad4524aeddf7ef9632a.
V1 had two failed tests (fixture command syntax and legacy early timeout
environment-read ordering); no process qualification credit. V2 corrected
both and passed; V3 additionally tested process restart and stop behavior.
The earlier paired Java/SQL integration proofs remain separate and were not
rerun here. No actual catalog/Keycloak credentials, role, migration, deploy,
model, human review or graph publication was performed.
