# SK-032 — graph-guided case recovery

The bounded search recovered **both missing case spans** and unlocked **all three** blocked SK-031 deductions. It did not rediscover the procedural links: the links were already supported by reviewed, exact printed clauses. The search used only the source page, each link's source offsets and the missing endpoint type, not the expected identifier values. The two automatic spans matched the separately reviewed source references exactly.

| Input to the three blocked SK-031 queries | Correct / emitted | Missing-input failures | Review queue |
|---|---:|---:|---:|
| Ordinary archived extraction | 0 / 0 | 3 | 0 |
| Recover High Court appeal endpoint only | 1 / 1 | 2 | 1 |
| Recover trial endpoint only | 0 / 0 | 2 | 0 |
| Both graph-guided deterministic endpoints | 3 / 3 | 0 | 3 |
| Both human-reviewed endpoints | 3 / 3 | 0 | 3 |

There were **zero unsupported deductions** in the guided and human-reviewed arms. With both endpoints, two direct proofs used three atoms each and the two-hop appeal lineage used five. The trial endpoint alone cannot connect without the intermediate appeal endpoint. These are counterfactual evaluations of just the three blocked queries, not a repeat of completed extraction or graph benchmarks.

## What the graph asked for

- **Find the High Court appeal and trial case IDs.** Two searches, 111 and 151 Unicode characters respectively. An unscoped case-pattern scan on the same page emitted four possible literals, including the two targets, but supplied no procedural ownership. The guided pass emitted two endpoint candidates attached to specific link clauses. Court tier and printed case type are not globally resolved court identities.
- **Find the station for an unscoped FIR occurrence.** The pinned page had the FIR number but no explicit station link admissible to this automatic pattern. The request withheld the attribute. It did not borrow the station from the header or from a neighboring police mention.
- **Find the printed role of a date.** An exact phrase tied the date to a detention order. It supports the date *printed on the order*, not when it was executed or the duration of detention. This witness check was not counted as a third recovered case endpoint.

## New archived evidence: 11 reviewed queries

Different from the SK-031 fictional controls. The reviewed source anchors and expected results were frozen before graph evaluation; this is a small, authored archival check, not a multi-reviewer or representative qualification.

| Identity handling on reviewed atoms | Correct / emitted | Precision | Recall | Unsupported | Review queue |
|---|---:|---:|---:|---:|---:|
| Bare string equality | 6 / 8 | 75% | 100% | 2 | 8 |
| Scoped evidence | 6 / 6 | 100% | 100% | 0 | 6 |

The archive supplied **five genuine cross-document positives** in one judicial proceeding family: a shared scoped FIR in separate trial and appellate judgments; an express trial-to-appeal link; the same appeal docket in its admission order and later judgment; and two intervals from printed dates (913 days trial judgment to appeal judgment; 862 days admission order to appeal judgment). The FIR scope was reviewed with the named respondent police unit, explicit recital and linked trial record; the isolated short number would not have been enough. These are source relationships, not factual findings about the events alleged.

The sixth positive was an exact tender identity repeated across a cover and an annexure **in the same PDF**, not a cross-document corroboration. The distinct archived tender was kept separate. No verified cross-document repeated-tender/shop identity or shared printed CNR pair was found. The CNR-like trial filename was not accepted: a native-text scan of 36 pages in the trial, admission, appeal and alternate rendition returned zero printed candidates; this is not proof none are visible. A different rendition of the same decision was not counted as independent corroboration.

Bare matching added two unsupported review items: a repeated person name and an equal FIR string with unverified scope. Scoped matching also withheld a cited precedent as a current proceeding. Accepted proofs used two or three graph atoms, expanding to two to seven exact source witnesses when scope receipts are counted. Review workload here means proposals/paths to inspect, not human review minutes. No new graph rules were needed.

## Evidence and resources

[Recovery rules](case_slot_recovery.py) · [Machine-readable results](metrics.json). Source PDFs and native text were digest-pinned and physical page/Unicode spans were replayed. The archive benchmark includes distinct PDFs as well as one same-PDF tender check; it does not establish independent factual corroboration or application canonical eligibility. The benchmark and private review paths remain local. Frozen archive reference digest: `6e9071bf8324a2af061207ece62003108bf45ef7f40918bcb13b2456e1cbc776`.

The existing Mac watchdog measured **0.137 s** for the supervised recovery and graph test, **48.9 MiB** peak sampled process-tree RSS and **zero new swapouts**. The timing excludes materializing the archived native pages before freeze; no OCR was used. The worker exited and its private process group was absent. No inference, production writes, integrations, services or feature activation. SK-031 actual and fictional results were left untouched. Historical extraction remains **199 strict / 1,000** (228 whitespace-equivalent); no case recovery or deduction here was added to it.

**Recommendation:** Use missing structured slots to request narrowly bounded source evidence. Keep cross-page scope and ambiguous identifiers in review unless printed role or identity evidence independently establishes the link.
