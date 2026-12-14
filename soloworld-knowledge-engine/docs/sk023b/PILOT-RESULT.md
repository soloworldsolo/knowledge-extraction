# SK-023B OpenNyAI pilot result

**Completed one approved CPU pilot. Useful person-name signal; no production qualification.** The verified 6,529,133-byte wheel matched SHA-256 `6cb24d7a553a5468dc1df36440408074398da7067497beaa17fa55979925b2b6`, pinned upstream revision `1d172dff01f1dc5cb85c8016eecb3f4c6d0461d6`. Its wheel metadata and embedded model metadata both explicitly say MIT (no standalone license notice in the wheel); the hosting card says Apache-2.0. No redistribution. The wheel's embedded JSON was valid. The synthetic test produced three exactly grounded spans and then all four frozen excerpts ran once. spaCy 3.8.11 emitted W095: the model was trained with 3.2.2 and declares >=3.2.2,<3.3.0. This is tested compatibility for this canary, not supported-version compatibility or evidence to suppress the warning. No installation, environment changes, services or dependency updates.

| Surface | Exact category hits / gold | Predictions | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| People | 20/21 | 21 | 95.2% | 95.2% | 95.2% |
| Organizations | 3/8 | 3 | 100% | 37.5% | 54.5% |
| Standalone designations | 0/16 | 0 | Undefined | 0% | 0% |
| Combined literal track | 23/45 | 24 | 95.8% | 51.1% | 66.7% |
| Participant roles | 14/23 | 18 | 77.8% | 60.9% | 68.3% |

All 29 native model spans exactly matched slices in the frozen diagnostic text; two native labels were outside the scoring taxonomy. No duplicate scored observations. Literal label accuracy among exact predicted spans was 23/23. Participant exact-span-only matches were 15/23 (15/18 precision); one exact participant name was incorrectly classified as a judge instead of lawyer. Another emitted judge span had no exact role-reference match. There were two unsubstantiated petitioner labels on this panel; the printed appellant reference was not substituted. Lawyer results were 12/20, all 12 correctly labeled. Exact source text is not proof of correct contextual role or eligibility.

Wall time 0.720 s including supervision and cleanup; four excerpt calls summed approximately 0.009 s after model load. Peak observed aggregate process-tree RSS 160,546,816 B (153.1 MiB); zero new swapouts. Worker reaped and private process group absent. No Gemma runs, retries, OCR, changes to mains, or publication of source/prediction records.

**Decision:** retain as a person-span candidate only. Do not trust its roles or promote a small counsel-heavy panel to general English or Tamil qualification. For the next separate experiment, prefer unseen district and high-court passages with different parties and role cues, and a prediction-blind GLiNER designation-only comparison if specifically authorized. Do not rerun generic spaCy or change historical scores. No historical metric directly comparable to this panel.

Public integrity references: frozen metrics digest `28f8bec742d1fbf294f508230692f38403db032b71c97aac9febd864f7d32ca4`; run-receipt digest `37b5add7bae83b48d9b2a0597eccf0b9d10d697539ab129bcd2fe022dc0a21b5`. Raw predictions remain private, with no canonical anchor or application admission.
