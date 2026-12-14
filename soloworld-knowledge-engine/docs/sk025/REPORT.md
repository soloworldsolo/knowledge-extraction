# SK-025 — Independent English specialist NER validation

**Research verdict: not qualified, even as a person-name extractor.** The same OpenNyAI small legal model and projection used in SK-023B found 41 of 108 exact names. Precision 91.1% missed the 95% target; recall 38.0% missed the 90% target. Keep it research-only. No model or mapping was tuned on this panel. No changes to either application, eligibility, history, or production. Gemma remains suspended.

## Panel and provenance

Six judgments, 26 preselected English passages: criminal, civil, land acquisition, and review of official administrative/police conduct (the latter procedurally a criminal appeal). Independent prediction-blind reviewers supplied the Madras panel and additional land passages; the remaining passages were manually annotated before model dispatch. The panel had 108 name occurrences, 35 selected organization references, 39 selected designations and 38 explicitly supported auxiliary role labels. The frozen primary name metric uses all 108 occurrences. Repeated spellings, initials, quoted case names, named and unnamed officers/witnesses, caption organizations, honorifics and literal bare roles were kept distinct. Name policy excludes salutations and office titles, includes initials as printed, and does not merge identities. There were 16 repeated-literal groups and 33 occurrences beyond their first literal appearance.

