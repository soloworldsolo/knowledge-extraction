"""Offline #196 KE interface export; source declarations only, never start/import KE."""
import argparse
import ast
import hashlib
import json
import os
import tempfile
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs/contracts/ke-contract-source-v1.json"
OUT = ROOT / "docs/contracts/generated"
SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
MAX_INPUT = 4 * 1024 * 1024

def need(ok):
    if not ok:
        raise ValueError("KE contract withheld (source or contract drift)")

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def stable_id(method,path):
    raw=json.dumps(["ke",method,path],sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    return "ke_"+method.lower()+"_"+digest(raw)[:16]

def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out)
        out[k]=v
    return out

def read(path):
    need(path.resolve(strict=True)==path and path.is_file() and not path.is_symlink()
         and 0 < path.stat().st_size <= MAX_INPUT)
    return path.read_bytes()

def parse(raw):
    return json.loads(raw.decode("utf-8"),object_pairs_hook=unique,parse_constant=lambda _: need(False))

def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()

def check_inputs(root,spec):
    # Verify complete Python package roster, no dynamic model/server import.
    paths={str(x.relative_to(root)) for x in (root/"src/knowledge_engine").glob("*.py")}
    paths.add("pyproject.toml")
    need(paths==set(spec["sourcePins"]))
    for name, expected in spec["sourcePins"].items():
        need(blob(read(root/name))==expected)
    # Structured source declaration proof distinct from registration/runtime.
    http=ast.parse(read(root/"src/knowledge_engine/collaborative_http.py"))
    assignments={}
    for node in http.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            v=node.value
            if isinstance(v,ast.Call) and isinstance(v.func,ast.Attribute) and v.func.attr=="compile" and isinstance(v.args[0],ast.Constant) and isinstance(v.args[0].value,str) and v.args[0].value.startswith("/"):
                assignments[node.targets[0].id]=v.args[0].value
            elif isinstance(v,ast.Constant) and isinstance(v.value,str) and v.value.startswith("/"):
                assignments[node.targets[0].id]=v.value
    dispatch=[n for n in ast.walk(http) if isinstance(n,ast.FunctionDef) and n.name=="_dispatch"]
    need(len(dispatch)==1)
    body=dispatch[0]
    selectors=set()
    for n in ast.walk(body):
        if isinstance(n,ast.Compare):
            if any(isinstance(x,ast.Attribute) and x.attr=="path" for x in [n.left,*n.comparators]):
                selectors.update(repr(x.value) for x in [n.left,*n.comparators] if isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value.startswith("/"))
                selectors.update(x.id for x in n.comparators if isinstance(x,ast.Name) and x.id in assignments)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=="fullmatch" and isinstance(n.func.value,ast.Name) and n.func.value.id in assignments:
            selectors.add(n.func.value.id)
    need(selectors=={r["selector"] for r in spec["http"]})
    # Identify exact dispatch branch method for each route. Lifecycle has an
    # outer route match and a nested method != POST rejection.
    declarations=set()
    def branch_selector(test):
        found=set()
        for n in ast.walk(test):
            if isinstance(n,ast.Compare):
                if any(isinstance(x,ast.Attribute) and x.attr=="path" for x in [n.left,*n.comparators]):
                    found.update(repr(x.value) for x in [n.left,*n.comparators] if isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value.startswith("/"))
                    found.update(x.id for x in n.comparators if isinstance(x,ast.Name) and x.id in assignments)
            elif isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=="fullmatch" and isinstance(n.func.value,ast.Name) and n.func.value.id in assignments:
                found.add(n.func.value.id)
        return found
    def method_selector(test,op=ast.Eq):
        return {n.comparators[0].value for n in ast.walk(test) if isinstance(n,ast.Compare)
                and isinstance(n.left,ast.Name) and n.left.id=="method" and len(n.ops)==1 and isinstance(n.ops[0],op)
                and isinstance(n.comparators[0],ast.Constant) and n.comparators[0].value in {"GET","POST"}}
    for n in ast.walk(body):
        if not isinstance(n,ast.If):continue
        found=branch_selector(n.test);methods=method_selector(n.test)
        if found=={"_LIFECYCLE"}:
            methods={m for v in n.body if isinstance(v,ast.If) for m in method_selector(v.test,ast.NotEq)}
        declarations.update((sel,met) for sel in found for met in methods)
    need(declarations=={(r["selector"],r["method"]) for r in spec["http"]})
    for r in spec["http"]:
        path=r["path"].replace("{document}","a"*64).replace("{revision}","b"*64).replace("{candidate}","cand-"+"a"*16)
        selector=r["selector"]
        if selector.startswith("'"):
            need(ast.literal_eval(selector)==path)
        else:
            need(re.fullmatch(assignments[selector],path) is not None)

def schema_refs(value, defs, prefix):
    if isinstance(value,dict):
        for k,v in value.items():
            if k=="$ref":
                need(type(v) is str and v.startswith(prefix) and v[len(prefix):] in defs)
            else:
                schema_refs(v,defs,prefix)
    elif isinstance(value,list):
        for item in value:
            schema_refs(item,defs,prefix)

