"""Offline native municipal statement witnesses. Currency requires explicitly scoped printed evidence."""
import argparse,contextlib,hashlib,json,re,resource,sys,time
from collections import Counter
from decimal import Decimal
from pathlib import Path
import fitz

AMOUNT=re.compile(r"(?:[-−]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?|\((?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?\))\Z")
ROLE=("code no","description of items","current year amount","previous year amount")
TITLES={"Balance Sheet":"balance_sheet","Income And Expenditure Statement":"income_expenditure"}

def sha(b):return hashlib.sha256(b).hexdigest()
def norm(t):
    v=re.sub(r"\s*\((?:₹|inr)\)\s*$","",(t or "").casefold())
    return " ".join(v.rstrip(".").split())

def currency_in_header(t):
    return "INR" if re.search(r"\((?:₹|INR)\)\s*$",t or "",re.I) else None

def total_label(t):
    return re.fullmatch(r"(?:sub\s*)?total(?:\s*\((?:assets|liabilities|income|expenditure)\))?", t or "",re.I) is not None

def label_attested(cell, layers, text):
    # Compare the original single span, not normalized text; ensure all intersecting glyphs belong to it.
    _, spans, glyphs=layers
    sr=[x for x in spans if x[2].intersects(cell) and x[1].strip()]
    hits=[x for x in glyphs if x[2].intersects(cell)]
    return bool(hits and len(sr)==1 and sr[0][1].strip()==text and sr[0][4] and
                contains(cell,sr[0][2]) and all(contains(cell,x[2]) and x[4] and x[0][:3]==sr[0][0] for x in hits))

def val(raw):
    if not AMOUNT.fullmatch(raw):return None
    v=raw.replace(",","").replace("−","-")
    if v.startswith("("):v="-"+v[1:-1]
    return format(Decimal(v),"f")

def contains(o,i):return o.x0<=i.x0<i.x1<=o.x1 and o.y0<=i.y0<i.y1<=o.y1
def frame(rect,p):return fitz.Rect(rect)*p.rotation_matrix

def read_layers(p):
    words=[(str(i),w[4],frame(w[:4],p)) for i,w in enumerate(p.get_text("words"))]
    spans=[];glyphs=[]
    for bi,b in enumerate(p.get_text("rawdict",flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]):
        for li,l in enumerate(b.get("lines",())):
            dx,dy=l["dir"]
            m=p.rotation_matrix
            forward=abs(dx*m.b+dy*m.d)<1e-4 and dx*m.a+dy*m.c>0.999
            for si,s in enumerate(l["spans"]):
                chars=s["chars"]
                spans.append(((bi,li,si),"".join(c["c"] for c in chars),frame(s["bbox"],p),
                              s["font"],forward and not any(c["synthetic"] for c in chars if not c["c"].isspace())))
                for ci,c in enumerate(chars):
                    if c["c"].isspace():continue
                    glyphs.append(((bi,li,si,ci),c["c"],frame(c["bbox"],p),s["font"],forward and not c["synthetic"]))
    return words,spans,glyphs

def attest(cell,layers,table_text):
    words,spans,glyphs=layers
    ws=[s for _,s,b in words if contains(cell,b)]
    sr=[x for x in spans if x[2].intersects(cell) and x[1].strip()]
    span_ok=(len(sr)==1 and contains(cell,sr[0][2]) and sr[0][4] and sr[0][1].strip()==table_text)
    hits=[x for x in glyphs if x[2].intersects(cell)]
    if not hits:return ws==[table_text],span_ok,None,"no_glyphs"
    if not all(contains(cell,x[2]) and x[4] for x in hits):return ws==[table_text],span_ok,None,"cross_edge_or_untrusted_character"
    if len({x[0][:2] for x in hits})!=1:return ws==[table_text],span_ok,None,"multiple_native_lines"
    if any(a[2].x0>=b[2].x0 or a[2].x1>b[2].x0+.15 for a,b in zip(hits,hits[1:])):
        return ws==[table_text],span_ok,None,"non_monotonic_or_overlapping_glyphs"
    # Do not invent spacing, separators or minus signs. The exact concatenation
    # must be identical to the table's independent logical cell transcription.
    if "".join(x[1] for x in hits)!=table_text:return ws==[table_text],span_ok,None,"different_literal"
    return ws==[table_text],span_ok,hits,None

