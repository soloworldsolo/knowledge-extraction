# Domain-independent knowledge discovery service (experimental)
Preserves the earlier CLI and main branch. Defaults to local Ollama gemma4:e4b, single-pass LangExtract, 3500-character chunks, one worker, temperature zero; relationship generation uses structured JSON. The generic prompt is deliberately different from the legal benchmark and requires fresh acceptance testing. No source documents or extracted records are included in this change.

Run from this directory:
```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python -m uvicorn service:app --host 127.0.0.1 --port 8091 --workers 1
```
Ollama must be available at http://127.0.0.1:11434 with gemma4:e4b installed. API docs: http://127.0.0.1:8091/docs.
```sh
curl --fail-with-body -F 'file=@document.pdf' http://127.0.0.1:8091/v1/discover/pdf -o discovery.json
```
POST /v1/discover/text accepts {"pages":["text of page 1","text of page 2"]}. Output includes document ID, candidates with page and character offsets, provisional relationships with supporting IDs, and a graph of nodes and edges. No database mutation occurs. HTTP 422 indicates invalid input; 502 indicates upstream or extraction failure. Local single-process prototype only: requests are synchronous, one inference job at a time; do not expose publicly without authentication, resource controls and operational review. Native text PDF only; scanned or empty pages fail explicitly. No OCR or table layout guarantees. Model configuration is deployment-controlled, not caller-controlled. Domain guidance can be provided as a form field or text request field, but does not replace evidence requirements.

Evidence matching is exact after whitespace normalization, with ambiguous spans held unless the supplied interval resolves them. Endpoint matching is a structural check, not proof of entailment. All claims remain pending review. No automatic entity merging, even across pages; terms are scoped to a document and page. Graph output is database-neutral. Consumers own persistence and review.

Historical benchmark (reported from the local legal-domain prototype, not a result of this service): 22 pages, 264 candidates, 253 independently matched spans, 108 provisional relationships, 612 nodes, 732 structural edges; extraction 194.26 s. Preserve local benchmark archives separately. The service is a new generalization of those settings and methods, not a byte-identical replay. Run the same legal document and a nonlegal document before promoting it.
