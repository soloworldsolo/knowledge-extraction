"""Frozen paired Gemma pilot. No Qwen code path or remote data egress."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
from time import monotonic
from uuid import uuid4
import json,os,urllib.error
from run import Engine, HASHES, CONFIG,state,new_journal
from classify import source,verify,schema,request,parse,envelope,FAMILY,digest

CAP=112
WALL=480
OUTPUT=74
MODELS=("gemma",)
ARMS=("combined","split","scoped")
PROFILE={"model":"gemma","artifact":HASHES["gemma"],"engine":CONFIG|{"max_tokens":OUTPUT},
         "max_requests":CAP,"max_wall_sec":WALL,"retries":0,"per_request_sec":15}

def packet(x):
    p,b=source(x)
    pair={}
    for name,k in (("A","a"),("B","b")):
        a,z,cat=x[k]
        pair[name]=dict(zip(("document_id","revision_id","physical_page","text_sha256"),b))|{"start":a,"end":z,"literal":p["text"][a:z],"category":cat}
    r=x.get("region")
    region=None if r is None else dict(zip(("document_id","revision_id","physical_page","text_sha256"),b))|{"start":r[0],"end":r[1],"method":"independently_reviewed"}
    verify(p,b,pair,region)
    return p,b,pair,region

def run(args):
    args.private.mkdir(mode=0o700,exist_ok=False)
    class SafeStop(RuntimeError):pass
    def new_engine(): return Engine(args.artifact,"gemma",args.private)
    e=new_engine(); start=monotonic()
    ops=Counter(); per_mode=defaultdict(Counter); lat=[]; by=defaultdict(Counter); stopped=None
    verified_count=Counter()
    try:
      with new_journal(args.private/"receipts.jsonl") as sink:
        e.ready()
        def ask(mode,p,b,pair,r=None):
            if e.violation: raise SafeStop(e.violation)
            if ops["started"]>=CAP or monotonic()-start>=WALL-15: raise SafeStop("fixed_budget")
            prompt=request(mode,p,b,pair,r)
            rid=uuid4().hex
            m={"id":rid,"config":PROFILE,"binding":b,"mode":mode,"prompt_sha256":digest(prompt)}
            sink(m|{"event":"start"}); t=monotonic(); meta={}; status="unknown"; finish=None; parsed=None
            ops["started"]+=1
            try:
                ans=e.req("/v1/chat/completions",{"model":"gemma","messages":[{"role":"user","content":prompt}],
                     "temperature":0,"seed":42,"max_tokens":OUTPUT,"stream":False,"chat_template_kwargs":{"enable_thinking":False},
                     "response_format":{"type":"json_schema","json_schema":{"name":"finite_classification","strict":True,"schema":schema(mode)}}},timeout=15)
                meta=ans.get("usage",{})
                rsp=ans["choices"][0];finish=rsp.get("finish_reason")
                if finish!="stop": status="truncated" if finish=="length" else "unexpected_stop"
                else:
                    parsed=parse(mode,rsp["message"]["content"])
                    status="parsed"
            except TimeoutError:status="timeout"
            except urllib.error.HTTPError:status="http_error"
            except (ValueError,TypeError,KeyError,IndexError):status="invalid_response"
            except OSError:status="transport"
            elapsed=monotonic()-t;lat.append(elapsed); per_mode[mode][status]+=1;ops[status]+=1
            ops["prompt_tokens"]+=meta.get("prompt_tokens",0);ops["output_tokens"]+=meta.get("completion_tokens",0)
            sink(m|{"event":"finish","status":status,"stop":finish,"usage":meta,"seconds":elapsed})
            if e.violation: raise SafeStop(e.violation)
            return parsed
        ss="The order GO 17 was issued on 19 March."
        can={"text":ss,"a":[ss.index("GO"),ss.index("GO")+5,"government_order"],"b":[ss.index("19"),ss.index("19")+8,"date"]}
        p,b,pair,_=packet(can)
        can_out=ask("combined",p,b,pair)
        can_pass=can_out=={"direction":"ab","kind":"date","status":"record_fact","qualifier":"issue_date"}
        if can_out is None:raise SafeStop("canary_contract")
        from hashlib import file_digest
        with args.panel.open("rb") as sealed:
            if file_digest(sealed,"sha256").hexdigest()!="31ec662a4471af525ae2289a07efcfa0bc88ceaa7a23f162a334d7377c97d611":raise SafeStop("fixture_hash")
        cases=json.loads(args.panel.read_text())
        if len(cases)>30: raise SafeStop("panel_cap")
        def score(a,x,out,p,b,pair,r):
            gold=x["expected"]
            gold=gold|{"kind":gold.get("kind",x["relation_family"] if gold["direction"] in ("ab","ba") else "not_applicable" if gold["direction"]=="unrelated" else "unknown")}
            positive=gold["direction"] in ("ab","ba")
            if out and envelope(p,b,pair,out,r):verified_count[a]+=1
            for axis in ("all","lang:"+x["language"],"domain:"+x["domain"],"family:"+x["relation_family"]):
                c=by[(a,axis)];c["attempted"]+=1;c["positive_truth"]+=int(positive)
                if out is None: c["invalid"]+=1;continue
                c["classified"]+=1;c["explicit_abstain"]+=int(out["direction"]=="unknown")
                c["existence_correct"]+=int((out["direction"] in ("ab","ba"))==positive and out["direction"]==gold["direction"] or (out["direction"] in ("ab","ba") and positive))
                for k,v in gold.items(): c[k+"_correct"]+=int(out[k]==v)
                c["full_correct"]+=int(out==gold)
                seen=out["direction"] in ("ab","ba")
                c["positive_predictions"]+=int(seen)
                c["correct_edge"]+=int(seen and positive and out["direction"]==gold["direction"] and out["kind"]==gold["kind"])
                c["statement_mismatch_correct_order"]+=int(seen and out["direction"]==gold["direction"] and out["status"]!=gold["status"])
                c["positive_full_correct"]+=int(positive and out==gold)
                c["negative_false_links"]+=int(seen and not positive)
                c["reversal"]+=int(seen and positive and out["direction"]!=gold["direction"])
        for x in cases:
            p,b,pair,r=packet(x)
            y=ask("combined",p,b,pair)
            score("combined",x,y,p,b,pair,None)
            d=ask("direction",p,b,pair);s=ask("classification",p,b,pair)
            score("split",x,d|s if d and s else None,p,b,pair,None)
            if r and [r["start"],r["end"]]!=[0,len(p["text"])]:
                z=ask("scoped",p,b,pair,r)
                score("scoped",x,z,p,b,pair,r)
                score("whole_page_on_scoped_subset",x,y,p,b,pair,None)
    except (SafeStop,RuntimeError) as exc:
      stopped=str(exc)
    finally:
      e.close()
      (args.private/"server.log").unlink(missing_ok=True)
    return {"profile":PROFILE,"stopped":stopped,"canary_semantically_exact":locals().get("can_pass"),
       "counts":ops,"per_call_profile":per_mode,"wall_sec":round(monotonic()-start,3),"request_median_sec":median(lat) if lat else None,
       "expected_cases":len(locals().get("cases",[])),"scores":{a:{k:by[a,k] for p,k in by if p==a} for a in dict.fromkeys(a for a,k in by)},
       "exact_unresolved_records":verified_count,"peak_aggregate_mib":e.peak/1024,"peak_model_mib":e.single/1024,
       "swapout_delta":state()[1]-e.base[1],"resident_after":e.proc.poll() is None,"resource_violation":e.violation}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--artifact",type=Path,required=True);p.add_argument("--panel",type=Path,required=True);p.add_argument("--private",type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
