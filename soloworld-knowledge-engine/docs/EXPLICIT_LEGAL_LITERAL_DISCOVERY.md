# Explicit legal literal discovery (offline, opt-in)

The existing atomic discovery command now recognises conservative printed
judge and advocate/counsel slots in English and Tamil and additional
FIR/Crime "Number" and Tamil "முதல் தகவல் அறிக்கை எண்" forms containing
a complete serial and four-digit year. Honorific words are excluded from
the exact name span; unknown, generic, multi-person and single-token
Latin slots abstain. Nonidentical overlapping incumbent person spans are
retained rather than generating a second conflicting observation.
The original No./CNR rules, source status checks, exact offsets,
identity/context-free provisional semantics and person-priority policy
are unchanged. A Tamil single token may be a name; the comparator only
observes the explicit printed slot and cannot determine identity, role,
claim truth or a relationship.

## Frozen fictional regression

Source 4ea94d33dd3987d631479f677eda1ce99887e4ab: all 12 existing
and added atomic-discovery tests passed (pytest). A direct comparison
used the identical 8 manually declared exact spans from the same
fictional test on incumbent main 312197f912d2b15df93702a36be47b08a980fce9
(tree identical to d579caa267dce44eb8f71ca04a7ca83ae8c7aaef) and this
candidate. Three admitted pages and one withheld partial page; all
counts are exact category, page and literal-span match, not approximate
name or semantic match. The gold specifically exercises this correction.

| Scope | Incumbent TP / FP / FN | Candidate TP / FP / FN |
| --- | ---: | ---: |
| Judge/advocate printed names | 0 / 4 / 4 | 4 / 0 / 0 |
| FIR/Crime printed IDs | 0 / 0 / 3 | 3 / 0 / 0 |
| CNR | 1 / 0 / 0 | 1 / 0 / 0 |
| Total | 1 / 4 / 7 | 8 / 0 / 0 |

Precision 20% → 100%, recall 12.5% → 100%, F1 15.38% → 100%;
duplicate exact spans zero in both. Existing tests also preserve
incumbent overlapping observations and denial of incomplete evidence.
This deliberately small tailored fixture is **not** representative
real judgment or model extraction quality. No model or LLM was called;
no private source, accepted assertion, graph relationship, runtime
enrollment or application integration was changed or tested.

Test log SHA-256
7a31e66378c8cfe7c15128f94cc1506ce059a413da978d80115e1e55e5e976e5.
Aggregate comparative log SHA-256
bae5a84008ef4f0ab188904f662b4764183136f6ed5c15b3ea06ef7549415a9c.

## Actual native adapter source (default off)

The exact protected native job's UUID page roster is revalidated against
its publication and snapshot. The shared explicit-literal parser, plus
existing FIR/Crime No. and CNR recognizers, produces a bounded private
provisional literal frame inside the existing worker final checkpoint
and Workspace commit/ACK comparison. No surrogate legacy document IDs,
extra store, fabricated stock model occurrence or runtime grant is
created. Each observation carries exact source UUID, page digest,
codepoint and UTF-8 literal/quote positions and digest. Existing
synthetic-only review/resume paths do not acquire new authority.

A stock raw occurrence at the identical source span is recorded as
sameSpanRawStockIds; this is only source-span co-observation, not
semantic/category agreement. The literal category remains separate;
newSourceSpanCandidate is false for that duplicate source span.
No inferred identity, relationship, accepted fact or consolidation
eligibility follows. The frame is produced only with the complete
admitted A/B provisional result, not a bypass of model qualification.

Exact source cbd740ff2c2f2ce26bd96d90b68b8e77f11c594a passed the
fictional real loopback TLS native admission and worker test (1/1).
The exact adapted UUID page yielded seven expected literal observations,
six new source spans and one same-span raw stock co-observation.
The test validates literal and quote offsets, byte digests, native
page identity and withheld tampered UUID/text and fixture-schema
inputs. A/B stock outputs were explicitly synthetic. All 15 relevant
existing unittest groups plus the atomic discovery pytest group passed:
159 total, 158 pass and one expected optional LangExtract skip.
Intermittent pre-existing asyncio ResourceWarning remains recorded.
Actual owner runtime attestation, real model/extraction quality,
human review and graph publication remain unqualified.

Focused log SHA-256
710751b8b42230707a09e1ed7888bf5a9b67aa9c02f989aadb190d252e1e26c4.
Relevant log SHA-256
2b2f978cd645c0b69de648fd2ed3acf28ed7d5f4a6366ce0765dbe79aeb348a8.


## Opt-in printed legal relationships

