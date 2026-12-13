# KE-014: evidence-constrained hybrid relationship extraction

**Research only.** No application integration, graph write, approval, deployment, or KE-015. The isolated branch starts from KE-013 `5da34b2aab63744b0123e4aed699dcacd3703f4d`. See the [frozen protocol and verifier limits](PROTOCOL.md), [panel denominators](panel-audit.json), [original judgment evidence gate](original-source-gate.json), and [official public scanned-order provenance](public-document-provenance.json).

## What changed

The prototype registers existing KE-013 literals under stable local IDs, asks a local model for directed relationships between those IDs, and independently validates exact canonical evidence and structural scope. The extra discovery arm checks exact unique canonical spans before model-proposed entities can become endpoints. All admitted edges are provisional and in memory. Literal grounding is not proof of the relationship or attribution. No code in either application invokes this research path.

KE-003/007/008 FIR/CNR behaviour is unchanged; KE-009 source losses are not patched with guesses; KE-010 exact anchor repair remains independent; KE-011 JSON parsing/journal primitives were reused and its full chunk runner is used for the pinned LangExtract compatibility ablation. No source segmentation or expansion change was made to the primary attribution arm. The historical KE-013 held-out zero semantic output is distinct from the new-panel KE-013 control.

## Independent qualification panel

15 independently authored fictional documents, 30 pages: five English, five Tamil, five mixed; three documents each for judgments, orders, tenders, municipal expenditure and land records. There are 155 exact endpoint annotations, 66 supported single-page relationships, 34 explicit unsupported cases, eight contradictions and six ambiguous cases. The frozen KE-013 registry covers 77/155 endpoints (77/81 emitted; 95.1% precision, 49.7% recall) and has both endpoints for only **21/66** positive relationships. With that registry, even perfect model reasoning could reach only 31.8% relationship recall. KE-013 emitted two role receipts and no relationships on this fresh panel; the panel is not a standalone role-receipt oracle.

Real source transfer checks are not credited in the synthetic numerators. The archived judgment's 22 exact RAG digests all pass, but every page is partial. A public image-only scanned order had no verified canonical text receipt; it was visually checked for provenance only. The archived six-page public tender adds a separate example: four non-partial pages and six valid digests, but zero verified record receipts in the archive. Neither real example establishes semantic quality.

## Measured results

See [release results](RESULTS.md) for model observations, operational resources, categories, limitations and disposition. [Category comparison CSV](category-comparison.csv) and aggregate JSON are supplementary, with all annotations, exact inputs, raw responses and private receipt IDs excluded.

## Decision boundary

No model should become an independent source of ownership or role assertions. Keep literal discovery and endpoint registration separate from interpretation. Next research, if separately authorized: first improve exact bilingual endpoint coverage and bring across RAG-authenticated row/paragraph receipts, then test schema-constrained selection from finite typed pair IDs. Resolve qualifiers, conflicts, and negative controls independently of citation matching. Test multiple source anchors only after the single-page method has demonstrated good coverage and precision. Neither stronger prompt wording nor appending neighboring pages can recreate missing source text or establish cross-record ownership. Do not open KE-015 here.
