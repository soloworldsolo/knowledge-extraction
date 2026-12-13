"""Read frozen inputs only for scoring; publish aggregates, no occurrence text."""
import argparse
import csv
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import resource
import sys
from time import perf_counter

from knowledge_engine import structured_probe as v1, structured_probe_v2 as v2
from knowledge_engine.combined_research import combine, STRUCTURED_KINDS

HELD = "67fbf3bd441650fa968f90357ab28da4030e0b919f09611d1127e7057a2ce202"
PDF = "601defbb8b389fafde01b02a375ea2d23f55940cd0a32b9b61a61fde1148c595"
INV = "b8e481addfb1f4ada9a64276a81506810d7c355517bf1e2351c460a60d9cc15e"
PRED = "56138eeead55be0237f2906b5dd264339eb67b851dfdd9e84719db165890e333"
ARMS=("v1","v2","fir_cnr","ke012","combined")
MAP={"case_number":"case_identifier","survey_id":"survey_number","tender_id":"tender_contract",
     "contract_id":"tender_contract","vehicle_id":"property_identifier","vehicle_property":"property_identifier"}
CATS=set(("fir_crime cnr current_case prior_case case_identifier government_order department survey_number "
          "property_identifier tender_contract money date time act_section designation quantity exhibit_document").split())
KEYS=("category","literal","exact_quote","char_start","char_end","quote_start","quote_end","normalized")


def d(b): return hashlib.sha256(b).hexdigest()
def load(p): return json.loads(p.read_text())
def rows(p):
    with p.open(newline="",encoding="utf-8-sig") as f: return list(csv.DictReader(f))


def fold(s): return " ".join(s.split())


def spans(s,needle,allow):
    if not needle.strip():
        return []
    if not allow:
        return [(x.start(),x.start()+len(needle)) for x in re.finditer("(?="+re.escape(needle)+")",s)]
    words=[]; pos=[]
    for m in re.finditer(r"\S+",s):
        if pos:
            pos.append(m.start()-1)
        words.append(m.group());pos.extend(range(m.start(),m.end()))
    target=fold(needle)
    return [(pos[m.start()],pos[m.start()+len(target)-1]+1)
            for m in re.finditer("(?="+re.escape(target)+")"," ".join(words))]


def ingest_held(file):
    assert d(file.read_bytes())==HELD
    payload=load(file)
    data=payload["pages"] if isinstance(payload,dict) else payload
    assert len(data)==18
    pages=[]; references=[]; meta={}
    for n,r in enumerate(data,1):
        s=r["text"]; key=r["id"]
        assert key not in meta and r["language"] in ("en","ta","mixed")
        domain=r.get("domain",r.get("document_type"))
        meta[key]=(r["language"],domain)
        pages.append((key,dict(text=s,document_id=d(("fixture:"+key).encode()),revision_id=HELD,
                               physical_page=n,text_sha256=d(s.encode()),extraction_status="partial")))
        for t in r["truth"]:
            a,z=t["start"],t["end"]; value=t["literal"]
            assert s[a:z]==value and t["category"] in CATS
            references.append(dict(key=key,start=a,end=z,literal=value,cat=t["category"]))
    assert len(references)==166
    return pages,references,meta,{key:p["text"] for key,p in pages}


def ingest_historical(a):
    import pymupdf
    assert d(a.pdf.read_bytes())==PDF and d(a.inventory.read_bytes())==INV
    b=(a.archive/"pages.jsonl").read_bytes()
    manifest=load(a.archive/"document_manifest.json")
    assert manifest["source_sha256"]==PDF and manifest["pages_jsonl_sha256"]==d(b)
    raw=[json.loads(l) for l in b.splitlines()]
    assert len(raw)==22 and all((i==p["page_number"]==p["physical_page"] and
         p["document_id"]==manifest["document_id"] and p["revision_id"]==manifest["revision_id"] and
         p["text_sha256"]==d(p["text"].encode()) and p["extraction_status"]=="partial") for i,p in enumerate(raw,1))
    pages=[(str(p["page_number"]),p) for p in raw]
    with pymupdf.open(a.pdf) as pdf: orig={str(i):p.get_text(sort=False) for i,p in enumerate(pdf,1)}
    truth=[]
    for x in rows(a.inventory):
        p=x["page"]; lo,hi=map(int,(x["char_start"],x["char_end"])); value=x["value"]
        assert fold(orig[p][lo:hi])==fold(value)
        truth.append(dict(key=p,start=lo,end=hi,literal=value,cat=MAP.get(x["category"],x["category"]),rid=x["reference_id"]))
    assert len(truth)==1000
    return pages,truth,{p:("en","judgment") for p,t in pages},orig


def scan(page,arm):
    if arm=="v1": return v1.mentions(page)
    if arm=="v2": return v2.mentions(page)
    if arm=="fir_cnr": return [r["evidence"] for r in combine([page],[]) if r["extractor"]=="deterministic-v2"]
    return v2.bilingual_mentions(page,expected_binding=tuple(page[k] for k in ("document_id","revision_id","physical_page","text_sha256")))


