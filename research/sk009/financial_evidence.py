"""Model-free, experimental receipts. Never changes canonical evidence/eligibility."""
import argparse
import contextlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import fitz

from sk008_native_finance import (
    ROLE, TITLES, assess as baseline, attest, contains, currency_in_header,
    label_attested, norm, read_layers, sha, val,
)

CODE = re.compile(r"[0-9]{3,7}\Z")
ISSUER = re.compile(r"[A-Z][A-Z .'-]+ (?:MUNICIPALITY|MUNICIPAL CORPORATION)\Z")
SERIES = re.compile(r"Page ([1-9][0-9]*) of ([1-9][0-9]*)\Z")
STAMP = re.compile(r"(?:Printed|Generated) Date\s*:\s*(.+)\Z")
SCOPE = (
    r"Financial Year\s*:\s*(\d{4}-\d{4})",
    r"Fund Name\s*:\s*([^;\r\n]+)",
    r"From Date\s*:\s*([^;\r\n]+);\s*To Date\s*:\s*([^;\r\n]+)",
)
CONTEXTS = {
    "balance_sheet": {"liabilities", "assets", "equity"},
    "income_expenditure": {"income", "expenditure", "revenue", "expenses"},
}

@dataclass
class Snapshot:
    number: int
    page: object
    table: object
    rows: list
    layers: tuple
    scope: tuple
    series: tuple | None
    header: tuple | None

def clean(s):
    return (s or "").strip()

def lanes(rect):
    return tuple(rect[x] for x in (0, 2)) if rect else None

def lane_eq(a,b):
    return a and b and max(abs(x-y) for x,y in zip(a,b)) <= 0.75

def full_span(page, rect, values):
    return [s for s in page if rect(s[2]) and s[4] and values(s[1].strip())]

def exact_context(spans, predicate, *, side, tbl):
    entries = full_span(
        spans, lambda box: (box.y1 <= tbl.y0 or box.y0 >= tbl.y1) if side == "either"
        else box.y1 <= tbl.y0 if side == "above" else box.y0 >= tbl.y1, predicate
    )
    return entries[0] if len(entries)==1 else None

def snapshot(d, i):
    p=d[i-1]; before=(tuple(p.cropbox),p.rotation)
    if p.cropbox_position!=fitz.Point(0,0):return None, "physical_frame"
    with contextlib.redirect_stdout(sys.stderr): grids=p.find_tables().tables
    if before!=(tuple(p.cropbox),p.rotation):return None,"detector_mutated_frame"
    if len(grids)!=1:return None,"missing_or_competing_tables"
    t=grids[0]; layers=read_layers(p); rows=t.extract(); text=p.get_text()
    tbl=fitz.Rect(t.bbox); spans=layers[1]
    issuer=exact_context(spans,ISSUER.fullmatch,side="above",tbl=tbl)
    title=exact_context(spans,lambda x:x in TITLES,side="above",tbl=tbl)
    fields=[re.findall(pat,text) for pat in SCOPE]
    # A scope fragment must be available above the grid, not elsewhere in the report.
    above=p.get_text(clip=fitz.Rect(0,0,p.rect.width,tbl.y0)*p.derotation_matrix)
    if not (issuer and title) or any(len(f)!=1 for f in fields):return None,"statement_or_scope_ambiguous"
    if any(re.findall(pat,above)!=match for pat,match in zip(SCOPE,fields)):
        return None,"scope_not_bound_above_table"
    stamp=exact_context(spans,STAMP.fullmatch,side="above",tbl=tbl)
    footer=exact_context(spans,SERIES.fullmatch,side="below",tbl=tbl)
    seq=tuple(map(int,SERIES.fullmatch(footer[1].strip()).groups())) if footer else None
    if seq and seq[0]>seq[1]:seq=None
    scope=(issuer[1].strip(), TITLES[title[1].strip()], fields[0][0], fields[1][0].strip(), fields[2][0],
           STAMP.fullmatch(stamp[1].strip()).group(1) if stamp else None)
    heads=[]
    for ri,row in enumerate(rows):
        names=[norm(x) for x in row]
        if any(names.count(k)>1 for k in ROLE):return None,"conflicting_header_roles"
        if not all(names.count(k)==1 for k in ROLE):continue
        bins=tuple(names.index(k) for k in ROLE)
        boxes=t.rows[ri].cells
        if any(not boxes[ci] or not label_attested(fitz.Rect(boxes[ci]),layers,clean(row[ci])) for ci in bins):
            return None,"unbound_header"
        if not (bins[0] < bins[1] < bins[2] < bins[3]):return None,"inconsistent_column_order"
        heads.append((ri,bins,tuple(currency_in_header(row[ci]) for ci in bins[2:]),tuple(lanes(boxes[ci]) for ci in bins)))
    if len(heads)>1:return None,"duplicate_headers"
    return Snapshot(i,p,t,rows,layers,scope,seq,heads[0] if heads else None),None

def col_text(s, ri):
    return [clean(x) for x in s.rows[ri]]

