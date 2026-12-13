"""Mac-only, private, serial research runner. No source or raw output in aggregates."""
from collections import Counter
from pathlib import Path
from time import monotonic,sleep
from threading import Event,Thread
import argparse, contextlib, json, os, re, resource, secrets, socket, subprocess, urllib.error, urllib.request
from uuid import uuid4

from hybrid import KEYS,TYPES,digest,prompt,register,discover,classify,types,validate,VERSION
from contextual import derive
from journal import new_journal

HASHES={"gemma":"fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634",
        "qwen":"a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50"}
RUNTIME="/Applications/Ollama.app/Contents/Resources/llama-server"
CONFIG={"context":4096,"threads":6,"temperature":0,"seed":42,"max_tokens":550,"gpu_layers":0}
MAX_WALL=80
RSS_LIMIT=6*1024*1024 # KiB, private process group + this runner
def sysval(*args):
    return subprocess.check_output(args,text=True,timeout=4)
def state():
    swap=int(re.search(r"^Swapouts:\s*(\d+)",sysval("/usr/bin/vm_stat"),re.M)[1])
    pressure=int(sysval("/usr/sbin/sysctl","-n","kern.memorystatus_vm_pressure_level"))
    return pressure,swap
def process_rss(pgid):
    a=[(int(g),int(r)) for g,r in (l.split() for l in sysval("/bin/ps","-axo","pgid=,rss=").splitlines())]
    rss=[r for g,r in a if g==pgid]
    return (max(rss,default=0),sum(rss)+resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)

