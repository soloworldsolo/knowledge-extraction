"""KE-015 redacted, read-only historical scoring recap and independent source availability audit."""
import argparse,csv,json,re
from pathlib import Path
from hashlib import file_digest
from collections import Counter,defaultdict

def sha(p):
    with p.open("rb") as f:return file_digest(f,"sha256").hexdigest()

def norm(s):return " ".join(s.split())

def relationship_audit(path,pdf,pages):
    import pymupdf
    x=json.loads(path.read_text(encoding="utf-8"))
    assert x["source_sha256"]==sha(pdf)
    raw=[json.loads(s) for s in pages.read_text(encoding="utf-8").splitlines()]
    assert set(r["page_number"] for r in raw)==set(range(1,23))
    statuses={r["page_number"]:r["extraction_status"] for r in raw}
    canonical={r["page_number"]:r["text"] for r in raw}
    assert all(s=="partial" for s in statuses.values())
    with pymupdf.open(pdf) as original:
        native={i:p.get_text(sort=False) for i,p in enumerate(original,1)}
    counts=Counter(); table=defaultdict(Counter); touched=set()
    for r in x["rows"]:
        n=r["physical_page"];a,z=r["original_start"],r["original_end"]; v=r["exact_quote"]
        assert 0<=a<z<=len(native[n]) and native[n][a:z]==v
        pub=canonical[n]
        matches=list(re.finditer(r"(?="+r"\s+".join(re.escape(y) for y in v.split())+r")",pub))
        strict_n=sum(pub.startswith(v,m.start()) for m in matches)
        status=("exact_unique" if strict_n==1 and len(matches)==1 else
                "whitespace_equivalent_unique" if len(matches)==1 else
                "whitespace_equivalent_ambiguous" if matches else "not_found")
        assert status==r["canonical_availability"], (n,status,r["canonical_availability"])
        if status.endswith("_unique"):
            begin,end=r["canonical_start"],r["canonical_end"]
            assert 0<=begin<end<=len(pub) and norm(pub[begin:end])==norm(v)
        assert r["canonical_page_status"]==statuses[n]
        touched.add(n);counts[status]+=1
        table[r["statement_status"]][status]+=1
    return {"original_pages_annotated":len(touched),"rows":len(x["rows"]),"canonical_availability":counts,
            "polarity":Counter(r["polarity"] for r in x["rows"]),"by_statement_status":table,
            "partial_physical_pages":sum(s=="partial" for s in statuses.values()),"eligible_physical_pages":0,
            "new_inference_calls":0,"semantic_accuracy":None,"semantic_recall":None}

def aggregate(root,replay,inventory,pdf,pages):
    r=json.loads(replay.read_text())["historical"]
    ke010=lambda a:json.loads((root/"ke010"/"results"/"v3"/(a+".json")).read_text())["score"]
    out={}
    for k,old in [("sprint1_archived","baseline"),("ke010_anchor","anchor_only")]:
        s=ke010(old)
        out[k]={"strict":s["strict_value"],"whitespace":s["normalized_value"]}
    for k,old in [("ke003_v2","ke003_v2"),("ke012","ke012"),("ke013","ke013_literal"),
                  ("ke013_plus_ke010","combined_with_ke010_anchors")]:
        out[k]={"strict":r[old]["strict"],"whitespace":r[old]["diagnostic"]}
    assert [(out[k]["strict"]["matched"],out[k]["whitespace"]["matched"]) for k in out]==[(115,135),(141,165),(113,127),(110,125),(115,130),(199,228)]
    assert r["combined_with_ke010_anchors"]["strict_anchor_baseline_retained"]==141
    rel=relationship_audit(inventory,pdf,pages)
    return {"historical_literal":out,"selected_relationships":rel,"upstream_absent_literal_count":93,
            "preserved_floor":199,"ke014_semantic_on_original":{"mode":"ineligible; all pages partial","live_inference_calls":0},
            "ke014b_c_d_on_original":{"mode":"do not apply rejected experimental rules to the frozen baseline",
                                     "live_inference_calls":0}}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("replay","inventory","pdf","pages","json","csv"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();o=aggregate(Path(__file__).resolve().parents[1],a.replay,a.inventory,a.pdf,a.pages)
    a.json.write_text(json.dumps(o,indent=2,sort_keys=True)+"\n")
    with a.csv.open("w",newline="",encoding="utf-8") as f:
        writer=csv.writer(f,lineterminator="\n");writer.writerow(["arm","match_mode","category","matched","predicted","truth"])
        for k,comparisons in o["historical_literal"].items():
            for name,data in comparisons.items():
                for cat,stats in sorted(data["by_category"].items()):
                    if isinstance(stats,int):
                        writer.writerow([k,name,cat,stats,None,None])
                    else:
                        writer.writerow([k,name,cat,stats.get("matched"),stats.get("predicted"),stats.get("truth",stats.get("references"))])
