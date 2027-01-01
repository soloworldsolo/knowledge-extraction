# Explicit legal literal discovery (offline, opt-in)

The existing atomic discovery command now recognises conservative printed
judge and advocate/counsel slots in English and Tamil and additional
FIR/Crime "Number" and Tamil "முதல் தகவல் அறிக்கை எண்" forms containing
a complete serial and four-digit year. Honorific words are excluded from
the exact name span; unknown, generic, multi-person and single-token
Latin slots abstain. Nonidentical overlapping incumbent person spans are
retained rather than generating a second conflicting observation.
The original No./CNR rules, source status checks, exact offsets,
identity/context-free provisional semantics and person-priority policy
are unchanged. A Tamil single token may be a name; the comparator only
observes the explicit printed slot and cannot determine identity, role,
claim truth or a relationship.

## Frozen fictional regression

Source 4ea94d33dd3987d631479f677eda1ce99887e4ab: all 12 existing
and added atomic-discovery tests passed (pytest). A direct comparison
used the identical 8 manually declared exact spans from the same
fictional test on incumbent main 312197f912d2b15df93702a36be47b08a980fce9
(tree identical to d579caa267dce44eb8f71ca04a7ca83ae8c7aaef) and this
candidate. Three admitted pages and one withheld partial page; all
counts are exact category, page and literal-span match, not approximate
name or semantic match. The gold specifically exercises this correction.

| Scope | Incumbent TP / FP / FN | Candidate TP / FP / FN |
| --- | ---: | ---: |
| Judge/advocate printed names | 0 / 4 / 4 | 4 / 0 / 0 |
| FIR/Crime printed IDs | 0 / 0 / 3 | 3 / 0 / 0 |
| CNR | 1 / 0 / 0 | 1 / 0 / 0 |
| Total | 1 / 4 / 7 | 8 / 0 / 0 |

Precision 20% → 100%, recall 12.5% → 100%, F1 15.38% → 100%;
duplicate exact spans zero in both. Existing tests also preserve
incumbent overlapping observations and denial of incomplete evidence.
This deliberately small tailored fixture is **not** representative
real judgment or model extraction quality. No model or LLM was called;
no private source, accepted assertion, graph relationship, runtime
enrollment or application integration was changed or tested.

Test log SHA-256
7a31e66378c8cfe7c15128f94cc1506ce059a413da978d80115e1e55e5e976e5.
Aggregate comparative log SHA-256
bae5a84008ef4f0ab188904f662b4764183136f6ed5c15b3ea06ef7549415a9c.
