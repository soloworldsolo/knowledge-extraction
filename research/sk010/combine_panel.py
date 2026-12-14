"""Summarize sealed per-source financial benchmark aggregates without touching gold."""
from pathlib import Path
import json
from collections import Counter

BASE=Path(__file__).parent
SOURCES={"chin":True,"naga":True,"man":False}
ARMS=("sk008","sk009","column_roles","column_roles_and_summaries")
KEYS=("exact","predictions","references")
def ratio(n,d):
    return n/d if d else None

def metrics(a):
    n,p,r=[a[k] for k in KEYS]
    return dict(exact=n,predictions=p,references=r,precision=ratio(n,p),recall=ratio(n,r),f1=ratio(2*n,p+r))

def run():
    docs={k:json.loads((BASE/f"fresh-{k}-aggregate.json").read_bytes()) for k in SOURCES}
    x={}
    for arm in ARMS:
        rr={}
        for group in ("all","native_available","scan_only"):
            keep=[d for s,d in docs.items() if group=="all" or (group=="native_available")==SOURCES[s]]
            vals=[d[arm] for d in keep]
            strict=Counter(); known=Counter(); unknown=Counter(); totals=Counter()
            c=Counter(); roles=Counter(); role_exact=Counter()
            for d in vals:
                strict.update({k:d["strict"][k] for k in KEYS})
                known.update({k:d["currency"]["known"][k] for k in KEYS})
                unknown.update({k:d["currency"]["unknown"][k] for k in KEYS})
                totals["complete_amount_pairs"]+=d["complete_period_pairs"]
                totals["gold_amount_pairs"]+=d["detailed"]["row_denominators"]["all"]
                totals["seconds"]+=d["seconds"]
                c.update(d["controls"])
                roles.update(d["detailed"]["references"])
                role_exact.update(d["detailed"]["matched"])
            rr[group]=dict(strict=metrics(strict),known_currency=metrics(known),unknown_currency=metrics(unknown),
                          coverage_without_currency_gate=strict["exact"]+c["wrong_currency"],
                          counts=dict(c),coverage_detail=dict(roles),strict_matches_detail=dict(role_exact),
                          amount_pairs=dict(totals))
        x[arm]=rr
    print(json.dumps({"results":x,"peak_rss_kib_linux":max(d["combined_process_peak_rss_kib_linux"] for d in docs.values()),
       "note":"Without-currency count is the narrow observed diagnostic for this panel (all differing currency values otherwise matched). Native-available is not a scope promotion."},indent=2))
if __name__=="__main__":run()
