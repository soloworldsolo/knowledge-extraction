# KE-014C: exact endpoint availability

**Research signal, not qualified.** Existing KE-013 remains frozen. Tested narrow explicit labels and exact full-value extraction with existing LangExtract 1.7.2 and KE-011 receipts. Additional endpoints carry canonical revision/page/Unicode offsets, not identities, roles or ownership. Partial source pages are not eligible for new discovery.

A fresh blinded panel comprised 12 English, Tamil and mixed snippets with 76 exact spans across ten categories, including blank fields and repeated or nearby actors. Same exact span/type metrics used for each arm.

| Arm | Correct / emitted | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| Frozen KE-013 | 7/7 | 100.0% | 9.2% | 16.9% |
| Explicit lexical extension | 7/7 | 100.0% | 9.2% | 16.9% |
| KE-013 + bounded LangExtract | 26/38 | 68.4% | 34.2% | 45.6% |

LangExtract adds 19 correct matches, but 12 proposals do not match an independently annotated exact span/type. At least two are same-span wrong-category errors. Exact source text does not validate its label or ownership. The broader KE-014 model-discovery arm had 98/155 hits and 57.3% precision on a different panel; no direct paired comparison against that historical run is claimed.

13 actual Gemma requests including a three-row canary. Eleven parsed nonempty chunks, one valid empty and one schema rejection. Zero retries, 3,195 prompt and 1,369 output tokens. 30.646 s, 5,046.8 MiB sampled aggregate peak, zero new swapouts, unloaded. Budget: 24 requests, 200 s, 230 output tokens with the fixed 6 GiB stop. [Aggregate breakdown](aggregate.json).

Do not activate either variant. Pre-validated typed source structure is a more defensible next input than reducing the type-validation requirement or broadly running another discovery prompt. FIR/CNR and KE-010 anchor behaviour remain unchanged.
