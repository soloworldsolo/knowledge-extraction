"""Frozen KE-013 literal-only derivation. The unqualified contextual binder is not included."""
"""KE-013: offline findings only; no app connection, identity linking, or approvals."""

import hashlib
import json
import re

from knowledge_engine import structured_probe_v2 as old
from knowledge_engine.structured_bilingual_rules import DESIGNATIONS
from knowledge_engine.structured_probe import ascii_digits

VERSION="ke013.literal.v1"
H=r"[ \t]"
HASH=re.compile(r"[0-9a-f]{64}")
TAMIL=r"\u0B80-\u0BFF"
CASE={"case_identifier","current_case","prior_case"}
ROLE_LABELS={
 "current":("Current case","Current proceeding","Present case","தற்போதைய வழக்கு"),
 "previous":("Previous case","Prior case","Earlier proceeding","முந்தைய வழக்கு"),
 "trial":("Trial case","Trial proceeding","விசாரணை வழக்கு"),
 "appellate":("Appellate case","Appeal proceeding","மேல்முறையீட்டு வழக்கு"),
 "precedent":("Cited precedent","Precedent citation","மேற்கோள் வழக்கு","முன்னுதாரண வழக்கு"),
 "miscellaneous":("Miscellaneous petition","Miscellaneous case","இதர மனு","இடைநிலை மனு"),
 "judge":("Judge","Presiding judge","நீதிபதி"),
 "advocate":("Advocate","Counsel","Government Advocate","Public Prosecutor",
             "Counsel for Appellant","Counsel for Respondent","வழக்கறிஞர்","அரசு வழக்கறிஞர்"),
 "petitioner":("Petitioner","மனுதாரர்"),
 "appellant":("Appellant","மேல்முறையீட்டாளர்"),
 "respondent":("Respondent","எதிர்மனுதாரர்"),
 "filing_date":("Filing date","Filed date","தாக்கல் தேதி","தாக்கல் நாள்"),
 "judgment_date":("Judgment date","Decision date","தீர்ப்பு தேதி","தீர்ப்பு நாள்"),
 "upload_date":("Upload date","Uploaded date","பதிவேற்ற தேதி","பதிவேற்ற நாள்"),
 "publication_date":("Publication date","Published date","வெளியீட்டு தேதி","வெளியீட்டு நாள்"),
 "issue_date":("Issue date","Issued date","வழங்கிய தேதி","வெளியிட்ட நாள்"),
 "estimate":("Estimate","Estimated amount","Estimated value","மதிப்பீடு","மதிப்பீட்டுத் தொகை"),
 "fee":("Tender fee","Fee","ஒப்பந்தப்புள்ளி கட்டணம்","கட்டணம்"),
 "deposit":("Deposit","EMD","Earnest money deposit","வைப்புத்தொகை","வைப்புத் தொகை","பிணைத் தொகை"),
 "contract_value":("Contract value","Contract amount","ஒப்பந்த மதிப்பு","ஒப்பந்தத் தொகை"),
 "tax":("Tax","Tax amount","வரி","வரித் தொகை"),
 "payment":("Payment","Paid amount","Payment amount","செலுத்திய தொகை","பணம் செலுத்தல்"),
}
ROLE_KINDS={k:("case" if k in {"current","previous","trial","appellate","precedent","miscellaneous"} else
               "person" if k in {"judge","advocate","petitioner","appellant","respondent"} else
               "date" if k.endswith("_date") else "money") for k in ROLE_LABELS}