Four Supreme Court PDFs were judiciary-hosted: [criminal](https://api.sci.gov.in/supremecourt/2026/33644/33644_2026_9_8_75238_Judgement_13-Oct-2026.pdf), [civil](https://api.sci.gov.in/supremecourt/2017/40404/40404_2017_13_1501_67367_Judgement_12-Jan-2026.pdf), [police-administrative review](https://api.sci.gov.in/supremecourt/2026/42208/42208_2026_2_1502_75852_Judgement_02-Nov-2026.pdf), and [land](https://api.sci.gov.in/supremecourt/2022/8206/8206_2022_6_1501_66446_Judgement_04-Dec-2025.pdf). The two Madras samples were court-issued judgments from accessible PDF copies; no equivalence to a RAG canonical revision is claimed. [Madras criminal judiciary record](https://mhc.tn.gov.in/judis/index.php/casestatus/viewpdf/2038201); decisive sample bytes came from the [criminal PDF mirror](https://www.livelaw.in/pdf_upload/a-vignesh-v-state-627825.pdf) and [land PDF mirror](https://pub-cc8438e664ef4d32a54c800c7c408282.r2.dev/fd577bb3-162b-424d-8a64-fa8d8033004d.pdf), the latter bearing neutral citation 2025:MHC:2746. Complete original PDF SHA-256s, physical page identifiers, native-text page digests and exact Unicode offsets were checked offline. All 140 raw emitted spans matched the frozen source at their claimed offsets; zero wrong source bindings in this native diagnostic. No authenticated revision-pinned canonical snapshot was available for these passages. These are native-text observations only, never application-admitted evidence. “Previously unseen” is relative to project evaluations, not a verified claim about the model’s training corpus. The civil judgment contributes 52 names, so the micro-average is not a population estimate.

## Results

| Category | Gold | Predictions | Exact correct | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Person-name, unchanged projection | 108 | 45 | 41 | 91.1% | 38.0% | 53.6% |
| Organization, selected reference lane | 35 | 11 | 7 | 63.6% | 20.0% | 30.4% |
| Designation, selected reference lane | 39 | 0 | 0 | Undefined | 0% | 0% |

| Document | Gold | Predicted | Correct |
|---|---:|---:|---:|
| Supreme Court criminal | 7 | 4 | 4 |
| Supreme Court civil | 52 | 19 | 18 |
| Supreme Court police-administrative review | 7 | 2 | 2 |
| Madras High Court criminal | 12 | 5 | 5 |
| Madras High Court land | 21 | 6 | 5 |
| Supreme Court land | 9 | 9 | 7 |

The four false person predictions were exact-boundary errors: three included extra source characters around the name and one overlapped without fully containing the gold name. None was wholly disjoint from a gold person span. No duplicate observations or identity links. Of 67 misses, 21 had exact boundaries under native party tags excluded by the frozen person projection (18 PETITIONER, 3 RESPONDENT); 31 overlapped a partial or differently labeled model span, and 15 had no raw overlap. This explains part of the miss rate, not a valid post-hoc recovery: party tags can denote organizations. Leave the projection unchanged, and do not promote party tags as person observations.

Native roles remained a separate diagnostic. Of 50 role emissions, 9 matched an explicit reference role at the exact name, 8 conflicted with a reviewed role at the exact name, 15 landed on exact person spans without role gold, and 18 had no exact person span. Do not turn the unbenchmarked roles into known wrong associations or report semantic relationship recall. The frozen scorer’s narrower set of role labels contains 32 positive references, so its 9/32 (28.1%) is restricted to that set; it is not recall over all semantic roles. Zero standalone designation emissions is a schema coverage result, not proof that no titles were present.

## Runtime and integrity

Existing artifact and CPU environment, no downloads of software/model, installs or configuration changes. The spaCy W095 warning remained present: the model declares >=3.2.2,<3.3.0; tested runtime is 3.8.11. The exact successful compatibility canary was reused. Active benchmark text inference summed 0.092 s, one supervised run 0.831 s including setup and shutdown. Peak sampled aggregate RSS 172,589,056 B (164.6 MiB); zero new swapouts; worker reaped, private group absent. The 6 GiB ceiling, original supervision and single worker were preserved.

Freeze: index SHA-256 `62b894fa8babad03cbafcea60d330c8374d618093d6306cfa91207128653f36f`; panel `e84c26ebc9530220052febd14992576c493dd31e9d77824c134b38fa47e5e41a`; gold `177c9ef5fcacf731c426ad117926ab3ca77c87d98e3f40d8b985a06eb27e7138`. Output metrics `fa23719e2d4c3ed284e545bca692cdad107238f57113fe6703bda73a3763abd9`; resource receipt `19bc57dc6ce915bfb676d87c4ab06e0584aa79c0c95d2ce70575e1d916ef9e1b`. Original PDFs, quotes, predictions and occurrence-level gold stay private.

## Prepared only: GLiNER organization and designation comparison

Use [GLiNER Small v2.1](https://huggingface.co/urchade/gliner_small-v2.1/tree/4e091416cf7c3481db542c2a3d26156916f3a47f) English, Apache-2.0; 166M parameters, pinned revision `4e091416cf7c3481db542c2a3d26156916f3a47f`. Exact weight `pytorch_model.bin` 610,652,234 B, SHA-256 `1d4e83e4e4ae4ae0a4fbc81a32ee6de480fb341650d73e808088bb2800312de4`; matching model config 477 B. [DeBERTa-v3-small](https://huggingface.co/microsoft/deberta-v3-small/tree/a36c739020e01763fe789b4b85e2df55d6180012) support files only: tokenizer `spm.model` 2,464,616 B, SHA-256 `c679fbf93643d19aab7ee10c0b99e460bdbc02fedf34b92b05af343b4af586fd` and config files 578 B and 52 B; do not fetch backbone weights. Candidate fingerprint totals 613,117,957 B excluding runtime. [Upstream v0.2.30 loader](https://github.com/urchade/GLiNER/blob/v0.2.30/gliner/model.py) supports `weights_only=True`; dependencies and native compatibility are not verified. No approval or download is inferred.

For a separate approval, restrict to labels `organization` then `official title or occupational designation`, threshold 0.5 fixed, CPU/offline, with complete prevalidated token coverage and exact native span replay. Reuse the 35/39 frozen references only as a *disclosed paired diagnostic* beside current OpenNyAI 7/35 and 0/39. Use a fresh prediction-blind qualification set for any later adoption. Report boundary errors, omissions, overlaps/nested spans, and model abstention separately. No role assignment or identity merging. Before authorization verify dependency closure and an isolated synthetic offset/resource canary plan, with the same 6 GiB and swap rules. No GLiNER download, installation or inference occurred.
