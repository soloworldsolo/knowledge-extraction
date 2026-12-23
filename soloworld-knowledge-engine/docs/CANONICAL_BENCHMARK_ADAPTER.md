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
JSON bytes and SHA-256. The receipt must have schema KE_RAW_PRECONSOLIDATION_V1,
status COMPLETED, capture_stage before_any_dedup_or_eligibility_filter, one existing arm (semantic-only, deterministic-only,
combined), exact current publication scope, candidate artifact digest/count,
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
prediction result.

Outputs are the existing #26 result/revisions/page-text shape plus a private
occurrence-to-scorer-ID mapping. UUIDv5 IDs are deterministic *benchmark-local*
identities keyed by receipt pin and raw occurrence ordinal; they are never
PostgreSQL document/revision/candidate IDs or execution authorization.
Duplicate occurrences therefore remain distinct rows for the one-to-one scorer.
The existing projector and candidate attribution verifier bind UTF-8 offsets;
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
