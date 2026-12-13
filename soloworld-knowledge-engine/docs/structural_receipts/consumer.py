"""Offline diagnostic reader of pre-pinned RAG packets, not an ingestion integration."""
from collections import Counter,defaultdict
from hashlib import sha256
import argparse,json,re
from pathlib import Path
from contextual import derive

FIELDS=("document_id","revision_id","source_sha256","physical_page","text_sha256")
SCHEMA="rag.structural_evidence_receipt.v1"
KEYS={"record_id","case_number","case_role","order_number","issue_date","contractor","estimate","award",
      "payment","person","designation","speaker","survey_number","rti_number"}
VALID_DIGEST=re.compile("[0-9a-f]{64}\\Z")
TYPED={"case_number":"case_identifier","order_number":"government_order","issue_date":"date","contractor":"person_or_organization_unresolved",
       "estimate":"money","award":"money","payment":"money","person":"person","designation":"designation","speaker":"person",
       "survey_number":"survey_number","rti_number":"rti_identifier"}

def digest(x):return sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def span(x,text):
    if (not isinstance(x,list) or len(x)!=2 or any(type(i) is not int for i in x) or not 0<=x[0]<x[1]<=len(text)):
        raise ValueError("invalid span")
    return tuple(x)
def contains(parent,child):return parent[0]<=child[0]<child[1]<=parent[1]

def observe(api,r):
    if (r["schema"]!=SCHEMA or any(api[k]!=r[k] for k in FIELDS) or "experimental_revision_id" in r or
        any(not isinstance(api[k],str) or not VALID_DIGEST.fullmatch(api[k]) for k in FIELDS if k!="physical_page") or
        type(api["physical_page"]) is not int or api["physical_page"]<1 or
        digest(api["text"])!=api["text_sha256"] or type(api["redacted"]) is not bool or api["redacted"]!=r["redacted"]
        or api["extraction_status"]!=r["page_status"] or any(r[k] is not False for k in ("eligible_for_semantic_extraction","eligible_for_consolidation","approved"))
        or r["observation_only"] is not True):
        raise ValueError("incompatible receipt")
    if api["redacted"] or api["extraction_status"]!="extracted_unverified":
        return {"hold":api["extraction_status"] if not api["redacted"] else "redacted","endpoints":[],"context_pairs":[]}
    text=api["text"];frags={}
    for n,f in enumerate(r["fragments"]):
        if f["fragment_id"]!=n:raise ValueError("source fragment")
        if f["canonical_span"] is None:continue
        a,b=span(f["canonical_span"],text)
        raw=f["text"]
        if f["anchor_status"]!="exact_unique" or text[a:b]!=raw:
            raise ValueError("false source fragment")
        if text.find(raw)!=a or text.find(raw,a+1)!=-1:
            return {"hold":"strict_consumer_nonunique_fragment","endpoints":[],"context_pairs":[]}
        if any(a<d and c<b for c,d in frags.values()):raise ValueError("overlapping fragments")
        frags[n]=(a,b)
    fields={}; ends=[]
    for f in r["explicit_fields"]:
        if f.get("assertion")!="literal_printed_label_only" or f["kind"] not in KEYS or f["fragment_id"] not in frags:
            raise ValueError("unbound printed field")
        pp=frags[f["fragment_id"]]; lab,val=span(f["label_span"],text),span(f["value_span"],text)
        if not contains(pp,lab) or not contains(pp,val) or lab[1]>val[0] or text[lab[1]:val[0]].strip()!=":":
            raise ValueError("field not explicit")
        fields.setdefault(f["fragment_id"],defaultdict(list))[f["kind"]].append(val)
        if f["kind"] in TYPED:
            ends.append({"kind":TYPED[f["kind"]],"span":val,"grounding":"literal_label","approved":False})
    pairs=[]
    for group in r["explicit_record_bounds"]:
        idx=group["fragment_id"]
        if group["authority"]!="same_line_explicit_fields_only" or idx not in frags or tuple(group["canonical_span"])!=frags[idx]:
            raise ValueError("unsupported record scope")
        fs=fields[idx]
        if fs.get("record_id")!=[tuple(group["record_value_span"])] or any(len(v)!=1 for v in fs.values()):
            continue
        # Co-labelled source context is not relationship assertion, identity, ownership or truth.
        for a,b in [("case_number","case_role"),("order_number","issue_date"),("record_id","estimate"),
                    ("record_id","award"),("record_id","payment"),("person","designation")]:
            if a in fs and b in fs:
                pairs.append({"context":"explicit_scope_only","relation_candidate":a+":"+b,"first_span":fs[a][0],"second_span":fs[b][0],
                              "eligible_for_approval":False,"authority":"same_anchored_record_line"})
    return {"hold":None,"endpoints":ends,"context_pairs":pairs}

def audit(path,sha):
    blob=path.read_bytes()
    if len(blob)>24*1024*1024 or digest(blob)!=sha:raise ValueError("private authorized packet digest")
    counts=Counter()
    for x in map(json.loads,blob.splitlines()):
        p,r=x["api"],x["receipt"]
        a=observe(p,r)
        counts["pages"]+=1
        if a["hold"]:
            counts["held_"+a["hold"]]+=1
            continue
        bind=tuple(p[k] for k in ("document_id","revision_id","physical_page","text_sha256"))
        exact=derive(p,expected_binding=bind)["observations"]
        prior={(v["char_start"],v["char_end"],v["category"]) for v in exact}
        new={(v["span"][0],v["span"][1],v["kind"]) for v in a["endpoints"]}
        counts["existing_baseline_observations"]+=len(prior)
        counts["new_diagnostic_endpoint_proposals"]+=len(new-prior)
        counts["co_label_context_pairs"]+=len(a["context_pairs"])
        counts["eligible_pages_research_only"]+=1
        assert all(not p["approved"] and not p["eligible_for_consolidation"] for p in exact)
    return dict(counts)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("packets",type=Path);p.add_argument("--sha",required=True)
    q=p.parse_args(); print(json.dumps(audit(q.packets,q.sha),indent=2))
