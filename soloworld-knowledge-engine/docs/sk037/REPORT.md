# SK-037 — atomic extraction and graph input recovery

**Nine of 12 investigative questions were answered after typed binding and the existing graph rules.** The remaining three were gated by the same missing appellate case identifier. This run did not change the generic graph rules or use SK-036's eleven answers to define extraction patterns.

## Fresh archive panel and scoring

Two other archived judicial editions (four independently annotated excerpts, plus a separate disposition witness for investigation) and fresh wrapped records on Chennai North annexure physical page 81. Independent judicial and procurement reviewers froze native spans without seeing predictions. Some categories were exhaustively annotated inside bounded excerpts, while names, designations, organizations, agency-file and event examples are recall-only probes. The procurement document/layout was disclosed from SK-035, but page 81's rows were not part of that score. Page 77's header and the previous continuation end were reused as reviewed scope; prior scored rows were not rerun. This is a small archive experiment, not whole-document or production qualification.

### Exact atomic extraction

| Exhaustive judicial category | Correct / emitted / gold |
|---|---:|
| Case identifiers | 7 / 7 / 8 |
| FIR identifiers | 1 / 1 / 1 |
| Dates | 7 / 8 / 7 |
| Money | 2 / 2 / 2 |
| **Total** | **17 / 18 / 18 — 94.4% precision, 94.4% recall** |

Strict matching used source identity, page, type and exact native Unicode span. Literal accuracy did not change between A and B because binding operates separately. The selected examples returned **11/12 event triggers**, **2/7 designations**, **0/8 names**, **0/7 organizations**, and **0/1 NCB agency-file reference**. No fresh authenticated matching saved NER outputs existed for the new document digests; precision on these selected examples is not estimated. The prior saved archive replay verified **56** person/organization spans, separately and without treating them as fresh extraction or resolved identities. The date scan mistakenly proposed a component of an agency file number as a date; the binding stage left it unresolved. Government-order rules were reused from the pinned deterministic extractor, but this fresh panel did not measure a government-order reference.

For the independently annotated page-81 rows, ownership moved from **0/3** under plain extraction to **3/3** with verified header/continuation scope and native closed-row geometry. All three exact shop/amount bindings matched. Eleven candidate rows were emitted from that page; the other eight are unscored, not claimed correct. Prices remain listed monthly minima, not awards or payments.

## Investigation comparison

| Input | Correct / emitted | Precision | Recall | Unsupported | Safety holds |
|---|---:|---:|---:|---:|---:|
| A — atomic observations alone on relationship/role questions | 0 / 0 | Undefined | 0/12 | 0 | 3/3 |
| B — source-supported typed inputs, direct fields | 6 / 6 | 100% | 6/12 | 0 | 3/3 |
| C — same B inputs + existing graph projection | 9 / 9 | 100% | 9/12 | 0 | 3/3 |
| D — independently reviewed typed inputs + graph | 12 / 12 | 100% | 12/12 | 0 | 3/3 |

A retained 69 observations on the seven selected pages, not zero data. B retained 91, adding 11 owned shop IDs and 11 corresponding amount observations. Binding exposed the printed registration unit, an explicitly labelled appellate header date, the tender's printed reference/date and the three requested amounts. Graph traversal added the **trial, appeal and disposition from the scoped FIR**, with four, five and six exact witnesses respectively. The unexpanded graphs did not traverse from an NCB agency-file number as though it were a FIR.

The remaining formatted appellate identifier was printed with punctuation around the regional bench marker that the frozen literal detector did not admit. Without that appeal seed, the binder withheld its trial target, date role and disposition. The pronouncement date itself was extracted, but remained unbound. The separate reviewed input supplied the docket and explicit procedural anchors, and all three questions then passed. A conditional fine-refund direction and an advertised tender minimum were not reported as completed payment or award. The three hold questions were an unsupported FIR identity, actual refund, and awarded bid.

## Evidence and operation

The [offline adapter](atomic_observations.py) retains original literal, optional normalization, type, source identity and physical page, exact Unicode offsets/digest, method, optional scope/binding and explicit unresolved attributes. PDF digest doubles as the offline edition key; native text offsets are not canonical application anchors. Docket forms and advice/trigger spans remain separate from legal status or identity. All 6/9/12 emitted paths in B/C/D replayed to their exact source spans. The 15-question score and per-category denominators are in [aggregates](metrics.json); private occurrence traces and annotations are not published.

Rules reused: KE-013 pinned deterministic literal engine, SK-029 trigger/date cues without a grammatical rerun, SK-035 reviewed row ownership, and the unchanged SK-036 graph projection. No rerun of earlier panels. Existing Mac watchdog: **0.360 s**, **88.2 MiB** peak sampled process-tree RSS, zero new swapouts, worker reaped and process group absent. No model inference, installs, services, Neo4j writes, or production changes. Gemma and LegalSeg remain suspended. Historical **199/1,000** strict (228 whitespace-equivalent) remains unchanged.

**Decision:** Keep the common atomic output and scope receipts offline. The priority is a narrowly validated docket-boundary improvement and safe date/identifier separation; the graph did not need a new reasoning algorithm.
