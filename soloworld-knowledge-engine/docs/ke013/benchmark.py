"""KE-013 offline evaluation. Inputs/occurrence traces are not published."""
from collections import Counter, defaultdict
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import resource
import sys
from time import perf_counter

from knowledge_engine import structured_probe_v2 as v2
from contextual import derive, fingerprint, CASE

HELD="dfe3c0c378d2c643c51bc369debfa977b9916d7bda410f5c74f40fa89e466e62"
RULES="487996c5d623520e34054149f2550b844f1ffcc4fffb57024fbfff6d24330929"
ARMS=("ke003_v2","ke012","ke013_literal","ke013_contextual")
ALIASES={"case_number":"case_identifier","survey_id":"survey_number","tender_id":"tender_contract",
         "contract_id":"tender_contract","vehicle_id":"property_identifier"}
CATEGORIES=CASE|set("case_identifier fir_crime cnr date time money designation quantity exhibit_document act_section survey_number property_identifier tender_contract department government_order person organization action object event".split())


def file_sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def literalc(k):
    return "case_identifier" if k in CASE else ALIASES.get(k,k)


def stats(n,p,m):
    return {"truth":n,"predicted":p,"matched":m,"precision":m/p if p else None,
            "recall":m/n if n else None,"f1":2*m/(p+n) if p+n else None,
            "unmatched_predictions":p-m,"missed":n-m}


def read(p): return json.loads(p.read_text())


def build_page(i,fixture,revision=HELD):
    s=fixture["text"]
    return dict(document_id=fingerprint("ke013-fixture",fixture["id"]),revision_id=revision,physical_page=i,
                text_sha256=hashlib.sha256(s.encode()).hexdigest(),text=s,extraction_status="partial")


def run(page,arm):
    bind=tuple(page[k] for k in ("document_id","revision_id","physical_page","text_sha256"))
    if arm in ARMS[2:]:
        return derive(page,expected_binding=bind,contextual=arm=="ke013_contextual")
    obs=v2.mentions(page) if arm=="ke003_v2" else v2.bilingual_mentions(page,expected_binding=bind)
    for x in obs:
        x["occurrence_id"]=fingerprint(*bind,x["char_start"],x["char_end"],x["category"])
    roles=[]; relationships=[]
    if arm=="ke012":
        for x in obs:
            if x.get("printed_case_role"):
                roles.append(legacy_receipt(x,"role",x["printed_case_role"]))
            ctx=x.get("printed_order_context")
            if ctx:
                src=[o for o in obs if o["category"]=="government_order" and
                     (o["char_start"],o["char_end"])==(ctx["char_start"],ctx["char_end"])]
                if len(src)==1:
                    z=legacy_receipt(x,"relationship_type","dated")
                    z.update(subject_occurrence_id=src[0]["occurrence_id"],object_occurrence_id=x["occurrence_id"],
                             char_start=src[0]["char_start"],char_end=x["char_end"],
                             exact_quote=page["text"][src[0]["char_start"]:x["char_end"]])
                    relationships.append(z)
    return {"observations":obs,"roles":roles,"relationships":relationships,"withheld":{}}


def legacy_receipt(row,key,value):
    fields=("document_id","revision_id","physical_page","text_sha256","occurrence_id","char_start","char_end","exact_quote")
    j={k:row[k] for k in fields}
    j.update(char_start=row["quote_start"],char_end=row["quote_end"],approved=False,eligible_for_consolidation=False)
    j[key]=value
    return j


def verified_span(p,x,kind):
    assert all(x[k]==p[k] for k in ("document_id","revision_id","physical_page","text_sha256"))
    assert not x.get("approved") and not x.get("eligible_for_consolidation")
    if kind=="literal":
        a,z=x["char_start"],x["char_end"]
        lo,hi=x["quote_start"],x["quote_end"]
        assert 0<=lo<=a<z<=hi<=len(p["text"])
        assert p["text"][a:z]==x["literal"] and p["text"][lo:hi]==x["exact_quote"]
    else:
        a,z=x["char_start"],x["char_end"]
        assert 0<=a<z<=len(p["text"]) and p["text"][a:z]==x["exact_quote"]


def literals(page,obs,oracle,fold=False):
    def key(a,b,cat,v):
        # Literal discovery gives no credit for contextual role assignment.
        return (a,b,literalc(cat)," ".join(v.split()) if fold else v)
    gold={}
    for x in oracle:
        k=key(x["start"],x["end"],x["category"],x["literal"])
        assert k not in gold and page["text"][x["start"]:x["end"]]==x["literal"]
        gold[k]=x["id"]
    seen={}
    found=set(); targets={}; metrics=defaultdict(Counter)
    for x in oracle:
        metrics[literalc(x["category"])]["truth"]+=1
    for x in obs:
        verified_span(page,x,"literal")
        k=key(x["char_start"],x["char_end"],x["category"],x["literal"])
        seen[k]=1
        metrics[k[2]]["predicted"]+=1
        if k in gold:
            targets[x["occurrence_id"]]=gold[k]
            if gold[k] not in found:
                found.add(gold[k]);metrics[k[2]]["matched"]+=1
    return targets,found,metrics,len(obs)-len(seen)


