# SK-028 — beyond named entity extraction

SK-027A is closed. This checkpoint reuses its saved private predictions and unchanged 73-reference packet. Neither NER model ran again. No application changes or artifact acquisition.

## Exact person-name union

All saved windows passed the frozen literal, original Unicode offset and native source-key checks. The unit is a source occurrence, not a person identity. Union keys are document digest, physical page, native-page digest, and exact start/end offsets; duplicate windows do not add a prediction. Applied the same frozen boundary check to GLiNER only, without the 0.80 confidence gate.

| Arm | Correct / emitted | Recall (17 names) | Precision | F1 |
| --- | ---: | ---: | ---: | ---: |
| OpenNyAI saved | 10 / 12 | 58.8% | 83.3% | 69.0% |
| GLiNER original label, boundary only | 8 / 8 | 47.1% | 100% | 64.0% |
| **Exact union, original label** | **14 / 16** | **82.4%** | **87.5%** | **84.8%** |
| Exact union, short-label arm | 14 / 17 | 82.4% | 82.4% | 82.4% |

In the original-label union, four correct names agreed exactly, six were unique to OpenNyAI, and four were newly contributed by GLiNER. GLiNER added no false spans; both remaining errors came from OpenNyAI. The short-label arm added the same number of correct names but one new error. This is exploratory, not qualification, and no identities or roles are merged.

## Printed designation diagnostic

[Token and head/modifier candidate](designation_diagnostic.py) uses general occupational and official head words with bounded adjacent modifiers and selected suffixes on the unmodified native excerpt. It does not use named people, source-specific expressions or reference values as features. Scanned once; no tuning from the 24 disclosed labels and no GLiNER label permutations.

**15/24 exact (15/25 emitted): 60.0% precision, 62.5% recall, 61.2% F1.** The nonexact outputs included eight predictions overlapping a designation reference and two without overlap; seven of the nine missed references had a nonexact overlapping prediction. This is primarily a full-title boundary problem, not solved by increasing title vocabulary alone. These are broad exploratory comparisons with the saved GLiNER short-label result (2/24, 2/2 emitted), not independent qualification.

Small authored checks: 5/5 complete title targets detected; 5/5 negative or conservative-abstention sentences emitted nothing. Tests include named and unnamed titles, multiword prefixes and a postpositive rank; abstentions included an unresolved possessive office mention. No inference of which job someone holds, or creation of a person-role association.

## Rhetorical role

The next specialist candidate is the publisher's [LegalSeg adjacent-context InLegalBERT](https://huggingface.co/L-NLProc/LegalSeg_InLegalBERT), evaluated against an explicit cue/heading baseline. [LegalEval](https://aclanthology.org/2023.semeval-1.318/) and [LegalSeg](https://aclanthology.org/2025.findings-naacl.63/) define rhetorical function, not whether the underlying claim is true. Score native model classes separately against prediction-blind, source-pinned target sentences; independently label procedural history versus current case, attributed facts, party arguments, reasoning, findings, final orders, quote source and statement status. The seven-class LegalSeg candidate has no dedicated procedural-history or finding class: report these as gap analyses, never infer those labels from “Facts,” “Reasoning,” or “Decision.” Do not dispatch or score with an unverified exact checkpoint class map. No specialist predictions were run in this checkpoint.

## Next event experiment

Freeze about 24 explicitly printed targets across six source-pinned judgment excerpts. Include filing, service, arrest/seizure and orders as distinct event types, and at least eight contrast cases across negation, proposed actions, reported allegations, quoted precedent, competing speakers/actors and adjacent dates. Annotate the exact trigger, explicit actor/action/object/date spans, voice/polarity, speaker and statement status separately. Mark omitted arguments and relative or ambiguous dates unresolved rather than inventing values.

Compare (A) a finite trigger-plus-sentence baseline and (B) the same trigger set with explicit clause, quotation and subject/object boundaries. Use exact existing native or canonical spans, never proximity joins or recovered text. Passive-agent and attribution controls must distinguish “X was arrested by Y” from “Y said X was arrested”; dates cannot cross the clause or quote boundary absent explicit evidence; “did not seize” is not a completed seizure. Report trigger precision/recall, exact per-slot scores, exact full-event matches, unsafe assertion flips, withheld slots and corpus coverage. No open-ended relationship generation, automatic approval, or integration. No event model was run in this checkpoint.
