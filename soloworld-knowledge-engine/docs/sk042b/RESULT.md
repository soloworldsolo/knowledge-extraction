# SK-042B: corrected specialist execution complete

**44/44 approved CPU inputs completed:** 26 GLiNER windows across the 22-page judgment and 18 dependency-parser pages containing 65 previously saved triggers. The exact token-ID parity gate passed before any GLiNER call. **No OpenNyAI rerun.** The [earlier partial run](../sk042/ARM-D-RESULT.md), [weights-free preflight](REPORT.md), original 1,000-reference benchmark and separate **KE-015 199 strict / 228 whitespace-equivalent** checkpoint are preserved.

## Cumulative literal extraction

Each arm uses the same frozen 1,000-reference inventory. Strict and whitespace-equivalent refer to the existing value contract, with exact physical native source identity and correct category required. Overlapping same-type exact occurrences were merged before reading reference labels; conflicting types remain separate. Unmatched observations count against precision and are not all proven false facts.

| Arm | Contract | Correct | Predictions | Unmatched | Duplicate matches | Missed | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Saved union + OpenNyAI baseline | Strict | 268 | 802 | 534 | 0 | 732 | 33.42% | 26.80% | 29.74% |
| Baseline + GLiNER | Strict | 293 | 855 | 562 | 0 | 707 | 34.27% | 29.30% | 31.59% |
| Baseline + parser dates only | Strict | 268 | 802 | 534 | 0 | 732 | 33.42% | 26.80% | 29.74% |
| Baseline + both | Strict | **293** | **855** | **562** | **0** | **707** | **34.27%** | **29.30%** | **31.59%** |
| Saved union + OpenNyAI baseline | Whitespace | 288 | 802 | 514 | 0 | 712 | 35.91% | 28.80% | 31.96% |
| Baseline + GLiNER | Whitespace | 312 | 855 | 543 | 0 | 688 | 36.49% | 31.20% | 33.64% |
| Baseline + parser dates only | Whitespace | 288 | 802 | 514 | 0 | 712 | 35.91% | 28.80% | 31.96% |
| Baseline + both | Whitespace | **312** | **855** | **543** | **0** | **688** | **36.49%** | **31.20%** | **33.64%** |

GLiNER contributed **25 strict / 24 whitespace-equivalent new matches**: strict people rose **41→55/125**, organizations **8→19/63**. No designations were emitted by GLiNER and combined strict designation hits stayed **19/146**. The raw GLiNER arm matched **74/151 predictions** across its 334 supported category references (49.0% precision). The frozen boundary arm retained **54/84** (64.3% precision): **40/50** person predictions and **14/34** organization predictions were correct. The filter withheld 67 predictions, including **20 correct hits**; it trades recall for precision. The 0.80 person sensitivity run reused these exact outputs: 11/11 predictions correct but only **11/125** references, and only one additional strict hit over baseline. Neither the high-threshold diagnostic nor the combined precision qualifies the extractor. Thirty-one same-occurrence GLiNER candidates and all six parser date spans overlapped the saved union. Ten conflicting source-span classifications remain unmerged. See [per-category and duplicate breakdown](categories.csv) and [aggregate metrics](metrics.json).

## Arguments and graph

The grammar arm returned **18 actor spans, 29 object spans, 3 speaker spans, and 6 exact literal dates** on the 65 saved triggers. All six dates were already present in the baseline; this is literal recovery only, not validated date ownership. Triggers, incomplete arguments and reported/proposed/directed events did not become complete action assertions or increase action recall. The original gold does not independently score grammatical argument ownership.

The unchanged graph rules produced **zero new contextual bindings**. The automatic arm remains **0/6 supported questions**, the reviewed diagnostic **6/6**, and all three negative controls held. An additional name or date mention did not prove identity or connect an FIR, proceeding or judicial disposition. No changes to eligibility, graph rules, production or feature flags.

## Operational receipt

**12.13 s**, **2.08 GiB peak sampled aggregate RSS**, zero new swapouts. Both worker groups were reaped and verified absent. No retries, downloads, new dependencies, Gemma, LegalSeg, or database writes. The private run and scored replay were saved separately; scored replay SHA-256 `0ceddea93381e7e00feec34c43f92ed246d5f760e52aff89e659c74373bd2116`. Use the union for research discovery only, not automatic approval or deployment.
