"""R&D only: literal header-role receipts, separate columns and statement moves."""
import contextlib
import re
import sys

import fitz

from financial_evidence import (
    ISSUER, SCOPE, CONTEXTS, CODE, exact_context, try_page, summary_role, lanes, lane_eq
)
from sk008_native_finance import ROLE,TITLES,currency_in_header,norm,read_layers,sha,val
from native_ink import OutlineWitness

SCHEDULE={"schedule no","schedule number","shedule no"}
FIELD_MAP={
    ROLE[0]:"account_code",ROLE[1]:"account_description",
    ROLE[2]:"current_period",ROLE[3]:"prior_period",
    **{alias:"schedule_no" for alias in SCHEDULE}
}
REQUIRED=("account_code","account_description","current_period","prior_period")


def header_roles(table, glyphs, grid_rows):
    headers=[]
    for ri,row in enumerate(grid_rows):
        roles={}
        boxes=table.rows[ri].cells
        for ci,lit in enumerate(row):
            key=FIELD_MAP.get(norm(lit))
            if key is None:continue
            if key in roles:return None,"duplicate_printed_role"
            roles[key]=(ci,boxes[ci],lit)
        if not all(k in roles for k in REQUIRED):continue
        if any(not b or not glyphs.cell(b,lit,rows=2) for _,b,lit in roles.values()):
            return None,"header_ink_unresolved"
        # Printed roles bind columns. Do not guess unnamed schedule boxes
        # or require their presence to interpret the independently bound values.
        for k in REQUIRED:
            if roles[k][1][0]>=roles[k][1][2]:return None,"role_geometry"
        nums=[roles[k][1] for k in ("current_period","prior_period")]
        if not (nums[0][2]<=nums[1][0] or nums[1][2]<=nums[0][0]):
            return None,"overlapping_role_columns"
        headers.append((ri,roles))
    return (headers[0],None) if len(headers)==1 else (None,"no_unique_printed_head")


def bound_scope(p,t):
    layers=read_layers(p); tbl=fitz.Rect(t.bbox)
    head=exact_context(layers[1],ISSUER.fullmatch,side="above",tbl=tbl)
    kind=exact_context(layers[1],lambda x:x in TITLES,side="above",tbl=tbl)
    raw=p.get_text(clip=fitz.Rect(0,0,p.rect.width,tbl.y0)*p.derotation_matrix)
    vals=[re.findall(q,raw) for q in SCOPE]
    global_vals=[re.findall(q,p.get_text()) for q in SCOPE]
    if not (head and kind) or any(len(q)!=1 for q in vals) or vals!=global_vals:
        return None
    return (head[1].strip(),TITLES[kind[1].strip()],vals[0][0],vals[1][0].strip(),vals[2][0])


def cell_row(r,t,i,glyphs,roles,kind,section):
    lookup={k:index for k,(index,_,_) in roles.items()}
    x=lookup["account_code"]; ds=lookup["account_description"]
    n1,n2=lookup["current_period"],lookup["prior_period"]
    boxes=t.rows[i].cells
    c=r[x] or ""
    is_account=bool(CODE.fullmatch(c))
    if is_account:
        if not boxes[x] or not glyphs.cell(boxes[x],c):return None,section
        desc_candidates=[j for j,(v,b) in enumerate(zip(r,boxes)) if v and b and j not in {x,n1,n2}
             and j!=lookup.get("schedule_no") and (j==ds or lane_eq(lanes(b),lanes(roles["account_description"][1])))]
        # PDF algorithms can isolate an extra physical partition in the
        # description column. Retain only a sole nonamount/nonschedule cell
        # entirely contained in the printed description lane.
        if not desc_candidates:
            lo,hi=lanes(roles["account_description"][1])
            desc_candidates=[j for j,(v,b) in enumerate(zip(r,boxes)) if v and b and j not in {x,n1,n2}
                and j!=lookup.get("schedule_no") and lo-.4<=b[0]<b[2]<=hi+.4]
        if len(desc_candidates)!=1:return None,section
        j=desc_candidates[0]
        dd=glyphs.cell(boxes[j],r[j],rows=3)
        # Details require exact account code and paper row. Description may be
        # unbound, but is not emitted without a separate glyph witness.
        return ("account",section,c,None,dd,glyphs.cell(boxes[x],c)),section

    ix=[j for j,v in enumerate(r) if v and j not in (n1,n2)]
    if len(ix)!=1:return None,None if any(r) else section
    j=ix[0];lit=r[j];b=boxes[j]
    physical=glyphs.cell(b,lit,rows=3) if b else None
    if not physical:return None,None
    if not r[n1] and not r[n2]:
        k=norm(lit)
        if k in CONTEXTS[kind]:return None,k
        return None,None
    tag,subscope,con=summary_role(lit.replace("\n"," "),kind,section)
    if not tag:return None,None
    if tag in ("opening_balance","closing_balance","carried_forward") and not subscope:return None,None
    return (tag,subscope,con,lit,physical,None),None