def detail(s, ri, cols):
    ci,di,_,_=cols; row=col_text(s,ri); b=s.table.rows[ri].cells
    return bool(CODE.fullmatch(row[ci]) and any(row[di:cols[2]]) and b[ci]
                and attest(fitz.Rect(b[ci]),s.layers,row[ci])[2])

def endpoints(s,cols):
    # Do not jump across totals, separators, contradictory sections or competing records.
    starts=(s.header[0]+1 if s.header else 0)
    filled=[i for i in range(starts,len(s.rows)) if any(col_text(s,i))]
    if not filled:return None,None
    first,last=filled[0],filled[-1]
    return (first if detail(s,first,cols) else None,last if detail(s,last,cols) else None)

def section_marks(s,ri,cols,kind):
    row=col_text(s,ri); cs,ce=cols[0],cols[2]
    useful=[i for i in range(cs,ce) if row[i]]
    if len(useful)!=1 or any(row[j] for j in cols[2:]):return None
    j=useful[0];label=norm(row[j]);b=s.table.rows[ri].cells[j]
    return label if label in CONTEXTS[kind] and b and label_attested(fitz.Rect(b),s.layers,row[j]) else None

def continuation(prev, cur, inherited):
    origin, prev_cols, roles, previous_geometry, section, chain = inherited
    if cur.number!=prev.number+1 or prev.scope!=cur.scope or not cur.scope[5]:
        return None,"different_or_unbound_statement_instance"
    if prev.page.rotation!=cur.page.rotation or tuple(prev.page.rect)!=tuple(cur.page.rect):
        return None,"different_display_frame"
    if not prev.series or not cur.series or (prev.series[0]+1,prev.series[1])!=cur.series:
        return None,"printed_pagination_gap"
    if cur.header:return None,"target_has_independent_header"
    target_codes=[(j,v) for j,v in enumerate(col_text(cur,0)) if CODE.fullmatch(v)]
    if not target_codes or target_codes[0][0]!=0:return None,"missing_first_account_code"
    # Do not guess the next table's column index by number; prove each role's lane from prior body rows.
    x=[lanes(b) for b in cur.table.rows[0].cells]
    slots=[]
    for needed in previous_geometry:
        possible=[j for j,xy in enumerate(x) if lane_eq(needed,xy)]
        if len(possible)!=1:return None,"ambiguous_or_dislocated_columns"
        slots.append(possible[0])
    if tuple(slots)!=tuple(sorted(set(slots))):return None,"duplicated_columns"
    first,_=endpoints(cur,slots);_,last=endpoints(prev,prev_cols)
    if first is None or last is None:return None,"no_direct_account_to_account_boundary"
    left=col_text(prev,last)[prev_cols[0]];right=col_text(cur,first)[slots[0]]
    # Require same explicit account family plus ordered boundary, not x-position alone.
    if not (len(left)==len(right)==7 and left[:4]==right[:4] and left<right):
        return None,"unproven_account_family_boundary"
    if any("₹" in x or re.search(r"\b(?:EUR|USD|GBP|INR)\b",x) for x in cur.page.get_text().splitlines()):
        return None,"local_currency_needs_separate_binding"
    return (origin,tuple(slots),roles,tuple(x[i] for i in slots),section,chain+(cur.number,)),None

def label_text(s,ri,cols):
    row=col_text(s,ri);slots=[j for j in range(cols[0],cols[2]) if row[j]]
    if len(slots)!=1:return None,None,None
    j=slots[0];box=s.table.rows[ri].cells[j]
    if not box or not label_attested(fitz.Rect(box),s.layers,row[j]):return None,None,None
    return row[j],tuple(box),j

def summary_role(label,statement,section):
    if not label:return None,None,None
    n=norm(label)
    acc=None
    m=re.fullmatch(r"(\d{3,7})\s*[-–:]\s*(.+)",n)
    if m:acc,n=m.groups()
    if statement=="income_expenditure":
        if re.fullmatch(r"(?:gross |net )?surplus(?: of income over expenditure)?",n):
            return "surplus","whole_statement",acc
        if re.fullmatch(r"(?:gross |net )?deficit(?: of expenditure over income)?",n):
            return "deficit","whole_statement",acc
    if n in ("grand total","overall total","total receipts and payments"):
        return "grand_total","whole_statement",acc
    if n in ("opening balance","closing balance","balance carried forward","amount carried forward","carried forward"):
        return {"opening balance":"opening_balance","closing balance":"closing_balance"}.get(n,"carried_forward"),section,acc
    m=re.fullmatch(r"(?:total (assets|liabilities|income|expenditure)|(assets|liabilities|income|expenditure) total)",n)
    if m:
        explicit=next(x for x in m.groups() if x)
        if section and section!=explicit:return None,None,None
        return "subtotal",explicit,acc
    if section and n in ("total","subtotal","sub total"):return "subtotal",section,acc
    return None,None,None

