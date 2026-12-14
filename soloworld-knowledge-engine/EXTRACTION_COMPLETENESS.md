# SK-017: Pass A extraction completeness

The existing collaborative worker can opt in with KE_EXTRACTION_COMPLETENESS=1
after review. It defaults off. Ordinary callers, standalone CLI behavior,
candidate eligibility, semantic checks, RAG, and authorization are unchanged.
No backfill, retry expansion, dependencies, database or inference framework.

## Execution and evidence

KE-011's exact chunk planning and strict valid-empty distinction are applied
to the installed pinned LangExtract 1.7.2 and existing local Ollama provider.
The 600-character planning setting, structured examples, prompt builder and
generation settings remain; the feature isolates each established chunk using
the library's actual plan. A single request is attempted per supported planned
chunk, with no application retry. Source text/digest and physical interval
checks happen before provider calls. Unsupported plans and scopes are not sent.
A chunk-level malformed reply, typed timeout, or provider failure does not
discard successful sibling chunks. The opt-in consumer records repeated
candidate IDs but retains each once.

The private mode-0600 extraction_completeness.json has Pass A page receipts:
document/revision/physical page/digest, source status, outcome, retained count,
and actual zero-based half-open Unicode chunk bounds. Attempted scopes are
provider calls initiated by the adapter, not proof of successful delivery.
Chunk status distinguishes valid-empty, valid-nonempty, malformed, timeout,
failed and unprocessed. Page status also distinguishes partial/mixed and
unavailable source. For unplanned/unavailable scope there are no fabricated
chunk intervals. Receipts do not contain prompt, model response, quote, source
text or error strings. They are materialized at the end; a failed or interrupted
run without its receipt cannot be inferred complete from the file system.

The opt-in report does not call a run complete if any Pass A scope fails or
remains partial, unavailable or unprocessed. Pass B remains unchanged: an
attempted Pass B is unclassified for this receipt, and the opt-in whole-run
report stays incomplete in that case even if Pass A succeeded. These are
observed execution outcomes, not proof that the provider captured every fact
or that accepted JSON was not truncated upstream before it reached the adapter.
This pins JSON, no-fence LangExtract/Ollama behavior and does not support other
providers or response formats. The application retains its existing upstream
revision/snapshot checks; chunk provenance never substitutes for them.

SK-015 exact numeric validation and SK-016's unresolved-only recovery remain.
When both modes are enabled, an exact anchor or a recovered witness must also
stay within the actual chunk that supplied the candidate. Recovered quotes
never become approval-eligible or new Pass B input. No candidate is autoapproved.

## Mac validation and rollback

Python 3.13.13 with the installed LangExtract 1.7.2 and available pytest 9.1.1.
22 focused tests passed, and the full suite returned 202 passed, no skips.
There was one existing grpc deprecation warning. Tests intercept the real
pinned Ollama transport with fixed local fixtures, including a wrapped typed
timeout; no actual model was loaded or called. Also covered valid empty,
malformed/mixed replies, source availability, duplicates, stale bindings,
chunk boundaries, smoke and the old flag-off path.

To roll back an eventual separately reviewed trial, unset the flag and use the
existing worker restart process. Keep prior private receipts and candidates; no
schema, dependency or historical benchmark is changed. Do not merge or deploy
as part of this milestone.
