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