The existing offline discover command accepts --legal-caption-relationships.
The default atomic artifact is unchanged. With the flag, a separate
legal_caption_relationships block in atomic_discovery.json observes a
single explicit, uniquely quoted named high-court heading and CORAM judge,
a bounded printed singular "For Appellant/Respondent" counsel listing, or
an explicit numbered witness designation with a name already admitted by
the existing literal witness grammar on an eligible physical page. Each endpoint, the cue, and its containing
quote retain exact codepoint/UTF-8 spans and hashes under the existing
source/session-independent revision binding. NAMED_IN_CORAM_OF needs no
proceeding identity. LISTED_COUNSEL_FOR identifies only the printed party
role; its canonical proceeding scope is absent and expressly marked
scope_missing. Secondary counsel lines are context, not another person.
Nonadjacent caption blocks remain distinct; no identity resolution or
scope inference occurs. DESIGNATED_AS relates a printed person span to the
exact printed witness marker only, with attribution
judgment_printed_witness_designation. The document/page and literal pairing
are observed, but the canonical proceeding identity for a numbered witness
is missing (scope_missing is true); it is not a statement about identity,
testimony, investigating role or the truth of narrated events. Conflicting
name pairings for the same witness number on one physical page abstain, as
do nonunique quotes. The default discovery and native protected roster are
unchanged.

This is provisional literal evidence, not a judicial finding, stock model
relationship, authenticated reviewer admission, or graph publication.
Unsupported narrative references, ambiguous or multiple captions, partial pages and
unsupported layout abstain. No model call, protected result schema or
publication authority is introduced.

### Printed FIR exhibit-to-crime reference

The same opt-in artifact now also observes an explicit bounded printed
`registered Ex.P… First Information Report in Crime No…` cue. The typed
endpoints are EXHIBIT and CRIME_REFERENCE. All spans refer to the exact
physical page and canonical Unicode/UTF-8 source bytes. It records only a printed judgment reference, not the narrator,
registration itself, or that the report's assertions were independently
established. The canonical
scope is absent and explicitly marked missing; no entity resolution,
accepted relationship, model admission, publication or graph write follows.
Duplicate/conflicting exhibit or crime mappings within a page, nearby
negation/uncertainty, malformed identifiers, incomplete/partial pages,
and cross-page joins withhold. The evidence span is the matched direct
phrase only; surrounding bounded context excludes obvious ambiguity,
never expands a quotation merely to match the reference.

Initial frozen same-corpus comparison (superseded candidate kept for audit), 22 pages, source code
7345bc9621012843d24c106dcb2d21fd1f0eef5b after main
f84236aa885f6cb7ce37f174eebd1a0618196e16:
packet SHA-256 43331091b1e118782c9848ed7b3cedfc8725b59692dd3514ef71d99f77bc71b4,
independent graph gold SHA-256 639f223196fd167a8fa390ad628342fe14ad8e75ba2fc7384dd9b1e3d6ffa6db,
existing scorer SHA-256 58ca7996502c5de38644a706e3cb5a26d033a07d040921ba38d38fcaf9aeb70c.

| Metric (10 frozen reference relationships) | Base | Candidate |
| --- | ---: | ---: |
| Valid literal graph-observation rows | 8 | 9 |
| Exact endpoint type/label/page matches | 6 | 7 |
| Full frozen evidence witness matches | 4 | 4 |
| Strict attribution/scope/full evidence matches | 1 | 1 |
| Scope-missing rows | 7 | 8 |

All eight prior observations and default discovery bytes are unchanged.
A useful new source locator is one exact 80-character printed FIR/exhibit
link (the complete frozen narrative witness is 339 characters, so it
earns no extra full/strict credit). This is same-case rule development,
not held-out generalization or extraction precision. 111 focused offline
tests passed, including fictional and malformed/ambiguity/offset controls.
No model, protected transport, data store or runtime was invoked.

Alternating 21 warmed, same-process discovery calls per version, excluding
fixture load and scoring: median 77.231 → 77.977 ms; ranges 76.529–80.055
and 77.224–79.997 ms respectively. This is a small model-free local timing
sample rather than an end-to-end latency benchmark. Aggregate receipt
SHA-256 9fba4e1bb75808bd4bfc43414326e8c4b943ef137ebac99bfd289ba50d6d1537;
replay comparison script SHA-256 42d4d65f6204c5d178f8ccff4d60885a698c1f63cb451037b62b69412169cee8.
The private frozen material and local receipts remain outside Git.

