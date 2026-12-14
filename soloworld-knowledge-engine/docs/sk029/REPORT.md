# SK-029 — model-free event extraction

**Clause scope reduced wrong associations, but neither approach safely extracts completed events.** A complete match required the exact trigger, actor, object, date and speaker spans, including correctly omitted slots, plus correct negation and assertion status.

| Measure | A: trigger + sentence | B: trigger + clause |
|---|---:|---:|
| Exact triggers, correct / emitted / references | 24 / 30 / 24 | 24 / 30 / 24 |
| Trigger precision / recall / F1 | 80.0% / 100% / 88.9% | 80.0% / 100% / 88.9% |
| Exact actor spans, correct / emitted / references | 3 / 17 / 8 | 4 / 9 / 8 |
| Exact object spans, correct / emitted / references | 9 / 24 / 22 | 10 / 16 / 22 |
| Exact dates, correct / emitted / references | 4 / 8 / 4 | 4 / 6 / 4 |
| Exact speakers, correct / emitted / references | 0 / 7 / 3 | 1 / 4 / 3 |
| Negation correct on matched triggers | 19 / 24 | 19 / 24 |
| Assertion status correct on matched triggers | 20 / 24 | 20 / 24 |
| Exact complete events, correct / emitted / references | 2 / 30 / 24 | 4 / 30 / 24 |
| Complete-event precision / recall / F1 | 6.7% / 8.3% / 7.4% | 13.3% / 16.7% / 14.8% |

[Machine-readable breakdown](metrics.json) separates incorrect spans, spurious associations, and withheld arguments.

## What failed

- Among matched triggers, wrong or unsupported actor spans fell from **10 to 3**. B withheld two explicitly printed actors; A withheld none. This was a precision gain partly bought by abstention. Clause scope still struggles with passive agents, conjuncts, and subordinate actors.
- Unsupported dates on matched triggers fell from **3 to 1**. Both arms found all four annotated dates, but assigning a nearby date to an event that has no stated date still caused errors. On the entire output there were four nonexact date emissions in A and two in B, including emissions on false triggers.
- Wrong or unsupported object spans on matched triggers fell from **12 to 6**; withheld explicit objects rose from **2 to 6**. Neither proximity nor a shallow clause boundary resolves coordinated or embedded phrases reliably.
- Both arms detected the one explicitly negated target, but both incorrectly marked five other matched events as negated. A nearby negation cue can apply to a different phrase. This single positive is not a negation qualification.
- Both arms made four assertion-status errors, including two flips from a reported or quoted status into an unqualified current-case recounting. They also confused a recital of a prior allowance with a present decision and missed a quoted direction expressed without the verb “direct.” Exact spans did not protect against these errors.
- The shared verb list generated six false positives under these gold definitions: reporting words, an embedded reference to a prior order and an infinitive in a permission. The shared trigger score measures discovery in these selected excerpts, not the full event vocabulary of the judgments.

## Evidence and execution

Six native text excerpts from the archived English judicial panel, one physical page per excerpt, four Supreme Court PDFs and two Madras High Court judgment mirrors. The panel includes an actual cited precedent, a quoted earlier order, active and passive constructions, competing actors, allegations, proposed acts and directions. The 24 hand-annotated targets were selected by event type, without seeing any predictions. This was a single-review, prediction-blind exploratory panel, not an independently double-annotated holdout or a claim of corpus recall. Two duplicate-text anchors required occurrence disambiguation before freeze; no predictions were generated during those checks. Source PDF and native export digests replayed. Scoring verified native-page digest, physical page, absolute Unicode offsets and exact source text for every predicted span. No authenticated canonical-page or admission claim.

The [frozen extractor](event_diagnostic.py) uses Python regular-expression token and source boundaries, and no model. Both arms shared an inflected trigger list; B added clause stops and conservative argument withholding. The worker read only source inputs, not gold; outputs were written per excerpt and arm. Both arms processed all six excerpts with no input failures, truncation or unprocessed references. Gold SHA-256: `b46a41a06b0b4665be25adda04dceef1d5b696a94baa33e79e42272c9ee8a912`. Private annotations, source text and predictions were not published.

On the existing Mac-native watchdog: **0.158 s** supervised wall time; extraction-only timings **2.37 ms A / 2.11 ms B** (one small run, no speed claim); **48.0 MiB** peak sampled process-tree RSS, **zero new swapouts**. Worker reaped and process group absent. No downloads, model runs, OCR, services, or application changes. LegalSeg remains suspended.

**Recommendation:** Use trigger hits for manual navigation only. Do not emit complete event assertions. Any next test should target exact speaker and negation scope, and score new controls that keep earlier orders, allegations and future directions separate from completed acts.
