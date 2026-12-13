"""Literal endpoint candidate ablation; no identity or semantic role assignment."""
import re,unicodedata
from contextual import derive,literal_evidence
from hybrid import KEYS,bounds,digest,types

VERSION="ke014c.typed-explicit.v1"
ALLOWED={"person","organization","designation","action","object","government_order","case_identifier","tender_contract","event","department"}
TA=r"[\u0B80-\u0BFF]"
WORD=r"[A-Z][a-z]+(?:['’][A-Z][a-z]+)?"
# Titles are context markers; they are not attributed to the name or included in the value.
PERSON=re.compile(r"(?<![\w\u0B80-\u0BFF])(?:Mr\.|Ms\.|Mrs\.|Dr\.|Shri|Smt\.|Justice|திரு\.?|திருமதி\.?|முனைவர்)\s+(?P<name>(?:[A-Z][.]\s*){0,3}"+WORD+r"(?:[ \t]+"+WORD+r"){0,2}|(?:"+TA+r"[.]\s*){0,3}"+TA+r"{2,}(?:[ \t]+"+TA+r"{2,}){0,1})")
LABELS={"organization":("Organization","Organisation","Agency","Institution","நிறுவனம்","அமைப்பு"),
        "department":("Department","Issuing department","துறை","வெளியிட்ட துறை"),
        "action":("Action","Activity","செயல்","நடவடிக்கை"),
        "object":("Object","Action object","பொருள்","செயல் பொருள்"),
        "event":("Event","நிகழ்வு")}
LABEL_RECORD=re.compile(r"^[ \t]*(?P<label>[^:=]{1,50})[:=][ \t]*(?P<value>\S(?:.*?\S)?)[ \t]*$")
AMBIG=re.compile(r"(?i)(^[-—?]$|^(?:nil|none|n/a|unknown|unspecified|not recorded|தெரியவில்லை|இல்லை)$|[“”\";]|\b(?:or|and/or)\b|அல்லது)")
LABEL_MAP={z.casefold():k for k,labels in LABELS.items() for z in labels}

def ordered(page,binding):
    if tuple(page[k] for k in KEYS)!=binding or digest(page["text"])!=binding[-1]:
        raise ValueError("binding")
    xs=derive(page,expected_binding=binding)["observations"]
    return {(r["char_start"],r["char_end"],types(r["category"])):r for r in xs}

def augmented(page,binding):
    existing=ordered(page,binding); s=page["text"]
    # Upstream partial evidence may retain pre-existing literal observations for historical scoring only.
    # It is never eligible for new discovery or associations.
    if page["extraction_status"]!="extracted_unverified": return existing
    def add(k,a,b):
        existing.setdefault((a,b,k),literal_evidence(page,a,b,k,VERSION))
    for m in PERSON.finditer(s):
        a,b=m.span("name")
        v=m["name"]
        if AMBIG.search(v) or v.split()[-1] in {"Department","Commissioner","Secretary","Committee","Council","Board","Engineer","அலுவலர்","அமைச்சர்","செயலாளர்","துறை"}:
            continue
        if s[s.rfind("\n",0,a)+1:a].count('"')%2:continue
        add("person",a,b)
    # Lines/cells with explicit labels. Do not reuse single values across adjacent records.
    for m in re.finditer(r"[^\n|\t]+",s):
        x=LABEL_RECORD.fullmatch(m.group())
        if not x:continue
        k=LABEL_MAP.get(x["label"].strip().casefold())
        v=x["value"]
        if not k or len(v)>80 or AMBIG.search(v) or not any(ch.isalpha() for ch in v):continue
        a,b=x.span("value");add(k,m.start()+a,m.start()+b)
    return existing

def validate_model_rows(page,binding,rows):
    base=ordered(page,binding)
    if page["extraction_status"]!="extracted_unverified":return base
    s=page["text"]
    for r in rows:
        k=r["class_name"];a,b=r["canonical_start"],r["canonical_end"]
        if k not in ALLOWED or not bounds(a,b,s) or b-a>85 or s[a:b]!=r["model_quote"] or AMBIG.search(r["model_quote"]):continue
        def pc(c):return c.isalnum() or c=="_" or unicodedata.category(c).startswith("M")
        if (a and pc(s[a-1]) and pc(s[a])) or (b<len(s) and pc(s[b]) and pc(s[b-1])):continue
        base.setdefault((a,b,k),literal_evidence(page,a,b,k,VERSION+".langextract"))
    return base
