"""Post-scoring review of the 61 KE-009 leads and the two prespecified holds."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

import pymupdf
from benchmark import archived, rows, read, sha, INV, PRED, PDF, point_in
from recovery import arm_result, fold, spans

# Benchmark classifications are permitted in this post-scoring driver only.
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"ke009"))
from audit import DROPPED, strong_fields


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("archived","references","predictions","ke009","pdf","combined","baseline","public","private"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    assert sha(a.references)==INV and sha(a.predictions)==PRED and sha(a.pdf)==PDF
    rr={r["reference_id"]:r for r in rows(a.references)}
    pages,authority,pairs=archived(a.archived)
    with pymupdf.open(a.pdf) as d: physical={i:p.get_text(sort=False) for i,p in enumerate(d,1)}
    raw=defaultdict(list); typed=defaultdict(set)
    for o in rows(a.predictions):
        typed[(int(o["page"]),o["category"],fold(o["value"]))].add(o["candidate_id"])
    for c,r in pairs:
        page=c["page_number"]; matches=spans(physical[page],r["extracted_statement"],align=True)
        if len(matches)==1:
            raw[page].append((c,r,matches[0]))
    combo=read(a.combined)["traces"]; base=read(a.baseline)["traces"]
    norm={x[1] for x in combo["normalized_value"] if x[1]}
    strict={x[1] for x in combo["strict_value"] if x[1]}
    dels={}
    for mode in base:
        l={i[1] for i in base[mode] if i[1]}
        r={i[1] for i in combo[mode] if i[1]}
        dels[mode]={"original_matches_retained":len(l&r),"newly_matched":len(r-l),"original_matches_lost":len(l-r)}
    trace=[]
    for row in rows(a.ke009):
        if row["stage"]=="schema_attribute_dropped":
            group="typed"
        elif row["unique_exact_canonical_reslice"]=="True":
            group="anchor"
        elif row["stage"]=="anchor_rejection":
            group="nonrecoverable_anchor"
        else:
            continue
        rid=row["reference_id"]; truth=rr[rid]; k=int(truth["page"]); target=(int(truth["char_start"]),int(truth["char_end"]))
        candidates=[]
        for c,r,match in raw[k]:
            if not point_in(match,target):
                continue
            keys=set(strong_fields(r["attributes"] or {},DROPPED.get(truth["category"],set()),truth["value"]))
            if group=="typed":
                if not keys or c["anchor_status"]!="exact_unique_text":
                    continue
                if c["candidate_id"] in typed[(k,truth["category"],fold(truth["value"]))]:
                    continue
            else:
                if c["candidate_id"] not in typed[(k,truth["category"],fold(truth["value"]))] or c["anchor_status"]=="exact_unique_text":
                    continue
                quote_spans=spans(pages[k-1]["text"],r["extracted_statement"],align=True)
                if group=="anchor" and len(quote_spans)!=1:
                    continue
            result=arm_result(pages[k-1],c,r,authority,typed=True,anchor=True)
            attributes={f["field_provenance"]:f["category"] for f in result["fields"] if f["field_provenance"] in keys}
            reason=result["reason"]
            if reason=="processed" and group=="typed":
                reason="typed_category_retained" if truth["category"] in attributes.values() else "no_qualifying_typed_category_or_value"
            elif reason=="processed":
                reason="canonical_quote_recovered" if result["anchor"] else "no_recovered_quote"
            candidates.append(dict(candidate_id=c["candidate_id"],keys=sorted(keys),reason=reason))
        assert candidates
        reason=sorted({x["reason"] for x in candidates})
        trace.append({"reference_id":rid,"physical_page":k,"category":truth["category"],"prespecified_group":group,
                      "recovered_normalized":rid in norm,"recovered_strict":rid in strict,"reasons":reason,"witnesses":candidates})
    assert Counter(x["prespecified_group"] for x in trace)=={"typed":13,"anchor":48,"nonrecoverable_anchor":2}
    counts={}
    for g in ("typed","anchor","nonrecoverable_anchor"):
        sample=[x for x in trace if x["prespecified_group"]==g]
        counts[g]={"investigated":len(sample),"strict_recovered":sum(x["recovered_strict"] for x in sample),
                   "diagnostic_recovered":sum(x["recovered_normalized"] for x in sample),
                   "unrecovered_reasons":dict(Counter("+".join(x["reasons"]) for x in sample if not x["recovered_normalized"]))}
    a.private.write_text(json.dumps(trace,ensure_ascii=False,indent=2)+"\n")
    a.private.chmod(0o600)
    a.public.write_text(json.dumps(dict(groups=counts,delta_by_scoring=dels),sort_keys=True,indent=2)+"\n")
    print(json.dumps(dict(groups=counts,delta_by_scoring=dels),indent=2))


if __name__=="__main__":
    main()
