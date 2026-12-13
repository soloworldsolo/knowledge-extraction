"""Separate compatibility comparator: pinned LangExtract prompt/resolver from KE-011.

Uses incumbent Pass B prompt/examples with exact KE-011 sentence-aware chunking.
It intentionally is not the current production Pass B: no released Pass A
candidate text is appended or manufacturing eligible anchors for fixtures.
"""
import argparse
from collections import Counter
from pathlib import Path
import json
from time import monotonic
from hashlib import sha256
from run import Engine, KEYS, HASHES, CONFIG, new_journal, page_input, state
from research_runner import Page, Reply, discover
from knowledge_engine.pipeline import RELATION_PROMPT, synthetic_examples

def main(ns):
    ns.private.mkdir(mode=0o700,exist_ok=False)
    total=Counter(); groups={}
    root=json.loads(ns.fixture.read_text())
    e=Engine(ns.artifact,ns.model,ns.private)
    try:
        with new_journal(ns.private/"legacy-receipts.jsonl") as journal:
            e.ready()
            for doc in root[:ns.limit]:
                for ph in doc["pages"]:
                    p=page_input(doc,ph)
                    baseline=Page(*[p[k] for k in KEYS],p["extraction_status"],p["text"])
                    c=Counter()
                    def wrapped(request):
                        assert not e.violation
                        st=monotonic(); res={}; stop="unknown"; result="unknown"
                        c["calls"]+=1
                        try:
                            res=e.go(request.prompt)
                            obj=res["choices"][0]
                            stop={"stop":"end","length":"length"}.get(obj["finish_reason"],"unknown")
                            result="ok"
                            return Reply(request.request_id,obj["message"]["content"],"ok",stop,res.get("id"))
                        except TimeoutError:
                            result="timeout"
                            raise
                        except (OSError,ValueError,KeyError,TypeError,IndexError):
                            result="transport"
                            return Reply(request.request_id,"","permanent","unknown")
                        finally:
                            usage=res.get("usage",{})
                            c["input_tokens"]+=usage.get("prompt_tokens",0); c["output_tokens"]+=usage.get("completion_tokens",0)
                            journal({"event":"model_receipt","model":ns.model,"model_sha256":HASHES[ns.model],
                                     "config":CONFIG,"source_binding":[p[k] for k in KEYS],
                                     "context_interval":[request.chunk.start,request.chunk.end],
                                     "prompt_digest":sha256(request.prompt.encode()).hexdigest(),"request_id":request.request_id,
                                     "response_id":sha256(res["id"].encode()).hexdigest() if isinstance(res.get("id"),str) else None,
                                     "retry_count":request.attempt-1,"status":result,"stop_reason":stop,"duration":monotonic()-st,"usage":usage})
                    rr=discover(page=baseline,expected_digest=p["text_sha256"],provider=wrapped,sink=journal,
                        description=RELATION_PROMPT,examples=synthetic_examples(),max_retries=1,retry_budget=1)
                    c["pages"]+=1;c["rows"]+=len(rr["rows"]);c["retry"]+=rr["retries"]
                    c.update({"chunks_"+k:v for k,v in rr["chunks"].items()})
                    c["exact_quotes"]+=sum(r["canonical_start"] is not None for r in rr["rows"])
                    for r in rr["rows"]:
                        attrs=r["attributes"] or {}
                        a,b=r["canonical_start"],r["canonical_end"]
                        if a is None: continue
                        for ep in ("subject","object"):
                            value=attrs.get(ep)
                            if not isinstance(value,str):continue
                            eligible=[o for o in ph["occurrences"] if a<=o["start"]<o["end"]<=b and o["literal"]==value]
                            c["exact_unique_endpoint_slots"]+=int(len(eligible)==1)
                        c["quote_with_exact_spo_slots"]+=int(all(isinstance(attrs.get(k),str) and attrs[k] for k in ["subject","predicate","object"]))
                    total.update(c)
                    for k in ("language:"+doc["language"],"domain:"+doc["domain"]):
                        groups.setdefault(k,Counter()).update(c)
                    if e.violation: raise RuntimeError(e.violation)
    finally:
        e.close()
        (ns.private/"server.log").unlink(missing_ok=True)
    return {"mode":"legacy_prompt_ke011_pinned_resolver","model":ns.model,"counts":dict(total),
            "groups":{k:dict(v) for k,v in groups.items()},"peak_process_mib":e.single/1024,
            "peak_aggregate_mib":e.peak/1024,"swapout_delta":state()[1]-e.base[1],"resident_after":e.proc.poll() is None}

if __name__=="__main__":
    q=argparse.ArgumentParser()
    q.add_argument("--artifact",type=Path,required=True);q.add_argument("--model",choices=HASHES,required=True)
    q.add_argument("--fixture",type=Path,required=True);q.add_argument("--private",type=Path,required=True)
    q.add_argument("--limit",type=int,default=3)
    args=q.parse_args()
    if not 1<=args.limit<=15:q.error("limit must be 1..15")
    print(json.dumps(main(args),indent=2))
