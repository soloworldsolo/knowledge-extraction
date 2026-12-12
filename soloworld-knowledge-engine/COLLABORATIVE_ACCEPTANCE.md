# Shared-workspace acceptance

The joint application qualification used RAGPipeline
`87c46d859c5276b8989a2723da258c02087367cb` and this engine at
`70015aaca669ebb0f595280115801679ae6e9f06`. The same-workspace credentials
worked through both actual HTTP APIs with a loopback HTTPS identity-provider
fixture; there is no local human enrollment. Two ordinary users and one
administrator exercised the workflow. Upload/preview/search/chat remain at
RAGPipeline. New originals were readable to the second user before indexing.
RAGPipeline published ready revision evidence only after indexing; the worker
discovered it without a manual or administrative request.

44/44 joint checks; KE 70 tests passed, one optional dependency-based skip;
RAGPipeline 1,192 passed, two skipped, five legacy service-bound tests
deselected. The isolated Mac mini application run executed both real
LangExtract passes with local Gemma 4 E2B on one fictional physical page.
Nine provisional candidates appeared. A regular user could read them and
could not review them. None were promoted automatically. Separate explicit
administrator approval and rejection were tested; a stale revision ceased
to be visible after replacement. Pending/failed evidence is not promoted;
unresolved candidates remain visible in their own view.

Application measurements for this fixture: upload response 4.65 ms;
shared original download available at 9.50 ms after upload began; indexing
worker 3.19 s; KE active work 16.82 s (Pass A 9.21 s, Pass B 7.59 s);
provisional observations reached the second user at 45.74 s after upload
started including polling. No new swapout, model unloaded. These are not
accuracy benchmarks or production capacity claims.

See COLLABORATIVE_AUTHORIZATION.md for API, bounded worker, current-revision
checks, and IdP role contract. No browser login UI, live IdP, account
administration, production deployment/data action or global entity-merge
workflow was changed or certified. Keep the new service off until approved
for rollout. For rollback stop the trial worker/API, retain immutable source,
workspace and audit, and resume the previous KE CLI only on its previous
isolated input/output state with a matching RAG evidence provider.
