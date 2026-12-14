"""Research-only structural candidate audit for native-text ULB aggregate statements.

Evidence here is a revision-pinned physical table cell, not a RAG canonical offset.
Audit status must be attested outside the page parser. Never infer cash payments.
"""
from __future__ import annotations

from collections import Counter
from contextlib import redirect_stdout
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import resource
import sys
import time

NUM = re.compile(r"-?(?:[0-9]+|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3})(?:\.[0-9]+)?$")
FISCAL = re.compile(r"Financial Year\s*:\s*(\d{4}-\d{4})")
FUND = re.compile(r"Fund Name\s*:\s*([^;\r\n]+)")
DATERANGE = re.compile(r"From Date\s*:\s*([^;\r\n]+);\s*To Date\s*:\s*([^;\r\n]+)")
SCHEMAS = {
    "balance_sheet": {
        "title": "Balance Sheet",
        "columns": ("code no", "description of items", "current year amount", "previous year amount"),
        "meaning": "period-end financial position, not payment",
    },
    "income_expenditure": {
        "title": "Income And Expenditure Statement",
        "columns": ("code no", "description of items", "current year amount", "previous year amount"),
        "meaning": "period recognized income or expense, not cash payment",
    },
    "receipts_payments": {"title": "Receipts And Payments Statement", "status": "schema_only_unvalidated",
                          "meaning": "recorded cash flow categories at statement aggregation"},
    "budget_estimates": {"title": "Budget Abstract", "status": "schema_only_unvalidated",
                         "meaning": "estimate; retain budget/actual column qualifier"},
    "fund_capital_schedule": {"title": None, "status": "schema_only_unvalidated",
                              "meaning": "aggregated costs/capital categories; no contractor payment inference"},
}

def header_key(text: str | None) -> str:
    return " ".join((text or "").casefold().replace("(₹)", "").split())

def candidates(page, identity):
    """Requires exact four semantic headers and unique row-code cells. No broad fuzzy matching."""
    text = page.get_text()
    families = [k for k, s in SCHEMAS.items() if s.get("title") in text.splitlines() and "columns" in s]
    fy, fund, r = FISCAL.search(text), FUND.search(text), DATERANGE.search(text)
    if len(families)!=1 or not fy or not fund or not r:
        return [], Counter(page_scope_unavailable=1)
    family=families[0]
    with redirect_stdout(sys.stderr):
        tables=page.find_tables().tables
    matching=[]
    for table in tables:
        for idx,row in enumerate(table.extract()[:4]):
            headers=[header_key(x) for x in row]
            required=SCHEMAS[family]["columns"]
            if all(headers.count(s)==1 for s in required):
                currency=all("₹" in (row[headers.index(s)] or "") for s in required[2:])
                if currency:
                    matching.append((table,idx,{s:headers.index(s) for s in required}))
    if len(matching)!=1:
        return [], Counter(table_scope_unavailable=1)
    table, header, cols = matching[0]
    result=[]; stats=Counter(verified_header=1)
    for idx,row in enumerate(table.extract()[header+1:],start=header+1):
        code=(row[cols["code no"]] or "").strip()
        if not re.fullmatch(r"\d{3,7}",code):
            stats["non_detail_or_unresolved_grid_rows"]+=1
            continue
        stats["numeric_detail_candidate_rows"]+=1
        for role, key in (("current_period","current year amount"),("prior_period","previous year amount")):
            col=cols[key]; raw=row[col]
            box=table.rows[idx].cells[col]
            if not box or raw is None or not NUM.fullmatch(raw):
                stats["value_unavailable"]+=1
                continue
            # Cell text and ordinary PDF words are distinct checks. Reject any
            # co-located word or missing character in the candidate value cell.
            tokens=page.get_text("words",clip=box)
            if len(tokens)!=1 or tokens[0][4]!=raw:
                stats["literal_clip_mismatch"]+=1
                continue
            result.append({
                "source_sha256":identity,"revision":identity,
                "physical_page":page.number+1,"table_bbox":table.bbox,
                "row":idx,"column":col,"cell_bbox":box,"literal":raw,
                "canonical_offsets":None,"normalized":str(Decimal(raw.replace(",",""))),
                "numeric_role":role,"currency":"INR","field_schema":family,
                "account_code":code,"statement_financial_year":fy[1],"fund":fund[1].strip(),
                "statement_scope_dates":[r[1].strip(),r[2].strip()],
                "audit_status":None,"knowledge_status":"offline_candidate_only",
                "contractor_payment_inferred":False,
            })
    return result,stats

def audit(path, selected=None):
    import fitz
    started=time.monotonic()
    data=Path(path).read_bytes(); identity=sha256(data).hexdigest()
    stats=Counter(); observations=[]
    with fitz.open(stream=data,filetype="pdf") as doc:
        for p in doc:
            if selected and p.number+1 not in selected: continue
            stats["pages"]+=1
            if not p.get_text().strip():
                stats["no_native_text"]+=1
                continue
            vals,st=candidates(p,identity)
            observations.extend(vals);stats.update(st)
    keys=[(o["physical_page"],o["table_bbox"],o["row"],o["column"]) for o in observations]
    bindings={(o["physical_page"],o["table_bbox"],o["row"]) for o in observations}
    rolecounts=Counter((o["physical_page"],o["table_bbox"],o["row"]) for o in observations)
    return {
        "source_sha256":identity,"pages_selected":selected,"counters":stats,
        "exact_cell_clip_matches":len(observations),"source_location_duplicates":len(keys)-len(set(keys)),
        "structural_detail_rows_with_any_match":len(bindings),
        "structural_detail_rows_with_both_years":sum(v==2 for v in rolecounts.values()),
        "audited_or_provisional_classifications":0,"canonical_admissions":0,
        "gold_scored":False, "seconds":round(time.monotonic()-started,4),
        "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("pdf");ap.add_argument("--pages",type=int,nargs="+")
    args=ap.parse_args()
    print(json.dumps(audit(args.pdf,args.pages),indent=2))
