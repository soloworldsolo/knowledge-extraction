# SK-031 — atomic knowledge graph diagnostic

**Scope made identity comparisons safer. It did not recover missing source observations.** This is a small offline research panel, with no persistent graph, automatic identity merge, or complete event assertion.

## Actual evidence: 12 queries, six supported answers

| Arm | Correct / emitted | Derived precision | Recall | Proposals to review |
|---|---:|---:|---:|---:|
| A — individual observations, no deduction | 0 / 0 | Undefined | 0% | 0 |
| B — saved extraction + shared reviewed context, bare identity | 3 / 3 | 100% | 50% | 3 |
| B — saved extraction + shared reviewed context, scoped identity | 3 / 3 | 100% | 50% | 3 |
| C — reviewed atom oracle, bare identity | 6 / 7 | 85.7% | 100% | 7 |
| C — reviewed atom oracle, scoped identity | 6 / 6 | 100% | 100% | 6 |

This measures derived answers only: A retains useful atomic observations; zero derived answers is by construction and not an extraction score. B recovered one explicitly witnessed appeal-to-leave link, the **21-day** difference between the recited arrest date and printed detention-order date (not a custody or legality conclusion), and **₹6,17,800/month** across three saved listed-minimum rows (not an award or payment). B used the saved extraction outputs plus pre-attested relation/record context shared across the arms; it did not discover that context itself.

C added two procedural links and a two-hop appellate lineage. Both missing case endpoints were absent at the required exact spans in saved predictions. These account for all three B misses; C demonstrates reasoning with reviewed atoms, not automated semantic recovery. Actual C-bare also proposed tying two identical FIR strings without proof that the second occurrence was scoped to the same police station. C-scoped held that proposal; this is an unsupported assertion, not proof that the two records are different. Actual cross-document same-FIR, CNR and repeated tender identities lacked a positive authenticated pair in this replay, so they are not claimed as real-world successes.

## Collision, scope and corroboration controls

On **23 separate fictional queries**, nine have a supported deduction. Bare identity returned 16 proposals, including seven unsupported joins (56.3% precision); scoped identity returned nine supported proposals and zero unsupported joins, retaining all nine. The seven collision cases covered different or missing FIR jurisdiction/station, mismatched proceeding scope, different tender/issuer, repeated person name and a case reference without an established role. This cut the review queue from 16 to 9 on the control panel, not a measured reduction in human review minutes.

The controls also exercised shared scoped FIR and CNR literals, cross-document same-case references, direction of appeal, scope for reused shop/tender identifiers, missing date ownership and same-edition conflicting numeric fields. The conflict output is a review flag, not a claim about what is true. Corroboration required distinct source digests **and independently supplied origin assertions**; a repeated police-book origin could not corroborate itself. The real panel did not establish independent cross-document corroboration. Actor identity, allegation versus finding, current versus cited proceedings and dates from unrelated records were never inferred from co-occurrence.

## Evidence, limits and runtime

Replayed **264** distinct source-span/type observations from saved judicial name/identifier and grammatical outputs, including 43 triggers and 13 grammatical actor spans. The archived NER furnished one FIR-like literal, but no saved CNR occurrence was authenticated in this replay. CNR coverage is fictional-control only. Reviewed and saved graph projections used 19 and 15 named graph atoms respectively; most literal observations lacked a scope or did not participate in the bounded questions. The three tender rows came from the saved CSV and were matched back to the exact original PDF row and amount, in the context of the printed tender header. The two 21-day dates came from different printed fields with separately attested roles. No inference supplied omitted values.

Each retained atom has source file digest (used internally as offline document/revision identity), physical page, native-text digest and exact Unicode span. The appeal proof traversed printed witness spans; the transitive result had a five-atom path. Scoped B emitted paths of 2–3 atoms, C 2–5. Scope annotations are supplemental evidence, not canonical offsets or proof of publishing authority. Do not treat distinct files as independent by default. There was no eligible disposable Neo4j fixture verified, so no Cypher execution or production service access.

Runtime **0.133 s** under the existing Mac watchdog, peak sampled process-tree RSS **51.5 MiB**, zero new swapouts, worker reaped and process group gone. An initial source-binding check stopped before graph evaluation because designation results came from a separate archive; the successful run validated and used the proper frozen source pages. No extraction/model reruns, installs, production changes or service starts. Gemma and LegalSeg remain suspended.

[Reasoning rules](graph_diagnostic.py) · [Aggregate metrics](metrics.json). Private evidence paths remain local. The historical judgment score is unchanged (**199 strict / 1,000; 228 whitespace-equivalent**); no graph deduction is counted as a recovered extraction reference.

**Recommendation:** Use scoped, source-backed paths as a research review queue. The biggest demonstrated gain would come from grounding missing case endpoints and explicit case-link witnesses, not adding more graph rules.