Superseding correction and comparison: source
43f08fd31ce39f418136270f27d6571da98ffe44 on merged main
13c11b85c6342cfa273a18821a4b51576708836f. Horizontal whitespace runs
are nonoverlapping and possessive; the ambiguity scan uses only surrounding
text, excluding the matched Crime No. Narrator identity remains unspecified.
The first narrow correction exposed two self-rejection regressions, which
are corrected; final 113 focused tests pass, including long malformed
whitespace and explicit counsel context. Exact frozen counts above are
unchanged (scope remains missing; no strict gain). New warmed alternating
21-call medians 79.068 → 78.812 ms; ranges 77.205–101.344 and
77.163–82.391 ms. No meaningful latency improvement is claimed. Corrected
aggregate receipt SHA-256
b3a7c1439c39bdaee5796e68f38f8e48cd9b0b6d216a3346dc9b1611ee66701b;
comparison replay script SHA-256
c5958924660cced761386bc0227eff9ed688c682e18a6ff11703c922a7b71b6e.

Codex boundary correction: source fa43dafc7d41b1d52bb4684eb5a640629a1c88bd
withholds straight/typographic apostrophe contracted negatives and dotted
numeric Crime identifier continuations (matching the preexisting atomic
literal suffix guard); a normal sentence period is not part of the locator.
119 focused tests pass, including both contracted-negation variants, dotted
suffix rejection and a valid sentence-ending positive. The frozen comparison
still reports 8→9 literal rows, 6→7 typed matches, 4→4 full and 1→1 strict,
with all eight previous rows unchanged. Alternating warmed median 77.983 →
78.219 ms, ranges 76.987–79.625 and 77.113–80.227 ms respectively, no speed
claim. The latest aggregate receipt SHA-256 is
7c00ed2f21e268662d53aab17d5f65ca925afe54ebc8a7fa56932879fdc18c8e;
comparison replay script SHA-256
e06ef6a110fe3132829e5bcf3d090f8893c388dec49e5c370ec8b67bf774afc0.
Prior receipts and the earlier test failure remain preserved.

### Native provider-free judge and counsel literals

The provider-free native path also projects the existing bounded, exact printed
CORAM and counsel-listing observations as person literals with the existing
judge/advocate slot rule IDs. It does not project a relationship, infer secondary
counsel, resolve identities or accept facts. The legacy discovery and stock
checkpoint paths retain their previous behavior. The observed literal-launcher
rule digest includes the caption recognizer, so a changed rule set requires a new
reviewed configuration digest rather than silently reusing a prior enrollment.

On the same private frozen 22-page evaluation input (36 labeled designations,
69 labeled evidence spans), the previous provider-free path covered 4/36 exact
designations and 4/69 evidence spans. The caption projection covers 7/36 and
10/69: judge 0/1 to 1/1, advocate 0/4 to 2/4, FIR and CNR unchanged at 2/2 each.
One additional exact printed counsel occurrence matches a labeled name at a
different page-local location; two pre-existing FIR mentions are outside the
nonexhaustive gold roster. These are not adjudicated false positives. This is a
private offline evaluation using synthetic binding identifiers, not live
admission, model quality or accepted graph accuracy. A synthetic signed CLI
fixture also verifies exact codepoint/UTF-8 role literals and quote digests,
with no provider invocation.

### Protected workload OAuth selection

The existing protected receiver and worker use exact profile scopes for all
four operations: `ke-dispatch`, `ke-packet`, `ke-result-pull` and
`ke-result-response`. The client-credentials grant always requests the
profile's sole standard OAuth scope; the returned signed token must have
that exact scope and the independently enrolled singleton audience. The
two workload clients can therefore have only the corresponding two ordinary
optional scopes each, avoiding additive default-audience mapping. No
default/combined scope or alternate token is accepted. This changes no
literal or stock extraction logic and does not enroll a live issuer.

The fixed pinned loopback issuer JWKS/token transport supports TLS 1.2 and
1.3 negotiation, with TLS 1.2 limited to forward-secret ECDHE AEAD suites.
Existing pinned CA, hostname verification, fixed issuer paths, response
bounds, one-connection/no-retry and exact signed claims are unchanged.
Packet and observe clients and the KE receiver (dispatch/result) still
require TLS 1.3. The deployed local issuer relay was observed to allow
only certificate-verified TLS 1.2 ECDHE AES-GCM; the revised candidate
successfully reads its public JWKS without any actual token request or
live configuration change. A synthetic signed cross-language fixture
uses TLS 1.2 issuer and TLS 1.3 machine traffic; weak TLS 1.2 cipher,
wrong CA and packet TLS 1.2 are denied. No new service or feature flag.
