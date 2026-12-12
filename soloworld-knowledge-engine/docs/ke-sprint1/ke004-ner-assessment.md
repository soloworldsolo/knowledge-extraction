# KE-004: entity extraction, small local baseline and candidate scan

## Measured installed CPU arm

Verified the existing ARM64 spaCy 3.8.11 / `en_core_web_sm` 3.8.0
installation against the 26 file digests in the previously approved local
E7 run. Only tok2vec and NER were loaded. Two frozen English pages (fictional
judgment and tender) from the separate six-page model panel, 23 exact
target spans. Strict match requires category, exact literal, identical
Unicode offsets and physical page. Official upstream:
[spaCy English model documentation](https://spacy.io/models/en#en_core_web_sm).

**6/23** spans; measured **6/10** precision on mapped predictions
(three additional predictions did not map to this inventory). In the five
mapped taxonomy types: 6/11 recall. Dates 3/3; people 2/4; organizations 1/2;
quantity 0/1; money 0/1. No case/tender ID, designation, action or statement
was recovered. The model absorbed designations or leading articles into
some entity spans. Cold import/load 999 ms; page inference 9.1 and 2.9 ms;
peak process RSS 143 MiB. This is a process-only peak, not aggregate system
memory. No Tamil inference. Existing English general NER is a comparator
only, not a remedy for designation/identity ownership.

## Reviewed alternatives, not run

- [GLiNER small v2.1](https://huggingface.co/urchade/gliner_small-v2.1/tree/main)
  and [multilingual v2.1](https://huggingface.co/urchade/gliner_multi-v2.1/tree/main):
  reported 166M/209M parameters; artifacts about 611 MB / 1.16 GB per
  weight alternative. Multilingual coverage does not establish Tamil
  judicial precision. No authenticated local GLiNER weights or package.
  [Community INT8 ONNX](https://huggingface.co/onnx-community/gliner_multi-v2.1/tree/main/onnx)
  is a derivative (~349 MB); not demonstrated authentic-runtime parity.
- [AI4Bharat IndicNER artifact](https://huggingface.co/ai4bharat/IndicNER)
  and [Naamapadam paper](https://aclanthology.org/2023.acl-long.582/):
  Tamil explicitly supported in the training corpus, generic person,
  location and organization only. Artifact metadata lists MIT and a
  667 MB PyTorch weight; exact artifact card and paper describe different
  architecture names, so don't infer they identify the same configuration.
  No judicial-role, dates or FIR-authority claim; no local model artifact.
- [OpenNyAI English legal small](https://huggingface.co/opennyaiorg/en_legal_ner_sm/tree/main):
  6.53 MB packaged model, [exact metadata](https://huggingface.co/opennyaiorg/en_legal_ner_sm/raw/main/meta.json)
  requires spaCy >=3.2.2,<3.3.0, not the installed 3.8 runtime.
  Package metadata and hosting license header differ; confirm exact release
  license. A compatible historical ARM64 wheel exists for an older Python
  ABI, not proof of compatibility with the current isolated 3.13 runtime.
  No artifact or compatible runtime was staged.

**Disposition:** model-free/current-cache work completed; specialist local
English/Tamil or GLiNER inference is blocked by missing reviewed artifacts
and, for some, the exact compatible runtime. Observed available disk during
screening approximately 130–200 MiB. Candidate weights/dependencies were not
downloaded or installed. If separately authorized later, prefer one isolated,
pinned English legal small configuration with reviewed licensing/runtime, or
one Tamil-specific configuration after sufficient storage is made available
and load-path provenance is qualified. Neither is a prerequisite for continuing
the remaining sprint work.
