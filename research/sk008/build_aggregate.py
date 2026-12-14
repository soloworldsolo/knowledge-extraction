"""Combine per-page blind scores without reopening reference text."""
import json
from collections import Counter
from pathlib import Path
from score_finance import compute
root=Path(__file__).parent
pages={p.name.removesuffix("-score.json"):json.loads(p.read_text()) for p in sorted(root.glob("*-score.json"))}
panels={"all_balance_and_income_numeric_witnesses":list(pages)}
for typ in ("balance_sheet","income_expenditure"):
    panels[typ]=[k for k,p in pages.items() if p["statement"]==typ]

def merge(keys,arm,block):
    return compute(*[sum(pages[p][arm][block][s] for p in keys) for s in ("exact","predictions","references")])

def aggregate():
    ag={}
    for panel,keys in panels.items():
        ag[panel]={}
        for arm in ("currency_required","allow_literal_only"):
            by=ag[panel][arm]={k:merge(keys,arm,k) for k in ("strict","known_currency_fields","exact_literal_with_row_and_role")}
            c=Counter()
            for k in keys:c.update(pages[k][arm]["counts"])
            by["counts"]=dict(c)
            by["runtime_s_sum"]=round(sum(pages[k][arm]["runtime_s"] for k in keys),4)
            by["process_peak_rss_kib_linux_max"]=max(pages[k][arm]["process_peak_rss_kib_linux"] for k in keys)
    return ag

if __name__=="__main__":
    print(json.dumps({"results":aggregate(),"pages":pages},indent=2))
