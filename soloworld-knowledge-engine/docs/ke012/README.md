# KE-012: bilingual deterministic extraction

**Decision: no broad qualification, integration or deployment.** Preserve the existing numbered FIR/Crime and CNR behavior. The new research extractor was frozen at **e681e5fc4a1108f48a44ab91352e99a6e75d1fe3**, a child of accepted KE-011 **8ae6563b5359c548de8399886d5087fd53152d55**, before opening the independently annotated held-out labels. No extractor changes followed held-out scoring.

KE-012 extends KE-003 V2 via the opt-in offline bilingual_mentions entry point. V1, V2 mentions and the narrow KE-007/008 FIR/CNR sidecar retain their original behavior. The study reviewed KE-003 V1/V2 (span boundaries and noisy quantities), KE-007/008 (narrow sidecar), KE-009 (source versus extractor losses), KE-010 (provenance and overlap), and KE-011 (trace limits). It does not reopen those findings. The [RAG companion](RAGPIPELINE_RECOMMENDATIONS.md) records actual printed conventions found in official Tamil court, land, order and procurement sources.

Rules use explicit bilingual labels, bounded same-row spans, longest listed titles and separate numeric normalization. Every candidate carries exact original Unicode quote and literal offsets, document/revision/page/digest, extractor version and rule. Unsupported owners are never inferred; a nearby person does not inherit a printed title. A printed trial/appellate cue does not make a case current or previous. A directly printed same-row order/date bridge is retained as context only. Partial-page candidates stay unresolved and cannot change eligibility. Repeated values at different offsets are distinct. No OCR repair, punctuation reconstruction, numeric date-order guessing, cross-row joins or legal-scope inference.

## Held-out strict results

18 independently annotated fictional pages, six each English, Tamil and mixed; judgments, orders, tenders, municipal expenditure and land records; 166 exact spans and hard negatives. Development examples are separate. Held-out SHA-256: 67fbf3bd441650fa968f90357ab28da4030e0b919f09611d1127e7057a2ce202. Normalized diagnostic counts are identical for this same-canonical-text panel.

| Arm | Matches / predictions | Precision | Recall of 166 | F1 |
|---|---:|---:|---:|---:|
| KE-003 V1 | 31 / 50 | 62.0% | 18.7% | 28.7% |
| KE-003 V2 | 48 / 66 | 72.7% | 28.9% | 41.4% |
| FIR/CNR sidecar | 10 / 10 | 100% | 6.0% whole set; **100% of its 10 in-scope** | 11.4% whole set |
| Frozen KE-012 | **114 / 128** | **89.1%** | **68.7%** | **77.6%** |
| KE-012 + KE-010 anchor-only | Not applicable: no archived predictions on held-out pages | — | — | — |

All 48 strict V2 matches retained; 66 new. Of 14 unmatched predictions, seven were exact-span generic case IDs where the reference assigned a current/prior role (safe abstentions on role, strict scoring losses), five times included terminal punctuation excluded by the reference, one designation was only a suffix of the longer title, and one compact token looked like a measurement but was not. There were 52 misses. No independent test was retuned or regenerated. Explicit ownership claims remained zero.

| Slice | Matches / references | Matches / predicted |
|---|---:|---:|
| English | 37 / 56 | 37 / 42 |
| Tamil | 42 / 52 | 42 / 44 |
| Mixed | 35 / 58 | 35 / 42 |
| Judgment | 23 / 41 | 23 / 30 |
| Government order | 22 / 29 | 22 / 23 |
| Tender | 24 / 34 | 24 / 27 |
| Municipal | 16 / 28 | 16 / 16 |
| Land | 29 / 34 | 29 / 32 |

## Category qualification