def deterministic(pages,arm):
    out=[]; bad=0; owners=0; approvals=0; bad_gate=0; excluded=0; beginning=perf_counter()
    for key,p in pages:
        extracted=scan(p,arm)
        if arm in {"ke012","combined"}:
            prior=[row for row in v1.mentions(p) if row["category"] in STRUCTURED_KINDS]
            assert [tuple(x[k] for k in KEYS) for x in extracted if x["category"] in STRUCTURED_KINDS]==[
                   tuple(x[k] for k in KEYS) for x in prior]
        for r in extracted:
            cat=MAP.get(r["category"],r["category"])
            if cat not in CATS:
                excluded+=1; continue
            q1,q2,l,h=(r[x] for x in ("quote_start","quote_end","char_start","char_end"))
            if (not 0<=q1<=l<h<=q2<=len(p["text"]) or r["literal"]!=p["text"][l:h]
                or r["exact_quote"]!=p["text"][q1:q2] or
                any(r[k]!=p[k] for k in ("text_sha256","document_id","revision_id","physical_page"))):
                bad+=1
            owners+=bool(r.get("ownership_asserted"))
            approvals+=bool(r.get("approved"))
            bad_gate+=bool(r.get("eligible_for_consolidation"))
            out.append(dict(key=key,start=l,end=h,literal=r["literal"],quote=r["exact_quote"],cat=cat,
                            status=p["extraction_status"],extractor=r["extractor"]))
    assert not bad and not owners and not approvals and not bad_gate
    return out,dict(extraction_ms=round((perf_counter()-beginning)*1000,3),
                    exact_evidence_bound=len(out),bad_bindings=bad,ownership_claims=owners,
                    approvals=approvals,eligibility_bypasses=bad_gate,out_of_scope_legacy_outputs=excluded)


def physical(r,pdf,allow):
    # Prefer original quote as context; preserve ambiguity instead of assigning order.
    q=spans(pdf,r["quote"],allow)
    value=spans(pdf,r["literal"],allow)
    scoped=[x for x in value if len(q)==1 and q[0][0]<=x[0]<x[1]<=q[0][1]]
    if len(scoped)==1: return scoped[0]
    if len(value)==1: return value[0]
    return None


def scoring(out,truth,meta,orig,pages,cohort,allow,anchored=False):
    ptext={k:p["text"] for k,p in pages}
    oracle=defaultdict(list); slots=defaultdict(set); allcat={t["cat"] for t in truth}|{o["cat"] for o in out}
    for i,t in enumerate(truth):
        f=fold(t["literal"]) if allow else t["literal"]
        oracle[(t["key"],t["start"],t["end"],t["cat"],f)].append(i)
        slots[(t["key"],t["start"],t["end"],f)].add(t["cat"])
    seen=set(); match={}; badcats=Counter(); unproven=0; offsets=[None]*len(out)
    for j,o in enumerate(out):
        if "historical_prediction" in o:
            rid=o.get("diagnostic_ref" if allow else "strict_ref")
            hit=[i for i,t in enumerate(truth) if t.get("rid")==rid] if rid else []
            idx=hit[0] if len(hit)==1 else None
        else:
            q=(o["start"],o["end"]) if cohort=="heldout" else physical(o,orig[o["key"]],allow)
            offsets[j]=q
            if q is None:
                unproven+=1
                idx=None
            else:
                f=fold(o["literal"]) if allow else o["literal"]
                choices=oracle[(o["key"],*q,o["cat"],f)]
                if not choices and slots[(o["key"],*q,f)] - {o["cat"]}:
                    badcats[o["cat"]]+=1
                idx=next((i for i in choices if i not in seen),None)
        if idx is not None and idx not in seen:
            seen.add(idx); match[j]=idx
    def stats(t,p,m):
        return dict(truth=t,predicted=p,matched=m,unmatched_predictions=p-m,missed=t-m,
                    precision=m/p if p else None,recall=m/t if t else None,f1=2*m/(p+t) if t+p else None)
    a=stats(len(truth),len(out),len(seen))
    a.update(incorrect_category_exact_span=dict(badcats),unproven_unique_native_projection=unproven,
             by_category={k:stats(sum(t["cat"]==k for t in truth),sum(o["cat"]==k for o in out),
                            sum(truth[i]["cat"]==k for i in seen)) for k in sorted(allcat)})
    for i,name in enumerate(("language","document_type")):
        a["by_"+name]={k:stats(sum(meta[t["key"]][i]==k for t in truth),
                               sum(meta[o["key"]][i]==k for o in out),
                               sum(meta[truth[j]["key"]][i]==k for j in seen))
                       for k in sorted({t[i] for t in meta.values()})}
    return a,seen