class Engine:
    def __init__(self,path,model,root):
        self.model=model; self.token=secrets.token_hex(24); self.root=root
        from hashlib import file_digest
        with open(path,"rb") as f: got=file_digest(f,"sha256").hexdigest()
        if got!=HASHES[model]: raise ValueError("model digest mismatch")
        self.base=state()
        if self.base[0]!=1 or __import__("shutil").disk_usage(root).free<2*1024**3: raise RuntimeError("resource_preflight")
        # Avoid loading alongside a shared runner; don't unload or modify it.
        ps=sysval("/bin/ps","-axo","command=")
        if any(re.search(r"(^|/)(llama-server |ollama runner )",l) for l in ps.splitlines() if not l.startswith("rg ")):
            raise RuntimeError("existing_inference_runner")
        with socket.socket() as s: s.bind(("127.0.0.1",0)); self.port=s.getsockname()[1]
        self.stop=Event(); self.violation=None; self.peak=0; self.single=0
        self.log=os.open(root/"server.log",os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        try:
            self.proc=subprocess.Popen([RUNTIME,"--offline","--host","127.0.0.1","--port",str(self.port),"--api-key",self.token,
                "--model",str(path),"--alias",model,"-ngl","0","--no-op-offload","-c","4096","-t","6",
                "-np","1","--no-context-shift","--reasoning","off","--no-webui"],
                stdout=self.log,stderr=self.log,start_new_session=True)
        finally: os.close(self.log)
        self.thread=Thread(target=self.monitor,daemon=True)
        self.thread.start()
    def monitor(self):
        while not self.stop.is_set():
            try:
                single,total=process_rss(self.proc.pid); self.single=max(single,self.single); self.peak=max(total,self.peak)
                p,s=state()
                if p!=1 or s!=self.base[1] or total>RSS_LIMIT:
                    self.violation="pressure" if p!=1 else "swapouts" if s!=self.base[1] else "rss_bound"
            except Exception: self.violation="observation_failure"
            if self.violation:
                self.proc.terminate()
                return
            self.stop.wait(.4)
    def req(self,path,payload=None,timeout=MAX_WALL):
        h={"Authorization":"Bearer "+self.token}
        data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
        if data is not None: h["Content-Type"]="application/json"
        req=urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",data=data,headers=h)
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(req,timeout=timeout) as f:
            content=f.read(131073)
        if len(content)>131072: raise ValueError("response cap")
        return json.loads(content)
    def ready(self):
        start=monotonic()
        while self.proc.poll() is None and monotonic()-start<90:
            try:
                if self.req("/health",timeout=1).get("status")=="ok": return round(monotonic()-start,3)
            except (OSError,ValueError): pass
            sleep(.3)
        raise RuntimeError(self.violation or "runtime_start")
    def close(self):
        self.stop.set()
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait(timeout=5)
        self.thread.join(timeout=5)
    def go(self,txt):
        return self.req("/v1/chat/completions",{"model":self.model,"messages":[{"role":"user","content":txt}],
          "temperature":0,"seed":42,"max_tokens":550,"chat_template_kwargs":{"enable_thinking":False},
          "response_format":{"type":"json_object"},"stream":False})
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None

def attempt(engine,txt,bind,interval,arm,parse,receipt,ops,calls):
    assert not engine.violation
    for attempt in range(2):
        rid=uuid4().hex
        meta={"request_id":rid,"model":engine.model,"model_sha256":HASHES[engine.model],"config":CONFIG,
              "source_binding":bind,"chunk_interval":interval,"prompt_sha256":digest(txt),"retry_count":attempt,"arm":arm}
        receipt(meta|{"event":"start"})
        start=monotonic(); status="unknown"; data={}; stop=None; out=None
        try:
            data=engine.go(txt); top=data["choices"][0]; stop=top["finish_reason"]
            if stop=="length": status="truncated"
            elif stop!="stop": status="invalid_stop"
            else:
                out=parse(top["message"]["content"])
                status="parsed"
        except TimeoutError: status="timeout"
        except urllib.error.HTTPError: status="http_error"
        except (OSError,ValueError,KeyError,TypeError,IndexError): status="malformed_or_transport"
        elapsed=monotonic()-start
        tokens=data.get("usage",{})
        checked=({"proposed":len(out[0]),"grounded":len(out[1]),"rejected":dict(out[2]),"decision":out[3]}
                 if isinstance(out,tuple) and len(out)==4 else {"rows":len(out)} if isinstance(out,list) else None)
        receipt(meta|{"event":"finish","status":status,"stop_reason":stop,"duration":elapsed,
                   "response_id":digest(data["id"]) if isinstance(data.get("id"),str) else None,
                   "tokens":tokens,"verification":checked})
        ops[status]+=1
        ops["input_tokens"]+=tokens.get("prompt_tokens",0); ops["output_tokens"]+=tokens.get("completion_tokens",0)
        calls.append(round(elapsed,3))
        if engine.violation: raise RuntimeError(engine.violation)
        if status=="parsed": return out
        # Only an invalid JSON/shape or truncation may retry once, same request bytes.
        if status not in {"malformed_or_transport","truncated"}: break
    return None

def page_input(doc,pg):
    s=pg["text"]
    return {"document_id":digest(doc["id"]), "revision_id":digest(json.dumps([x["text"] for x in doc["pages"]],ensure_ascii=False)),
            "physical_page":pg["page"],"text_sha256":digest(s),"text":s,"extraction_status":"extracted_unverified"}

def key(o):
    return (o["char_start"],o["char_end"],types(o["category"]))

def measures(c):
    hit,pred,gold=(c[k] for k in ("correct","predicted","truth"))
    return dict(c)|{"precision": hit/pred if pred else None,"recall":hit/gold if gold else None,
                    "f1":2*hit/(pred+gold) if pred+gold else None}

def score(doc,pg,arm,raw,registered,agg):
    occ={o["id"]:(o["start"],o["end"],types(o["category"])) for o in pg["occurrences"]}
    # Fixed equivalence for the annotation vocabulary; broad amount labels do NOT imply a correct award/fee subtype.
    aliases={"affiliated_with":"represents","occurred_at":"event_date"}
    amounts={"estimate","contract_value","fee","deposit","payment","work_payment"}
    both=lambda x:x["subject"] in occ and x["object"] in occ
    truth={ (occ[x["subject"]],occ[x["object"]],aliases.get(x["predicate"],x["predicate"]),x.get("classification","record_fact")):x["status"]
            for x in doc["truth"] if both(x) }
    def metric(group):
        return agg.setdefault(arm,{}).setdefault(group,Counter())
    for group in ("all","language:"+doc["language"],"domain:"+doc["domain"]):
        m=metric(group)
        m["truth"]+=sum(x=="supported" for x in truth.values())
        m["literal_truth"]+=len(set(occ.values()))
        e={key(o) for o in registered.values()}
        m["literal_predicted"]+=len(e); m["literal_correct"]+=len(e&set(occ.values()))
        m["reachable_truth"]+=sum(s=="supported" and a in e and b in e for (a,b,_,_),s in truth.items())
    for (_,_,rel,_),s in truth.items():
        metric("relationship:"+rel)["truth"]+=int(s=="supported")
    mapped=set()
    for a,b,t,c in raw:
        original=t
        if t in amounts and not any((x,y,rel)==(key(a),key(b),t) for x,y,rel,_ in truth):
            t="has_amount"
        mapped.add((key(a),key(b),t,c,original))
    by_pair=set()
    for a,b,t,c,original in sorted(mapped):
        matched=(a,b,t,c)
        v=truth.get(matched)
        collision=matched in by_pair
        by_pair.add(matched)
        for group in ("all","language:"+doc["language"],"domain:"+doc["domain"],"relationship:"+t):
            m=metric(group)
            m["predicted"]+=1
            m["correct"]+=int(v=="supported" and not collision)
            m["classification_mismatch"]+=int(not v and any((a,b,t)==k[:3] for k in truth))
            m["reversal"]+=int(not v and any((b,a,t)==k[:3] and z=="supported" for k,z in truth.items()))
            m["known_negative"]+=int(v in {"unsupported","ambiguous","contradictory"})
            m["contradictory"]+=int(v=="contradictory")
            m["unmatched"]+=int(v is None)
            m["wrong_or_unannotated_roles"]+=int(v!="supported" or collision)
            m["unsupported_owner"]+=int(original=="owned_by" and v!="supported")
            m["amount_or_date_mismatch"]+=int((t=="has_amount" or original in amounts|{"dated","event_date"}) and v!="supported")

CANARY={"id":"canary","language":"EN","domain":"tender","pages":[{"page":1,"text":"Tender ID: TW-2415/2026 | Estimate: ₹5,40,000"}]}
def run(args):
    args.private.mkdir(mode=0o700,exist_ok=False)
    aggregate={}; gates=Counter(); ops=Counter(); times=[]
    filespec=args.private/"receipts.jsonl"
    engine=Engine(args.artifact,args.model,args.private)
    report={"version":VERSION,"artifact":HASHES[args.model],"config":CONFIG}
    try:
        with new_journal(filespec) as receipt:
            report["startup_sec"]=engine.ready()
            cp=page_input(CANARY,CANARY["pages"][0]); cb=tuple(cp[k] for k in KEYS); cr=register(cp,cb)
            can=attempt(engine,prompt(cp,cr),cb,(0,len(cp["text"])),"canary",
                      lambda t:classify(cp,cb,cr,t,[dict(zip(KEYS,cb))|{"start":0,"end":len(cp["text"]),"kind":"verified_table_row"}]),receipt,ops,times)
            report["canary"]={"parsed":can is not None,"grounded":len(can[1]) if can else 0,"endpoint_count":len(cr)}
            if can is None: raise RuntimeError("synthetic_canary_contract")
            if not args.fixture: return report
            root=json.loads(args.fixture.read_text(encoding="utf-8"))
            for doc in root[:args.limit]:
                for pg in doc["pages"]:
                    pp=page_input(doc,pg); bind=tuple(pp[k] for k in KEYS); interval=(0,len(pp["text"]))
                    try: ep=register(pp,bind)
                    except ValueError:
                        gates["source_or_context_limit"]+=1; continue
                    annotated={x["id"] for x in pg["occurrences"]}
                    gates["cross_page_supported_excluded"]+=sum(x["status"]=="supported" and
                         x["subject"] in annotated and x["object"] not in annotated for x in doc["truth"])
                    rr=[dict(zip(KEYS,bind))|{"start":x["start"],"end":x["end"],"kind":"verified_narrative_record"}
                        for x in pg.get("regions",[])]
                    # Fixture region offsets are withheld shape metadata distinct from truth.
                    validate(pp,bind)
                    det=derive(pp,expected_binding=bind,contextual=True)
                    mapped={e["occurrence_id"]:e for e in ep.values()}
                    base=[(mapped[x["subject_occurrence_id"]],mapped[x["object_occurrence_id"]],x["relationship_type"],"record_fact")
                          for x in det["relationships"] if x["subject_occurrence_id"] in mapped and x["object_occurrence_id"] in mapped]
                    score(doc,pg,"ke013",base,ep,aggregate)
                    if len(ep)>=2 and any(any(types(a["category"]) in ss.split() and types(b["category"]) in oo.split() and a is not b
                        for a in ep.values() for b in ep.values()) for ss,oo in TYPES.values()):
                        out=attempt(engine,prompt(pp,ep),bind,interval,"selected_ids",lambda t:classify(pp,bind,ep,t,rr),receipt,ops,times)
                    else:
                        out=None; gates["incompatible_deterministic_endpoint_pool"]+=1
                    if out:
                        raw,grounds,why,decision=out; gates.update(why); gates["decision:"+decision]+=1
                    else: raw,grounds=[],[]
                    score(doc,pg,"selected_ids",raw,ep,aggregate)
                    score(doc,pg,"hybrid",[(z["subject"],z["object"],z["relationship_type"],z["qualifiers"]["statement_class"]) for z in grounds],ep,aggregate)
                    if not args.discovery: continue
                    discovered=attempt(engine,prompt(pp),bind,interval,"discovery",lambda t:discover(pp,bind,t),receipt,ops,times) or []
                    try: ed=register(pp,bind,discovered)
                    except ValueError: gates["discovery_registry_cap"]+=1; ed=ep
                    out=attempt(engine,prompt(pp,ed),bind,interval,"discovery_attribution",lambda t:classify(pp,bind,ed,t,rr),receipt,ops,times) if len(ed)>=2 and len(ed)>len(ep) else None
                    if out:
                        rx,gx,rejected,decision=out; gates.update({"discovery:"+k:v for k,v in rejected.items()}); gates["discovery_decision:"+decision]+=1
                    else: rx,gx=raw,grounds
                    score(doc,pg,"discovery_ids",rx,ed,aggregate)
                    score(doc,pg,"hybrid_plus_discovery",[(z["subject"],z["object"],z["relationship_type"],z["qualifiers"]["statement_class"]) for z in gx],ed,aggregate)
    except RuntimeError as ex:
        report["stopped"]=str(ex)
    finally:
        engine.close()
        report.update({"model_resident_after":engine.proc.poll() is None,"calls":len(times),"operational_counts":dict(ops),
             "max_sec":max(times,default=None),"total_request_sec":round(sum(times),3),
             "median_sec":__import__("statistics").median(times) if times else None,"peak_model_mib":engine.single/1024,
             "peak_measured_aggregate_mib":engine.peak/1024,"swapout_delta":state()[1]-engine.base[1],
             "resource_stop":engine.violation,"gates":dict(gates),"metrics":{
              arm:{g:measures(v) for g,v in by.items()} for arm,by in aggregate.items()}})
        if (args.private/"server.log").exists(): (args.private/"server.log").unlink() # never publish logs
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--artifact",type=Path,required=True);p.add_argument("--model",choices=HASHES,required=True)
    p.add_argument("--fixture",type=Path);p.add_argument("--private",type=Path,required=True)
    p.add_argument("--limit",type=int,default=15);p.add_argument("--discovery",action="store_true")
    args=p.parse_args()
    if not 1<=args.limit<=15: p.error("outside run cap")
    print(json.dumps(run(args),ensure_ascii=False,indent=2))