TYPED_LABELS={
    "person":("Person","Name","Officer","Actor","Owner","Record owner","Representative","Contractor",
              "நபர்","பெயர்","அலுவலர்","செயலாற்றியவர்","உரிமையாளர்","பிரதிநிதி","ஒப்பந்ததாரர்"),
    "designation":("Designation","Title","பதவி","பதவிப்பெயர்"),
    "organization":("Organization","Organisation","Institution","Employer","Represented organization",
                    "நிறுவனம்","அமைப்பு","சார்ந்த நிறுவனம்"),
    "department":("Department","Issuing department","துறை","வெளியிட்ட துறை"),
    "action":("Action","Activity","செயல்","நடவடிக்கை"),
    "object":("Object","Action object","Subject matter","பொருள்","செயல் பொருள்"),
    "event":("Event","நிகழ்வு"),
    "date":("Date","Event date","நாள்","தேதி","நிகழ்வு தேதி"),
    "time":("Time","Event time","நேரம்","நிகழ்வு நேரம்"),
    "money":("Amount","தொகை"),
    "tender_contract":("Tender ID","Tender No.","Tender","Contract ID","Contract No.","Work Order No.",
                       "ஒப்பந்தப்புள்ளி எண்","ஒப்பந்த எண்","பணி ஆணை எண்"),
    "government_order":("Government order","Order","G.O.","G.O. No.","அரசாணை","அரசாணை எண்","அரசு ஆணை"),
    "property_identifier":("Property ID","Property No.","Patta No.","Door No.","Assessment No.","சொத்து எண்",
                            "பட்டா எண்","கதவு எண்","மதிப்பீட்டு எண்"),
    "survey_number":("Survey No.","Survey number","Sub-division No.","சர்வே எண்","புல எண்","உட்பிரிவு எண்"),
    "case":("Case","Case No.","Proceeding","வழக்கு","வழக்கு எண்","நடவடிக்கை எண்"),
    "control":("Record","Record ID","Row","பதிவு","பதிவு எண்","வரிசை"),
}
FIELD_INDEX={label.casefold():(cat,None) for cat,labels in TYPED_LABELS.items() for label in labels}
FIELD_INDEX.update({label.casefold():(ROLE_KINDS[role],role) for role,labels in ROLE_LABELS.items() for label in labels})
PROCEDURAL_ORIGIN={"appealed from","மேல்முறையீட்டு மூல வழக்கு"}
FIELD_INDEX.update({label:("case",None) for label in PROCEDURAL_ORIGIN})
EXTRA_TITLES=(
 "Deputy Tahsildar","Special Tahsildar","Revenue Inspector","Additional Chief Secretary",
 "Principal Secretary","Joint Secretary","Assistant Secretary","Under Secretary",
 "Public Prosecutor","Additional Public Prosecutor","Government Advocate",
 "Court Clerk","Assistant Engineer","Junior Engineer","Section Officer","Executive Officer",
 "Deputy Commissioner","Procurement Officer","Project Director","Deputy Collector",
 "துணை வட்டாட்சியர்","வருவாய் ஆய்வாளர்","இணைச் செயலாளர்","உதவிச் செயலாளர்",
 "மண்டல அலுவலர்","அரசு வழக்கறிஞர்","வழக்கறிஞர்","நீதிமன்ற எழுத்தர்","உதவிப் பொறியாளர்","இளநிலைப் பொறியாளர்",
)
TITLE=re.compile(r"(?<![\w"+TAMIL+r"])(?:"+"|".join(re.escape(t) for t in sorted(set(DESIGNATIONS+EXTRA_TITLES),key=lambda t:(-len(t),t)))+r")(?![\w"+TAMIL+r"])",re.I)
AMBIG=re.compile(r"(?i)(?:\bor\b|and/or|மற்றும்/அல்லது|அல்லது|[\"“”«»]|\b(?:alleged(?:ly)?|unconfirmed|unverified|not\s+confirmed|reported\s+by|claimed|disputed|conflicting|contradictory|unknown|illegible|unspecified|unresolved|uncertain|pending\s+verification)\b|கூறப்படுகிறது|குற்றச்சாட்டு|தெரியவில்லை|சரிபார்க்கப்படவில்லை)")
PERSON_MULTI=re.compile(r"(?i)(?:\s+and\s+|\s+மற்றும்\s+|[,&;/])")
IDENT=re.compile(r"[A-Z0-9"+TAMIL+r"][A-Z0-9"+TAMIL+r"./_() \t:-]{0,66}",re.I)
VALID_WORDS=re.compile(r"[^\d\s]+")
TIME_EDGE=re.compile(r"\b(?:AM|PM)\.$")
COMPACT_UNIT=re.compile(r"(?:[0-9௦-௯]+(?:\.[0-9௦-௯]+)?)[A-Za-zµ²³]+$")
CLEAR_DURATION=re.compile(r"(?:\bfor\b|\bperiod\s+of\b|\bterm\s+of\b|\bsentenced\s+to\b|\b(duration|term)\s*[:=]|காலம்\s*[:=])[ \t]*$",re.I)
PEOPLE_COUNT=re.compile(r"(?:persons|people|நபர்கள்)$",re.I)
CASETYPE=((re.compile(r"(?:^|\b)(?:Crl\.\s*A\.|W\.?\s*A\.?|appeal\b|மேல்முறையீடு)",re.I),"appellate"),
          (re.compile(r"^(?:S\.\s*C\.|C\.\s*C\.|S\.\s*T\.\s*C\.|O\.\s*S\.|trial\b)",re.I),"trial"),
          (re.compile(r"^(?:Crl\.\s*M\.\s*P\.|C\.\s*M\.\s*P\.|M\.\s*P\.|miscellaneous\b)",re.I),"miscellaneous"))
