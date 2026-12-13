"""Read-only source fidelity/gate audit. No inference, production data or snippets."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

def audit(p):
    out=Counter()
    with p.open(encoding="utf-8") as f:
        prev=0; revision=None; document=None
        for line in f:
            x=json.loads(line)
            n=x.get("page_number",x.get("physical_page"))
            out["pages"]+=1
            if n!=prev+1: out["physical_order_mismatch"]+=1
            prev=n
            out["canonical_digests_match"]+=int(sha256(x["text"].encode()).hexdigest()==x["text_sha256"])
            d,r=x["document_id"],x["revision_id"]
            if revision is None: document,revision=d,r
            if (d,r)!=(document,revision): out["mixed_document_or_revision"]+=1
            out["status_"+x["extraction_status"]]+=1
            out["eligible_status"]+=int(x["extraction_status"]=="extracted_unverified" and bool(x["text"].strip()))
            out["pages_with_declared_verified_regions"]+=int(bool(x.get("verified_regions")))
    return dict(out)
if __name__=="__main__":
    q=argparse.ArgumentParser();q.add_argument("archive",type=Path);a=q.parse_args()
    print(json.dumps(audit(a.archive),indent=2))
