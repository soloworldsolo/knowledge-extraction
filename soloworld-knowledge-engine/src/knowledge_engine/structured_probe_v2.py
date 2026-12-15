"""Research-only exact expression comparator. No extraction-worker integration."""
from bisect import bisect_right
from datetime import date
from hashlib import sha256
import re

from . import structured_probe as v1

H = r"[ \t]"
P, S = H + "*", H + "+"
START = r"(?<![\w.])"
END = r"(?![\w/-]|\.[\w]|[ \t]*\([\w])"
YEAR = r"\d{4}"
DATE_NUMERIC = r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})"
MONTHS = {**v1.MONTH, "ஜனவரி":1, "பிப்ரவரி":2, "மார்ச்":3, "ஏப்ரல்":4,
          "மே":5, "ஜூன்":6, "ஜூலை":7, "ஆகஸ்ட்":8, "செப்டம்பர்":9,
          "அக்டோபர்":10, "நவம்பர்":11, "டிசம்பர்":12}
MON = "(?:" + "|".join(re.escape(m) for m in sorted(MONTHS, key=len, reverse=True)) + ")"
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
DATE_WORD = (DAY + S + r"(?:day" + S + r"of" + S + r")?" + MON + r"\.?(?:" + S + r"|," + P + r")" + YEAR
             + "|" + MON + r"\.?" + S + DAY + r",?" + S + YEAR)
DATE_LABEL = (r"\b(?:date(?:d)?|pronounced" + S + r"on|signed" + S + r"on|issued" + S + r"on|"
              r"decided" + S + r"on|filed" + S + r"on|received" + S + r"on|heard" + S + r"on|"
              r"delivered" + S + r"on|order" + S + r"dated|as" + S + r"on|on|from|until|by)\b"
              r"|(?<!\w)(?:தேதி|நாள்|அன்று)(?!\w)")

ORDINAL = r"\d{1,2}(?:st|nd|rd|th)"
ORDINAL_WORD = ORDINAL + S + MON + r"\.?" + r"(?:" + S + r"|," + P + r")" + YEAR
POSTFIX_DATE = r"(?:" + DATE_NUMERIC + r"|" + DATE_WORD + r")(?=" + S + r"அன்று(?:\s|[\W]|$))"
DATE = (r"(?P<value>(?:(?:" + DATE_LABEL + r")" + P + r"(?:[:=]" + P + r")?"
        + r"(?P<labelled>" + DATE_NUMERIC + r"|" + DATE_WORD + r")|"
        + START + r"(?:" + ORDINAL_WORD + r"|" + POSTFIX_DATE + r")))" + END)


CASE_KIND = (
    r"(?:Spl\." + P + r")?(?:C" + P + r"\." + P + r"C\.?|S" + P + r"\." + P + r"C\.?|"
    r"Crl\.?" + P + r"(?:A\.?|R\.?" + P + r"C\.?|R\.?" + P + r"P\.?|"
    r"O\.?" + P + r"P\.?|M\.?" + P + r"P\.?|Rev\.?|P\.?)|"
    r"W\.?" + P + r"(?:P\.?|A\.?)|C\.?" + P + r"M\.?" + P + r"A\.?|"
    r"O\.?" + P + r"S\.?|S\.?" + P + r"A\.?|A\.?" + P + r"S\.?|"
    r"(?:Civil|Criminal)" + S + r"(?:Appeal|Revision|Petition)|Writ" + S + r"Petition|"
    r"(?:(?:Trial|Appeal|Previous|Prior)" + S + r")?Case" + S + r"(?:No\.?|Number)|"
    r"(?:வழக்கு|மேல்முறையீடு|மனு)" + S + r"எண்)"
)
CASE_LOCATION = r"(?:\(" + P + r"(?:MD|Madurai)" + P + r"\)" + P + r")?"
CASE_NO = r"(?:Nos?\.?" + P + r")?[:#]?" + P
NUM_YEAR = r"\d{1,9}" + P + r"(?:/|of" + S + r")" + P + YEAR

CASE_LINK = P + r"(?:," + P + r"|(?:and|&|மற்றும்)" + S + r")"
CASE_GROUP_LABEL = CASE_KIND + P + CASE_LOCATION + r"Nos\.?" + P
CASE_GROUP = CASE_GROUP_LABEL + r"(?:\d{1,9}" + CASE_LINK + r"){1,8}" + NUM_YEAR
CASE_GROUP_YEAR = CASE_GROUP_LABEL + NUM_YEAR + r"(?:" + CASE_LINK + NUM_YEAR + r"){1,8}"
CASE = (START + r"(?P<value>(?:" + CASE_GROUP_YEAR + r"|" + CASE_GROUP + r"|"
        + CASE_KIND + P + CASE_LOCATION + CASE_NO + NUM_YEAR + r"))" + END)


