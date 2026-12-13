"""Benchmarks scripted transport only. Prints aggregate counts, never source text."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from knowledge_engine.pipeline import DISCOVERY_PROMPT, synthetic_examples
from research_runner import Page, Reply, discover, digest

SYNTH = (
    "The Rainsong clerk filed a motion for a revised order. "
    "தமிழ்: அலைக்கோட்டை குழு புதிய ஆவணத்தைப் பதிவு செய்தது. "
    "குறிப்பு: visitor filed a third receipt at 10:20. "
    "The Hillview registrar issued one receipt for the ledger."
)
EMPTY = '{"extractions":[]}'


def run(p, provider, cap, budget=16):
    events = []
    out = discover(page=p,expected_digest=p.text_sha256,provider=provider,sink=events.append,
                   description=DISCOVERY_PROMPT,examples=synthetic_examples(),
                   max_char_buffer=cap, retry_budget=budget)
    asks=[x for x in events if x["event"]=="request_started"]
    return {"status":out["execution_status"],"source_evidence_status":p.status,
            "planned_chunks":events[0]["planned_chunks"],"mock_requests":len(asks),
            "retries":out["retries"],"retained_provisional_rows":len(out["rows"]),
            "approval_changes":events[-1]["approval_changes"],"eligibility_changes":events[-1]["eligibility_changes"],
            "terminal_chunk_outcomes":out["chunks"]}


def attempt(x,scenario):
    if scenario=="recovered" and x.chunk.ordinal==1 and x.attempt==1:
        return Reply(x.request_id,'{"extractions":[')
    if scenario=="permanent" and x.chunk.ordinal==1:
        return Reply(x.request_id,'{"extractions":[')
    if scenario=="empty" or (scenario=="permanent" and x.chunk.ordinal==2):
        return Reply(x.request_id,EMPTY,stop_status="end")
    return Reply(x.request_id,json.dumps({"extractions":[{"observation":x.chunk.text}]}),stop_status="end")


def archived(a):
    m=json.loads((a/"document_manifest.json").read_text())
    b=(a/"pages.jsonl").read_bytes()
    assert sha256(b).hexdigest()==m["pages_jsonl_sha256"]
    assert m["source_sha256"]=="601defbb8b389fafde01b02a375ea2d23f55940cd0a32b9b61a61fde1148c595"
    pages=[json.loads(l) for l in b.splitlines()]
    assert len(pages)==22
    c=Counter(); started=perf_counter()
    for i,p in enumerate(pages,1):
        assert (i==p["physical_page"]==p["page_number"] and p["document_id"]==m["document_id"]
                and p["revision_id"]==m["revision_id"] and p["extraction_status"]=="partial"
                and digest(p["text"])==p["text_sha256"])
        r=run(Page(p["document_id"],p["revision_id"],i,p["text_sha256"],p["extraction_status"],p["text"]),
              lambda x: Reply(x.request_id,EMPTY), 600)
        c.update({k:r[k] for k in ("planned_chunks","mock_requests","retries","approval_changes","eligibility_changes")})
    assert c["planned_chunks"]==68 and c["mock_requests"]==68 and c["retries"]==0
    return {"source_pages":len(pages),"source_partial_pages":22,"stub_replies_synthetic_empty":68,
            "no_historical_results_reclassified":True,"planning_and_mock_receipt_wall_ms":round(1000*(perf_counter()-started),2),**c}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, required=True); p.add_argument("--output", type=Path, required=True)
    a=p.parse_args()
    synthetic=Page("synthetic", "version-1", 1, digest(SYNTH), "partial", SYNTH)
    results={s:run(synthetic,lambda x:attempt(x,s),64) for s in ("empty","recovered","permanent")}
    assert results["recovered"]["status"]=="complete" and results["permanent"]["status"]=="incomplete"
    assert results["recovered"]["retries"]==results["permanent"]["retries"]==1
    assert results["permanent"]["retained_provisional_rows"]>0
    report={"live_model_calls":0,"synthetic_sibling_fault_injection":results,"archive_chunk_plan_replay":archived(a.archive)}
    a.output.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps(report,sort_keys=True,indent=2))