LEGACY_CATS={"fir_crime","cnr"}

def fingerprint(*xs):
    return hashlib.sha256(json.dumps(xs,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def literal_evidence(page, a, b, cat, rule, quote=None):
    s=page["text"]
    qa,qb=quote or (a,b)
    if not (type(a) is int and type(b) is int and 0<=qa<=a<b<=qb<=len(s)):
        raise ValueError("invalid KE-013 span")
    envelope={k:page[k] for k in ("document_id","revision_id","physical_page","text_sha256")}
    basis=tuple(envelope.values())
    return dict(envelope, occurrence_id=fingerprint(*basis,a,b,cat),category=cat,char_start=a,char_end=b,
                quote_start=qa,quote_end=qb,literal=s[a:b],exact_quote=s[qa:qb],status="unresolved",
                extractor_version=VERSION,rule_id=rule,offset_basis="unicode_codepoint_v1",
                source_evidence_status=page["extraction_status"],approved=False,eligible_for_consolidation=False,
                ownership_asserted=False)


def parse_fields(text):
    """Only explicit complete delimiter rows or single label lines. Never join lines."""
    output=[]; at=0
    for line in text.splitlines(keepends=True):
        end=at+len(line.rstrip("\r\n"))
        body=text[at:end]
        sep = "|" if "|" in body else "\t" if "\t" in body else None
        cells=list(re.finditer(r"[^|]+",body)) if sep=="|" else list(re.finditer(r"[^\t]+",body)) if sep=="\t" else [re.match(r".*",body)]
        found=[]; invalid=False
        for c in cells:
            if c is None or not c.group().strip():
                continue
            raw=c.group()
            m=re.match(r"^[ \t]*(?P<label>[^:=]{1,60})[:=][ \t]*(?P<value>.+?)[ \t]*$",raw)
            if not m:
                invalid=True; continue
            lab=" ".join(m["label"].split()).casefold()
            dims=FIELD_INDEX.get(lab)
            if not dims:
                invalid=True; continue
            a=at+c.start()+m.start("value"); b=at+c.start()+m.end("value")
            cat,role=dims
            found.append(dict(label=lab,cat=cat,role=role,a=a,b=b))
        if found:
            output.append((at,end,sep,invalid,found))
        at+=len(line)
    return output


def valid_text(s,cat):
    if not s or len(s)>95 or AMBIG.search(s) or re.search(r"[|;\n\r]",s) or s in {"-","—","?","N/A","NA","None","nil"}:
        return False
    if cat=="person":
        return not PERSON_MULTI.search(s) and any(c.isalpha() for c in s) and len(s.split())<=8 and not any(c.isdigit() for c in s)
    if cat=="designation":
        return TITLE.fullmatch(s) is not None
    if cat in {"organization","department","action","object","event"}:
        return any(c.isalpha() for c in s) and len(s.split())<=12
    if cat in {"case","case_identifier","property_identifier","survey_number","tender_contract","government_order"}:
        return IDENT.fullmatch(s) is not None and any(c.isdecimal() for c in s)
    return False


# Additional explicit printed forms only; the frozen legacy No./CNR scan
# is unchanged. The full span includes its actual FIR/Crime label and year.
LEGAL_FIR=re.compile(r"(?<![\w./-])(?:(?:Crime|F\.?I\.?R\.?)"
                     r"[ \t]+Number|முதல் தகவல் அறிக்கை எண்)"
                     r"[ \t]*[:#]?[ \t]*\d{1,8}[ \t]*(?:/|of[ \t]+)"
                     r"[ \t]*\d{4}(?![\w/-]|\.\d)",re.I)
LEGAL_HONORIFIC=re.compile(r"^(?:(?:The[ \t]+)?(?:Hon['’]ble|Honourable)[ \t]+|"
                          r"(?:Mr\.?|Mrs\.?|Ms\.?|Dr\.?|Justice|திரு\.?|திருமதி\.?)[ \t]+)+",re.I)
LEGAL_LATIN=re.compile(r"(?:[A-Z]\.|[A-Z][A-Za-z]+(?:[-'’][A-Z]?[A-Za-z]+)*)"
                       r"(?:[ \t]+(?:[A-Z]\.|[A-Z][A-Za-z]+(?:[-'’][A-Z]?[A-Za-z]+)*)){1,7}")
LEGAL_TAMIL=re.compile(r"(?:[\u0B85-\u0BB9][\u0B80-\u0BFF]*\.?)"
                       r"(?:[ \t]+[\u0B85-\u0BB9][\u0B80-\u0BFF]*\.?){0,7}")
LEGAL_NONNAME=re.compile(r"(?i)\b(?:none|absent|present|appearance|judge|advocate|counsel|"
                         r"court|government|public|prosecutor|not|unknown|pending|"
                         r"appointed|unavailable|party|in person|self)\b|"
                         r"ஆஜராகவில்லை|தெரியவில்லை|இல்லை|நீதிபதி|வழக்கறிஞர்")


def legal_name_span(text, start, end):
    """Conservative printed slot only, preserving exact source codepoints.

    Never manufacture a person/role relationship or resolve an identity.
    Ambiguous, multi-name, non-name and incomplete values abstain.
    """
    value=text[start:end]
    prefix=LEGAL_HONORIFIC.match(value)
    if prefix:
        start+=prefix.end()
        value=text[start:end]
    if not valid_text(value,"person") or LEGAL_NONNAME.search(value):
        return None
    if not (LEGAL_LATIN.fullmatch(value) or LEGAL_TAMIL.fullmatch(value)):
        return None
    if not any(c.isalpha() for c in value) or (value.endswith(".") and len(value.split()[-1])<=2):
        return None
    return start,end


def explicit_legal_proposals(text, *, parsed_fields=None):
    """Pure exact-span subset shared by legacy and validated native evidence."""
    for m in LEGAL_FIR.finditer(text):
        yield ("fir_crime",*m.span(),"ke013.explicit_fir_number",m.span(),
               " ".join(ascii_digits(m.group()).split()))
    rows=parse_fields(text) if parsed_fields is None else parsed_fields
    for a,z,_,_,fields in rows:
        for f in fields:
            if f["role"] in {"judge","advocate"}:
                span=legal_name_span(text,f["a"],f["b"])
                if span is not None:
                    yield ("person",*span,"ke013.printed_"+f["role"]+"_slot",(a,z),None)


def legacy_adjust(items,page):
    return _legacy_adjust(items,page)


# A bare numbered-witness marker or title is not a name. Permit a single
# Latin token only with an explicit honorific or a printed police-title
# delimiter. Bounded in-page line breaks handle extracted PDF layout; no
# arbitrary narrative joining or name splitting at punctuation.
_WITNESS_MARK=r"(?<![\w./-])(?P<marker>(?i:P\.?W\.?)[ \t]*+(?:-[ \t]*+)?[0-9]{1,4})(?![\w/-])"
# Possessive horizontal runs remove overlapping whitespace backtracking:
# each PDF line boundary is consumed at most twice, with no split ambiguity.
_WITNESS_GAP=r"(?:(?:[ \t]*+\r?\n){1,2}[ \t]++|[ \t]++)"
_WITNESS_WORD=r"[A-Z](?:[a-z]+|(?=['’]))(?:[-'’][A-Z]?[a-z]+)*"
# Exact lowercase particles may occur only before another proper name word.
# A partial match before an unmatched particle is withheld below.
_WITNESS_PARTICLE=r"(?:de|da|del|della|di|du|la|le|des|van|von|der|den|ten|ter|dos|das|al|bin|ibn|binti)"
_WITNESS_NAME_PART=r"(?:[A-Z]\.[ \t]*+){0,4}"+_WITNESS_WORD
_WITNESS_NAME=(r"(?P<name>"+_WITNESS_NAME_PART
               +r"(?:[ \t]++(?:"+_WITNESS_PARTICLE+r"[ \t]++){0,2}"
               +_WITNESS_NAME_PART+r"){0,5})")
_WITNESS_PARTICLE_TAIL=re.compile(r"[ \t]++"+_WITNESS_PARTICLE+r"(?![\w'’-])")
# A physical line end is not reliable name punctuation in a PDF text
# layer. Withhold before a plausible capitalized continuation or lowercase
# particle on the next nonblank line; do not manufacture a joined name.
# Possessive whitespace scanning preserves the bounded linear gap behavior.
_WITNESS_LINE_CONTINUATION=re.compile(
    r"[ \t]*+\r?\n(?:[ \t]*+\r?\n)*[ \t]*+"
    r"(?:[A-Z][A-Za-z'’]+|[A-Z]\.(?:[ \t]++|(?=[A-Z][A-Za-z]))|"
    +_WITNESS_PARTICLE+r"(?![\w'’-]))"
)
# Terminal possessives are ambiguous as printed designations; abstain
# rather than returning the possessive or manufacturing a trimmed name.
_WITNESS_POSSESSIVE=re.compile(r"['’]s(?=[ \t]|$)")
_WITNESS_TITLE=(r"(?i:(?:(?:Assistant|Deputy)[ \t]+(?:Commissioner|Superintendent)"
                r"[ \t]+of[ \t]+Police|(?:Sub[ -])?Inspector(?:[ \t]+of[ \t]+Police)?"
                r"|Head[ \t]+Constable|Police[ \t]+Constable|Investigat(?:ing|ion)[ \t]+Officer))")
_WITNESS_NAME_PATTERNS=(
    re.compile(_WITNESS_MARK+_WITNESS_GAP+_WITNESS_NAME
               +r"(?:[ \t]*,[ \t]*(?i:the)[ \t]+|[ \t]+[-–—][ \t]+)"
               +_WITNESS_TITLE+r"(?![\w-])"),
    re.compile(_WITNESS_MARK+_WITNESS_GAP+_WITNESS_TITLE
               +r"[ \t]*+[-–—][ \t]*+(?:\r?\n[ \t]*+){0,2}"+_WITNESS_NAME
               +r"(?=[ \t]*(?:[,;]|$))",re.M),
    re.compile(_WITNESS_MARK+_WITNESS_GAP+r"(?i:Mr|Mrs|Ms|Dr)\.[ \t]*"+_WITNESS_NAME
               +r"(?=(?:[ \t]+[a-z]|[ \t]*[,;)]|[ \t]*$))",re.M),
)
_WITNESS_NONNAME=re.compile(r"(?i)\b(?:witness|officer|police|inspector|constable|"
                             r"commissioner|superintendent|head|assistant|deputy|"
                             r"prosecution|accused|justice|honourable|unknown|"
                             r"unnamed|anonymous|unidentified|nil|missing)\b")


def printed_witness_name_matches(text):
    """Exact bounded named-witness matches; no identity resolution."""
    seen=set()
    for pattern in _WITNESS_NAME_PATTERNS:
        for m in pattern.finditer(text):
            a,b=m.span("name")
            value=m["name"]
            if ((a,b) in seen or not valid_text(value,"person")
                    or LEGAL_NONNAME.search(value) or _WITNESS_NONNAME.search(value)
                    or _WITNESS_POSSESSIVE.search(value)
                    or _WITNESS_PARTICLE_TAIL.match(text,b)
                    or _WITNESS_LINE_CONTINUATION.match(text,b)):
                continue
            seen.add((a,b))
            yield m


def printed_witness_names(text):
    """Literal person span and its printed witness context; never a relation."""
    for m in printed_witness_name_matches(text):
        yield *m.span("name"),m.span()


def _legacy_adjust(items,page,base=None):
    s=page["text"]
    adjusted=[]
    for row in items:
        r=dict(row);k=r["category"]; begin,end=r["char_start"],r["char_end"]; v=r["literal"]
        if k=="time" and TIME_EDGE.search(v):
            end-=1
            r.update(char_end=end,literal=s[begin:end],quote_end=min(r["quote_end"],end),
                     exact_quote=s[r["quote_start"]:min(r["quote_end"],end)],rule_id="ke013.time_terminal_sentence_stop")
        if k=="quantity" and COMPACT_UNIT.fullmatch(r["literal"]):
            units=re.sub(r"[\d.]","",r["literal"])
            if units not in {"g","mg","kg","kgf","ml","cl","km","cm","mm","m²","m³"}:
                continue
        if k=="designation" and any(t.start()<=begin and end<=t.end() and (t.start(),t.end())!=(begin,end)
                                    for t in TITLE.finditer(s)):
            continue
        adjusted.append(r)
    # Only specifically labelled or syntactically scoped durations and explicit full
    # person-counts. Do not re-open arbitrary number-plus-word grammar.
    for m in (old.mentions(page) if base is None else base):
        if m["category"]!="quantity":
            continue
        v=m["literal"]; a=m["char_start"]
        if PEOPLE_COUNT.search(v) and re.match(r"^\d{1,7}[ \t]",v):
            r=dict(m,rule_id="ke013.explicit_people_count")
        elif re.search(r"(?:days?|months?|years?|hours?|நாட்கள்|மாதங்கள்|ஆண்டுகள்)$",v,re.I) and CLEAR_DURATION.search(s[max(0,a-42):a]):
            r=dict(m,rule_id="ke013.explicit_duration_scope")
        else:
            continue
        adjusted.append(r)
    return adjusted


def derive(page, *, expected_binding):
    incumbent,base=old._bilingual_and_base(page,expected_binding=expected_binding)
    s=page["text"]; findings={}
    def add(a,b,k,rule,quote=None,extra=None):
        x=literal_evidence(page,a,b,k,rule,quote)
        if extra:
            x.update(extra)
        return findings.setdefault((a,b,k),x)
    for r in _legacy_adjust(incumbent,page,base):
        add(r["char_start"],r["char_end"],r["category"],r.get("rule_id","ke012.literal"),
            (r["quote_start"],r["quote_end"]),dict(normalized=r.get("normalized"),printed_case_role=r.get("printed_case_role")))
    for m in TITLE.finditer(s):
        add(*m.span(),"designation","ke013.explicit_title")
    rows=parse_fields(s)
    for kind,x,y,rule,quote,normalized in explicit_legal_proposals(s,parsed_fields=rows):
        # The incumbent person overlap policy remains unchanged.
        if kind=="person" and any(c=="person" and (u,w)!=(x,y) and u<y and x<w
                                  for u,w,c in findings):
            continue
        add(x,y,kind,rule,quote,{"normalized":normalized} if normalized is not None else None)
    for a,b,quote in printed_witness_names(s):
        # A witness label/title describes the printed context only. Preserve
        # incumbent nonidentical overlapping person spans, as with legal slots.
        if not any(c=="person" and (u,w)!=(a,b) and u<b and a<w
                   for u,w,c in findings):
            add(a,b,"person","ke013.printed_witness_name",quote)
    # Field grammar for literal discovery is deliberately distinct from role/edge admission.
    for a,z,_,_,fields in rows:
        for f in fields:
            x,y=f["a"],f["b"]; k=f["cat"]; v=s[x:y]
            if f["role"] in {"judge","advocate"}:
                continue
            allowed=CASE if k=="case" else {k}
            # Any overlapping incumbent in the original slot scope precludes
            # emitting a second printed-slot observation, including partial values.
            if any(c in allowed and (x<=u<w<=y or (a<=u<=x<w==y)) for u,w,c in findings):
                continue
            if valid_text(v,k):
                if k=="case" and not re.search(r"(?:" + old.NUM_YEAR + r")$",v,re.I):
                    continue
                add(x,y,"case_identifier" if k=="case" else k,"ke013.printed_slot",(a,z))
    obs=list(findings.values())
    for o in obs:
        if o["category"] in CASE:
            # Identifier form is a separate, descriptive type field only.
            o["proceeding_type"]=next((kind for rx,kind in CASETYPE if rx.search(o["literal"])),None)
    return obs
