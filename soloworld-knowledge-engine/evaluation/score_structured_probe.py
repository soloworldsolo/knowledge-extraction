"""Blind, exact source-interval scoring; outputs aggregates only."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import resource
import sys
from time import perf_counter_ns

from knowledge_engine import structured_probe, structured_probe_v2


def validate_ranges(text, key):
    _, literal, start, end = key
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
        raise ValueError("Invalid interval")
    if text[start:end] != literal:
        raise ValueError("Nonliteral interval")


def overlap(key, others):
    kind, _, start, end = key
    return any(k == kind and max(start, a) < min(end, b) for k, _, a, b in others)


def score(data, function):
    totals = defaultdict(Counter)
    runtime = 0
    for number, line in enumerate(data.decode().splitlines(), 1):
        row = json.loads(line)
        text = row["text"]
        expected = Counter((f["category"], f["literal"], f["start"], f["end"]) for f in row["truth"])
        if any(count != 1 for count in expected.values()):
            raise ValueError("Oracle contains a duplicate typed interval")
        for key in expected:
            validate_ranges(text, key)
        packet = {
            "document_id":sha256(str(number).encode()).hexdigest(),
            "revision_id":sha256(text.encode()).hexdigest(),
            "text":text, "physical_page":1, "text_sha256":sha256(text.encode()).hexdigest(),
        }
        started = perf_counter_ns()
        result = function(packet)
        runtime += perf_counter_ns()-started
        keys = [(f["category"], f["literal"], f["char_start"], f["char_end"]) for f in result]
        actual = Counter(keys)
        for f, key in zip(result, keys, strict=True):
            validate_ranges(text, key)
            validate_ranges(text, (f["category"],f["exact_quote"],f["quote_start"],f["quote_end"]))
            if (f["document_id"],f["revision_id"],f["physical_page"],f["text_sha256"]) != (
                packet["document_id"],packet["revision_id"],1,packet["text_sha256"]
            ):
                raise ValueError("Comparator escaped the exact page scope")
        norm = {k:f["normalized"] for k,f in zip(keys,result,strict=True)}
        eligible_normalized = {
            (f["category"],f["literal"],f["start"],f["end"]):f["normalized"]
            for f in row["truth"] if f["category"]=="date" and "normalized" in f
        }
        common = expected & actual
        missed, unexpected = expected - actual, actual - expected
        totals["total"]["pages"] += 1
        totals["total"]["perfect_pages"] += not (missed or unexpected)
        for key in expected.keys() | actual.keys():
            for bucket in ("total", "domain/"+row["domain"], "language/"+row["language"],
                           "category/"+key[0]):
                found = totals[bucket]
                found["expected"] += expected[key]
                found["predicted"] += actual[key]
                found["exact"] += common[key]
                found["unexpected_overlap_only"] += unexpected[key]*overlap(key,missed)
                found["missed_overlap_only"] += missed[key]*overlap(key,unexpected)
                if key in common and key in eligible_normalized:
                    found["date_normalization_checked"] += 1
                    found["date_normalization_exact"] += norm[key]==eligible_normalized[key]
    return {
        "score":dict(totals), "parser_ms":runtime/1_000_000,
        "process_peak_rss_mib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/
                               (1024**2 if sys.platform=="darwin" else 1024),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cohort",type=Path)
    parser.add_argument("--expected-sha256",required=True)
    parser.add_argument("--variant",choices=("v1","v2"),required=True)
    args=parser.parse_args()
    data=args.cohort.read_bytes()
    digest=sha256(data).hexdigest()
    if digest!=args.expected_sha256:
        raise ValueError("Frozen control hash mismatch")
    method=structured_probe if args.variant=="v1" else structured_probe_v2
    print(json.dumps({"variant":args.variant,"cohort_sha256":digest,**score(data,method.mentions)},
                     sort_keys=True))


if __name__=="__main__":
    main()
