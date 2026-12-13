"""KE-013: offline findings only; no app connection, identity linking, or approvals."""
from collections import Counter, defaultdict
import hashlib
import json
import re

from knowledge_engine import structured_probe_v2 as old
from knowledge_engine.structured_bilingual_rules import DESIGNATIONS

VERSION="ke013.contextual.v1"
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
               "person" if k in {"judge","petitioner","appellant","respondent"} else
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


def legacy_adjust(items,page):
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
    for m in old.mentions(page):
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


def derive(page, *, expected_binding, contextual=False):
    incumbent=old.bilingual_mentions(page,expected_binding=expected_binding)
    s=page["text"]; findings={}
    def add(a,b,k,rule,quote=None,extra=None):
        x=literal_evidence(page,a,b,k,rule,quote)
        if extra:
            x.update(extra)
        return findings.setdefault((a,b,k),x)
    for r in legacy_adjust(incumbent,page):
        add(r["char_start"],r["char_end"],r["category"],r.get("rule_id","ke012.literal"),
            (r["quote_start"],r["quote_end"]),dict(normalized=r.get("normalized"),printed_case_role=r.get("printed_case_role")))
    for m in TITLE.finditer(s):
        add(*m.span(),"designation","ke013.explicit_title")
    rows=parse_fields(s)
    withheld=Counter(); row_outputs=[]
    # Field grammar for literal discovery is deliberately distinct from role/edge admission.
    for a,z,sep,invalid,fields in rows:
        candidates=[]
        for f in fields:
            x,y=f["a"],f["b"]; k=f["cat"]; v=s[x:y]; selected=None
            allowed=CASE if k=="case" else {k}
            pool=[it for (u,w,c),it in findings.items() if c in allowed and
                  (x<=u<w<=y or (a<=u<=x<w==y))]
            exact=[p for p in pool if p["char_start"]==x and p["char_end"]==y]
            # Accept a label-bearing amount/ID only if the entire value slot is covered,
            # never a partial amount or a range tail.
            outer=[p for p in pool if p["char_start"]<=x and p["char_end"]==y]
            if len(exact)==1:
                selected=exact[0]
            elif len(outer)==1:
                selected=outer[0]
            elif not pool and valid_text(v,k):
                if k=="case" and not re.search(r"(?:" + old.NUM_YEAR + r")$",v,re.I):
                    continue
                selected=add(x,y,"case_identifier" if k=="case" else k,"ke013.printed_slot",(a,z))
            if selected:
                candidates.append((f,selected))
        row_outputs.append((a,z,sep,invalid,fields,candidates))
    obs=list(findings.values())
    for o in obs:
        if o["category"] in CASE:
            # Identifier form is a separate, descriptive type field only.
            o["proceeding_type"]=next((kind for rx,kind in CASETYPE if rx.search(o["literal"])),None)
    if not contextual:
        return {"observations":obs,"roles":[],"relationships":[],"withheld":{}}

    def anchored(x):
        assert s[x["char_start"]:x["char_end"]]==x["literal"]
        assert s[x["quote_start"]:x["quote_end"]]==x["exact_quote"]

    roles=[]; proposals=[]; blocked=defaultdict(set)
    for a,z,sep,invalid,fields,candidates in row_outputs:
        if invalid or AMBIG.search(s[a:z]) or len(fields)>12:
            withheld["untrusted_or_ambiguous_row"]+=1
            continue
        if len({f["label"] for f in fields})!=len(fields):
            withheld["duplicate_slot"]+=1
            continue
        buckets=defaultdict(list)
        for f,o in candidates:
            buckets[f["cat"]].append((f,o))
        # Role binding is stricter than literal discovery. An entire simple slot,
        # with a direct printed role label, is all we claim here.
        for k, slot in buckets.items():
            if len(slot)!=1 and not (k=="case" and len({f["label"] for f,o in slot})==len(slot)):
                withheld["multiple_same_kind_slots"]+=1
                continue
            for f,o in slot:
                role=f["role"]
                if role is not None:
                    anchored(o)
                    role_kind="proceeding_type" if role in {"trial","appellate","miscellaneous"} else "contextual_role"
                    roles.append(dict(occurrence_id=o["occurrence_id"],role=role,role_kind=role_kind,
                        document_id=o["document_id"],revision_id=o["revision_id"],physical_page=o["physical_page"],
                        text_sha256=o["text_sha256"],char_start=a,char_end=z,exact_quote=s[a:z],
                        rule_id="ke013.explicit_role_slot",extractor_version=VERSION,attribution_method="printed_same_line_label",
                        status="provisional",approved=False,eligible_for_consolidation=False))

        if sep is None:
            continue
        def one(k):
            xs=buckets[k]; return xs[0] if len(xs)==1 else (None,None)
        def add_edge(left,right,predicate, subject_label=None, qualifier=None):
            l,S=one(left); r,O=one(right)
            if not S or not O or S["occurrence_id"]==O["occurrence_id"] or (subject_label and l["label"] not in subject_label):
                return
            if not (a<=S["char_start"]<S["char_end"]<=z and a<=O["char_start"]<O["char_end"]<=z):
                return
            if any(AMBIG.search(q["literal"]) for q in (S,O)):
                return
            anchored(S);anchored(O)
            qual=(r["role"] or "untyped") if qualifier else None
            identity=(left,S["literal"],predicate,qual) if left in {"government_order","tender_contract","property_identifier","survey_number","case"} else None
            row=dict(subject_occurrence_id=S["occurrence_id"],object_occurrence_id=O["occurrence_id"],
                     relationship_type=predicate,field_qualifier=qual,
                     exact_quote=s[a:z],document_id=S["document_id"],revision_id=S["revision_id"],
                     physical_page=S["physical_page"],text_sha256=S["text_sha256"],
                     char_start=a,char_end=z,rule_id="ke013.explicit_record_slots",
                     extractor_version=VERSION,attribution_method="single_delimited_record_explicit_slots",
                     status="provisional",approved=False,eligible_for_consolidation=False)
            proposals.append((identity,O["literal"],row))
            if identity:
                blocked[identity].add(O["literal"])
        nonconfig=[f["cat"] for f in fields if f["cat"]!="control"]
        resolved=[f["cat"] for f,o in candidates]
        if Counter(nonconfig)!=Counter(resolved) or len(nonconfig)!=len(set(nonconfig)):
            # The two-case exception requires a printed relation-bearing slot,
            # not merely two opposing case numbers in neighboring fields.
            if nonconfig==["case","case"] and resolved==nonconfig and len(candidates)==2:
                roots=[o for f,o in candidates if f["role"] in {"current","appellate"}]
                origins=[o for f,o in candidates if f["label"] in PROCEDURAL_ORIGIN]
                if len(roots)==len(origins)==1 and roots[0]["literal"]!=origins[0]["literal"]:
                    S,O=roots[0],origins[0]
                    anchored(S);anchored(O)
                    proposals.append((("case",S["literal"],"appealed_from",None), O["literal"],dict(
                        subject_occurrence_id=S["occurrence_id"],object_occurrence_id=O["occurrence_id"],
                        relationship_type="appealed_from",field_qualifier=None,exact_quote=s[a:z],
                        document_id=S["document_id"],revision_id=S["revision_id"],physical_page=S["physical_page"],
                        text_sha256=S["text_sha256"],char_start=a,char_end=z,rule_id="ke013.printed_procedural_origin",
                        extractor_version=VERSION,attribution_method="explicit_appealed_from_same_record",
                        status="provisional",approved=False,eligible_for_consolidation=False)))
                    blocked[("case",S["literal"],"appealed_from",None)].add(O["literal"])
                    continue
            withheld["unresolved_or_repeated_record_field"]+=1
            continue
        # Fixed role schemas. Unexpected combinations become unresolved rather than donating a nearby field.
        add_edge("person","designation","has_designation")
        add_edge("person","organization","affiliated_with",
                 subject_label={"representative","represented person","contractor","பிரதிநிதி","ஒப்பந்ததாரர்"})
        if one("object")[1]:
            add_edge("person","action","performed",subject_label={"actor","செயலாற்றியவர்"})
            if one("person")[0] and one("person")[0]["label"] in {"actor","செயலாற்றியவர்"}:
                add_edge("action","object","acted_on")
        if one("money")[0] and one("money")[0]["role"]:
            add_edge("tender_contract","money","has_amount",qualifier=True)
        add_edge("government_order","department","issued_by")
        if one("date")[0] and one("date")[0]["role"]=="issue_date":
            add_edge("government_order","date","dated",qualifier=True)
        add_edge("event","date","occurred_at",qualifier=True)
        add_edge("event","time","occurred_at",qualifier=True)
        if one("person")[0] and one("person")[0]["label"] in {"record owner","owner","உரிமையாளர்"}:
            for k in ("property_identifier","survey_number"):
                if not (one("property_identifier")[1] and one("survey_number")[1]):
                    add_edge(k,"person","owned_by")
    relationships=[]
    for key,_,edge in proposals:
        if key and len(blocked[key])>1:
            withheld["conflicting_repeated_record_values"]+=1
        else:
            relationships.append(edge)
    return {"observations":obs,"roles":roles,"relationships":relationships,"withheld":dict(withheld)}
