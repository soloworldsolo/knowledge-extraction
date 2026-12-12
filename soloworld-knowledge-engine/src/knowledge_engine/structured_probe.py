"""Isolated KE-003 comparator: authenticated page envelope in, exact mentions out.

Not called by either worker or application. The caller supplies a page already
validated by the evidence client. A normalized value never replaces its source,
asserts a record owner, establishes locale, or makes a candidate approvable.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import re
import unicodedata

H = r"[ \t]"
N = r"\d"
CODE = r"[A-Z0-9][A-Z0-9/_-]{1,59}"
MON = r"January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
AMOUNT = r"(?:\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
DECIMAL = r"\d+(?:\.\d+)?"
HASH = re.compile(r"[0-9a-f]{64}")
MONEY = r"(?P<value>(?:₹|Rs\.?)" + H + "*" + AMOUNT + r"(?:/-)?)(?![\w,/]|\.\d)"
TYPE_PATTERNS = {
    "fir_crime": r"(?P<value>(?:(?:Crime|F\.?I\.?R\.?)"+H+r"*No\.?|குற்ற எண்)"+H+r"*(?:[:#]"+H+r"*)?"+N+r"{1,8}"+H+r"*(?:/|of"+H+r"+)"+H+r"*"+N+r"{4})(?![\w/-])",
    "cnr": r"\bCNR"+H+r"*(?:No\.?)?"+H+r"*[:#]?"+H+r"*\{?(?P<value>[A-Z]{4}[0-9]{12})(?![\w/-])",
    "case_number": r"(?P<value>(?:C\s*\.\s*C\.|Crl\.?"+H+r"*A\.?"+H+r"*(?:\(MD\))?|CRL"+H+r"+MP"+H+r"*(?:\(MD\))?|W\.?P\.?)"+H+r"*Nos?\.?"+H+r"*"+N+r"{1,9}"+H+r"*(?:/|of"+H+r"+)"+H+r"*"+N+r"{4})(?![\w/-])",
    "tender_id": r"\bTender"+H+r"+ID"+H+r"*[:#]"+H+r"*(?P<value>[0-9]{4}_[A-Z][A-Z0-9]{1,15}_[0-9]{1,12}_[0-9]{1,6})(?![\w/-])",
    "contract_id": r"\bContract"+H+r"+(?:ID|No\.?)"+H+r"*[:#]"+H+r"*(?P<value>"+CODE+r")(?![\w/-])",
    "government_order": r"\b(?:G\.?O\.?"+H+r"*(?:\([A-Za-z.]+\))?|Government"+H+r"+Order)"+H+r"*No\.?"+H+r"*[:#]?"+H+r"*(?P<value>"+CODE+r")(?![\w/-])",
    "money": MONEY,
    "quantity": r"(?<![\w,.])(?P<value>"+DECIMAL+H+r"+(?:kgs?|g|mg|kilograms?|tonnes?|kgf|grams?|bags|litres?|millilitres?|metres?|m|cm|mm|km|boxes|items|copies|கிலோ|லிட்டர்|பெட்டிகள்))(?!\w)",
    "exhibit_document": r"(?P<value>\bEx\."+H+r"*[PD]\.?-?"+H+r"*"+N+r"{1,4})(?![\w/-])",
    "witness_id": r"(?P<value>\bP\.?W\.?"+H+r"*-?"+H+r"*"+N+r"{1,4})(?![\w/-])",
    "act_section": r"(?P<value>\bSection"+H+r"+"+N+r"{1,4}[A-Z]?(?:\([A-Za-z0-9]{1,6}\)){0,3})(?![\w/-])",
    "vehicle_id": r"(?<!\w)(?P<value>[A-Z]{2}-\d{2}-[A-Z]{1,3}-\d{4})(?![\w/-])",
    "survey_id": r"\bSurvey"+H+r"+No\.?"+H+r"*[:#]"+H+r"*(?P<value>\d{1,8}(?:/[A-Z0-9]{1,8}){0,3})(?![\w/-])",
    "date": r"(?:\b(?:Date|Dated)\b|தேதி)"+H+r"*(?:[:=]"+H+r"*)?(?P<value>\d{4}-\d{2}-\d{2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|\d{1,2}"+H+r"+(?:"+MON+r")"+H+r"+\d{4})(?![\w/-]|\.\d)",
}
PATTERNS={kind:re.compile(pattern,re.IGNORECASE) for kind,pattern in TYPE_PATTERNS.items()}
MONTH={p.lower():i for i,p in enumerate("January February March April May June July August September October November December".split(),1)}
MONTH.update({p[:3]:i for p,i in list(MONTH.items())})

def ascii_digits(value):
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in value)

def normalized(kind,literal):
    tok=ascii_digits(literal)
    if kind=="date":
        s=re.split(r"[-/. ]+",tok)
        try:
            if len(s[0])==4:
                return date(int(s[0]),int(s[1]),int(s[2])).isoformat(), "literal"
            if not s[1].isdigit():
                return date(int(s[2]),MONTH[s[1].lower()],int(s[0])).isoformat(),"literal"
            a,b,year=int(s[0]),int(s[1]),int(s[2])
            if not (tok.count(tok[len(s[0])])==2 and len(s)==3):
                return None,"invalid"
            possibles=set()
            for mm,dd in ((b,a),(a,b)):
                try: possibles.add(date(year,mm,dd).isoformat())
                except ValueError: pass
            if len(possibles)==1: return possibles.pop(),"literal"
            return None,("ambiguous_date_order" if possibles else "invalid")
        except (ValueError,KeyError,IndexError): return None,"invalid"
    if kind=="money":
        try:
            n=re.sub(r"^(?:₹|Rs\.?)\s*","",tok,flags=re.IGNORECASE).removesuffix("/-").replace(",","")
            return {"currency":"INR","amount":format(Decimal(n),"f")},"literal"
        except InvalidOperation: return None,"invalid"
    return " ".join(tok.split()),"literal"

def mentions(page):
    document=page["document_id"]; revision=page["revision_id"]; text=page["text"]
    n=page["physical_page"]; digest=sha256(text.encode("utf-8")).hexdigest()
    if (not HASH.fullmatch(document) or not HASH.fullmatch(revision)
        or page["text_sha256"]!=digest or type(n) is not int or n<=0
        or not 0<=len(text)<=256_000):
        raise ValueError("Unverified or oversized comparison page")
    out=[]
    for kind,pattern in PATTERNS.items():
        for m in pattern.finditer(text):
            start,end=m.span("value"); literal=text[start:end]; form,state=normalized(kind,literal)
            out.append({"category":kind,"literal":literal,"exact_quote":m.group(0),
                        "char_start":start,"char_end":end,"quote_start":m.start(),"quote_end":m.end(),
                        "offset_basis":"unicode_codepoint_v1","normalized":form,
                        "status":state,"document_id":document,"revision_id":revision,
                        "physical_page":n,"text_sha256":digest,"extractor":"structured_probe_v1"})
    return sorted(out,key=lambda x:(x["char_start"],x["char_end"],x["category"]))
