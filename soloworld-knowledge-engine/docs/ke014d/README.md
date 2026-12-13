# KE-014D: independently bounded record scope

A fresh frozen nine-case bilingual/mixed panel tested the same verified endpoints with full-page text versus a single independently reviewed canonical region. Six positives shared one valid region; two negatives crossed separate records and one had overlapping competing scope. Whole-page classification was run for all nine; the candidate scope gate held the three negatives without inference. Those holds are not model abstentions. Code froze at 8e15f0e before opening the sealed label file.

| Arm | Correct directed family | All fields correct on positives | False links on three negatives |
|---|---:|---:|---:|
| Whole page | 4/6 | 2/6 | 3/3 |
| Trusted scope + gate | 2/6 | 0/6 | 0/3 |

Recall for the directed-family metric declined 66.7% to 33.3%; precision 4/9 to 2/6. Narrower text and conservative holds did not make the classifier reliable on supported pairs. Keep the structural hold concept as an offline trust contract, not as model promotion or proof of user-facing accuracy.

16 Gemma calls including canary, all parsed, zero retries; 5,778 input and 684 output tokens; 1.270 s median, 20.874 s wall, peak aggregate 4,964.9 MiB; zero new swapouts and model unloaded. Fixed ceiling 6 GiB, 25 requests, 120 s, 74 generated tokens. [Aggregate counts by language, domain and relationship type](aggregate.json).

## RAG integration boundary

RAGPipeline at 93a42e1 exports 1-based physical page, sanitized canonical text, revision/snapshot/source and page SHA, extraction status and optional page geometry. It does not export text-level geometry, paragraph/record owners, row/column receipts, or the default-off trusted table/furniture/cross-page proof enrollment from the chat path. The KE evidence client pins and validates the canonical page slot but cannot manufacture absent authority. Unique ranked-search offsets never establish ownership. Keep PDF ingestion, OCR/layout, native source witnesses and physical receipt issuance inside RAG; semantic interpretation and adjudication stay in KE. Neither branch is altered on main.

Tested regions are independently labelled mock receipts, not real RAG metadata. A future versioned sidecar could bind document/revision/page/canonical hash plus exact owned ranges, row/column identifiers and physical provenance, with partial/redacted/ambiguous receipts held. Validate against live independently annotated real PDFs before exposing this contract. Do not bridge adjacency, mixed editions, or multiple cells with an assumed owner. Current model semantic errors and absent production receipts block independent qualification.
