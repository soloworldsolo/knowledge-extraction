"""Archive adapter, four-arm scoring and frozen controls; does not invoke a model."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time

from recovery import ARMS, STATUS, execute, arm_result, fold, spans, validate_page

INV = "b8e481addfb1f4ada9a64276a81506810d7c355517bf1e2351c460a60d9cc15e"
PRED = "56138eeead55be0237f2906b5dd264339eb67b851dfdd9e84719db165890e333"
BOARD = "cfb95281c86b90b92a959bb8a22ad455b8f15e8510b26134d29967cf2d637fab"
IMPL = "09c59720339f32f1268a3d12d415999971f36496a6f4fffad163ac9afcc249a9"
PDF = "601defbb8b389fafde01b02a375ea2d23f55940cd0a32b9b61a61fde1148c595"
SCORING = ("normalized_value", "strict_value", "strict_quote_and_value")


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text())
def readlines(p): return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
def rows(p):
    with p.open(newline="",encoding="utf-8") as f:
        return list(csv.DictReader(f))

def point_in(b,q):
    return b[0]<=q[0] and b[1]>=q[1]

def med_ms(pairs,pages,authority,arm):
    values=[]
    for _ in range(7):
        start=time.perf_counter()
        x=execute(pages,authority,pairs,arm)
        values.append((time.perf_counter()-start)*1000)
    from statistics import median
    return x, round(median(values),3),round(max(values),3)


def archived(a):
    manifest=read(a/"document_manifest.json")
    assert manifest["source_sha256"]==PDF and sha(a/"pages.jsonl")==manifest["pages_jsonl_sha256"]
    pages=readlines(a/"pages.jsonl")
    assert [p["physical_page"] for p in pages]==list(range(1,23))
    assert all(p["document_id"]==manifest["document_id"] and p["revision_id"]==manifest["revision_id"] for p in pages)
    authority={(p["document_id"],p["revision_id"],p["physical_page"]):p["text_sha256"] for p in pages}
    for p in pages: assert validate_page(p,authority)
    candidates=read(a/"unverified_candidates.json")
    parsed=[p for p in readlines(a/"raw_extractions.jsonl") if "knowledge_type" in p]
    assert len(candidates)==len(parsed)==328 and len({p["candidate_id"] for p in candidates})==312
    for c,r in zip(candidates,parsed,strict=True):
        assert r["extracted_statement"]==c["exact_quote"]==c["extracted_statement"] and r["page_number"]==c["page_number"]
        assert r["knowledge_type"]==c["knowledge_type"]
        assert authority[(c["document_id"],c["revision_id"],c["page_number"])]==c["text_sha256"]
    return pages,authority,list(zip(candidates,parsed,strict=True))


def control_panel(path, expected_sha=BOARD):
    assert sha(path)==expected_sha
    results=[]; visit=Counter()
    for c in read(path)["cases"]:
        p=c["page"]; orig=c["candidate"]; expected=c["expected"]; q=orig["exact_quote"]
        # The independent artifact defines canonical text, submitted candidate bindings
        # and an oracle separately. Build the historical candidate shape without oracle.
        authority={(p["document_id"],p["revision_id"],p["physical_page"]):p["text_sha256"]}
        candidate=dict(orig,page_extraction_status=p["extraction_status"],candidate_id=c["id"], evidence_class=orig.get("evidence_class","explicit_statement"))
        hits=spans(p["text"],q,align=False)
        candidate.update(anchor_status="exact_unique_text" if len(hits)==1 else "unresolved_text",
                         validation_status="verified" if len(hits)==1 else "quarantined",
                         char_start=hits[0][0] if len(hits)==1 else None,char_end=hits[0][1] if len(hits)==1 else None)
        parsed=dict(knowledge_type=candidate.get("knowledge_type"),extracted_statement=q,page_number=orig["page_number"],
                    attributes={**orig["attributes"],**{k:orig.get(k) for k in ("subject","predicate","object","attribution")}})
        outputs={a: arm_result(p,candidate,parsed,authority,typed=ARMS[a][0],anchor=ARMS[a][1]) for a in ("typed_only","anchor_only","combined")}
        got=outputs["anchor_only"]; virtual=got["anchor"]
        actual="recover_exact" if virtual else "existing_exact" if len(hits)==1 and got["reason"]=="processed" else "unresolved"
        want=expected["anchor_only"]; exanchor=want.get("anchor")
        def akey(x):
            return x["attribute"],x["original_value"],x["canonical_value"],x["start"],x["end"]
        def fkey(x):
            return x["field_provenance"],x["original_value"],x["canonical_value"],x["char_start"],x["char_end"]
        inherited_not_a_new_anchor=(actual=="existing_exact" and want["status"]=="unresolved"
                                   and virtual is None and len(spans(p["text"],q,align=True))>1)
        anchor_match=actual==want["status"] or inherited_not_a_new_anchor
        if anchor_match and virtual:
            anchor_match=(virtual["canonical_quote"],virtual["canonical_quote_start"],virtual["canonical_quote_end"])==(
                exanchor["original_canonical_quote"],exanchor["start"],exanchor["end"])
        if anchor_match and actual=="existing_exact" and not inherited_not_a_new_anchor:
            anchor_match=(p["text"][hits[0][0]:hits[0][1]],*hits[0])==(exanchor["original_canonical_quote"],exanchor["start"],exanchor["end"])
        row=dict(case=c["id"],language=c["language"],anchor_pass=anchor_match,actual_anchor=actual,
                 expected_anchor=want["status"],anchor_reason=got["reason"],legacy_exact_retained_without_new_anchor=inherited_not_a_new_anchor,unsupported_new_fields=0,
                 wrong_provenance=0,automatic_approvals=0,eligibility_bypasses=0)
        for arm in ("typed_only","combined"):
            o=outputs[arm]
            seen=Counter(fkey(x) for x in o["fields"])
            oracle=Counter(akey(x) for x in expected[arm])
            row[arm+"_pass"]=seen==oracle
            row[arm+"_correct"]=sum((seen&oracle).values())
            row[arm+"_missing"]=sum((oracle-seen).values())
            row[arm+"_extras"]=sum((seen-oracle).values())
            row["unsupported_new_fields"]+=row[arm+"_extras"]
            for x in o["fields"]+[o["anchor"]] if o["anchor"] else o["fields"]:
                row["wrong_provenance"]+=int((x["document_id"],x["revision_id"],x["physical_page"],x["text_sha256"])!=
                                             (p["document_id"],p["revision_id"],p["physical_page"],p["text_sha256"]))
                row["automatic_approvals"]+=int(x["approved"] or x["status"]!=STATUS)
                row["eligibility_bypasses"]+=int(x["eligible_for_consolidation"])
                if x in o["fields"] and c["id"] in {"EN14","EN15"} and x["canonical_value"]:
                    visit[(x["document_id"],x["revision_id"],x["physical_page"],x["field_provenance"],x["char_start"],x["char_end"])]+=1 if x["field_provenance"]=="name" else 0
        results.append(row)
    totals={k:sum(r[k] for r in results) for k in (
        "anchor_pass","typed_only_pass","combined_pass","typed_only_correct","combined_correct",
        "typed_only_missing","combined_missing","typed_only_extras","combined_extras","unsupported_new_fields",
        "wrong_provenance","automatic_approvals","eligibility_bypasses")}
    totals["cases"]=len(results)
    totals["legacy_exact_retained_without_new_anchor"]=sum(r["legacy_exact_retained_without_new_anchor"] for r in results)
    totals["repeated_name_distinct_occurrences_retained"]=sum(n>0 for n in visit.values())
    totals["by_language"]={l:{k:sum(r[k] for r in results if r["language"]==l) for k in ("anchor_pass","typed_only_pass","combined_pass")}
                           for l in ("en","ta","mixed")}
    return totals,results


def score(ref,pred,pairs,pages,physical,recovered,mode):
    """Only this function sees frozen labels; recover() never receives ref or pred."""
    obs=list(pred); rix=defaultdict(list); values={}; exactmap={}
    by_id={c["candidate_id"]:c for c,r in pairs}; newanchors={r["candidate_id"]:r for r in recovered["anchors"]}
    for r in ref:
        key=(int(r["page"]),r["category"],fold(r["value"]))
        rix[key].append(r)
        values[r["reference_id"]]=(int(r["char_start"]),int(r["char_end"]))
    for f in recovered["fields"]:
        obs.append(dict(page=f["physical_page"],category=f["category"],value=f["original_value"],
                        candidate_id=f["candidate_id"],recovery=f))
    matched=set(); duplicates=0; success=Counter(); detail=[]; unsupported=[]
    for o in obs:
        page=int(o["page"]); source=physical[page]
        ids=o["candidate_id"]; f=o.get("recovery")
        c=by_id[ids]; old_anchor=c["anchor_status"]=="exact_unique_text"; a=newanchors.get(ids)
        canonical=(f or a or {}).get("canonical_quote",c["exact_quote"])
        valid=bool(f or a or old_anchor)
        qhits=spans(source,canonical,align=(mode!="strict_quote_and_value")) if valid else []
        possible=[]
        canonical_typed_physical_proof=False
        if len(qhits)==1:
            qs=qhits[0]
            found_values=[v for v in spans(source,o["value"],align=(mode=="normalized_value")) if point_in(qs,v)]
            if f:
                intrinsic=[v for v in found_values if fold(source[v[0]:v[1]])==fold(f["canonical_value"])]
                if len(intrinsic)!=1:
                    found_values=[]
                else:
                    found_values=intrinsic
                    canonical_typed_physical_proof=True
            for r in rix[(page,o["category"],fold(o["value"]))]:
                rr=r["reference_id"]
                if point_in(qs,values[rr]) and values[rr] in found_values:
                    possible.append(r)
        ok=len(possible)==1
        evidence=possible[0]["reference_id"] if ok else None
        if evidence in matched:
            duplicates+=1
        elif ok:
            matched.add(evidence)
            success[o["category"]]+=1
        if f and not ok:
            unsupported.append(dict(candidate_id=ids,category=o["category"],field_provenance=f["field_provenance"],
                                    page=page,strict_literal_source_occurrence=canonical_typed_physical_proof))
        detail.append((ids,evidence,"typed" if f else "anchor" if a and not old_anchor else "baseline"))
    n=len(ref); p=len(obs); t=len(matched)
    return {"matched":t,"predicted":p,"unmatched_predictions":p-t-duplicates,"duplicate_predictions":duplicates,
            "precision":t/p,"recall":t/n,"f1":2*t/(p+n),"by_category":dict(success),
            "typed_predictions_not_matched":len(unsupported),
            "typed_predictions_without_unique_original_pdf_span":sum(not x["strict_literal_source_occurrence"] for x in unsupported)},matched,detail,unsupported


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("archived","pdf","references","predictions","ke009_ledger","controls","private","output"):
        p.add_argument("--"+k.replace("_","-"),type=Path,required=True)
    p.add_argument("--arm",choices=ARMS,required=True)
    a=p.parse_args()
    assert sha(Path(__file__).with_name("recovery.py"))==IMPL
    assert sha(a.pdf)==PDF and sha(a.references)==INV and sha(a.predictions)==PRED
    pages,authority,pairs=archived(a.archived)
    rec,timing,p95=med_ms(pairs,pages,authority,a.arm)
    # Only after recovery has completed do we load the frozen reference labels.
    ref=rows(a.references); pred=rows(a.predictions); audit=rows(a.ke009_ledger)
    assert len(ref)==len(audit)==1000
    assert len(pred)==541
    import pymupdf
    with pymupdf.open(a.pdf) as d: physical={i:p.get_text(sort=False) for i,p in enumerate(d,1)}
    frozen_good={r["reference_id"] for r in ref if r["status"]=="correct"}
    target_typed={r["reference_id"] for r in audit if r["stage"]=="schema_attribute_dropped"}
    target_anchor={r["reference_id"] for r in audit if r["unique_exact_canonical_reslice"]=="True"}
    hold_two={r["reference_id"] for r in audit if r["stage"]=="anchor_rejection" and r["unique_exact_canonical_reslice"]=="False"}
    assert len(frozen_good)==135 and len(target_typed)==13 and len(target_anchor)==48 and len(hold_two)==2
    scopes={}
    all_detail={}; all_misses={}
    for mode in SCORING:
        sc,matched,trace,misses=score(ref,pred,pairs,pages,physical,rec,mode)
        if mode=="normalized_value" and a.arm=="baseline":
            assert matched==frozen_good, (len(matched),len(frozen_good-matched),len(matched-frozen_good))
        sc.update(original_135_retained=len(matched&frozen_good),new_vs_frozen_135=len(matched-frozen_good),
                  recovered_of_13_typed=len(matched&target_typed),recovered_of_48_anchor=len(matched&target_anchor),
                  two_held_still_unresolved=len(hold_two-matched),references=len(ref))
        scopes[mode]=sc
        all_detail[mode]=trace
        all_misses[mode]=misses

    from knowledge_engine.combined_research import combine
    from knowledge_engine.combined_research import STRUCTURED_KINDS
    old=combine(pages,[c for c,r in pairs])
    gold=defaultdict(list)
    for r in ref:
        if r["category"] in STRUCTURED_KINDS:
            gold[(int(r["page"]),r["category"],fold(r["value"]))].append(r)
    side=set(); unbound=0
    for r in old:
        if r["extractor"]!="deterministic-v2":
            continue
        e=r["evidence"]; page=e["physical_page"]; v=e["literal"]
        found=spans(physical[page],v,align=True)
        hits=[x["reference_id"] for x in gold[(page,e["category"],fold(v))]
              if (int(x["char_start"]),int(x["char_end"])) in found]
        if len(hits)==1 and len(found)==1:
            side.add(hits[0])
        else:
            unbound+=1
    current={x[1] for x in all_detail["normalized_value"] if x[1]}
    repetitions=Counter((x["document_id"],x["revision_id"],x["physical_page"],x["category"],x["char_start"],x["char_end"])
                       for x in rec["fields"])
    bad_bind=[]
    for x in rec["anchors"]+rec["fields"]:
        page=pages[x["physical_page"]-1]
        if (x["document_id"]!=page["document_id"] or x["revision_id"]!=page["revision_id"]
            or x["text_sha256"]!=page["text_sha256"] or page["text"][x["canonical_quote_start"]:x["canonical_quote_end"]]!=x["canonical_quote"]
            or ("canonical_value" in x and page["text"][x["char_start"]:x["char_end"]]!=x["canonical_value"])):
            bad_bind.append(x["candidate_id"])
    assert not bad_bind and all(not x["approved"] and not x["eligible_for_consolidation"] and not x["ownership_asserted"] for x in rec["anchors"]+rec["fields"])
    panel,panelrows=control_panel(a.controls)
    cert={"arm":a.arm,"score":scopes,"historical_candidate_rows":len(pairs),
          "historical_duplicate_candidate_rows":len(pairs)-len({c["candidate_id"] for c,r in pairs}),
          "recovery_anchor_rows":len(rec["anchors"]),"recovery_unique_anchor_candidate_ids":len({x["candidate_id"] for x in rec["anchors"]}),
          "recovery_field_observations":len(rec["fields"]),"recovery_unique_field_occurrences":len(repetitions),
          "recovery_duplicate_field_observations":sum(n-1 for n in repetitions.values()),
          "outcomes":rec["outcomes"],"no_model_calls":True,"approved":0,"eligibility_changes":0,"invalid_source_bindings":len(bad_bind),
          "comparison_with_existing_sidecar":{"historical_sidecar_exact_unique_physical_refs":len(side),"sidecar_occurrences_without_unique_physical_proof":unbound,
                "overlap_with_all":len(side&current),"overlap_with_new":len(side&(current-frozen_good))},
          "median_recovery_ms_7_runs":timing,"max_recovery_ms_7_runs":p95,
          "peak_process_rss_mib_including_scoring":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=="darwin" else 1024),2)}
    if a.arm=="combined":
        cert["independent_safety_controls"]=panel
        cert["independent_failed_controls"]=[r for r in panelrows if not (r["anchor_pass"] and r["typed_only_pass"] and r["combined_pass"])]
    a.private.mkdir(mode=0o700, exist_ok=True)
    a.output.mkdir(parents=True,exist_ok=True)
    out=a.private/(a.arm+"-private.json")
    out.write_text(json.dumps(dict(recovery=rec,traces=all_detail,unmatched_typed=all_misses,sidecar_refs=sorted(side),
                                    panel=panelrows),ensure_ascii=False,indent=2)+"\n")
    out.chmod(0o600)
    (a.output/(a.arm+".json")).write_text(json.dumps(cert,sort_keys=True,indent=2)+"\n")
    print(a.arm,json.dumps({k:[v["matched"],v["predicted"]] for k,v in scopes.items()}),flush=True)


if __name__=="__main__":
    main()
