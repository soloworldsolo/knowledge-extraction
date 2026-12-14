# SK-008 · Structured extraction coverage

**Decision: research only.** Neither independently scored family meets its qualification thresholds. Baseline KE commit `4bed38add2afb20c65d47c990485d488722af8dc`; historical judgment results stay 199 strict and 228 whitespace-equivalent of 1,000. No canonical evidence, production defaults or eligibility changes.

## Municipal finance

[Method, documents, score table and limitations](MUNICIPAL.md) · [Aggregate JSON](municipal-aggregate.json)

The frozen literal-only mode recovered 72 additional exact amounts whose currency was not printed. It did not infer INR. On six blind pages from four municipalities, the original-gold strict result was **189/190 precision, 189/244 recall, 87.10% F1, 94/122 complete two-period amount slices**. The source-adjudicated sensitivity check corrected one gold transcription, not the extractor: 190/190 precision, 190/244 recall and 95/122 complete slices. The strict known-currency arm recovered 117/124 scoped references on original gold. Those results cannot be pooled to qualify monetary fields on documents whose currency is unknown.

The next model-free hypothesis is to validate table continuation and record/section scope explicitly. It addresses 44 withheld continuation values and ten withheld summary/result values. Using municipality locale or carrying a nearby currency or total across pages would be wrong. Budget versus actual requires its own printed-role schema; the available native budget control is out of scope. The separate scanned payment statement did not expose native text; no transaction or payment accuracy asserted.

## Gazette, receipts and procurement

The [RAGPipeline SK-008 report](https://github.com/soloworldsolo/ragpipeline/tree/research/sk008-structured-coverage-v1/research/sk008) holds the coordinate experiment, Gazette scope test and independent OCR preparation. RAG owns physical source bytes, geometry, line ordering and receipts. KE owns the application-independent meanings of typed observations. A correction notice's printed prior-value and replacement-value scopes remain separate observations, with distinct source locators. An issue/notification citation does not prove a row-level link, so nothing is overwritten or joined. These receipts have no canonical offsets and are not admitted to the existing KE candidate pipeline.

Frozen KE-013 cannot consume native-only receipts through the existing canonical gate. No score was fabricated for it, for an unrun label+schema arm, or for a source-ineligible OCR/Docling path. The runs compare paired research arms within each family, not a universal extraction score. Procurement remains **0/20 eligible retained record bodies** and unscored. The [manual public response import procedure](../sk007/PROCUREMENT.md) is unchanged; no replay or speculative JSON mapping.

## Reproducibility and stopping point

Five municipal tests, plus the prior three native amount tests, passed. Only aggregate scores and code/synthetic tests are committed; original PDFs, annotations, and occurrence-level traces remain private. No inference, OCR execution, new Docling conversion or installs. Both application mains are unchanged. Stop for review before OCR, production integration, cross-document reconciliation or KE-016.
