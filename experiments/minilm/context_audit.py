#!/usr/bin/env python3
"""Local-only MiniLM context ablation. Inference never loads the answer key.
Run with 'infer', then 'score'. No retrieval changes or candidate reranking.
"""
import argparse
import collections
import hashlib
import json
import math
import re
import resource
import statistics
import sys
import time
import unicodedata
from pathlib import Path

MODEL = "deepset/minilm-uncased-squad2"
REVISION = "934656cdda79824eabf503ed56e15c01ddbdbe3f"
MODES = ("384", "256", "128", "64", "paragraph", "sentence")
DEPTHS = (1, 5, 20)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def normalize(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))

def segments(text, mode):
    # Preserve original character offsets; never discard non-whitespace text.
    if mode == "paragraph":
        boundaries = [m.end() for m in re.finditer(r"\n\s*\n", text)]
    elif mode == "sentence":
        boundaries = [m.end() for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Z])|\n\s*\n", text)]
    else:
        return [(0, text)]
    result = []
    for a, b in zip([0] + boundaries, boundaries + [len(text)]):
        if text[a:b].strip():
            result.append((a, text[a:b]))
    return result

def infer(a):
    import torch
    import transformers
    from transformers import AutoTokenizer, AutoModelForQuestionAnswering
    torch.set_num_threads(a.threads)
    root = Path(a.data)
    frozen = root / "frozen-retrieval.json"
    rows = json.loads(frozen.read_text())["cases"]
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, use_fast=True, local_files_only=True)
    model = AutoModelForQuestionAnswering.from_pretrained(MODEL, revision=REVISION, local_files_only=True).eval()
    if not tok.is_fast:
        raise RuntimeError("Fast tokenizer required")
    for mode in a.modes:
        target = out / ("contexts-" + mode + ".jsonl")
        if target.exists():
            raise FileExistsError(target)
        length = int(mode) if mode.isdigit() else 384
        stride = min(128, length // 3) if mode.isdigit() else 128
        with target.open("x") as f:
            def emit(value):
                f.write(json.dumps(value, ensure_ascii=False) + "\n")
                f.flush()
            emit(dict(kind="manifest", mode=mode, model=MODEL, revision=REVISION,
                      max_length=length, nominal_stride=stride, input_sha256=digest(frozen),
                      torch=torch.__version__, transformers=transformers.__version__,
                      generative_calls=0, max_answer_tokens=40))
            for row in rows:
                start = time.perf_counter()
                q = row["question"]
                hits = row["retrieved"]
                pieces = [(i, offset, text) for i, hit in enumerate(hits)
                          for offset, text in segments(hit["text"], mode)]
                capacity = length - len(tok(q, add_special_tokens=False)["input_ids"]) - tok.num_special_tokens_to_add(pair=True)
                if capacity < 2:
                    raise ValueError("Question too long for context mode: " + mode)
                actual_stride = min(stride, capacity - 1)
                enc = tok([q] * len(pieces), [p[2] for p in pieces],
                          truncation="only_second", max_length=length, stride=actual_stride,
                          return_overflowing_tokens=True, return_offsets_mapping=True,
                          padding=True, return_tensors="pt")
                mapping = enc["overflow_to_sample_mapping"].tolist()
                offsets = enc["offset_mapping"].tolist()
                sequence = [enc.sequence_ids(i) for i in range(len(mapping))]
                inputs = {k: v for k, v in enc.items() if k in tok.model_input_names}
                # Store all raw logits and absolute offsets, not only chosen answers.
                windows = []
                with torch.inference_mode():
                    for base in range(0, len(mapping), a.batch_size):
                        pred = model(**{k: v[base:base+a.batch_size] for k, v in inputs.items()})
                        for j, (s, e) in enumerate(zip(pred.start_logits, pred.end_logits)):
                            idx = base + j
                            hit, offset, _ = pieces[mapping[idx]]
                            cls = inputs["input_ids"][idx].tolist().index(tok.cls_token_id)
                            valid = [k for k, v in enumerate(sequence[idx])
                                     if v == 1 and offsets[idx][k][1] > offsets[idx][k][0]]
                            windows.append(dict(hit=hit, null=float(s[cls]+e[cls]),
                                offsets=[[offset+offsets[idx][k][0], offset+offsets[idx][k][1]] for k in valid],
                                start=[float(s[k]) for k in valid], end=[float(e[k]) for k in valid]))
                emit(dict(kind="case", id=row["id"], question=q, windows=windows,
                          seconds=time.perf_counter()-start, segments=len(pieces),
                          actual_stride=actual_stride))
                print(mode, row["id"], len(windows), "windows", flush=True)
            emit(dict(kind="complete", count=len(rows),
                      peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss *
                      (1 if sys.platform == "darwin" else 1024)))

def rank_chunks(row, hits):
    by = collections.defaultdict(dict)
    for w in row["windows"]:
        offsets = w["offsets"]
        d = by[w["hit"]]
        for x in range(len(offsets)):
            for y in range(x, min(x+40, len(offsets))):
                u, v = offsets[x][0], offsets[y][1]
                margin = w["start"][x] + w["end"][y] - w["null"]
                d[(u, v)] = max(d.get((u,v), -math.inf), margin)
    result = []
    for i, h in enumerate(hits):
        spans = sorted(by[i].items(), key=lambda t: (-t[1], t[0]))
        result.append([dict(answer=h["text"][u:v], score=s, source=h["source"],
                            page=h["page"], point_id=h["point_id"], start=u, end=v)
                       for (u,v), s in spans[:20]])
    return result

def evaluate(row, hits, gold):
    chunks = rank_chunks(row, hits)
    aliases = {normalize(v) for v in gold["aliases"]}
    refs = gold["reference_pages"]
    def matches(c, source):
        return c["source"] == source and c["page"] in refs[source] and normalize(c["answer"]) in aliases
    ranks = {source: min((i for candidates in chunks for i,c in enumerate(candidates,1)
                         if matches(c,source)), default=None) for source in refs}
    # Raw maximum null margin across all retrieved chunks. Fixed threshold 0.
    # No document filters, heuristics, or cross-document intersection at inference.
    candidates = [c for chunk in chunks for c in chunk]
    top = max(candidates, key=lambda c: c["score"], default=None)
    chosen = top if top and top["score"] > 0 else None
    exact = normalize(chosen["answer"]) in aliases if chosen else not refs
    supported = bool(exact and (not refs or (len(refs)==1 and matches(chosen,next(iter(refs))))))
    return dict(id=row["id"], answerable=bool(refs), ranks=ranks,
                recall={str(k): bool(refs) and all(r is not None and r<=k for r in ranks.values()) for k in DEPTHS},
                exact=bool(exact), source_supported=supported,
                wrong_nonabstaining=bool(chosen and not supported),
                chosen=chosen, raw_top=top, seconds=row["seconds"],
                windows=len(row["windows"]), segments=row["segments"])

def score(a):
    root = Path(a.data)
    frozen = root / "frozen-retrieval.json"
    cases = {r["id"]:r for r in json.loads(frozen.read_text())["cases"]}
    gold = {r["id"]:r for r in json.loads((root/"answer-key.json").read_text())["cases"]}
    if set(cases) != set(gold):
        raise ValueError("Mismatched question sets")
    summaries = {}
    for mode in a.modes:
        path = Path(a.output)/("contexts-"+mode+".jsonl")
        with path.open() as f:
            manifest = json.loads(next(f))
            if manifest["input_sha256"] != digest(frozen) or manifest["mode"] != mode or manifest["revision"] != REVISION:
                raise ValueError("Manifest mismatch")
            results = []
            complete = None
            for line in f:
                row = json.loads(line)
                if row["kind"] == "complete":
                    complete = row
                    break
                case = cases[row["id"]]
                key = gold[row["id"]]
                if row["question"] != case["question"] or row["question"] != key["question"]:
                    raise ValueError("Question mismatch")
                results.append(evaluate(row,case["retrieved"],key))
        if not complete or len(results)!=len(cases) or {r["id"] for r in results} != set(cases):
            raise ValueError("Incomplete or duplicated results")
        ans = [r for r in results if r["answerable"]]
        unknown = [r for r in results if not r["answerable"]]
        times = sorted(r["seconds"] for r in results)
        summary = dict(total=len(results), answerable=len(ans), unanswerable=len(unknown),
                       recall_counts={str(k):sum(r["recall"][str(k)] for r in ans) for k in DEPTHS},
                       exact=sum(r["exact"] for r in results),
                       factual_exact=sum(r["exact"] for r in ans),
                       source_supported=sum(r["source_supported"] for r in results),
                       factual_source_supported=sum(r["source_supported"] for r in ans),
                       correct_abstention=sum(r["exact"] for r in unknown),
                       wrong_nonabstaining=sum(r["wrong_nonabstaining"] for r in results),
                       median_seconds=statistics.median(times), p95_seconds=times[math.ceil(.95*len(times))-1],
                       windows=sum(r["windows"] for r in results), cumulative_process_peak_rss_bytes=complete["peak_rss_bytes"])
        summaries[mode] = dict(manifest=manifest, summary=summary, cases=results)
        print(mode, json.dumps(summary), flush=True)
    dest = Path(a.output)/"context-score.json"
    with dest.open("x") as f:
        json.dump(summaries,f,ensure_ascii=False,indent=2)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("infer","score"))
    p.add_argument("--data", default=".")
    p.add_argument("--output", default="context-audit")
    p.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--batch-size", type=int, default=8)
    a = p.parse_args()
    if min(a.threads,a.batch_size)<1 or len(set(a.modes))!=len(a.modes):
        p.error("Positive thread/batch counts and distinct modes required")
    (infer if a.action=="infer" else score)(a)

if __name__ == "__main__":
    main()
