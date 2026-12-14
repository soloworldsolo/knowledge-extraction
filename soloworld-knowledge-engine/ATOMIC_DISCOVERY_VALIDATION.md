# SWI Integration 01: Knowledge Extraction validation

**Decision: draft for review. Do not merge or activate on these measurements.** Implementation frozen at `521170222664ed4fc6cba31805c59beea9ab469b`. Tested base: `88e981d0f8fb36840e051aff282296434944e130`. Run instructions, result semantics and rollback are in [ATOMIC_DISCOVERY.md](ATOMIC_DISCOVERY.md).

## Frozen judgment: native-source diagnostic

Original 1,000 references and matching definitions were unchanged. The replay adapted only saved exact occurrences whose native page, literal and code-point offsets could be confirmed independently of gold. It used the same pure discovery and priority operator as the command, under a separately labeled native-source scope. This is not an evaluation of canonical evidence eligibility or a fresh real-document qualification panel.

| Arm | Strict correct | Whitespace correct | Scored predictions | Strict precision | Strict recall | Strict F1 |
|---|---:|---:|---:|---:|---:|---:|
| Sprint 1 reproduction | 115 | 135 | 541 | 21.26% | 11.50% | 14.93% |
| KE-015 historical checkpoint, not independently reproduced | 199 | 228 | — | — | — | — |
| SK-042B discovery | 293 | 312 | 855 | 34.27% | 29.30% | 31.59% |
| SK-043 priority review | 188 | 188 | 211 | 89.10% | 18.80% | 31.05% |
| Integrated deterministic only | 173 | 173 | 250 | 69.20% | 17.30% | 27.68% |
| Integrated broad literals | 265 | 265 | 393 | 67.43% | 26.50% | 38.05% |
| Integrated priority review | 185 | 185 | 208 | 88.94% | 18.50% | 30.63% |

All integrated broad observations stayed provisional: 393 scored literal rows and 110 argument/trigger-only observations, which were not scored as complete historical actions. All 503 observed spans replayed exactly on their native source. The priority list contained 208 IDs, with no removal from the source inventory. It represents 59% fewer rows to review than the full 503-row discovery output; 80 strict literal hits remained in discovery outside priority. Row counts estimate workload, not review time. Unmatched: 77 deterministic, 128 broad scored, 23 priority. Missed: 827, 735, and 815 respectively.

An additional 353 archived inputs did not meet the strict source/type replay intake and remained in the private archive; the operator also withheld 154 individual prepared receipts (76 unsupported types, 11 incomplete boundaries and 67 rejected person boundaries). These are receipt counts, not unique output rows or false-positive estimates. Historical stages differ in intake and therefore cannot establish a causal accuracy gain. Relative to SK-042B, exact-span intake sacrifices historical discovery coverage; relative to SK-043, observed priority quality is similar but not improved. No new model inference ran.

Native assay: 0.228 s, ~25.3 MiB process peak, zero new swapouts. Runtime does not include producing the saved model receipts.

## Production canonical gate

The authentic revision has 22 of 22 pages marked partial. The opt-in command admits none of those pages under existing rules. This is withheld source availability, not a measured 0% extractor recall, and none of the 503 native spans are claimed as eligible production observations from this revision. A fresh eligible, revision-pinned judicial document and an independently annotated source panel remain necessary to qualify real-document transfer and review workload. No contextual binding, truth inference, auto-approval, graph relationship or partial-page bypass was introduced.

## Regression and resource receipt

Five focused controls passed, covering the opt-in CLI and private output, exact Unicode grounding and duplicate handling, revision/source mismatch, unsupported types and conflicts, receipt digest pinning, abbreviated amount boundaries and discovery-only identifiers. Mac suite: **218 passed, 23 skipped**, 4.45 s wall, 113,770,496 B peak process RSS, normal categorical pressure and zero new swapouts. The 23 skipped existing tests require pinned LangExtract 1.7.2; that runtime was not available in the Mac test environment. This is not an all-green release claim. No dependency installation, feature activation, main-branch change or deployment.
