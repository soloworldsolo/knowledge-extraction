"""Model-free blind-panel accounting and independent deterministic endpoint ceiling."""
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import sys

from run import key,page_input
from hybrid import KEYS,register,types,verified_regions

def audit(path):
    docs=json.loads(path.read_text(encoding="utf-8"))
    with path.open("rb") as f: sha=file_digest(f,"sha256").hexdigest()
    if sha!="6ae60df28248b4629a6be5364d6bf8ea914bf53e05a48243576033c75d889270":
        raise ValueError("blind panel hash mismatch")
    total=Counter()
    groups={}
    for d in docs:
        c=Counter(); loc={}; avail=set(); regs={}
        for row in d["pages"]:
            p=page_input(d,row); c["pages"]+=1
            b=tuple(p[k] for k in KEYS)
            mentions={key(o) for o in register(p,b).values()}
            oc=set()
            for o in row["occurrences"]:
                a,z,ca,lit=o["start"],o["end"],types(o["category"]),o["literal"]
                assert row["text"][a:z]==lit and o["id"] not in loc
                loc[o["id"]]=(row["page"],a,z)
                oc.add((a,z,ca))
                if (a,z,ca) in mentions: avail.add(o["id"])
            c["literal_truth"]+=len(oc);c["literal_predicted"]+=len(mentions);c["literal_correct"]+=len(mentions&oc)
            regs[row["page"]]=verified_regions(p,b,[dict(zip(KEYS,b))|{"kind":"verified_narrative_record",
                                     "start":x["start"],"end":x["end"]} for x in row["regions"]])
        for t in d["truth"]:
            c[t["status"]]+=1
            if t["status"]!="supported": continue
            si,oi=t["subject"],t["object"]
            s,a,b=loc[si]; o,x,y=loc[oi]
            if s!=o: c["cross_page_positive"]+=1; continue
            c["same_page_positive"]+=1
            if si in avail and oi in avail:
                c["same_page_with_both_endpoints"]+=1
                if any(lo<=min(a,x) and max(b,y)<=hi for lo,hi in regs[s]):
                    c["same_page_with_both_endpoints_in_record"]+=1
        for g in ("language:"+d["language"],"domain:"+d["domain"]):
            groups.setdefault(g,Counter()).update(c)
        total.update(c)
    return {"fixture_sha256":sha,"documents":len(docs),"all":dict(total),"groups":groups}
if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,sort_keys=True))
