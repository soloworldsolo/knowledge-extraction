# Version-bound guarded KE receipts

This independent opt-in path preserves existing service authorities and human
review. Existing defaults do not change. Integrated configuration explicitly
requires the trusted issuer, login-only authorized client and accepted roles.

Guarded admissibility requires authenticated exact original/revision/snapshot/
activation binding, complete eligible page coverage and exact selected witness
admission. Versioned RAG canonical request echo and digest are checked, not
used as a substitute for authenticated transport. This integration has bounded
revision and roster limits; an unsupported revision is not an empty result.

Schema-2 binding version 1 adds the original ID, purpose, activation,
issuer-bound reviewer identifier and an integer millisecond approval time.
The compact sorted-key UTF-8 JSON digest covers the complete receipt except
the digest itself. Conditional evidence and said-by context remain candidate
semantics, not verified facts. This milestone supports complete relationship
payloads only; standalone entities and other kinds require their own reviewed
contract and do not export under a relationship label. Candidate versions
remain positive signed 32-bit integers.

A separately authorized new activation receives newly scoped candidate IDs.
Historical records and decisions remain available to the existing authorized
audit path; neither a re-enrollment nor a configuration downgrade can restore
earlier approvals. Upstream failures withhold current admission while
authorized historical revocation remains available. Point-in-time observations
do not claim a distributed transaction or a downstream acceptance decision.

Synthetic qualification: 335 KE tests passed with the pinned installed
runtime. These tests do not establish model accuracy or live cross-service
acceptance. No production activation or changes to default feature flags.
