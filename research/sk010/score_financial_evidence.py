"""Independent aggregate scorer. Output intentionally excludes PDF contents and private gold literals."""
import argparse
from collections import Counter
from pathlib import Path
from time import monotonic
import resource
import json
import re
from financial_evidence import baseline, sha, try_page, TITLES
from sk008_native_finance import norm
from structured_columns import extract

ROOT = Path(__file__).parent
ROLES = ["current_period","prior_period"]

def checked(path, expected):
    b = Path(path).read_bytes()
    if sha(b) != expected: raise ValueError("input hash mismatch")
    return b

def load_panel(raw,fmt,source=None):
    if fmt=="new-jsonl":
        filtered=[r for r in map(json.loads,raw.splitlines()) if r["document"]==source]
        if not filtered:raise ValueError("sealed dataset does not have the named source")
        defaults={"bbox":None}
        for r in filtered:
            r.setdefault("render_dpi",72)
        return load_panel(("\n".join(json.dumps(r) for r in filtered)).encode(),"pan-jsonl")
    if fmt=="chin-json":
        q=json.loads(raw)
        out=[]
        for r in q["rows"]:
            role={"account":"account","subtotal":"subtotal","section_total":"subtotal","total":"subtotal"}.get(r["row_role"],r["row_role"])
            out.append(dict(page=r["physical_page"],code=r["account_code"],label=r["label"],kind=role,
                    year=q["financial_year"],fund=q["fund"],statement="balance_sheet",
                    section=r["section"].lower() if r["section"] else None,
                    bounds=(q["from_date"],q["to_date"]),continuation=False,
                    slots=[dict(role=ROLES[i],literal=s["literal"],currency=q["currency"],box=None)
                           for i,s in enumerate(r["slots"])]))
        return out

    if fmt=="pan-jsonl":
        rows=[]
        for r in map(json.loads,raw.splitlines()):
            kind={"detail":"account","section_total":"subtotal","statement_result":
                  "deficit" if "Deficit" in r["label"] else "surplus"}[r["role"]]
            slots=[]
            for k,q in enumerate([r["current"],r["prior"]]):
                box=q.get("bbox")
                slots.append(dict(role=ROLES[k],literal=q["literal"],currency=q["currency"],
                     box=[v*72/r["render_dpi"] for v in box] if box else None))
            rows.append(dict(page=r["page"],code=r["code"],label=r["label"],kind=kind,
               year=r["year"],fund=r["fund"],statement=TITLES[r["title"]],
               section=r["section"].lower() if r["section"] else None,bounds=(r["from"],r["to"]),
               continuation=r["column_header_page"]!=r["page"],slots=slots))
        return rows
    g=json.loads(raw)
    if fmt=="basic-json":
        rows=[]
        for r in g["rows"]:
            label=r["label"]
            kind="surplus" if re.fullmatch(r"(?:Gross|Net) Surplus.*",label,re.I) else (
                "deficit" if re.fullmatch(r"(?:Gross|Net) Deficit.*",label,re.I) else (
                "subtotal" if r["account_code"] is None else "account"))
            rows.append(dict(page=r["physical_page"],code=r["account_code"],label=label,kind=kind,
                year=g["financial_year"],fund=g["fund"],statement=TITLES[g["statement"]],
                section=r["section"].lower() if r["section"] else None,bounds=None,
                continuation=r["physical_page"]==g.get("continuation_physical_page"),
                slots=[dict(role=ROLES[k],literal=q["literal"],currency=g["currency"],box=None)
                       for k,q in enumerate(r["slots"])]))
        return rows
    if fmt=="sk8":
        rows=[]
        for r in g["rows"]:
            kind= "account" if r["account_code"] else "subtotal"
            rows.append(dict(page=g["physical_page"],code=r["account_code"],label=r["original_total_label"],kind=kind,
                year=g["financial_year"],fund=g["fund"],statement=g["statement"],section=None,
                bounds=tuple(g["printed_period_bounds"]),continuation=False,
                slots=[dict(role=k,literal=q["literal"],currency=q["currency"],box=q.get("value_box"))
                       for k in ROLES if (q:=r[k])["status"] in {"number","blank"}]))
        return rows
    raise ValueError("unknown format")

def totals(n,d,r):
    return {"exact":n,"predictions":d,"references":r,"precision":n/d if d else None,
            "recall":n/r if r else None,"f1":2*n/(d+r) if d+r else None}

def center(q):
    if not q["box"]:return None
    x,y,a,b=q["box"]
    return (x+a)/2,(y+b)/2

def placed(p,c):
    x,y,a,b=p["table_cell_box"]
    return x<=c[0]<=a and y<=c[1]<=b

def currency(v):
    return {"INR":"INR","₹":"INR",None:None}[v]

