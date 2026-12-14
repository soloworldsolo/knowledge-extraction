"""Score frozen municipal adapter against a sealed, independent full-page visual panel.
Only aggregate results are emitted; source/gold literals stay private.
See MUNICIPAL.md for the gold interchange format and scoring limits.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import json
from pathlib import Path
import resource
import time
from native_finance import assess, sha

FROZEN = "73375294c7833084b8475c5090b9b543bd191343717da062afcc84e6612697d1"
ROLES = ("current_period", "prior_period")

def compute(n, predictions, references):
    return dict(exact=n, predictions=predictions, references=references,
                precision=n/predictions if predictions else None,
                recall=n/references if references else None,
                f1=2*n/(predictions+references) if predictions+references else None)

def printed_currency(v):
    return {"₹":"INR","INR":"INR",None:None}[v]

def score(data, g, literal_only):
    t = time.monotonic()
    pred, diagnostics = assess(data, g["source_sha256"], g["physical_page"], literal_only=literal_only)
    def key(row):
        return ("account",row["account_code"]) if row["account_code"] is not None else ("label",row["original_total_label"])
    predictions=defaultdict(list); gold=defaultdict(list)
    c=Counter(); counts=Counter()
    for p in pred:
        scope=(p["source_sha256"]==g["source_sha256"] and p["revision"]==g["source_sha256"]
               and p["physical_page"]==g["physical_page"])
        c["wrong_source_or_revision"]+=not scope
        c["unsupported_assertions"]+=bool(p["approved"] or p["payment_assertion"])
        predictions[key(p)+(p["role"],)].append(p)
        counts["money_predictions"]+=p["currency"] is not None
    for row in g["rows"]:
        for role in ROLES:
            q=row[role]
            if q["status"] in ("unscorable","fused_unknown"):
                c["unknown_gold_cells"]+=1
                continue
            gold[key(row)+(role,)].append(q)
            n=q["status"]=="number"
            counts["numeric_references"]+=n
            counts["money_references"]+=n and q["currency"] is not None
            c["blank_gold_cells"]+=q["status"]=="blank"
    matched=set()
    for k, qq in gold.items():
        pp=predictions[k]
        if len(qq)!=1:
            c["duplicate_gold_keys"]+=len(qq)
            c["numeric_abstentions"]+=sum(q["status"]=="number" for q in qq) if not pp else 0
            continue
        q=qq[0]
        n=q["status"]=="number"
        if not pp:
            c["numeric_abstentions"]+=n
            c["correct_blank_withholding"]+=q["status"]=="blank"
            continue
        if len(pp)!=1:
            c["duplicate_predictions"]+=len(pp)
            continue
        p=pp[0]
        if not n:
            c["prediction_in_blank_or_nonnumeric_slot"]+=1
            continue
        c["wrong_currency_qualifier"]+=p["currency"]!=printed_currency(q["currency"])
        c["wrong_accounting_scope"]+=not (p["financial_year"]==g["financial_year"] and p["fund"]==g["fund"]
                                        and tuple(p["printed_period_bounds"])==tuple(g["printed_period_bounds"])
                                        and p["statement"]==g["statement"])
        if q.get("value_box") is None:
            c["geometry_gold_missing"]+=1
            row_col_supported=True # Source row keyed by unique printed code/label and column by role.
        else:
            x0,y0,x1,y1=q["value_box"]
            row_col_supported=all(
                a<=(x0+x1)/2<=z and b<=(y0+y1)/2<=w
                for a,b,z,w in [p["table_cell_box"]])
            c["wrong_row_or_column_geometry"]+=not row_col_supported
        literal=p["original_literal"]==q["literal"]
        c["exact_literal_account_and_role"]+=literal
        c["wrong_numeric_literal"]+=not literal
        if "decimal" in q:
            c["decimal_matches"]+=Decimal(p["normalized_decimal"])==Decimal(q["decimal"])
        if (literal and row_col_supported and p["currency"]==printed_currency(q["currency"])
            and p["financial_year"]==g["financial_year"] and p["fund"]==g["fund"]
            and tuple(p["printed_period_bounds"])==tuple(g["printed_period_bounds"])
            and p["statement"]==g["statement"] and p["source_sha256"]==g["source_sha256"]
            and p["revision"]==g["source_sha256"] and p["physical_page"]==g["physical_page"]):
            matched.add(k)
            counts["money_exact"]+=p["currency"] is not None
    for k,pp in predictions.items():
        if pp and k not in gold:c["predictions_without_gold_key"]+=len(pp)
    rows=[r for r in g["rows"] if any(r[k]["status"]=="number" for k in ROLES)]
    for r in rows:
        ok=all((key(r)+(role,) in matched if r[role]["status"]=="number" else
                r[role]["status"]=="blank" and not predictions[key(r)+(role,)]) for role in ROLES)
        c["complete_annotated_amount_rows"]+=ok
    c["annotated_rows_with_numeric_content"]=len(rows)
    return {"strict":compute(len(matched),len(pred),counts["numeric_references"]),
            "exact_literal_with_row_and_role":compute(c["exact_literal_account_and_role"],len(pred),counts["numeric_references"]),
            "known_currency_fields":compute(counts["money_exact"],counts["money_predictions"],counts["money_references"]),
            "counts":dict(c),"source_gate":diagnostics,"runtime_s":round(time.monotonic()-t,5),
            "process_peak_rss_kib_linux":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("pdf",type=Path);p.add_argument("sealed_gold",type=Path);p.add_argument("gold_sha256")
    a=p.parse_args()
    raw=a.sealed_gold.read_bytes()
    if sha(raw)!=a.gold_sha256 or sha(Path(__file__).with_name("native_finance.py").read_bytes())!=FROZEN:
        raise ValueError("gold or frozen parser checksum mismatch")
    g=json.loads(raw);b=a.pdf.read_bytes()
    result={k:g[k] for k in ("source_sha256","physical_page","statement")}
    result|={"extractor_sha256":FROZEN,"gold_sha256":a.gold_sha256,"currency_required":score(b,g,False),
             "allow_literal_only":score(b,g,True)}
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
