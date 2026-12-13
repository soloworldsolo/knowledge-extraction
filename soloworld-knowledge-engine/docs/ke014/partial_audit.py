"""Locate retained fault conditions without replaying the model or retaining raw replies."""
import argparse,json,os
from collections import Counter
from pathlib import Path
from hybrid import KEYS
from run import page_input

FAULT_TYPES={"selected_ids":"dated", "discovery_attribution":"appealed_from"}
MATCH_ALIAS={"dated":{"dated"},"appealed_from":{"appealed_from"}}

def audit(fixture,receipts,private=None):
    docs=json.loads(fixture.read_text())
    records={tuple(page_input(d,g)[k] for k in KEYS):(d,g) for d in docs for g in d["pages"]}
    work=[json.loads(l) for l in receipts.read_text().splitlines()]
    starts=[r for r in work if r["event"]=="start"]
    ends=[r for r in work if r["event"]=="finish"]
    pages={tuple(r["source_binding"]) for r in starts if r["arm"]!="canary"}
    planned=set(records)
    assert pages<=planned
    aggregate={"plan_pages":len(planned),"attempted_pages":len(pages),"unexecuted_pages":len(planned-pages),
        "plan_documents":len(docs),"attempted_documents":len({r[0] for r in pages}),
        "request_starts_including_canary":len(starts),"terminal_receipts_including_canary":len(ends),
        "parsed_model_calls_including_canary":sum(r["status"]=="parsed" for r in ends),
        "parsed_benchmark_calls":sum(r["status"]=="parsed" and r["arm"]!="canary" for r in ends),
        "normal_model_stop_including_canary":sum(r.get("stop_reason")=="stop" for r in ends),
        "interrupted_calls":sum(r["status"]=="http_error" and r.get("stop_reason") is None for r in ends),
        "attempted_domain_language":[dict({"domain":k[0],"language":k[1],"pages":v}) for k,v in sorted(
             Counter((records[b][0]["domain"],records[b][0]["language"]) for b in pages).items())],
        "faults":[]}
    candidates=[]
    for row in ends:
        arm=row["arm"]
        if arm not in FAULT_TYPES or not (row.get("verification") or {}).get("grounded"):
            continue
        doc,page=records[tuple(row["source_binding"])]
        positions={o["id"]:o for o in page["occurrences"]}
        rel=FAULT_TYPES[arm]
        oracle=[(i,x) for i,x in enumerate(doc["truth"]) if x["predicate"] in MATCH_ALIAS[rel] and
                x["subject"] in positions and x["object"] in positions and x["status"]=="supported"]
        expected=sorted({x["classification"] for _,x in oracle})
        aggregate["faults"].append({"arm":arm,"type":rel,"domain":doc["domain"],"language":doc["language"],
            "supported_same_type_controls_on_page":len(oracle),"expected_classes":expected,
            "actual_class_retained":False,"confirmed_dimension":"statement_classification",
            "raw_payload_replayed":False})
        candidates.append({"arm":arm,"type":rel,"source_binding":row["source_binding"],"private_request_id":row["request_id"],
            "expected_positive_controls":[{"truth":x,"subject":positions[x["subject"]],"object":positions[x["object"]],
             "exact_source_intervals":[{"page":s["page"],"start":s["start"],"end":s["end"],"quote":page["text"][s["start"]:s["end"]]}
                                    for s in x["source"] if s["page"]==page["page"]]} for _,x in oracle],
            "original_model_response_retained":False,
            "regression_requirement":"Reject/hold any changed statement classification even if given the same IDs, direction, relation type and exact source."})
    if private is not None:
        fd=os.open(private,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump({"cases":candidates},f,indent=2,ensure_ascii=False)
    return aggregate

if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("fixture",type=Path);a.add_argument("receipts",type=Path);a.add_argument("--private-regression",type=Path)
    v=a.parse_args()
    print(json.dumps(audit(v.fixture,v.receipts,v.private_regression),indent=2,ensure_ascii=False))
