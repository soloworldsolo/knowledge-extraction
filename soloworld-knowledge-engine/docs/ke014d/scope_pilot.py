"""Offline D scope A/B: no inferences for missing, ambiguous, or invalid receipts."""
import argparse,json,urllib.error
from hashlib import file_digest
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
from time import monotonic
from uuid import uuid4

from run import Engine,HASHES,CONFIG,state,new_journal
from classify import schema,parse,request,verify,source,digest
from pilot import packet
from hybrid import KEYS,bounds

BUDGET={"requests":25,"runtime_s":120,"max_tokens":74,"request_s":12,"retries":0,"rss_mib":6144}
def choose_scope(p,b,pair,raw):
    verify(p,b,pair)
    if not isinstance(raw,list) or len(raw)>12:return "unsupported_receipts",None
    ordered=[]
    for t in raw:
        if not isinstance(t,dict) or set(t)!={"start","end"} or not bounds(t["start"],t["end"],p["text"]):
            return "invalid_receipt",None
        a,z=t["start"],t["end"]
        if any(a<y and x<z for x,y in ordered):return "ambiguous_overlap",None
        ordered.append((a,z))
    hit=[(a,z) for a,z in ordered if all(a<=e["start"]<e["end"]<=z for e in pair.values())]
    if len(hit)!=1:return "no_verified_joint_scope",None
    a,z=hit[0]
    r=dict(zip(KEYS,b))|{"start":a,"end":z,"method":"independently_reviewed"}
    assert verify(p,b,pair,r)
    return "trusted_panel_scope",r

def analyze(args):
    with args.panel.open("rb") as f:
        if file_digest(f,"sha256").hexdigest()!=args.sha:raise ValueError("seal mismatch")
    items=json.loads(args.panel.read_text())
    if not isinstance(items,list) or not 1<=len(items)<=12:raise ValueError("predeclared panel size")
    ops=Counter(); gates=Counter(); scores=defaultdict(Counter); latency=[]
    args.private.mkdir(mode=0o700,exist_ok=False)
    e=Engine(args.artifact,"gemma",args.private); start=monotonic(); stopped=None
    class Stop(RuntimeError):pass
    try:
      with new_journal(args.private/"receipts.jsonl") as sink:
        e.ready()
        def attempt(p,b,pair,r=None):
            if e.violation:raise Stop(e.violation)
            if monotonic()-start>108 or ops["started"]>=25:raise Stop("planned_budget_stop")
            st=monotonic(); rid=uuid4().hex; result=None; status="invalid"; finish=None; use={}
            prompt=request("combined",p,b,pair,r)
            sink({"event":"start","id":rid,"binding":b,"prompt_hash":digest(prompt),"budget":BUDGET,"artifact":HASHES["gemma"],
                  "mode":"scoped" if r else "page","span":[r["start"],r["end"]] if r else [0,len(p["text"])]})
            ops["started"]+=1
            try:
                x=e.req("/v1/chat/completions",{"model":"gemma","messages":[{"role":"user","content":prompt}],"temperature":0,"seed":42,
                       "max_tokens":74,"stream":False,"response_format":{"type":"json_schema","json_schema":{"name":"finite_classification","strict":True,"schema":schema("combined")}},
                       "chat_template_kwargs":{"enable_thinking":False}},timeout=12)
                use=x.get("usage",{}); c=x["choices"][0];finish=c.get("finish_reason")
                if finish=="stop":
                    result=parse("combined",c["message"]["content"]);status="parsed"
                else:status="truncated" if finish=="length" else "unknown_stop"
            except TimeoutError:status="timeout"
            except urllib.error.HTTPError:status="http_error"
            except (ValueError,TypeError,KeyError,IndexError):status="parse_rejected"
            except OSError:status="transport"
            elapsed=monotonic()-st;latency.append(elapsed);ops[status]+=1
            ops["input_tokens"]+=use.get("prompt_tokens",0);ops["output_tokens"]+=use.get("completion_tokens",0)
            sink({"event":"finish","id":rid,"status":status,"stop":finish,"elapsed_sec":elapsed,"usage":use})
            if e.violation:raise Stop(e.violation)
            return result
        def score(x,res,mode,held=False):
            truth=x["expected"];positive=truth["direction"] in {"ab","ba"}
            gold=truth|{"kind":x["relation_family"] if positive else "not_applicable" if truth["direction"]=="unrelated" else "unknown"}
            for g in ("all","language:"+x["language"],"domain:"+x["domain"],"kind:"+x["relation_family"]):
                c=scores[(mode,g)];c["attempted"]+=1;c["truth_positive"]+=int(positive)
                if held:c["structural_holds"]+=1;c["negative_holds"]+=int(not positive);continue
                if res is None:c["invalid"]+=1;continue
                seen=res["direction"] in {"ab","ba"}
                c["positives_emitted"]+=int(seen);c["false_links"]+=int(seen and not positive)
                c["explicit_abstentions"]+=int(res["direction"]=="unknown")
                c["statuses_correct"]+=int(res["status"]==gold["status"])
                c["edge_correct"]+=int(seen and positive and res["direction"]==gold["direction"] and res["kind"]==gold["kind"])
                c["all_fields_correct"]+=int(res==gold)
        fixed={"text":"Boreal Works received tender KX-42.","a":[22,34,"tender_contract"],"b":[0,12,"organization"]}
        p,b,pair,_=packet(fixed)
        if attempt(p,b,pair) is None:raise Stop("canary_contract")
        for x in items:
            p,b,pair,_=packet(x)
            reason,r=choose_scope(p,b,pair,x.get("regions"))
            gates[reason]+=1
            a=attempt(p,b,pair)
            score(x,a,"whole")
            if r is None:score(x,None,"scoped",True)
            else:
                score(x,a,"whole_eligible_subset")
                s=attempt(p,b,pair,r);score(x,s,"scoped");score(x,s,"scoped_eligible_subset")
    except (Stop,RuntimeError) as ex:stopped=str(ex)
    finally:
        e.close();(args.private/"server.log").unlink(missing_ok=True)
    return {"fixture_sha256":args.sha,"budget":BUDGET,"planned":len(items),"gates":gates,"ops":ops,"stopped":stopped,
            "score":{m:{k:c for (n,k),c in scores.items() if n==m} for m in dict.fromkeys(n for n,k in scores)},
            "peak_aggregate_mib":e.peak/1024,"swapout_delta":state()[1]-e.base[1],"resource_violation":e.violation,
            "resident_after":e.proc.poll() is None,"wall_sec":round(monotonic()-start,3),
            "median_call_sec":median(latency) if latency else None}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--artifact",type=Path,required=True);p.add_argument("--panel",type=Path,required=True)
    p.add_argument("--sha",required=True);p.add_argument("--private",type=Path,required=True)
    print(json.dumps(analyze(p.parse_args()),indent=2))