def semantics(p,f,result,ref_map,observations):
    role_gold={(x["occurrence"],x["role"]) for x in f["roles"]}
    rel_gold={(x["subject"],x["predicate"],x["object"]) for x in f["relationships"]}
    negatives={(x["subject"],x["predicate"],x["object"]):x["reason"] for x in f["negatives"]}
    ambiguous={x["occurrence"] for x in f["ambiguous"]}
    assert not (rel_gold & negatives.keys())
    mapped=lambda oid: ref_map.get(oid, "unmatched:"+oid)
    role_pred=[]; link_pred=[]
    for x in result["roles"]:
        verified_span(p,x,"role")
        item=observations[x["occurrence_id"]]
        assert x["char_start"]<=item["char_start"]<item["char_end"]<=x["char_end"]
        role_pred.append((mapped(x["occurrence_id"]),x["role"]))
    for x in result["relationships"]:
        verified_span(p,x,"edge")
        for endpoint in ("subject_occurrence_id","object_occurrence_id"):
            item=observations[x[endpoint]]
            assert x["char_start"]<=item["char_start"]<item["char_end"]<=x["char_end"]
        link_pred.append((mapped(x["subject_occurrence_id"]),x["relationship_type"],mapped(x["object_occurrence_id"])))
    role_hits=set(role_pred)&role_gold; link_hits=set(link_pred)&rel_gold
    n_hits=set(link_pred)&negatives.keys()
    unknown_links=set(link_pred)-rel_gold
    counts=dict(role_truth=len(role_gold),role_predicted=len(role_pred),role_matched=len(role_hits),
                edge_truth=len(rel_gold),edge_predicted=len(link_pred),edge_matched=len(link_hits),
                explicit_negative_controls=len(negatives),negative_controls_triggered=len(n_hits),
                ambiguity_markers=len(f["ambiguous"]),
                ambiguous_occurrences_touched=len(ambiguous & {o for s,pred,o in link_pred} | ambiguous & {s for s,pred,o in link_pred}),
                incorrect_role_assignments=sum(x not in role_gold and any(other[0]==x[0] for other in role_gold) for x in role_pred),
                unsupported_edges=len(unknown_links),
                neighboring_record_leaks=sum(any(w in negatives[key].lower() for w in ("neighbor","adjacent","preceding","previous record","cross-record"))
                                              for key in n_hits),
                wrong_actor_assignments=sum((x[1]=="performed" and any(g[1:]==x[1:] and g[0]!=x[0] for g in rel_gold))
                                            or (x in negatives and "actor" in negatives[x].lower()) for x in unknown_links),
                role_reversals=sum((o,k,s) in rel_gold for s,k,o in unknown_links),
                unsupported_ownership=sum(x[1]=="owned_by" for x in unknown_links))
    by_role=defaultdict(Counter); by_edge=defaultdict(Counter)
    for rows,column,counter,i in ((role_gold,"truth",by_role,1),(role_pred,"predicted",by_role,1),
                                  (role_hits,"matched",by_role,1),(rel_gold,"truth",by_edge,1),
                                  (link_pred,"predicted",by_edge,1),(link_hits,"matched",by_edge,1)):
        for x in rows:
            counter[x[i]][column]+=1
    return counts,by_role,by_edge


def tally(c):
    return {k:stats(x["truth"],x["predicted"],x["matched"]) for k,x in sorted(c.items())}


def add_counters(into,part):
    for k,v in part.items(): into[k].update(v)


