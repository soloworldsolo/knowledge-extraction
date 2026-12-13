# KE-013 pre-freeze independent regression review (redacted)

Reviewed only the existing KE-012 historical development material and its already-scored held-out panel; no new KE-013 inputs or labels were opened, no runner or applications were changed, and no models were called. Loaded the frozen KE-012 benchmark with original PDF/inventory/archived page receipts. Reproduced the V2 and KE-012 strict matched-reference index sets from the actual rules; no text or fixture values are published here.

## Historical judgment: all ten are genuine extraction regressions

V2 matched 113 strict reference occurrences; KE-012 matched 110. They share 103; KE-012 added 7 and lost 10. **All ten** lost occurrences are quantities: five explicit head counts and five explicit durations (four year units, one day unit). Against independently verified physical offsets and page-bound canonical text, the V2 candidates align to the original occurrences; KE-012 emits no overlapping candidate at any of the ten locations, even under whitespace-diagnostic scoring. They are not canonical boundary failures, source omissions, unsupported owner associations, or cases requiring a different category.

The cause is explicit: the incumbent V2 branch in `bilingual_mentions` applies a blanket suffix stop to time-interval and person/count words. Of the 49 historic V2 quantity predictions, **25** are removed by that suffix stop: 10 strictly matched the frozen reference and 15 did not. The same stop removes **zero** incumbent candidates from the old held-out panel. Unmatched historical candidates cannot be assumed false because annotation coverage and exact-boundary differences are distinct from factual errors.

| Historical quantity metric | V2 | KE-012 |
|---|---:|---:|
| Strict matched / predicted / reference | 24 / 49 / 53 | 14 / 24 / 53 |
| Strict precision | 49.0% | 58.3% |
| Strict recall | 45.3% | 26.4% |
| Strict F1 | 47.1% | 36.4% |

These five head counts are noun-bounded literal counts; the five durations are explicitly printed custody or sentencing interval values. Reintroducing all blocked candidates would be unsafe and does not follow from the ten positives. For a fresh research control, test a typed noun/count or unambiguous duration cue firmly bound to the same clause; separate discovery of an exact quantity span from any assertion of actor, beneficiary, validity, sentence start/end or legal effect. Use negatives that differ only by role or boundary (adjacent identifier, incidental times, generic conversational periods, parenthetical date fragments, and body-vs-header). No old instance or cue strings should be copied into new qualification material.

## Previously scored held-out: distinguish unsupported role output from missing role evidence

The frozen KE-012 arm reproduces 114 of 128 emitted candidates as strict exact matches against 166 targets. Independently classified all 14 unmatched outputs:

| Class | Count | Diagnosis |
|---|---:|---|
| Exact identifier, generic case category | 7 | All seven identifier spans are exact and carry no typed role (four current, three prior in the oracle). All seven source phrases actually contain local, immediately adjacent printed role cues. Frozen abstention is correct given its unsupported grammar; the source is not inherently ambiguous. Count these as case-role grammar coverage gaps, not false current/prior assertions or bad identifiers. General design: require a direct same-phrase typed cue and recognized case syntax with bounded separators. Abstain for bare references, headings, context-only assumptions, competing roles, citations, or any attempted nearby/cross-row inheritance. Do not expand the evidence literal to include the role cue; record the attesting span separately. |
| Time boundary overrun | 5 | Every candidate starts at the reference start and includes exactly one extra terminal U+002E. The clerk/filing/clock value is otherwise complete. Four mixed and one English. General design: separate lexed time token from surrounding punctuation; preserve internal abbreviation punctuation and exact quote offsets; test embedded abbreviations and period-delimited text independently. |
| Incomplete designation | 1 | Matched only the suffix of a longer printed title, omitting a modifier. No owner/authority assignment was justified. General design: recognize validated longer titles or fail closed on unresolved title modifiers; longest supported span first, no generic suffix substitution. |
| False compact quantity | 1 | Legacy quantity arm parsed a recognized compact unit within an unrecognized slash-joined identifier-like token. Boundary pattern does not exclude a preceding slash. Guard complete identifier/ratio boundaries independently of whether a typed ID rule recognizes the token; preserve truly standalone compact quantities under explicitly typed measurement context. No example value supplied. |

The seven case candidates are safe **abstentions on role**, not seven correct role extractions. Exact correct span is separately measurable. Five time overhangs and the title suffix are extraction-span defects, not automatically incorrect legal attribution. The one compact quantity is a spurious extraction. These are retrospective diagnoses, not an independent new-test qualification. Freeze candidate recovery/guards before scoring any new independent material, preserve qualified FIR/CNR behavior, and report both newly recovered spans and any ability to keep an explicit role unresolved.
