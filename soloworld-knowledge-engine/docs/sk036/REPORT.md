# SK-036 — generalizable knowledge primitives

**All 11 SK-035 answerable questions were representable once exact, scoped inputs were manually supplied.** The frozen extraction templates were not changed or executed again. This is an input-sufficiency result, not an automatic extraction gain.

| Panel and input | Correct / emitted | Recall | Unsupported | Required abstentions held |
|---|---:|---:|---:|---:|
| Real archive A: saved machine observations | 0 / 0 | 0/11 | 0 | 3/3 |
| Real archive B: reviewed typed observations, direct fields only | 4 / 4 | 4/11 | 0 | 3/3 |
| Real archive C: same reviewed inputs, generic graph rules | 11 / 11 | 11/11 | 0 | 3/3 |
| Separate fictional controls B: reviewed typed input, direct only | 1 / 1 | 1/8 | 0 | 4/4 |
| Separate fictional controls C: same inputs, generic graph rules | 8 / 8 | 8/8 | 0 | 4/4 |

Precision was undefined for the empty automatic arm and 100% for each non-empty arm on these small panels. The fictional panel was independently authored without access to the implementation or predictions; it is not a real-document qualification. The reviewer typed scopes and links into exact source witnesses before these queries ran. The generic graph did not extract or independently verify those semantic links.

## Where the eleven failed

- **Missing atomic extraction or typing: nine questions.** The saved observations lacked the required trial identifiers, procedural dates/dispositions, two competing values under the same date predicate, or Gazette order/period observations. This is not equivalent to the original documents lacking them.
- **Missing contextual binding: one question.** The single-appeal docket existed as a literal, but the saved output had neither a scoped FIR seed nor a typed bridge connecting it to the trial and appeal. No wrong contextual binding was emitted; the binding was missing.
- **Incomplete one-to-many input: one question.** Reviewed page routing preserved one docket literal for the three-appeal family, not all three or their shared trial links. Across both families only **three saved case mentions representing two distinct literal values** were available. None carried a complete identity scope.
- **Document-specific assumptions contributed to these failures.** The frozen harness expected a particular parenthesized FIR caption, a single docket, specific disposition wording, and a Tamil Nadu order template. It also asked a narrower clock-disagreement question than the new trial-date conflict. These causes overlap the input failures above; they are not additional missed questions.
- **Representation versus reasoning:** The original one-answer projector did not express a set of appeal endpoints. The existing graph traversal already did once a generic set-valued projector was used. After reviewed input and that projection, no residual reasoning miss appeared on this panel. This does not prove the graph handles every jurisdiction, query or ambiguous record.

## Reusable primitives

- **Identifiers:** Keep exact printed literals and source spans separate from keys scoped by jurisdiction and authority/court, identifier class where applicable, and year. Missing scope means no identity join. No person merge by name.
- **Proceedings:** Model directed reviewed edges from FIR to trial and trial to each appeal. Use a separate merits-order node for disposition; a shared disposition may be reachable from several appeals without becoming three independent witnesses. Do not replace the set with a single selected docket.
- **Citations and dates:** A document’s citation to an order is not its own issuance. Keep issue date, effective date and policy bounds as distinct predicates; retain temporal roles and source anchors. The two Gazette orders share a date and department but remain distinct.
- **Financial ownership:** On the separate controls, a printed shop-17 minimum stayed separate from the adjacent shop and from its later awarded amount. The minimum/award comparison was a successful predicate-separation control, not a statement that cash was paid. SK-035’s real wrapped-row mechanism was not rerun.
- **Conflicts:** Match the verified subject, predicate, record/stage and statement status before comparing values. The two printed trial dates were returned together as a possible **same-source** conflict. No true date was selected. A cited allegation did not become a disposition or established fact.

The archive graph added seven answers beyond its four direct fields: six judicial reachability answers and one scoped conflict flag. All emitted answers retained exact source proof; archive graph paths contained **1–10** distinct witnesses. The controls kept all four no-answer cases unresolved, including equal bare FIR and case numbers under different scopes. Review queue: 11 archive proposals and eight control proposals, not measured review time.

[Generic projection](typed_projection.py) · [Measured aggregates](metrics.json). The existing traversal, identity and conflict kernels were reused unchanged; the projection contains no authority names, case IDs or family-specific extraction patterns. Mac watchdog: **0.136 s**, peak sampled RSS **48.2 MiB**, zero new swapouts and verified worker exit. No models, installations, applications, services, database writes, or feature changes. Gemma and LegalSeg remain suspended. Historical **199/1,000** strict (228 whitespace-equivalent) is unchanged.

**Decision:** Improve typed extraction and binding upstream before adding more graph rules. Keep the representation and evidence-path checks available for review; do not activate automatic intake on the strength of oracle-fed results.