UNIT = (
    r"(?:kgs?|k\." + P + r"gs?\.?|kgf|grams?|gms?\.?|g|mg|kilograms?|"
    r"tonnes?|tons?|bags|lit(?:re|er)s?|ltrs?\.?|ml|millilit(?:re|er)s?|met(?:re|er)s?|"
    r"m|cm|mm|km|sq\." + P + r"m|sq" + S + r"m|m²|m³|boxes|items|copies|"
    r"pieces|pcs\\.?|nos\\.?|numbers?|sets|units|rolls|packets|bundles|samples|"
    r"persons|people|workers|employees|days?|months?|years?|hours?|"
    r"நபர்கள்|பணியாளர்கள்|நாட்கள்|மாதங்கள்|ஆண்டுகள்|"
    r"கிலோ(?:கிராம்)?|கிராம்|மில்லிகிராம்|லிட்டர்(?:கள்)?|மீட்டர்(?:கள்)?|"
    r"மில்லிமீட்டர்|பெட்டிகள்|பிரதிகள்)"
)
SHORT_UNIT = r"(?:kgf|kgs?|g|mg|ml|cm|mm|km|m²|m³)"
NUM = r"(?:\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
CARDINAL = (r"(?:one|two|three|four|five|six|seven|eight|nine|ten|"
            r"ஒரு|ஒன்று|இரண்டு|மூன்று|நான்கு|ஐந்து|ஆறு|ஏழு|எட்டு|ஒன்பது|பத்து)")
MATERIAL = r"(?:white|black|red|blue|green|khaki|colou?red|plastic|paper|cloth|polythene|metal|gunny)"
OBJECT = r"(?:bags?|covers?|boxes|containers?|pouches?|envelopes?|packets?)"
MODIFIED_UNIT = r"(?:(?:numbers?" + S + r"of" + S + r")?(?:" + MATERIAL + S + r"){1,4}" + OBJECT + r")"
QUANTITY = (r"(?<![\w,.+\-])(?P<value>(?:" + NUM + r"|" + CARDINAL + r")"
            + S + r"(?:" + MODIFIED_UNIT + r"|" + UNIT + r")|" + NUM + SHORT_UNIT
            + r")(?![\w/-]|\.\d|[ \t]+\d)")

EXHIBIT_BODY = (r"(?:(?:Ex(?:hibit)?\.?" + P + r"[PDC]\.?" + P + r"[-:]?" + P
                + r")|(?:M" + P + r"\." + P + r"O\.?" + P + r"-?" + P
                + r"|MO" + P + r"-" + P + r")|(?:(?:ஆவண|சான்று)" + S
                + r"எண்" + P + r"[:#]?" + P + r"))\d{1,5}(?:\([a-z0-9]{1,6}\))?")
EXHIBIT = (START + r"(?P<value>" + EXHIBIT_BODY + r"(?:" + S + r"(?:to|முதல்)" + S
           + EXHIBIT_BODY + r")?)" + END)


SECTION_LABEL = r"(?:Sections?|Secs?\.|பிரிவு(?:கள்)?)"
SECTION_NUMBER = r"\d{1,4}[A-Z]?(?:\([A-Za-z0-9]{1,6}\)){0,4}"
SECTION_REF = r"(?:" + SECTION_LABEL + S + r")?" + SECTION_NUMBER
JOIN = (r"(?:" + P + r"," + P + r"|" + P + r"[,;]?" + S
        + r"(?:and|or|to|read" + S + r"with|r/w|r\.w\.|மற்றும்|உடன்)" + S + r")")
ACT_NAME = r"(?:(?:the|The)" + S + r")?(?:[A-Za-z][A-Za-z'’\-]*" + S + r"){0,11}(?:Act|Code)(?:" + P + r"," + P + YEAR + r")?"

ACT_SHORT = r"(?:BNS|BNSS|BSA|IPC|Cr\.?P\.?C\.?|CPC|PMLA|NDPS|POCSO|IT Act)"
STATUTE = (START + r"(?P<value>" + SECTION_LABEL + S + SECTION_NUMBER
           + r"(?:" + JOIN + SECTION_REF + r"){0,12}(?:" + S + r"(?:(?:of|under)" + S
           + r"(?:" + ACT_NAME + r"|" + ACT_SHORT + r")|" + ACT_SHORT + r"))?)" + END)


PATTERNS = {
    **v1.PATTERNS,
    **{k: re.compile(p, re.IGNORECASE) for k, p in {
        "case_number": CASE, "date": DATE, "quantity": QUANTITY,
        "exhibit_document": EXHIBIT, "act_section": STATUTE,
    }.items()},
}

