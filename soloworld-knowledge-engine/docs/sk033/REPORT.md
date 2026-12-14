# SK-033 — multi-hop expansion and contradiction discovery

## Evidence expansion

Used one scoped FIR in the archived trial/appeal family, then **separately** one issued TASMAC tender reference. No link was created between those seeds. The experiment traversed only typed, source-attested edges; a reached date or statute is reported with its path and subject, not automatically reassigned to the FIR.

| Newly reachable at exact shortest depth | One hop | Two hops | Three hops | Four hops | Unique total |
|---|---:|---:|---:|---:|---:|
| Judicial FIR seed | 5 | 6 | 3 | 3 | 17 |
| Tender seed | 3 | 7 | 3 | 0 | 13 |
| Total | 8 | 13 | 6 | 3 | 30 |

Compared with the eight direct results, up to four hops exposed **22 additional path-qualified observations**. These include already recorded atoms and links, not 22 new historical facts. On this small authored, source-reviewed panel, there were **zero unsupported emissions**, one duplicate conclusion withheld (an alternate route to the same appeal), one invalid transition rejected (a cited precedent is not the FIR's proceeding), and one unsupported station slot held. All **31 retained proof paths** for 30 conclusions, including the duplicate witness path, replayed exact source file digest, physical page, native-text digest and Unicode offsets. Paths contained one to nine distinct source spans; 60 witness atoms were checked. This is not independent qualification or evidence that arbitrary longer paths are reliable.

Representative judicial path: **FIR → trial proceeding → appeal proceeding → appellate decision → operative disposition**. Admission dates belong to the admission order, not to FIR registration or final judgment. The tender path reaches the annexure, listed monthly minimum, municipal rate, statutes referenced in the tender, and three government-order identifiers with dates printed in the tender. Those citations neither authenticate the original government orders nor establish an award or payment.

## Actual contradictions and provenance

Reviewed eight candidate comparisons. **Two actual discrepancies were flagged for review; neither is independently corroborated.** No fictional contradiction controls were run in this milestone.

| Observation | What the archive supports |
|---|---|
| Trial judgment date labels | Form A labels **20 Dec 2022** the judgment date; Form B labels **7 Dec 2022** the judgment date and separately labels **20 Dec** the sentencing date. The final page explicitly records pronouncement on **20 Dec**. That confirms what the pronouncement clause says; it does not explain the Form B label or establish a second judgment. Preserve both. |
| Tip-off time in the prosecution narrative | The trial recital gives about **6:00 a.m.**; the appellate recap gives about **6:15 p.m.** These are different printed descriptions of the same reported tip-off, not two independent eyewitness accounts. No underlying station record was verified. |
| FIR number on earlier arrest memos | The appellate court describes a chronology discrepancy. The originals of the earlier memos were not available here. Kept as a distinct chronology review lead, not another verified contradiction or allegation of fabrication. |
| Other comparison holds | A trial conviction and later appellate acquittal are different stages. A sentencing date is not automatically a judgment date. A municipal rate and village rate apply to different categories. A stated registration time and an “after” recital are not necessarily inconsistent. |

No verified independent pair attested the **same disputed proposition**. The trial, admission and merits documents each provide primary evidence of their own procedural act. But copied or alternate appellate renditions, repeated recitals from the same police/witness account, and a tender cover plus its own annexure do not add independent confirmations. The previously reported SK-032 interval remains a difference between two printed dates; it must not now be presented as a uniquely resolved judgment-to-judgment interval. This checkpoint does not overwrite the earlier measurement.

## Targeted recovery and operating limits

Eight bounded requests: recovered **five** exact witnesses (the trial pronouncement date, the printed FIR exhibit locator and three government-order dates as quoted by the tender). Held **three**: no unique printed CNR, original arrest memos absent, and original government-order texts not established. The recovered exhibit locator is not the original exhibit. Review workload: 30 distinct graph proposals (not 31), two discrepancy flags, and three unresolved searches. There was no human review-time measurement.

[Traversal and conflict rules](typed_paths.py) · [Aggregate metrics](metrics.json). Existing Mac watchdog: **0.146 s** supervised wall time, **49.0 MiB** peak sampled aggregate RSS, zero new swapouts, worker reaped and private group absent. Timing excludes the pre-run source snapshot; no OCR or model inference. The first exact-span check found an abbreviated statute cue before the freeze; the exact printed cue was used, without adding source text. No infrastructure, graph writes, integrations, deployment, or feature changes. SK-032 and all earlier checkpoints are unchanged, including **199/1,000** historical strict extraction matches.

**Decision:** Keep typed four-hop expansion as a review aid, and keep contradiction flags separate from findings. The highest-value evidence follow-up would be the original trial docket or signed record that distinguishes the judgment and sentencing dates.
