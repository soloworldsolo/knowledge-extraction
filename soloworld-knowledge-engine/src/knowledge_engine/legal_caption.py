"""Opt-in literal court-caption observations, never accepted graph assertions."""

import re
from hashlib import sha256

from .evidence_wire import canonical_sha256
from .extraction_anchors import exact_match

SCHEMA = "swi.legal-caption-relationships.v1"
# Keep all layout joins bounded, in-page and unambiguous. Only a printed
# named high-court heading and explicit CORAM/name line are admitted; dates
# and blank lines are the only intervening material.
_INDENT = r"[ \t]{0,256}+"
_SPACE = r"[ \t]{1,8}+"
_WORD = r"(?:[A-Z]{2,48}|[A-Z][a-z]{1,47})(?:[-'’][A-Z]?[A-Za-z]{1,32}){0,2}"
_NAME = (r"(?P<name>(?:(?:[A-Z]\.[ \t]{0,3}+){1,4}" + _WORD
         + r"(?:[ \t]{1,3}+" + _WORD + r"){0,5}|" + _WORD
         + r"(?:[ \t]{1,3}+" + _WORD + r"){1,5}))")
_DATE = (r"(?:(?:JUDGMENT" + _SPACE + r")?(?:RESERVED|PRONOUNCED|DELIVERED)"
         + _SPACE + r"ON|DATED(?:" + _SPACE + r"ON)?)"
         + r"[ \t]{0,8}+:[ \t]{0,8}+[0-9]{1,4}[-./][0-9]{1,2}[-./][0-9]{2,4}")
_LINE = r"\r?\n"
_BLANK = _INDENT + _LINE
_DATE_LINE = _INDENT + _DATE + _INDENT + _LINE
_COURT = (r"(?P<court>THE" + _SPACE + r"[A-Z][A-Z &'.-]{0,94}[A-Z]"
          + _SPACE + r"HIGH" + _SPACE + r"COURT)")
_CAPTION = re.compile(
    r"(?m)^" + _INDENT + r"(?P<heading>BEFORE" + _SPACE + _COURT + r")"
    + _INDENT + _LINE + r"(?:" + _DATE_LINE + r"|" + _BLANK + r"){0,4}"
    + _INDENT + r"(?P<cue>CORAM)" + _INDENT + _LINE
    + r"(?:" + _BLANK + r"){0,2}" + _INDENT
    + r"(?i:THE" + _SPACE + r"HON['’]BLE" + _SPACE
    + r"(?:MR|MRS|MS)\.?[ \t]{0,8}+JUSTICE)" + _SPACE
    + _NAME + _INDENT + r"\r?$"
)
_NONNAME = re.compile(
    r"(?i)\b(?:and|the|unknown|unnamed|anonymous|vacant|absent|acting|"
    r"pending|unavailable|present|not|none|judge|justice|court|honourable|"
    r"honble|mr|mrs|ms|dr|bench|member)\b"
)
_GENERIC_COURT = re.compile(
    r"THE[ \t]+(?:THIS|SAID|HONOURABLE|HONBLE|AFOREMENTIONED)[ \t]+HIGH[ \t]+COURT"
)


def _span(text, start, end):
    literal = text[start:end]
    return {
        "literal": literal,
        "char_start": start,
        "char_end": end,
        "utf8_start": len(text[:start].encode("utf-8")),
        "utf8_end": len(text[:end].encode("utf-8")),
        "sha256": sha256(literal.encode("utf-8")).hexdigest(),
    }


def observations(binding, eligible):
    """Only the existing atomic-discovery validated page roster is supplied here."""
    rows = []
    for page in eligible.values():
        text = page["text"]
        matches = list(_CAPTION.finditer(text))
        # A repeated/ambiguous caption is not silently turned into a relation.
        if len(matches) != 1:
            continue
        m = matches[0]
        if (_NONNAME.search(m["name"]) or len(m["name"]) > 100
                or _GENERIC_COURT.fullmatch(m["court"])):
            continue
        start, end = m.start("heading"), m.end("name")
        if end - start > 2048 or exact_match(text, text[start:end]) != (start, end):
            continue
        subject = {"type": "PERSON", **_span(text, *m.span("name"))}
        target = {"type": "COURT", **_span(text, *m.span("court"))}
        quote = _span(text, start, end)
        cue = _span(text, *m.span("cue"))
        identity = canonical_sha256([SCHEMA, binding, page["physical_page"],
                                     page["text_sha256"], subject, target, quote, cue])
        rows.append({
            **binding, "id": identity, "relation": "NAMED_IN_CORAM_OF",
            "subject": subject, "object": target, "evidence": quote, "cue": cue,
            "physical_page": page["physical_page"], "text_sha256": page["text_sha256"],
            "source_attribution": "judgment_caption_explicit_role", "scope": None,
            "offset_basis": "unicode_codepoint_v1", "status": "provisional",
            "fact_validation_status": "not_verified", "identity_scope": None,
            "context_binding": None, "approved": False, "eligible_for_consolidation": False,
        })
    return {"schema": SCHEMA, "observations": rows}
