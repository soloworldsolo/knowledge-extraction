"""Frozen literal extractor comparison, research-only. No production reader calls."""
import argparse,json,resource,importlib.util
from collections import Counter
from pathlib import Path
from hashlib import sha256
from time import perf_counter
from contextual import derive
from benchmark import ALIASES,CATEGORIES,verified_span

def h(t):return sha256(t.encode() if isinstance(t,str) else t).hexdigest()
def load_lines(path,seal):
    blob=path.read_bytes()
    if h(blob)!=seal or len(blob)>8*1024*1024:raise ValueError("untrusted snapshot")
    return [json.loads(l) for l in blob.splitlines()]
def bnd(p):
    return tuple(p[k] for k in ("document_id","revision_id","physical_page","text_sha256"))
def scan(key,p,offset=0):
    if p["extraction_status"]!="partial":raise ValueError("expected frozen partial research input")
    out=[]
    for r in derive(p,expected_binding=bnd(p))["observations"]:
        verified_span(p,r,"literal")
        if r["eligible_for_consolidation"] or r["approved"]:raise ValueError("eligibility changed")
        cat=ALIASES.get(r["category"],r["category"])
        if cat in CATEGORIES:
            out.append({"key":key,"start":offset+r["char_start"],"end":offset+r["char_end"],
                      "cat":cat,"literal":r["literal"],"quote":r["exact_quote"]})
    return out

def sig(r):return tuple(r[k] for k in ("key","start","end","cat","literal"))
def unique(rows):
    r={}
    for x in rows:r.setdefault(sig(x),x)
    return list(r.values()),len(rows)-len(r)

def verify_pair(old,side,ex,source_sha):
    n=old["physical_page"]
    bind=[old["document_id"],old["revision_id"],source_sha,n,old["text_sha256"]]
    body=old["text"]; E=ex["text"]
    if (side["binding"]!=bind or ex["source_sha256"]!=source_sha or ex["physical_page"]!=n or
        ex["parent_revision_id"]!=old["revision_id"] or ex["parent_page_sha256"]!=old["text_sha256"] or
        ex["experimental_revision_id"]==old["revision_id"] or h(E)!=ex["text_sha256"] or
        not E.startswith(body) or ex["body_range"]!=[0,len(body)] or
        ex["extraction_status"]!=old["extraction_status"] or ex["new_semantic_eligibility"] or ex["approved"]):
        raise ValueError("mismatched research binding or eligibility")
    rr={x["id"]:x for x in side["verified"]};segments=[];used=set()
    for region in ex["regions"]:
        item=rr[region["native_item_id"]]
        lo,hi=region["canonical_span"]
        if (not len(body)<=lo<hi<=len(E) or E[lo:hi]!=item["text"] or item["id"] in used or region["lane"]!=item["lane"] or
            item["binding"]!=bind or region["source_line_id"]!=item["source_id"] or item["physical_page"]!=n or
            item["kind"]=="unclassified" or item["approved"] or item["eligible_for_semantic_extraction"] or item["eligible_for_consolidation"]):
            raise ValueError("incorrect sidecar source or typed region")
        used.add(item["id"]);segments.append((lo,hi,item))
    if used!=set(rr) or any(j>k for (_,j,_),(k,_,_) in zip(segments,segments[1:])):
        raise ValueError("missing or overlapping metadata regions")
    return segments

def run(a):
    spec=importlib.util.spec_from_file_location("prior_frozen_scorer",a.ke012_bench)
    q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
    pages,truth,meta,orig=q.ingest_historical(a)
    source_sha=h(a.pdf.read_bytes())
    side={x["body_reference"]["physical_page"]:x for x in load_lines(a.sidecar,a.sidecar_sha)}
    ex={x["physical_page"]:x for x in load_lines(a.experimental,a.exp_sha)}
    assert set(side)==set(ex)==set(range(1,23))
    assert len({x["experimental_revision_id"] for x in ex.values()})==1
    t=perf_counter()
    base=[];derived=[];supplement=[];dropped=Counter();source_counts=Counter()
    for k,p in pages:
        n=p["physical_page"];candidate=ex[n]; s=side[n]
        ranges=verify_pair(p,s,candidate,source_sha)
        base.extend(scan(k,p))
        x=p|{"text":candidate["text"],"text_sha256":candidate["text_sha256"],"revision_id":candidate["experimental_revision_id"]}
        for row in scan(k,x):
            if row["end"]<=len(p["text"]) or any(a<=row["start"]<row["end"]<=b for a,b,_ in ranges):
                derived.append(row)
            else:dropped["experimental_cross_boundary_or_marker"]+=1
        for lo,hi,item in ranges:
            text=item["text"]
            seg=p|{"text":text,"text_sha256":h(text),"revision_id":h("offline-only:"+candidate["experimental_revision_id"]+":"+str(n)+":"+item["id"])}
            supplement.extend(scan(k,seg,lo))
            source_counts[item["kind"]]+=1
    arms={"BODY":base,"metadata_sidecar_verified_only":base+supplement,"experimental_revision_verified_only":derived}
    result={};seen={}
    for name,raw in arms.items():
        vals,dups=unique(raw);combo,roll,pr=q.combined_archive(vals,a,pages)
        strict,which=q.scoring(combo,truth,meta,orig,pages,"historical",False)
        diag,wh=q.scoring(combo,truth,meta,orig,pages,"historical",True)
        seen[name]=(which,wh)
        result[name]={"strict":strict,"whitespace_diagnostic":diag,"within_arm_exact_duplicates":dups,"merged_archive_duplicate_suppression":roll}
    assert result["BODY"]["strict"]["matched"]==199 and result["BODY"]["whitespace_diagnostic"]["matched"]==228
    for name,d in result.items():
        s,w=seen[name];x,y=seen["BODY"];d.update(strict_added=len(s-x),strict_lost=len(x-s),whitespace_added=len(w-y),whitespace_lost=len(y-w))
    return {"arm_scores":result,"typed_sidecar_items_processed":dict(source_counts),"new_sidecar_literal_proposals_before_dedup":len(supplement),
       "filtered_cross_region_proposals":dict(dropped),"incorrect_source_bindings":0,"eligibility_changes":0,"semantic_relationships_scored":0,
       "elapsed_sec":round(perf_counter()-t,3),"peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1048576,2)}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("ke012-bench","archive","pdf","inventory","predictions","ke010-anchor","sidecar","experimental"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--sidecar-sha",required=True);p.add_argument("--exp-sha",required=True)
    print(json.dumps(run(p.parse_args()),ensure_ascii=False,indent=2))