def _normalize_date(literal):
    tok = v1.ascii_digits(literal).lower()
    if re.fullmatch(DATE_NUMERIC, tok):
        return v1.normalized("date", tok)
    tokens = [t for t in re.sub(r"[,\.]", " ", tok).split() if t not in {"day", "of"}]
    try:
        left, right, year = tokens
        if left in MONTHS:
            left, right = right, left
        day = int(re.sub(r"(st|nd|rd|th)$", "", left))
        return date(int(year), MONTHS[right], day).isoformat(), "literal"
    except (ValueError, KeyError, OverflowError):
        return None, "invalid"


def mentions(page):
    document, revision, text = (page[key] for key in ("document_id", "revision_id", "text"))
    physical_page = page["physical_page"]
    if (type(text) is not str or not 0 <= len(text) <= 256_000
            or type(document) is not str or v1.HASH.fullmatch(document) is None
            or type(revision) is not str or v1.HASH.fullmatch(revision) is None
            or type(physical_page) is not int or physical_page <= 0):
        raise ValueError("Unverified or oversized comparison page")
    digest = sha256(text.encode("utf-8")).hexdigest()
    if page["text_sha256"] != digest:
        raise ValueError("Unverified or oversized comparison page")
    out = []
    for kind, pattern in PATTERNS.items():
        for hit in pattern.finditer(text):
            start, end = hit.span("value")
            if kind == "date" and hit.group("labelled") is not None:
                start, end = hit.span("labelled")
            literal = text[start:end]
            value, state = _normalize_date(literal) if kind == "date" else v1.normalized(kind, literal)
            out.append({
                "category": kind, "literal": literal, "exact_quote": text[hit.start():hit.end()],
                "char_start": start, "char_end": end, "quote_start": hit.start(), "quote_end": hit.end(),
                "offset_basis": "unicode_codepoint_v1", "normalized": value, "status": state,
                "document_id": document, "revision_id": revision, "physical_page": physical_page,
                "text_sha256": digest, "extractor": "structured_probe_v2",
            })
    return sorted(out, key=lambda m: (m["char_start"], m["char_end"], m["category"]))


def bilingual_mentions(page, *, expected_binding):
    """Opt-in offline extension; legacy mentions() and the FIR/CNR sidecar are unchanged.

    expected_binding must come from an independently validated evidence receipt.
    No inferred owners, case relationships or approve/publish capabilities.
    """
    return _bilingual_and_base(page, expected_binding=expected_binding)[0]


def _maximal_spans(rows):
    """Return boundary pairs not strictly nested in another pair in this category."""
    if len(rows) <= 1:
        return {(row["char_start"], row["char_end"]) for row in rows}
    ordered = sorted((row["char_start"], -row["char_end"]) for row in rows)
    largest_end = -1  # Emitted offsets are nonnegative.
    result = set()
    for start, negative_end in ordered:
        end = -negative_end
        if end > largest_end:
            result.add((start, end))
            largest_end = end
    return result


def _containment_lookup(rows):
    """Snapshot exact boundaries for queries against other categories."""
    ordered = sorted((row["char_start"], row["char_end"]) for row in rows)
    starts, maximum_ends = [], []
    largest_end = -1
    for start, end in ordered:
        starts.append(start)
        largest_end = max(largest_end, end)
        maximum_ends.append(largest_end)

    def contains(start, end):
        index = bisect_right(starts, start) - 1
        return index >= 0 and end <= maximum_ends[index]

    return contains