| Category | Exact / predicted / reference | Decision |
|---|---:|---|
| FIR / Crime | 6 / 6 / 6 | Preserve existing qualified behavior |
| CNR | 4 / 4 / 4 | Preserve existing qualified behavior |
| Money | 16 / 16 / 16 | Met sample targets; still research-only |
| Survey / subdivision | 11 / 11 / 11 | Met sample targets; still research-only |
| Government order | 7 / 7 / 7 | Met sample targets; still research-only |
| Statutory section | 4 / 4 / 4 | Met sample targets; still research-only |
| Generic case identifier | 1 / 8 / 4 | Not qualified |
| Current case | 0 / 0 / 4 | Not qualified |
| Prior case | 0 / 0 / 4 | Not qualified |
| Department | 12 / 12 / 13 | Not qualified |
| Property identifier | 6 / 6 / 13 | Not qualified |
| Procurement identifier | 7 / 7 / 8 | Not qualified |
| Date | 14 / 14 / 19 | Not qualified |
| Time | 6 / 11 / 15 | Not qualified |
| Designation | 5 / 6 / 16 | Not qualified |
| Quantity / percent | 13 / 14 / 18 | Not qualified |
| Exhibit / document | 2 / 2 / 4 | Not qualified |

Six groups met 95% precision and recall on this small sample, including the two already qualified. No new category is approved for activation. Admitted deterministic observations passed **100% canonical grounding** (128 held-out; 178 judgment) with zero wrong document/revision/page bindings, explicit ownership assertions, approvals, partial-page eligibility bypasses or duplicate deterministic keys.

## Original judgment replay

The frozen 22-page judgment and 1,000-reference inventory were not changed. Strict scoring requires same-page native literal projection; the second column allows **whitespace only**. Canonical grounding remains exact in both. This is historical development material and includes references outside the structured rule inventory. Generic case mentions are not credited as specific roles.

| Arm | Strict matches / predictions | Whitespace diagnostic matches / predictions |
|---|---:|---:|
| V1 | 53 / 115 | 56 / 115 |
| V2 | 113 / 189 | 127 / 189 |
| Narrow FIR/CNR | 6 / 7 | 7 / 7 |
| KE-012 | 110 / 178 | 125 / 178 |
| KE-012 + frozen KE-010 anchor-only | **196 / 644** | **225 / 644** |

Standalone KE-012 retained 103 strict V2 matches, added seven and lost ten on the historical judgment. It slightly regressed total recall there despite improving precision (61.80% vs 59.79%). The combined arm preserved all **141 strict** and **165 diagnostic** KE-010 matches and added **55 strict** and **60 diagnostic** beyond them. It suppressed **75** exact canonical prediction-key overlaps; reference overlap was 55 strict and 65 diagnostic. The strict combined precision/recall/F1 is **30.43% / 19.60% / 23.84%** on the *full* reference inventory. Do not add arm totals or confuse them with the held-out structured metrics.

KE-012 measured **11.345 ms / 19.53 MiB** held-out and **30.219 ms / 63.53 MiB** historical. V2 measured **3.171 ms / 19.41 MiB** and **12.325 ms / 63.34 MiB**. Combined deterministic extraction took 30.874 ms, with separate anchor adapter time in [the run receipt](results/historical-combined.json). Extraction time includes the FIR/CNR invariance check but not input loading or scoring; RSS is per-process peak including scoring and PDF reads, not host RAM. No model was called.

## Disposition and RAG coordination

- Keep the qualified FIR/CNR behavior. Validate money, survey, order and statutory rules on fresh real bilingual evidence before any promotion. Mixed-language case-role labels, date/time boundaries, title hierarchies, municipal property forms and unseparated unit syntax need new independent experiments.
- Do **not** auto-assign case roles from headings or neighboring labels, reconstruct punctuation from approximate spelling, replace a full designation with its suffix, or treat compact letters next to digits as a measurement without explicit justification. Use fresh controls after design changes, not this held-out oracle to tune.
- **None of the 93 known missing same-page source occurrences** became a verified match, including in the offline union. Treat furniture, character/serialization losses and clipped rows as upstream; do not “recover” a value missing from immutable source text. The [separate recommendations](RAGPIPELINE_RECOMMENDATIONS.md) address revision-bound furniture metadata, exact date/row roles, serialization integrity and explicit unknowns without any RAG code or data change.
- Both app mains and benchmarks are unchanged. No model or dependency downloads, inference, deployment, approval, auth/SQL/infrastructure changes, or KE-013. Review before activating anything.

[Aggregate JSON](results/aggregate.json) · [category comparison CSV](results/category-comparison.csv) · [individual results](results/) · [development controls](test_bilingual.py) · [offline benchmark](benchmark.py). The benchmark accepts authorized private inputs explicitly; source documents, held-out texts/labels, candidate joins and occurrence evidence are not in this branch. **211 tests passed** with one expected injected-LangExtract schema warning.
