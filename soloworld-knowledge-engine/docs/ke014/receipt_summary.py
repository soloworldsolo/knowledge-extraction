"""Reduce internal hash-only request receipts to publishable counters."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
from statistics import median

def reduce(path):
    started={}; ended=set(); groups=defaultdict(Counter); seconds=defaultdict(list)
    with path.open(encoding="utf-8") as f:
        for line in f:
            row=json.loads(line)
            identity=row["request_id"]
            arm=row["arm"]
            if row["event"]=="start":
                if identity in started:raise ValueError("reused identity")
                started[identity]=(row["source_binding"],row["prompt_sha256"],row["chunk_interval"],row["arm"],row["retry_count"])
                continue
            if row["event"]!="finish" or identity in ended or started.get(identity)!=(
                row["source_binding"],row["prompt_sha256"],row["chunk_interval"],row["arm"],row["retry_count"]):
                raise ValueError("invalid terminal receipt")
            ended.add(identity)
            c=groups[arm]; c["attempts"]+=1; c["retries"]+=int(row["retry_count"]>0)
            status=row["status"]
            if status=="malformed_or_transport" and row["stop_reason"]=="stop":status="terminal_output_parse_or_schema_failure"
            c["status:"+status]+=1
            c["prompt_tokens"]+=row["tokens"].get("prompt_tokens",0)
            c["output_tokens"]+=row["tokens"].get("completion_tokens",0)
            seconds[arm].append(row["duration"])
            verification=row["verification"] or {}
            if set(verification)=={"rows"}:
                c["validated_discovery_rows"]+=verification["rows"]
            elif verification:
                c["ids_resolved_proposals"]+=verification["proposed"]
                c["grounded_provisional"]+=verification["grounded"]
                c["decision:"+verification["decision"]]+=1
                c.update({"quarantine:"+k:v for k,v in verification["rejected"].items()})
    return {"start_events":len(started),"finish_events":len(ended),"incomplete_events":len(set(started)-ended),
            "arms":{k:dict(c)|{"median_sec":median(seconds[k]),"total_sec":round(sum(seconds[k]),3)} for k,c in groups.items()}}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("receipts",type=Path)
    print(json.dumps(reduce(p.parse_args().receipts),indent=2,sort_keys=True))