def try_page(data,digest,num,*,literal_only=False):
    if sha(data)!=digest or type(num) is not int or num<1:raise ValueError("source binding")
    base,c=baseline(data,digest,num,literal_only=literal_only)
    with fitz.open(stream=data,filetype="pdf") as d:
        dst,why=snapshot(d,num)
        if not dst:return base,{"legacy":c,"extended":0,"abstention":why}
        inherited=None
        scan_floor=max(1,num-8)
        for j in range(scan_floor,num+1):
            s,why=snapshot(d,j) if j!=num else (dst,None)
            if not s:
                prev,inherited=None,None
                continue
            if s.header:
                h,cols,cur,head_geom=s.header
                valid=[i for i in range(h+1,len(s.rows)) if detail(s,i,cols)]
                geom=head_geom
                if valid:
                    terminal=valid[-1]; boxes=s.table.rows[terminal].cells
                    description=[k for k in range(cols[1],cols[2]) if boxes[k] and col_text(s,terminal)[k]]
                    if len(description)==1:
                        geom=tuple(lanes(boxes[k]) for k in (cols[0],description[0],*cols[2:]))
                    else:
                        geom=(None,)*4
                inherited=(j,cols,cur,geom,None,(j,))
            elif inherited and prev:
                inherited,why=continuation(prev,s,inherited)
            else:why="missing_predecessor_witness"
            if inherited and j!=num:
                origin,cols,currency,geom,section,chain=inherited
                for i in range((s.header[0]+1 if s.header else 0),len(s.rows)):
                    section=section_marks(s,i,cols,s.scope[1]) or section
                    if any(col_text(s,i)) and not detail(s,i,cols) and not section_marks(s,i,cols,s.scope[1]):section=None
                inherited=(origin,cols,currency,geom,section,chain)
            prev=s
        if not inherited:return base,{"legacy":c,"extended":0,"abstention":why}
        origin,cols,currencies,geom,section,chain=inherited
        if not literal_only and not all(currencies):return base,{"legacy":c,"extended":0,"abstention":"unprinted_currency"}
        from_i=dst.header[0]+1 if dst.header else 0; extras=[]
        for i in range(from_i,len(dst.rows)):
            row=col_text(dst,i)
            if mark:=section_marks(dst,i,cols,dst.scope[1]):
                section=mark
                continue
            if not any(row):continue
            is_acct=detail(dst,i,cols)
            if is_acct and dst.header:continue
            label,label_box,_=label_text(dst,i,cols)
            kind,summary_scope,code=summary_role(label,dst.scope[1],section)
            if is_acct:
                kind,summary_scope,code="account",section,row[cols[0]]
            if not kind or (kind in ("opening_balance","closing_balance","carried_forward") and not summary_scope):
                if not is_acct:section=None
                continue
            for k,ci in enumerate(cols[2:]):
                literal=row[ci]; b=dst.table.rows[i].cells[ci]
                if val(literal) is None or not b or not lane_eq(lanes(b),geom[2+k]):continue
                rect=fitz.Rect(b)
                if not contains(dst.page.rect,rect):continue
                _,_,hits,_=attest(rect,dst.layers,literal)
                if not hits:continue
                category=kind
                # Separate reported rollups; never compute, sum, balance or approve them.
                extras.append(dict(source_sha256=digest,revision=digest,physical_page=num,
                   table_cell_box=tuple(b),row_ordinal=i+1,column_ordinal=ci+1,account_code=code,row_kind=category,
                   original_total_label=None if is_acct else label,label_box=None if is_acct else label_box,
                   statement=dst.scope[1],financial_year=dst.scope[2],fund=dst.scope[3],
                   printed_period_bounds=dst.scope[4],role=("current_period","prior_period")[k],
                   original_literal=literal,normalized_decimal=val(literal),currency=currencies[k],
                   currency_status="known" if currencies[k] else "unknown",summary_scope=summary_scope,
                   non_additive=not is_acct,header_source_page=origin,series=dst.series,
                   continuity_pages=chain if origin!=num else (),
                   glyph_addresses=[x[0] for x in hits],glyph_display_boxes=[tuple(x[2]) for x in hits],
                   approved=False,canonical_offsets=None,payment_assertion=False))
            if not is_acct:section=None
        existing={(x["row_ordinal"],x["column_ordinal"]) for x in extras}
        out=[x for x in base if (x["row_ordinal"],x["column_ordinal"]) not in existing]
        # Fail closed if a malformed physical grid allocates one glyph twice.
        out+=extras
        ids=[a for x in out for a in x["glyph_addresses"]]
        if len(set(ids))!=len(ids):raise ValueError("cross-cell glyph allocation")
        return out,{"legacy":c,"extended":len(extras),"continuation_header":origin if origin!=num else None}

if __name__=="__main__":
    arg=argparse.ArgumentParser()
    arg.add_argument("pdf",type=Path);arg.add_argument("sha256");arg.add_argument("physical_page",type=int)
    arg.add_argument("--literal-only",action="store_true")
    a=arg.parse_args();out,diag=try_page(a.pdf.read_bytes(),a.sha256,a.physical_page,literal_only=a.literal_only)
    print(json.dumps({"observations":len(out),"counts":diag},indent=2))
