"""Offline source-scoped research engine. No network, production writes or joins."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import urlsplit,parse_qs
from collections import Counter
import re

HEX=re.compile(r"[a-f0-9]{64}")
NUM=re.compile(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?")
ID=re.compile(r"[0-9]{4}_[A-Z0-9]+_[0-9]+_[0-9]+")
VOID=set("area base br col embed hr img input link meta param source track wbr".split())

def digest(blob): return sha256(blob).hexdigest()
def norm(s): return " ".join(s.split()).casefold()

@dataclass(frozen=True)
class Field:
    key:str
    aliases:tuple[str,...]
    kind:str
    locations:tuple[str,...]
    scope:str
    limitation:str
    units:str|None=None
    currency:str|None=None

@dataclass(frozen=True)
class Schema:
    key:str
    version:str
    family:str
    authority:str
    url:str
    authority_sha256:str
    form:str
    edition:str
    fields:tuple[Field,...]
    provenance:str
    conflict:str

class Node:
    def __init__(self,tag="",attrs=None,parent=None):
        self.tag=tag
        self.attrs=dict(attrs or [])
        self.parent=parent
        self.kids=[]
    def path(self):
        if self.parent is None:return ()
        return self.parent.path() + (self.parent.kids.index(self),)
    def nodes(self):
        yield self
        for c in self.kids:
            if isinstance(c,Node):yield from c.nodes()
    def text(self):
        if self.tag in {"script","style","template"}:return ""
        return "".join(x.text() if isinstance(x,Node) else x for x in self.kids)

class DOM(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True)
        self.root=self.current=Node()
        self.feed(text)
        self.close()
    def handle_starttag(self,t,a):
        node=Node(t,a,self.current)
        self.current.kids.append(node)
        if t not in VOID:self.current=node
    def handle_startendtag(self,t,a):
        self.current.kids.append(Node(t,a,self.current))
    def handle_endtag(self,t):
        cur=self.current
        while cur.parent:
            if cur.tag==t:
                self.current=cur.parent
                break
            cur=cur.parent
    def handle_data(self,data):
        self.current.kids.append(data)

def eligible(n):
    while n:
        if n.tag in {"script","style","template"} or "hidden" in n.attrs or n.attrs.get("aria-hidden")=="true" or any(str(n.attrs.get(x,'1'))!='1' for x in ('rowspan','colspan')) or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",n.attrs.get("style") or "",re.I):
            return False
        n=n.parent
    return True

def pairs(root):
    for n in root.nodes():
        if n.tag!="tr" or not eligible(n):continue
        cells=[x for x in n.kids if isinstance(x,Node) and x.tag in {"td","th"}]
        if len(cells) not in {2,4,6}:continue
        for label,val in zip(cells[::2],cells[1::2]):
            if not eligible(label) or not eligible(val) or any(
                x.tag in {"table","tr","input","script","style","template","br"} or not eligible(x)
                for c in (label,val) for x in c.nodes() if x is not c):
                continue
            yield norm(label.text().strip().rstrip(":")),val

def scalar(raw,kind):
    v=raw.strip(); low=norm(raw)
    if not v:return "blank",None
    if low in {"n/a","na","not applicable"}:return "na",None
    if low in {"[redacted]","redacted","withheld"}:return "redacted",None
    if kind in {"money","percentage","days","number"}:
        # Units come from each field specification, not from OCR or an inferred conversion.
        if kind=="money":v=re.sub(r"^(?:₹|INR\s+|Rs\.\s*)","",v,flags=re.I).strip()
        if kind=="percentage" and v.endswith("%"):v=v[:-1].strip()
        if not NUM.fullmatch(v):return "invalid",None
        n=Decimal(v.replace(",",""))
        if kind in {"percentage","days"} and n<0 or kind=="percentage" and n>100 or kind=="days" and n!=n.to_integral_value():return "invalid",None
        return ("zero" if n==0 else "present"),format(n,"f")
    if kind=="date_time":
        for f in ("%d-%b-%Y %I:%M %p","%d-%b-%Y %H:%M","%d-%b-%Y"):
            try:return "present",datetime.strptime(v,f).isoformat(sep=" ") if " " in f else datetime.strptime(v,f).date().isoformat()
            except ValueError:pass
        return "invalid",None
    if kind=="tender_id" and not ID.fullmatch(v):return "invalid",None
    return "present",v

def table_path(n):
    while n and n.tag!="table":n=n.parent
    return n.path() if n else None

def extract_html(schema,blob,*,url,expected_sha256,expected_record,verified_detail_tables):
    """Manifest must come from trusted local capture, not document metadata.

    Scope is one document, with exactly one explicit tender ID agreeing with the manifest.
    Capture-time provenance must independently attest that this is a single-record detail
    variant. Do not use listing, error, award or synthetic pages as authentic evidence.
    """
    parts=urlsplit(url)
    if parts.scheme!="https" or parts.netloc not in {"tntenders.gov.in","www.tntenders.gov.in"} or parts.path!="/nicgep/app" or parse_qs(parts.query).get("page") not in (["FrontEndViewTender"],["FrontEndTenderDetails"]):
        return {"status":"source_url_unrecognized","fields":{}}
    if not HEX.fullmatch(expected_sha256) or len(blob)>4_000_000 or expected_sha256!=digest(blob):
        return {"status":"digest_or_size_mismatch","fields":{}}
    try: root=DOM(blob.decode("utf-8-sig")).root
    except UnicodeDecodeError:return {"status":"unsupported_encoding","fields":{}}
    # Paths must be supplied by the trusted capture receipt after independently
    # identifying the detail variant and its tables. Never self-attest from HTML.
    if not verified_detail_tables:
        return {"status":"detail_scope_unverified","fields":{}}
    all_pairs=list(pairs(root))
    matched=[(key,n) for key,n in all_pairs if table_path(n) in verified_detail_tables]
    keys=[n for key,n in matched if key=="tender id"]
    if len(keys)!=1 or not ID.fullmatch(expected_record) or keys[0].text().strip()!=expected_record:
        return {"status":"record_missing_or_conflicting","fields":{}}
    out={}
    for field in schema.fields:
        accepted={norm(x) for x in field.aliases}
        found=[(alias,n) for alias,n in matched if alias in accepted]
        # Presence of the same label in an out-of-scope table is not new proof.
        # A separate explicit role/scope comparison is required to type it.
        if len(found)!=1:
            out[field.key]={"value_state":"absent" if not found else "conflict","status":"unresolved"}
            continue
        alias,node=found[0]; literal=node.text()
        state,value=scalar(literal,field.kind)
        out[field.key]={"original_literal":literal,"normalized":value,"value_state":state,
            "status":"provisional" if state in {"present","zero"} else "unresolved",
            "locator":{"kind":"html_dom_child_path","path":node.path(),"label":alias,
                       "value_encoding":"decoded HTML text nodes; not byte offsets"},
            "record":expected_record,"source_url":url,"document_sha256":expected_sha256,
            "revision":expected_sha256,"schema":schema.key,"rule_version":schema.version,
            "units":field.units,"currency":field.currency,"limitation":field.limitation,
            "approved":False}
    return {"status":"observation_only","document_sha256":expected_sha256,"record":expected_record,
            "fields":out,"automatic_associations":[]}

def voucher_identity(*,authority,year,voucher_type,fund,account,number):
    parts=(authority,year,voucher_type,fund,account,number)
    if not all(isinstance(x,str) and x and x==x.strip() for x in parts):return None
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}",year) or (int(year[:4])+1)%100!=int(year[5:]):return None
    return parts  # A candidate key, not a record join or settlement assertion.

def arithmetic_difference(left,right):
    states=[scalar(x,"money") for x in (left,right)]
    if any(s not in {"present","zero"} for s,_ in states):return None
    # Restrict to legal numeric lengths; required local precision prevents implicit rounding.
    from decimal import localcontext
    with localcontext() as ctx:
        ctx.prec=sum(len(x) for _,x in states)+4
        return {"difference":format(Decimal(states[0][1])-Decimal(states[1][1]),"f"),
                "status":"provisional_arithmetic_only","payment_asserted":False}


@dataclass(frozen=True)
class Page:
    source_identity:str
    source_sha256:str
    revision:str
    physical_page:int
    text_sha256:str
    text:str
    extraction_status:str
    canonical_offsets_verified:bool

@dataclass(frozen=True)
class CellWitness:
    # Externally attested form/slot assignment; this adapter does not construct it.
    source_sha256:str
    revision:str
    physical_page:int
    page_sha256:str
    schema:str
    version:str
    record:str
    location:str
    start:int
    end:int
    literal:str
    attestation:str
    box:tuple[float,float,float,float]|None=None
    merged:bool=False
    redacted:bool=False
    scope_verified:bool=False
    cell_state:str="value"

def review_pdf_fields(schema,page,witnesses):
    """Research-only review of supplied exact anchors. Not PDF auto extraction."""
    if not HEX.fullmatch(page.source_sha256) or not page.source_identity or not page.revision or type(page.physical_page) is not int or page.physical_page<1 or digest(page.text.encode())!=page.text_sha256:
        return []
    if page.extraction_status!="complete" or not page.canonical_offsets_verified:return []
    from math import isfinite
    field_by_loc={l:f for f in schema.fields for l in f.locations}
    accepted=[]
    for w in witnesses:
        if (w.source_sha256,w.revision,w.physical_page,w.page_sha256,w.schema,w.version)!=(
            page.source_sha256,page.revision,page.physical_page,page.text_sha256,schema.key,schema.version):continue
        if not w.attestation or not w.record or not w.scope_verified or w.merged or w.redacted:continue
        if type(w.start) is not int or type(w.end) is not int or not 0<=w.start<w.end<=len(page.text) or page.text[w.start:w.end]!=w.literal:continue
        if w.box is not None and (len(w.box)!=4 or not all(isfinite(x) for x in w.box)
                                 or not (0<=w.box[0]<w.box[2] and 0<=w.box[1]<w.box[3])):continue
        f=field_by_loc.get(w.location)
        if not f or w.cell_state!="value":continue
        state,n=scalar(w.literal,"number" if f.kind=="sqm" else f.kind)
        if f.kind=="date":
            state,n=scalar(w.literal,"date_time")
        if f.kind=="extent_literal" and state=="present":n=None
        accepted.append((w,f,state,n))
    roles=Counter((w.record,f.key) for w,f,_,_ in accepted)
    spans=Counter((w.start,w.end) for w,_,_,_ in accepted)
    return [{"original_literal":w.literal,"normalized":n,"value_state":state,"schema":schema.key,
             "rule_version":schema.version,"authority_reference":schema.url,"record":w.record,"field":f.key,
             "source_identity":page.source_identity,"source_sha256":page.source_sha256,"revision":page.revision,
             "locator":{"kind":"pdf_page","physical_page":page.physical_page,"canonical_offsets":[w.start,w.end],
                        "page_sha256":page.text_sha256,"box":w.box,"slot":w.location},
             "status":"provisional" if state in {"present","zero"} else "unresolved","approved":False,
             "units":f.units,"currency":f.currency,"limitation":f.limitation,
             "method":"externally_attested_cell_only"} for w,f,state,n in accepted
            if roles[w.record,f.key]==1 and spans[w.start,w.end]==1]
