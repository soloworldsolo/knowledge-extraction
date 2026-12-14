# SK-030 — grammatical events and statements

**Dependency parsing improved exact event reconstruction, but is not safe for creating event assertions.** The effect persisted on a small fresh passage panel, while actor improvements did not. Keep event triggers as source navigation only. Do not replace the designation baseline.

## Exact event results

Counts under each arm give exact matches / emitted spans. Gold counts are common to arms within a panel.

| Field | Disclosed gold | Saved clause | Dependency | Fresh gold | Clause | Dependency |
|---|---:|---:|---:|---:|---:|---:|
| Trigger | 24 | 24/30 | 24/30 | 15 | 13/13 | 13/13 |
| Actor | 8 | 4/9 | 7/7 | 8 | 4/6 | 4/6 |
| Object | 22 | 10/16 | 11/19 | 15 | 5/10 | 8/11 |
| Date | 4 | 4/6 | 3/3 | 3 | 3/5 | 1/1 |
| Speaker | 3 | 1/4 | 1/1 | 1 | 0/0 | 0/0 |
| Complete event | 24 | 4/30 | 10/30 | 15 | 2/13 | 6/13 |

- Complete-event precision/recall: disclosed **13.3%/16.7% → 33.3%/41.7%**; fresh **15.4%/13.3% → 46.2%/40.0%**. Complete means all emitted fields, correct absences, polarity, and assertion status.
- Disclosed negation P/R: **16.7%/100% → 100%/100%**. This is one positive: both caught it, attachment removed five false negations. Fresh had zero positive negation targets; false negations fell 1→0, and recall is undefined. Do not generalize polarity from these denominators.
- Disclosed matched-trigger wrong or unsupported actor associations fell 3→0, date associations 1→0, and speaker associations 2→0. Object errors rose 6→8 even though exact matches increased by one. The dependency arm withheld 1 actor, 3 objects, 1 date, and 2 speakers with gold spans. On fresh passages actor errors stayed 2, object errors fell 5→3, and date errors fell 2→0 at the cost of withholding two valid dates. The sole fresh speaker belonged to a missed trigger.
- Disclosed assertion status: two of four wrong classifications became explicit abstentions, leaving two wrong classifications and two unresolved statuses. Two flips from a reported or quoted role to an unqualified current-case recounting fell to zero under that narrow measure. One quoted report still lost its quote status, and an earlier quoted direction was still labeled recounting. Fresh: a prior ruling wrongly classified as a present decision became unresolved, not correctly classified. The dependency arm also withheld sparse cases rather than equating missing arguments with absence.

## Statement and title diagnostics

The dependency arm linked five matched triggers to a reporting verb and an exact complement span on the disclosed panel (three distinct propositions). None of these links had an explicit usable speaker in scope: the text used impersonal reporting or a pronoun. A separate exact speaker hit on a reporting trigger does not establish speaker recovery for embedded claims. The fresh arm found no proposition links, and trigger vocabulary missed a denial and a proposed action. The original benchmark has no independent proposition-boundary gold; these are source-checked link counts, not proposition precision/recall.

For designations the [SK-028 diagnostic](../sk028/REPORT.md) found **15/24 at 60% precision** (15/25 emitted). Grammar-constrained head/modifier spans found **12/24 at the same 60% precision** (12/20), with six nonexact overlaps. Passing dependencies discarded valid titles without making accepted output more precise. No vocabulary expansion. The original title dashboard had aggregate counts only; its frozen recognizer was replayed solely to supply candidate coordinates to the dependency pass, not to recompute its baseline score.

## Procedure and resource receipts

[Candidate source](dependency_diagnostic.py) and [aggregate scores](metrics.json). Existing installed spaCy 3.8.11 / `en_core_web_sm` 3.8.0; English parser, tagger and lemmatizer enabled, **NER excluded**. Used saved SK-029 clause trigger spans and predictions unmodified for the disclosed comparator. Actor/object/date links were derived from grammatical attachments, not nearest-name/date rules; the constrained date matcher accepts directly linked “on” dates and temporal modifiers only. Whitespace was collapsed only in parser input, then exact spans were projected back and replayed against original physical-page digest, offsets and literal text. No canonical application eligibility claim.

Disclosed: six archived judicial excerpts, 24 events; five archived title excerpts, 24 titles. Fresh: four new passage scopes from the same authenticated archive (new passages, not unseen judgments), 15 event targets privately annotated and frozen before predictions; gold SHA-256 `10b236a75acc123859b677ed095ffe469e2d0895b34281d7a937094a4bfa8ffe`. No tuning after the disclosed score. Same grammar logic, shared frozen trigger list. No ordinary input failures. Both fresh misses were absent from the shared trigger output, not unprocessed input. These small authored panels are not independent qualification.

Mac-native supervised wall time **0.776 s disclosed, 0.561 s fresh**; peak sampled aggregate RSS **173.1 MiB, 163.9 MiB**; both zero new swapouts and verified worker exit / empty process group. Disclosed parser and extraction passes took 40.8 ms for events and 40.5 ms for titles; fresh grammar 17.3 ms. No artifact downloads or installations, no Gemma or LegalSeg, no NER model runs, OCR, integration, or application changes.

**Decision:** Preserve grammatical candidates for offline study only. The largest unresolved question is explicit speaker/statement ownership, not a larger inventory of entity names. Scope an independently annotated reporting benchmark if this line continues; do not auto-promote an allegation, prior ruling, or future direction into a completed event.