def match(rows,pred,digest,*,semantic=True):
    c=Counter(); used=set(); exact_by_role=Counter(); refs_by_role=Counter(); complete_by_role=Counter()
    pred_by_role=Counter(); by_currency=Counter(); diag=Counter()
    for p in pred:
        c["source_binding_errors"]+=p["revision"]!=digest or p["source_sha256"]!=digest
        c["unsupported_assertions"]+=bool(p.get("approved") or p.get("payment_assertion"))
        pred_by_role["detail" if p["row_kind"]=="account" else "summary"]+=1
        by_currency[(p["currency"] is not None,"pred")]+=1
    for r in rows:
        is_detail=r["kind"]=="account"
        cat="detail" if is_detail else "summary"
        rowks=[cat,"continuation" if r["continuation"] else "local"]
        okrow=True
        for q in r["slots"]:
            isblank=q["literal"] is None
            c["blank_slots"]+=isblank
            if not isblank:
                for k in rowks:refs_by_role[k]+=1
                by_currency[(currency(q["currency"]) is not None,"ref")]+=1
            options=[]
            for i,p in enumerate(pred):
                if p["role"]!=q["role"] or p["physical_page"]!=r["page"]: continue
                # Exclude a raw field in an adjacent row even when the amount equals the expected amount.
                if (xy:=center(q)) and not placed(p,xy):continue
                if r["code"]:
                    if p["account_code"]!=r["code"]:continue
                elif norm(p.get("original_total_label"))!=norm(r["label"]):
                    continue
                if semantic and not is_detail:
                    if p["row_kind"]!=r["kind"]:continue
                    if r["section"] is not None and p.get("summary_scope")!=r["section"]:continue
                elif semantic and p["row_kind"]!="account":continue
                options.append((i,p))
            if len(options)!=1 or isblank:
                okrow &= isblank and not options
                c["blank_withheld"]+=isblank and not options
                c["ambiguous_slots"]+=len(options)>1
                c["slot_abstention"]+=not isblank and not options
                continue
            i,p=options[0]
            c["geometry_checked"]+=bool(center(q))
            pinned=(p["revision"]==digest and p["source_sha256"]==digest and p["physical_page"]==r["page"])
            scope=(p["fund"]==r["fund"] and p["statement"]==r["statement"] and p["financial_year"]==r["year"]
                   and (r["bounds"] is None or tuple(p["printed_period_bounds"])==r["bounds"]))
            same_currency=p["currency"]==currency(q["currency"])
            same_lit=p["original_literal"]==q["literal"]
            solely_space=fold_space(p["original_literal"])==fold_space(q["literal"])
            c["wrong_fund_period_or_statement"]+=not scope
            c["wrong_currency"]+=not same_currency
            c["wrong_literal"]+=not same_lit
            c["folded_value_equal"]+=solely_space and scope and same_currency and pinned and i not in used
            passed=pinned and scope and same_currency and same_lit and i not in used
            if passed:
                used.add(i)
                for k in rowks:exact_by_role[k]+=1
                by_currency[(p["currency"] is not None,"exact")]+=1
            okrow &= passed
        complete_by_role["all"]+=okrow
        for k in rowks:complete_by_role[k]+=okrow
    return dict(strict=totals(len(used),len(pred),sum(refs_by_role[k] for k in ("detail","summary"))),
          detailed={"references":dict(refs_by_role),"matched":dict(exact_by_role),"complete_rows":dict(complete_by_role),
                    "row_denominators":dict(Counter(["all" for r in rows]+["summary" if r["kind"]!="account" else "detail" for r in rows]+["continuation" if r["continuation"] else "local" for r in rows]))},
          currency={k:totals(*(by_currency[(t,z)] for z in ("exact","pred","ref"))) for k,t in (("known",True),("unknown",False))},
          complete_period_pairs=complete_by_role["all"],controls=dict(c))

def fold_space(a):
    return "".join(a.split())

def evaluate(path,expected_sha,gold,gold_sha,fmt,pages=(),*,semantic=True):
    raw=checked(gold,gold_sha)
    data=checked(path,expected_sha)
    for l in (ROOT/"FREEZE.sha256").read_text().splitlines():
        d,n=l.split()
        checked(ROOT/n,d)
    rows=load_panel(raw,fmt,source=Path(path).name)
    pages=sorted(set(pages)|{r["page"] for r in rows})
    result={"source_sha256":expected_sha,"sealed_gold_sha256":gold_sha,"pages":pages,"gold_rows":len(rows)}
    for name,fn in (("sk008",baseline),("sk009",try_page),
                    ("column_roles",extract),
                    ("column_roles_and_summaries",lambda *a,**k:extract(*a,summaries=True,**k))):
        start=monotonic()
        out=[];diags={}
        for p in pages:
            q,diag=fn(data,expected_sha,p,literal_only=True)
            out.extend(q);diags[str(p)]=diag
        result[name]=match(rows,out,expected_sha,semantic=semantic)|dict(diagnostics=diags,
                        seconds=round(monotonic()-start,5))
    result["combined_process_peak_rss_kib_linux"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("pdf");p.add_argument("pdf_sha256");p.add_argument("gold");p.add_argument("gold_sha256")
    p.add_argument("format",choices=("pan-jsonl","basic-json","sk8","new-jsonl","chin-json"));p.add_argument("--additional-page",type=int,action="append",default=[])
    p.add_argument("--literal-only-score",action="store_true")
    a=p.parse_args()
    print(json.dumps(evaluate(a.pdf,a.pdf_sha256,a.gold,a.gold_sha256,a.format,a.additional_page,
                              semantic=not a.literal_only_score),indent=2))