def convert(value):
    if isinstance(value,dict):
        return {k:("#/components/schemas/"+v.removeprefix("#/$defs/") if k=="$ref" else convert(v)) for k,v in value.items()}
    if isinstance(value,list):
        return [convert(x) for x in value]
    return value

def produce(spec, source_bytes, tool_bytes):
    need(spec["version"]=="SWI-KE-CONTRACT-SOURCE-V1")
    defs=spec["schemas"]
    schema_refs(defs,defs,"#/$defs/")
    ids=set(); pairs=set()
    inventory=[]
    for r in spec["http"]:
        method,path=r["method"],r["path"]
        need(method in {"GET","POST"} and path.startswith("/") and (method,path) not in pairs)
        pairs.add((method,path)); op=stable_id(method,path)
        need(op not in ids);ids.add(op)
        need(r["response"] in defs and (r["request"] is None or r["request"] in defs) and r["tests"])
        inventory.append(dict(r,operationId=op,profiles=["active-source"]+(["read-only"] if path=="/health" else []),
          schemaStatus="PARTIAL_RESPONSE_HOLD" if r["response"] in {"RevisionList","CandidateList","AuditList","IdentityList","IdentityResponse","ReviewResponse","WorkspaceRevisions","WorkspaceCandidates"} else "STRUCTURAL", schemaRef="#/components/schemas/"+r["response"]))
    need(len(pairs)==12)
    for r in spec["interfaces"]:
        need(r["id"] not in ids and (r["schema"] is None or r["schema"] in defs) and r["tests"])
        ids.add(r["id"])
    common={"sourceCommit":spec["sourceCommit"],"sourceTree":spec["sourceTree"],"qualification":"SOURCE_ONLY_RUNTIME_HOLD"}
    outputs={}
    outputs["inventory.json"]={"version":"SWI-KE-INTERFACE-INVENTORY-V1",**common,"http":inventory,
       "nonHttp":spec["interfaces"],"excluded":spec["excluded"],"dependencies":spec["dependencies"],
       "authority":"NONE","executeAllowed":False}
    outputs["non-http.schema.json"]={"$schema":SCHEMA_DIALECT,"$id":"urn:soloworld:ke:non-http:v1",
       "title":"KE structural interfaces; independent runtime validation remains mandatory","$defs":defs,
       "x-swi-source":common,"x-swi-authority":"NONE","x-swi-executeAllowed":False}
    for profile in ("active-source","read-only"):
        paths={}
        for r in inventory:
            if profile not in r["profiles"]: continue
            response="HealthReadOnly" if profile=="read-only" else r["response"]
            parameters=[]
            for param in re.findall(r"\{([^}]+)\}",r["path"]):
                parameters.append({"name":param,"in":"path","required":True,
                  "schema":{"type":"string","pattern":"^cand-[a-f0-9]{16}$" if param=="candidate" else "^[a-f0-9]{64}$"}})
            for name,shape,required in r["query"]:
                parameters.append({"name":name,"in":"query","required":required,"schema":convert(shape)})
            security=[] if r["access"]=="NONE" else [{"lifecycleKey":[]} if r["access"]=="LIFECYCLE_KEY" else {"humanBearer":[]}]
            result={"operationId":r["operationId"],"summary":"Source-declared "+r["handler"],"parameters":parameters,
                 "security":security,"x-swi-access":r["access"],"x-swi-availability":r["condition"],
                 "x-swi-side-effect":r["sideEffect"],"x-swi-tests":r["tests"],"x-swi-qualification":common["qualification"],
                 "x-swi-schema-status":r["schemaStatus"],"responses":{"200":{"description":"Source-defined success, authorization and actual readiness not implied",
                 "content":{"application/json":{"schema":{"$ref":"#/components/schemas/"+response}}}},
                 "default":{"description":"Workspace JSON errors on handled paths; framework parser/unsupported-method responses may differ",
                 "content":{"application/json":{"schema":{"$ref":"#/components/schemas/Error"}}}}}}
            if r["request"]:
                result["requestBody"]={"required":True,"content":{"application/json":{"schema":{"$ref":"#/components/schemas/"+r["request"]}}},
                                       "x-swi-max-body-bytes":16384}
            paths.setdefault(r["path"],{})[r["method"].lower()]=result
        used_schemes={} if profile=="read-only" else {"humanBearer":{"type":"http","scheme":"bearer",
            "description":"Introspected human token bound to issuer/audience/client and workspace role; no role or case access granted"},
            "lifecycleKey":{"type":"apiKey","in":"header","name":"X-KE-Lifecycle-Key","description":"Distinct guarded machine key; Bearer, Cookie and Origin forbidden"}}
        # Do not advertise unrelated schemas in read-only profile. Source-only active also exports only referenced dependency closure.
        components={}
        def walk_refs(v):
            if isinstance(v,dict):
                for k,x in v.items():
                    if k=="$ref":
                        name=x.removeprefix("#/components/schemas/")
                        if name not in components:
                            components[name]=convert(defs[name]);walk_refs(components[name])
                    else: walk_refs(x)
            elif isinstance(v,list):
                for x in v: walk_refs(x)
        walk_refs(paths)
        doc={"openapi":"3.1.0","jsonSchemaDialect":SCHEMA_DIALECT,"info":{"title":"KE "+profile+" source contract","version":"1.0.0"},
              "servers":[{"url":"/","description":"Relative documentation placeholder only; no target or live Try-it-out"}],"paths":paths,
              "components":{"schemas":components,"securitySchemes":used_schemes},"x-swi-source":common,
              "x-swi-runtime":"NOT_RUN","x-swi-executeAllowed":False,"x-swi-body-path-limits":"Active 16KiB JSON body, path 1024 or 2048 workspace; exact query checks and guard semantics remain runtime constraints"}
        schema_refs(doc,components,"#/components/schemas/")
        outputs["openapi-"+profile+".json"]=doc
    # Synthetic fixture only; hash relationships calculated from the literal, never use real data.
    literal="Synthetic evidence only."
    page={"physicalPage":1,"revisionId":"00000000-0000-0000-0000-000000000004",
          "text":literal,"textSha256":digest(literal.encode())}
    packet={"caseId":"00000000-0000-0000-0000-000000000001","documentId":"00000000-0000-0000-0000-000000000002",
            "indexJobId":digest(b"synthetic job"),"sourceSha256":digest(b"synthetic source"),
            "nativePacketSha256":digest(b"synthetic native packet"),"pages":[page],
            "snapshotSha256":digest(("SW-PG-PAGES-v1\n1\t"+page["revisionId"]+"\t"+page["textSha256"]+"\n").encode("ascii"))}
    pub={k:v for k,v in packet.items() if k!="pages"}
    pub.update(routeGeneration="00000000-0000-0000-0000-000000000003",pointCount=1,
               pointSetSha256=digest(b"synthetic points"),selectionSha256=digest(b"synthetic selection"),
               receiptSha256=digest(b"synthetic receipt"))
    outputs["examples.json"]={"version":"SWI-KE-SYNTHETIC-EXAMPLES-V1","authority":"NONE",
      "qualification":"SYNTHETIC_STRUCTURAL_ONLY","examples":[
        {"schema":"HealthReadOnly","value":{"status":"ok","mode":"read-only"}},
        {"schema":"Error","value":{"error":"Synthetic example; route withheld"}},
        {"schema":"CanonicalPacket","value":packet},{"schema":"CanonicalPublication","value":pub}]}
    encoded={k:canonical(v) for k,v in outputs.items()}
    entries=[]
    for file,profile,kind,dialect in [("openapi-active-source.json","active-source","OPENAPI","3.1.0"),("openapi-read-only.json","read-only","OPENAPI","3.1.0"),("non-http.schema.json","typed-non-http","JSON_SCHEMA",SCHEMA_DIALECT)]:
        entries.append({"service":"knowledge-extraction","repository":spec["repository"],**common,"profile":profile,"kind":kind,"dialect":dialect,
         "inputSha256":digest(encoded[file]),"canonicalSha256":digest(encoded[file]),"toolchainSha256":digest(tool_bytes),"inventorySha256":digest(encoded["inventory.json"])})
    encoded["manifest.json"]=canonical({"version":"SWI-KE-CONTRACT-MANIFEST-V1","entries":entries,"artifacts":{k:digest(v) for k,v in encoded.items()},
       "sourceSpecSha256":digest(source_bytes),"toolchain":"Python stdlib source verification only; execution version recorded separately; no normative schema qualification claimed"})
    return encoded

def export(root=ROOT):
    source_bytes=read(root/SPEC.relative_to(ROOT)); spec=parse(source_bytes)
    check_inputs(root,spec)
    return produce(spec,source_bytes,read(root/"tools/export_ke_contracts.py"))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true",help="Write source-owned golden contract artifacts; default check only")
    args=parser.parse_args()
    outputs=export()
    if args.write:
        OUT.mkdir(parents=True,exist_ok=True)
        need(OUT.resolve(strict=True)==OUT)
        for name,raw in outputs.items():
            path=OUT/name
            need(not path.is_symlink())
            fd,tmp=tempfile.mkstemp(prefix=".contract-",dir=OUT)
            try:
                with os.fdopen(fd,"wb") as f: f.write(raw)
                os.replace(tmp,path)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
    else:
        need({x.name for x in OUT.iterdir()}==set(outputs))
        need(all(read(OUT/name)==raw for name,raw in outputs.items()))
    print(json.dumps({"status":"SOURCE_ARTIFACTS_MATCHED","files":len(outputs),"authority":"NONE","runtime":"NOT_RUN"},sort_keys=True))

if __name__=="__main__":
    main()