def assess(data,expected,page_no,*,literal_only=False):
    if sha(data)!=expected or not isinstance(page_no,int) or page_no<1:raise ValueError("source binding")
    c=Counter()
    with fitz.open(stream=data,filetype="pdf") as d:
        p=d[page_no-1];text=p.get_text()
        if p.rotation not in {0,90,180,270} or p.cropbox_position!=fitz.Point(0,0):
            return [],{"scope_unavailable":"coordinate_frame"}
        present=[k for k in TITLES if k in text.splitlines()]
        fields=[re.findall(x,text) for x in (r"Financial Year\s*:\s*(\d{4}-\d{4})",r"Fund Name\s*:\s*([^;\r\n]+)",r"From Date\s*:\s*([^;\r\n]+);\s*To Date\s*:\s*([^;\r\n]+)")]
        if len(present)!=1 or any(len(q)!=1 for q in fields):return [],{"scope_unavailable":"statement header"}
        with contextlib.redirect_stdout(sys.stderr): grid=p.find_tables().tables
        eligible=[]
        for table in grid:
            rows=table.extract()
            for i,rs in enumerate(rows[:4]):
                hs=[norm(q) for q in rs]
                if all(hs.count(k)==1 for k in ROLE):
                    at={k:hs.index(k) for k in ROLE}
                    currencies={k:currency_in_header(rs[at[k]]) for k in ROLE[2:]}
                    # Independently retain per-column currency; never propagate from adjacent headers.
                    if literal_only or all(currencies.values()):eligible.append((table,rows,i,at,currencies))
        if len(eligible)!=1:return [],{"scope_unavailable":"table/header ownership"}
        t,rows,header,at,currencies=eligible[0];layers=read_layers(p);out=[]
        for ri,row in enumerate(rows[header+1:],header+1):
            code=row[at[ROLE[0]]] or ""
            label=row[at[ROLE[1]]] or ""
            code_ok=re.fullmatch(r"[0-9]{3,7}",code) is not None
            total_ok=not code and total_label(label)
            row_kind="account" if code_ok else ("subtotal" if norm(label).replace(" ","").startswith("subtotal") else "total")
            if not (code_ok or total_ok):c["non_account_rows"]+=1;continue
            locator=t.rows[ri].cells[at[ROLE[0] if code_ok else ROLE[1]]]
            if not locator or not (attest(fitz.Rect(locator),layers,code)[2] if code_ok else
                                  label_attested(fitz.Rect(locator),layers,label)):
                c["account_row_unbound"]+=1;continue
            for key,role in zip(ROLE[2:],("current_period","prior_period")):
                ci=at[key];raw=row[ci];box=t.rows[ri].cells[ci]
                if raw is None:c["missing_or_merged_amount"]+=1;continue
                if not raw:c["blank_amount_withheld"]+=1;continue
                if val(raw) is None:c["unsupported_literal"]+=1;continue
                h=t.rows[header].cells[ci]
                if not box or not h or abs(box[0]-h[0])>.1 or abs(box[2]-h[2])>.1 or not contains(p.rect,fitz.Rect(box)):
                    c["column_boundary_mismatch"]+=1;continue
                c["scoped_numeric_candidates"]+=1
                old=p.get_text("words",clip=box)
                c["original_word_clip_exact"]+=len(old)==1 and old[0][4]==raw
                wc,sc,hits,why=attest(fitz.Rect(box),layers,raw)
                c["frame_correct_word_exact"]+=wc;c["frame_correct_span_exact"]+=sc
                if not hits:c[why]+=1;continue
                out.append({"source_sha256":expected,"revision":expected,"physical_page":page_no,"rotation_degrees":p.rotation,
                            "locator_frame":"rotated display points (PyMuPDF)","table_cell_box":box,
                            "row_ordinal":ri+1,"column_ordinal":ci+1,"account_code":code or None,"row_kind":row_kind,
                            "original_total_label":label if total_ok else None,
                            "statement":TITLES[present[0]],"financial_year":fields[0][0],"fund":fields[1][0].strip(),
                            "printed_period_bounds":fields[2][0],"role":role,"original_literal":raw,
                            "normalized_decimal":val(raw),"currency":currencies[key],"currency_status":"known" if currencies[key] else "unknown",
                            "observation_class":"printed_currency_numeric" if currencies[key] else "literal_numeric_only",
                            "period_status":"printed_current_bounds" if role=="current_period" else "prior_role_only",
                            "amount_semantics":"not_a_payment_assertion","glyph_addresses":[x[0] for x in hits],
                            "glyph_display_boxes":[tuple(x[2]) for x in hits],"glyph_fonts":sorted({x[3] for x in hits}),
                            "audit_status":None,"canonical_offsets":None,"approved":False,
                            "payment_assertion":False})
        members=[x for r in out for x in r["glyph_addresses"]]
        if len(members)!=len(set(members)):raise ValueError("cross-cell glyph allocation")
        return out,dict(c)|{"glyph_exact":len(out),"rotation":p.rotation,"layout_roles_bound":True,"canonical_admissions":0}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("sha256");p.add_argument("page",type=int)
    p.add_argument("--literal-only",action="store_true")
    a=p.parse_args();s=time.monotonic();out,c=assess(a.source.read_bytes(),a.sha256,a.page,literal_only=a.literal_only)
    c|={"currency_known":sum(r["currency"] is not None for r in out),"currency_unknown":sum(r["currency"] is None for r in out)}
    print(json.dumps(c|{"runtime_seconds":round(time.monotonic()-s,4),"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},indent=2))