def _bilingual_and_base(page, *, expected_binding):
    """Return the bilingual view and the same validated comparator scan."""
    from . import structured_bilingual_rules as b

    binding=(page["document_id"],page["revision_id"],page["physical_page"],page["text_sha256"])
    if (type(expected_binding) is not tuple or len(expected_binding)!=4 or
            type(expected_binding[2]) is not int or binding!=expected_binding):
        raise ValueError("KE-012 source binding mismatch")
    incumbent=mentions(page)  # Mandatory baseline digest, ID, size and page checks.
    source=page["text"]
    status=page.get("extraction_status")
    if status not in {"partial","extracted_unverified","empty"} or (status=="empty" and source.strip()):
        raise ValueError("KE-012 invalid physical evidence status")
    emitted=[]
    def emit(kind, start, end, quote_start, quote_end, value, rule, role=None):
        assert 0<=quote_start<=start<end<=quote_end<=len(source)
        emitted.append(dict(category=kind,literal=source[start:end],exact_quote=source[quote_start:quote_end],
            char_start=start,char_end=end,quote_start=quote_start,quote_end=quote_end,
            offset_basis="unicode_codepoint_v1",normalized=value,status="unresolved",
            document_id=binding[0],revision_id=binding[1],physical_page=binding[2],text_sha256=binding[3],
            extractor=b.VERSION,rule_id=rule,printed_case_role=role,source_evidence_status=status,
            ownership_asserted=False,approved=False,eligible_for_consolidation=False))
    if status=="empty":
        return [], incumbent
    for m in incumbent:
        k=m["category"]
        if k in {"fir_crime","cnr"}:
            # Keep the previously qualified byte-exact boundaries and normalization.
            emit(k,m["char_start"],m["char_end"],m["quote_start"],m["quote_end"],m["normalized"],"ke003-v1."+k)
    for name,p in b.RULES.items():
        for hit in p.finditer(source):
            a,z=hit.span("value"); kind=name; literal=hit["value"]; role=None
            normalized=None
            if name=="literal_case":
                kind,role=b.CASE_ROLES.get((hit["cue"] or "").lower(),("case_identifier",None))
            elif name=="money":
                normalized=b.normalize_money(literal)
            elif name in {"time_label","time_marker"}:
                kind="time"
                components=re.findall(r"\d+",b.v1.ascii_digits(literal))
                if (int(components[0])>23 or int(components[1])>59 or
                        (len(components)==3 and int(components[2])>59)):
                    continue
                normalized=b.normalize_time(literal)
            elif name in {"tamil_date_long","labelled_date"}:
                kind="date"
                normalized,state=((b.normalize_tamil_long(literal), "invalid") if name=="tamil_date_long"
                                  else _normalize_date(literal))
                if normalized is None and state=="invalid":
                    continue
            elif name=="quantity_extra":
                kind="quantity"
            elif name=="section_tamil":
                kind="act_section"
            elif name=="exhibit_tamil":
                kind="exhibit_document"
            if name=="department":
                z=a+len(literal.rstrip())
            emit(kind,a,z,hit.start(),hit.end(),normalized,"ke012."+name,role)
    # Retain proven V2 grammars where valid; add typed case *forms*, never infer
    # which case is current just because its identifier appears next to a person.
    for m in incumbent:
        k=m["category"]; lit=m["literal"]; norm=m["normalized"]; role=None
        if k not in {"case_number","date","quantity","act_section","exhibit_document","vehicle_id"}:
            continue
        if k=="case_number":
            cue=re.match(r"(?:previous|prior|trial|appeal)\b",lit,re.I)
            k,role=b.CASE_ROLES.get(cue.group().lower() if cue else "",("case_identifier",None))
        elif k=="vehicle_id":
            k="property_identifier"
        elif k=="date":
            if m["status"]=="invalid":
                continue
        elif k=="quantity":
            # Non-physical broad periods/people previously regressed on archived prose.
            if re.search(r"(?:days?|months?|years?|hours?|persons|people|numbers?|நாட்கள்|மாதங்கள்|ஆண்டுகள்|நபர்கள்|பணியாளர்கள்)$",lit,re.I):
                continue
        emit(k,m["char_start"],m["char_end"],m["quote_start"],m["quote_end"],norm,"ke003-v2."+m["category"],role)
    # Prefer the earliest extension and the longer same-category span. Exact
    # occurrences at different locations, including repeated rows, stay distinct.
    chosen=[]
    all_id={"fir_crime","cnr","current_case","prior_case","case_identifier","government_order",
            "survey_number","property_identifier","tender_contract","exhibit_document"}
    kinds={k:[] for k in {r["category"] for r in emitted}}
    seen=set()
    for row in emitted:
        ident=(row["category"],row["char_start"],row["char_end"])
        if ident not in seen:
            kinds[row["category"]].append(row)
            seen.add(ident)
    in_scoped_case = _containment_lookup(
        row for row in emitted if row["category"] in {"current_case", "prior_case"}
    )
    for group in kinds.values():
        maximal = _maximal_spans(group)
        for row in group:
            a, z = row["char_start"], row["char_end"]
            if (a, z) not in maximal:
                continue
            if row["category"] == "case_identifier" and in_scoped_case(a, z):
                continue
            chosen.append(row)
    labelled_date_bridge=re.compile(r"^[ \t]*(?:[,;|][ \t]*)?(?:dated|தேதி|நாள்)[ \t]*[:=]?[ \t]*$", re.I)
    for row in chosen:
        if row["category"]!="date":
            continue
        for ref in chosen:
            if ref["category"]!="government_order" or not 0 < row["char_start"]-ref["char_end"]<=32:
                continue
            if labelled_date_bridge.fullmatch(source[ref["char_end"]:row["char_start"]]):
                row["printed_order_context"]=dict(char_start=ref["char_start"],char_end=ref["char_end"],
                                                literal=ref["literal"],meaning="same_row_explicit_dated_label")
                break
    in_identifier_or_money = _containment_lookup(
        row for row in chosen if row["category"] in all_id or row["category"] == "money"
    )
    return sorted([row for row in chosen if not (
                      row["category"] in {"date", "time", "quantity"}
                      and in_identifier_or_money(row["char_start"], row["char_end"])
                  )], key=lambda m: (m["char_start"], m["char_end"], m["category"])), incumbent
