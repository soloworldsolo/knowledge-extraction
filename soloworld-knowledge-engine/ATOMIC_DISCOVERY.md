# SWI Integration 01: provisional discovery

This is an opt-in command, not a change to normal ingest, smoke, run, or approval behavior. It makes no model request. Without a supplied receipt file it runs only the carried-forward KE-003/012/013 literal grammars and SK-038 identifier recognition. It does not run the SK-043 contextual binder. All annotations, including identifiers, speaker/actor argument spans, names and review selections, are provisional and do not assert identity, truth, ownership, eligibility or approval.

```sh
knowledge-engine --evidence-origin "$RAG_EVIDENCE_ORIGIN" discover \
  --document-id "$DOCUMENT_ID" --revision-id "$REVISION_ID" \
  --output "$NEW_OWNER_PRIVATE_DIR"
# Optional: --receipts "$OWNER_PRIVATE_JSON" --receipts-sha256 "$PINNED_SHA256"
```

Uses the existing evidence credentials and revision-pinned ingest path. The transport validates document, revision and snapshot; committed local pages are reloaded and validated before extraction. Pages marked partial or empty are neither processed nor eligible, even if an exact substring is present. Oversized pages are withheld rather than truncated. Geometry cannot supply text offsets.

The new owner-private `atomic_discovery.json` stores all accepted exact-span provisional discoveries and a separate list of `priority_review_ids`. An occurrence identity includes the immutable revision/snapshot and exact category and Unicode offsets; identical names at different positions remain distinct. Same-span incompatible categories remain in discovery but not in priority review. The priority policy favors deterministic structured categories with grounded literals; a potentially incomplete amount is not prioritized. A person span needs exact agreement between OpenNyAI and boundary-filtered GLiNER (confidence at least 0.50). Case, tender, survey and government-order identifiers remain discovery-only. Arguments and historical-only observations do not become higher-confidence review candidates by default. No value is inferred for unknown currency. The sidecar is not compatible with the application’s candidate and approval ingestion path and cannot trigger graph writes.

## Optional saved receipts

The owner-private 0600 JSON file is pinned by its byte SHA-256. The format is `swi.atomic.span-receipts.v1`:

- Top-level keys are `version`, `binding` and `receipts`.
- `binding` contains exact `document_id`, `revision_id`, `source_sha256`, and `snapshot_sha256` from authenticated RAG evidence. It cannot name another snapshot.
- Each receipt contains `method`, `category`, `physical_page`, `text_sha256`, `char_start`, `char_end`, and `literal`. GLiNER also requires finite numeric `confidence`. Offsets are Unicode code points; the literal must equal the exact page substring. Normalized text, bounding boxes and unmatched model statements cannot supply spans.
- `opennyai` is scoped to `person`; `gliner` to `person`, `organization` and `designation`; `grammar` to the four argument-span classes and `event_trigger`; `historical` to a finite, non-relational set of literal observation types. Method and confidence are owner-provided provenance claims. The digest authenticates the pinned file bytes and the RAG binding, not the model execution, extraction confidence or semantic label.
- Invalid records are counted by reason. Source archive and unmatched witnesses stay unchanged and private. No calls, corrections, retries, cross-revision mapping, complete event synthesis or automatic field bindings occur.

## Review and rollback

The original benchmark is native-source research; authenticating a native quotation does not grant production canonical eligibility. Compare those metrics separately from the revision-pinned CLI. Reverting the feature commits removes only the opt-in command and research sidecar; not invoking `discover` leaves all existing workflows unchanged. No migrations, configuration changes, activation or deployment.
