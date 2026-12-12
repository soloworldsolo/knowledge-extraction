"""Research-only exact expression comparator. No extraction-worker integration."""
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