def heldout(path, expected_sha=HELD, expected_size=(15,126)):
    assert file_sha(path)==expected_sha
    fixtures=read(path)
    assert (len(fixtures),sum(len(x["truth"]) for x in fixtures))==expected_size
    out={}
    for arm in ARMS:
        lang=defaultdict(Counter); domain=defaultdict(Counter); lit=defaultdict(Counter)
        role=defaultdict(Counter); edge=defaultdict(Counter); sem=Counter(); outcomes=Counter()
        by_lang_sem=defaultdict(Counter); by_dom_sem=defaultdict(Counter)
        elapsed=0.; duplicates=0; normalized_matches=0
        for i,f in enumerate(fixtures,1):
            p=build_page(i,f,expected_sha); t=perf_counter(); result=run(p,arm); elapsed+=perf_counter()-t
            obs=[o for o in result["observations"] if literalc(o["category"]) in CATEGORIES]
            maps,found,mt,xtra=literals(p,obs,f["truth"])
            _,diag,_,_=literals(p,obs,f["truth"],True)
            normalized_matches+=len(diag); duplicates+=xtra
            add_counters(lit,mt)
            count=dict(truth=len(f["truth"]),predicted=len(obs),matched=len(found))
            lang[f["language"]].update(count); domain[f["domain"]].update(count)
            k,r,e=semantics(p,f,result,maps,{x["occurrence_id"]:x for x in obs})
            sem.update(k); add_counters(role,r);add_counters(edge,e)
            by_lang_sem[f["language"]].update(k);by_dom_sem[f["domain"]].update(k)
            outcomes.update(result["withheld"])
        sc=lambda x,t:stats(x[t+"_truth"],x[t+"_predicted"],x[t+"_matched"])
        out[arm]=dict(strict_literal=stats(sum(x["truth"] for x in lit.values()),sum(x["predicted"] for x in lit.values()),
                                          sum(x["matched"] for x in lit.values())),
                      diagnostic_whitespace_matches=normalized_matches,literal_by_language=tally(lang),literal_by_domain=tally(domain),
                      literal_by_category=tally(lit),literal_duplicate_observations=duplicates,exact_canonical_binding_failures=0,
                      roles=sc(sem,"role"),relationships=sc(sem,"edge"),safety=dict(sem),
                      semantic_by_language={k:dict(v) for k,v in by_lang_sem.items()},
                      semantic_by_domain={k:dict(v) for k,v in by_dom_sem.items()},
                      by_predicate=tally(edge),by_role=tally(role),withheld_record_reasons=dict(outcomes),
                      semantic_abstention_rate=(sem["role_truth"]+sem["edge_truth"]-sem["role_matched"]-sem["edge_matched"])/
                                                (sem["role_truth"]+sem["edge_truth"]),
                      semantic_coverage_adjusted_accuracy=(sem["role_matched"]+sem["edge_matched"])/
                                                            (sem["role_truth"]+sem["edge_truth"]),
                      elapsed_ms=round(elapsed*1000,3))
    return out


def archive_score(args):
    spec=importlib.util.spec_from_file_location("ke012_prior_benchmark",args.ke012_bench)
    b=importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
    pages,truth,meta,orig=b.ingest_historical(args)
    old_matches=read(args.ke012_losses_dir/"historical-v2.json")["strict"]
    newer=set(read(args.ke012_losses_dir/"historical-ke012.json")["strict"])
    losses=set(old_matches)-newer; assert len(losses)==10
    out={}; last=None
    for arm in ARMS:
        vals=[]; t=perf_counter()
        for key,p in pages:
            for r in run(p,arm)["observations"]:
                verified_span(p,r,"literal")
                cat=ALIASES.get(r["category"],r["category"])
                if cat not in CATEGORIES:
                    continue
                vals.append(dict(key=key,start=r["char_start"],end=r["char_end"],cat=cat,
                                 literal=r["literal"],quote=r["exact_quote"]))
        ms=round((perf_counter()-t)*1000,3)
        strict,s=b.scoring(vals,truth,meta,orig,pages,"historical",False)
        diag,w=b.scoring(vals,truth,meta,orig,pages,"historical",True)
        out[arm]=dict(strict=strict,diagnostic=diag,known_ten_quantity_regressions_recovered=len(s&losses),
                      literal_ms=ms,source_binding_failures=0,relationship_recall=None)
        last=vals
    assert last is not None
    t=perf_counter()
    combo,counts,proof=b.combined_archive(last,args,pages)
    strict,s=b.scoring(combo,truth,meta,orig,pages,"historical",False)
    diag,w=b.scoring(combo,truth,meta,orig,pages,"historical",True)
    x={truth[i]["rid"] for i in s}; y={truth[i]["rid"] for i in w}
    out["combined_with_ke010_anchors"]=dict(strict=strict,diagnostic=diag,overlap=counts,
        strict_anchor_baseline_retained=len(x&proof["strict_value"]),
        diagnostic_anchor_baseline_retained=len(y&proof["normalized_value"]),
        strict_new_beyond_anchors=len(x-proof["strict_value"]),diagnostic_new_beyond_anchors=len(y-proof["normalized_value"]),
        adapter_and_scoring_ms=round((perf_counter()-t)*1000,3),relationship_recall=None)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("heldout","ke012_bench","ke012_losses_dir","archive","pdf","inventory","predictions","ke010_anchor","output"):
        p.add_argument("--"+n.replace("_","-"),type=Path,required=True)
    args=p.parse_args()
    assert file_sha(Path(__file__).with_name("contextual.py"))==RULES
    s=heldout(args.heldout); a=archive_score(args)
    result=dict(heldout=s,historical=a,live_model_calls=0,
        heldout_combined={"result":"not_applicable","reason":"No archived KE-010 anchor-only predictions exist on held-out fixtures."},
        historical_relationship_recall={"result":"not_applicable","reason":"The frozen original inventory has no relationship labels."},
        peak_process_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=="darwin" else 1024),2))
    args.output.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    for k,v in s.items(): print(k,v["strict_literal"],v["roles"],v["relationships"],v["safety"])
    for k,v in a.items(): print(k,v["strict"]["matched"],v["diagnostic"]["matched"],v.get("known_ten_quantity_regressions_recovered"))
    print("rss",result["peak_process_rss_mib"])


if __name__=="__main__":
    main()