def combined_archive(out,a,pages):
    assert d(a.predictions.read_bytes())==PRED
    track=load(a.ke010_anchor)
    assert "strict_value" in track["traces"] and track["recovery"]["fields"]==[]
    archive=load(a.archive/"unverified_candidates.json")
    assert len(archive)==328
    preds=rows(a.predictions); assert len(preds)==541
    old={c["candidate_id"]:c for c in archive}; repaired={r["candidate_id"]:r for r in track["recovery"]["anchors"]}
    canonical={key:p for key,p in pages}
    proof=defaultdict(set); baseline=[]
    existing=set()
    for i,p in enumerate(preds):
        cid=p["candidate_id"]; c=old[cid]; key=p["page"]; b=canonical[key]
        assert c["page_number"]==int(key) and c["document_id"]==b["document_id"] and c["revision_id"]==b["revision_id"] and c["text_sha256"]==b["text_sha256"]
        rs=track["traces"]["strict_value"][i]; ns=track["traces"]["normalized_value"][i]
        assert cid==rs[0]==ns[0]
        if rs[1]:
            proof["strict_value"].add(rs[1])
        if ns[1]:
            proof["normalized_value"].add(ns[1])
        if cid in repaired:
            x=repaired[cid]
            assert x["text_sha256"]==b["text_sha256"] and x["document_id"]==b["document_id"] and x["revision_id"]==b["revision_id"] and x["physical_page"]==b["physical_page"]
            q,z=x["canonical_quote_start"],x["canonical_quote_end"]
            assert b["text"][q:z]==x["canonical_quote"]
        elif c["anchor_status"]=="exact_unique_text":
            q,z=c["char_start"],c["char_end"]
            assert b["text"][q:z]==c["exact_quote"]
        else:
            q=z=None
        cat=MAP.get(p["category"],p["category"])
        value=p["value"]
        h=spans(b["text"][q:z],value,False) if type(q) is int else []
        if len(h)==1:
            existing.add((key,q+h[0][0],q+h[0][1],cat,value))
        baseline.append(dict(key=key,cat=cat,historical_prediction=True,strict_ref=rs[1],diagnostic_ref=ns[1]))
    assert len(proof["strict_value"])==141 and len(proof["normalized_value"])==165
    retained=[]; duplicates=0
    for r in out:
        k=(r["key"],r["start"],r["end"],r["cat"],r["literal"])
        if k in existing:
            duplicates+=1
        else:
            retained.append(r)
    return baseline+retained,dict(anchor_only_strict=141,anchor_only_diagnostic=165,
              canonical_occurrence_duplicates_suppressed=duplicates,archived_predictions_retained=541),proof


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm",choices=ARMS,required=True); p.add_argument("--cohort",choices=("heldout","historical"),required=True)
    for n in ("heldout","pdf","inventory","archive","predictions","ke010_anchor","ke009_trace","output","private"):
        p.add_argument("--"+n.replace("_","-"),type=Path,required=True)
    a=p.parse_args()
    if a.cohort=="heldout" and a.arm=="combined":
        raise SystemExit("Combined not applicable: no independently archived anchor-only provider output on held-out pages")
    P,T,M,O=ingest_held(a.heldout) if a.cohort=="heldout" else ingest_historical(a)
    out,resource_stats=deterministic(P,a.arm)
    duplicate_count=len(out)-len({(r["key"],r["start"],r["end"],r["cat"],r["literal"]) for r in out})
    union={}; proof={}
    if a.arm=="combined":
        started=perf_counter()
        out,union,proof=combined_archive(out,a,P)
        resource_stats["anchor_adapter_ms"]=round((perf_counter()-started)*1000,3)
    strict,s=strict_score=scoring(out,T,M,O,P,a.cohort,False)
    diagnostic,n=scoring(out,T,M,O,P,a.cohort,True)
    blocked=set()
    if a.cohort=="historical":
        blocked={x["reference_id"] for x in rows(a.ke009_trace) if x["stage"]=="rag_literal_value_absent"}
        assert len(blocked)==93
    strict_r={T[i].get("rid") for i in s}; normalized_r={T[i].get("rid") for i in n}
    report=dict(arm=a.arm,cohort=a.cohort,pages=len(P),strict=strict,diagnostic_whitespace=diagnostic,
      original_scope_target_references=sum(t["cat"] in CATS for t in T),
      strict_rag_omission_overlap=len(blocked & strict_r),diagnostic_rag_omission_overlap=len(blocked & normalized_r),
      duplicate_deterministic_occurrences=duplicate_count,physical_occurrence_union=union,
      peak_process_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=="darwin" else 1024),2),
      **resource_stats)
    if a.arm=="combined":
        report.update(strict_anchors_retained=len(proof["strict_value"]&strict_r),
          diagnostic_anchors_retained=len(proof["normalized_value"]&normalized_r),
          strict_new_beyond_anchors=len(strict_r-proof["strict_value"]),
          diagnostic_new_beyond_anchors=len(normalized_r-proof["normalized_value"]))
    a.private.mkdir(mode=0o700,exist_ok=True)
    (a.private/(a.cohort+"-"+a.arm+".json")).write_text(json.dumps(dict(strict=sorted(s),diagnostic=sorted(n)))+"\n")
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/(a.cohort+"-"+a.arm+".json")).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(a.cohort,a.arm,[(k,report[k]["matched"],report[k]["predicted"]) for k in ("strict","diagnostic_whitespace")])


if __name__=="__main__":
    main()