def extract(data,digest,page_no,*,summaries=False,literal_only=True):
    if sha(data)!=digest or type(page_no) is not int or page_no<1:raise ValueError("source digest or page")
    old,why=try_page(data,digest,page_no,literal_only=literal_only)
    carry=[v for v in old if v["row_kind"]=="account"]
    # The already frozen bound continuation remains usable under its own guard;
    # a local revised role map cannot bypass that guard.
    if why.get("continuation_header"):
        return (old if summaries else carry),{"mode":"retained_sk009_continuation","retained":len(carry),"baseline":why}
    with fitz.open(stream=data,filetype="pdf") as d:
        p=d[page_no-1]
        if p.cropbox_position!=fitz.Point(0,0):
            return carry,{"mode":"unsupported_crop","retained":len(carry)}
        identity=tuple(p.cropbox),p.rotation
        with contextlib.redirect_stdout(sys.stderr): tables=p.find_tables().tables
        if len(tables)!=1 or (tuple(p.cropbox),p.rotation)!=identity:
            return carry,{"mode":"missing_or_ambiguous_grid","retained":len(carry)}
        t=tables[0]
        scope=bound_scope(p,t)
        if not scope:return carry,{"mode":"unbound_report_scope","retained":len(carry)}
        rows=t.extract()
        glyphs=OutlineWitness(p)
        q,err=header_roles(t,glyphs,rows)
        if q is None:return carry,{"mode":err,"retained":len(carry)}
        marker,roles=q
        currencies={k:currency_in_header(v[2]) for k,v in roles.items() if k in ("current_period","prior_period")}
        if not literal_only and not all(currencies.values()):
            return carry,{"mode":"unknown_currency","retained":len(carry)}
        issuer,stmt,year,fund,bounds=scope
        out=[]; section=None
        for i in range(marker+1,len(rows)):
            row=[v or "" for v in rows[i]]
            if not any(row):continue
            e,section=cell_row(row,t,i,glyphs,roles,stmt,section)
            if not e:continue
            tag,subscope,acc,label,desc,code_ink=e
            if not summaries and tag!="account":continue
            for k in ("current_period","prior_period"):
                j,h,head=roles[k];box=t.rows[i].cells[j]
                v=row[j]
                if not box or not lane_eq(lanes(box),lanes(h)) or val(v) is None:continue
                ink=glyphs.cell(box,v)
                if not ink:continue
                out.append(dict(source_sha256=digest,revision=digest,physical_page=page_no,
                   table_cell_box=tuple(box),row_ordinal=i+1,column_ordinal=j+1,account_code=acc,row_kind=tag,
                   original_total_label=label,summary_scope=subscope,non_additive=tag!="account",
                   statement=stmt,financial_year=year,fund=fund,printed_period_bounds=bounds,role=k,
                   original_literal=v,normalized_decimal=val(v),currency=currencies[k],
                   currency_status="known" if currencies[k] else "unknown",
                   period_header_literal=head,period_header_box=tuple(h),
                   schedule_header_printed="schedule_no" in roles,
                   glyph_addresses=[x.key for x in ink],
                   glyph_display_boxes=[tuple(x.ink or x.envelope) for x in ink],
                   embedded_outline_receipts=[x.font_receipt for x in ink if x.font_receipt],
                   code_glyph_addresses=[x.key for x in code_ink or ()],
                   row_label_glyph_addresses=[x.key for x in desc or ()] if tag!="account" else [],
                   approved=False,canonical_offsets=None,payment_assertion=False))
        ids=[x for a in out for x in a["glyph_addresses"]]
        if len(ids)!=len(set(ids)):raise ValueError("glyph ownership reuse")
        # Preserve existing detail observations that failed the stricter
        # alternative, without adding duplicates or overwriting a conflict.
        def slot(r):return r["row_ordinal"],r["column_ordinal"]
        trusted={slot(x):x for x in carry}
        overlaps={slot(x) for x in out}&set(trusted)
        conflict={slot(x) for x in out if slot(x) in overlaps and any(
               x[k]!=trusted[slot(x)][k] for k in ("original_literal","role","account_code","currency"))}
        final=[x for x in carry if slot(x) not in overlaps]+[x for x in out if slot(x) not in conflict]
        return final,{"mode":"explicit_printed_roles","outline_glyphs_on_page":sum(a.ink is not None for a in glyphs.atoms),
                      "baseline_retained":sum(slot(x) not in overlaps for x in carry),"conflicting_slots_withheld":len(conflict),
                      "explicit_local_witnesses":len(out),"qualified":False}
