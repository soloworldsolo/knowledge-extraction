# SoloWorld Knowledge Engine

Standalone evidence-grounded knowledge discovery proof of concept. The v1 CLI
uses an authenticated RagPipeline evidence endpoint; it does not read PDFs,
Qdrant, or SQL. Configure the origin and inject the API key through the
environment. Use a loopback HTTP or HTTPS origin.

```bash
pip install -e ".[test]"
knowledge-engine --evidence-origin http://127.0.0.1:8000 documents
knowledge-engine ingest --document-id "$DOCUMENT_ID" --revision-id "$REVISION_ID" --output "$PRIVATE_OUTPUT"
knowledge-engine smoke --document-id "$DOCUMENT_ID" --revision-id "$REVISION_ID" --output "$PRIVATE_OUTPUT" --model-url http://127.0.0.1:19491
knowledge-engine run --document-id "$DOCUMENT_ID" --revision-id "$REVISION_ID" --output "$PRIVATE_OUTPUT" --model-url http://127.0.0.1:19491
pytest -q
```

Use `RAG_EVIDENCE_ORIGIN` instead of the global option when convenient.
`RAG_EVIDENCE_API_KEY` is required for all operations; never put it in commands
or reports. The selected document and immutable revision are required. Source
availability, revision, complete 1-based page order, and exact UTF-8 page
text hashes are checked. Page text is kept unchanged, including empty and
partial physical pages; do not treat them as proof that a fact is absent.
Offsets refer to the exact RagPipeline page text identified by its digest,
not PDF bytes or older pypdf text. Optional geometry describes only the PDF page MediaBox and rotation, not the location of any text or fact.

Use `knowledge-engine search --document-id ... --revision-id ... --query ...`
only when you expressly need scoped search. The ordinary ingest/run path never
searches or substitutes another revision, PDF parser, or data store.
Transient read errors have bounded retries; invalid, stale, and unauthorized
responses fail closed. Use a new or empty owner-private mode 0700 output directory for each run; the JSONL pages and
candidate reports contain potentially sensitive text. Never commit real
or personal document outputs. The published pre-v1 commit remains the
rollback point, not a runtime fallback.

Smoke/run retain LangExtract's existing local Ollama inference and
relationship/candidate flows. Use `--model-url http://127.0.0.1:19491`
on smoke/run to direct both passes to a separate Ollama instance. An explicit URL is required; there is no shared
server default. Validation of a source quote is not
acceptance of an extracted fact. Ingest and document listing do not invoke
Ollama. Inference is not needed for the client tests.

The run report records attempted, succeeded, empty, failed, and no-eligible-anchor pages by pass. Incomplete runs exit 2 instead of reporting success. The source manifest retains the upstream snapshot digest and the exact locally committed page JSONL digest.
