"""Score only independently sealed, source-pinned samples. No literals in outputs."""
import argparse,json,time,resource
from collections import Counter
from pathlib import Path
from native_amounts import assess,sha
FROZEN="2186e5c1ea994e363d7e058235901df440ad2a69b87a7132bd857ed7c603a05a"
def score(pdf,gold,expected_gold):
    started=time.monotonic()
    raw=gold.read_bytes()
    if sha(raw)!=expected_gold or sha(Path(__file__).with_name("native_amounts.py").read_bytes())!=FROZEN:
        raise ValueError("gold or frozen parser mismatch")
    g=json.loads(raw)
    refs={(x["account_code"],role):x[role] for x in g["rows"] for role in ("current_period","prior_period") if x[role] is not None}
    codes={r["account_code"] for r in g["rows"]}
    if len(codes)!=len(g["rows"]):raise ValueError("duplicate gold account key in target range")
    data,stat=assess(pdf.read_bytes(),g["source_sha256"],g["physical_page"])
    p=[x for x in data if x["account_code"] in codes]
    counts=Counter((x["account_code"],x["role"]) for x in p)
    exact={};literal_correct=set();correct_context=0;wrong_currency=0
    # Normalize the gold currency notation only; no inference when absent.
    expected_currency={"₹":"INR","INR":"INR",None:None}[g["amount_currency_printed"]]
    for x in p:
        k=x["account_code"],x["role"]
        ctx=(x["financial_year"]==g["statement_financial_year"] and x["fund"]==g["fund"]
             and tuple(x["printed_period_bounds"])==(g["from_date"],g["to_date"])
             and x["currency"]==expected_currency)
        correct_context+=int(ctx)
        wrong_currency+=x["currency"]!=expected_currency
        if counts[k]==1 and x["original_literal"]==refs.get(k):
            literal_correct.add(k)
            if ctx:exact[k]=1
    y,n,m=len(exact),len(p),len(refs)
    return {"source_sha256":g["source_sha256"],"gold_sha256":expected_gold,"frozen_sha256":FROZEN,
            "physical_page":g["physical_page"],"expected_amount_fields":m,"matched_exact_with_scope_and_currency":y,
            "predictions_in_scope":n,"exact_literal_with_account_and_numeric_role":len(literal_correct),"precision":y/n if n else None,"recall":y/m if m else None,
            "f1":2*y/(n+m) if n+m else None,"complete_annotated_two_amount_rows":sum(
                all((code,role) in exact for role in ("current_period","prior_period")) for code in codes),
            "annotated_rows":len(codes),"other_candidate_cells_unscored":len(data)-n,
            "wrong_currency_predictions":wrong_currency,"same_scope_and_currency_predictions":correct_context,
            "repeated_predictions":sum(max(0,v-1) for v in counts.values()),"source_gate":stat,
            "runtime_seconds":round(time.monotonic()-started,4),"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("pdf",type=Path);p.add_argument("gold",type=Path);p.add_argument("gold_sha256")
    a=p.parse_args();print(json.dumps(score(a.pdf,a.gold,a.gold_sha256),indent=2))
