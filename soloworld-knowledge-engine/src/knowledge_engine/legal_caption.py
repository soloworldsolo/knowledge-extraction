"""Opt-in literal court-caption observations, never accepted graph assertions."""

import re
from hashlib import sha256

from .atomic_literal import LEGAL_NONNAME
from .evidence_wire import canonical_sha256
from .extraction_anchors import exact_match

SCHEMA = "swi.legal-caption-relationships.v1"
# Keep all layout joins bounded, in-page and unambiguous. Only a printed
# named high-court heading and explicit CORAM/name line are admitted; dates
# and blank lines are the only intervening material.
_INDENT = r"[ \t]{0,256}+"
_SPACE = r"[ \t]{1,8}+"
_WORD = r"(?:[A-Z]{2,48}|[A-Z][a-z]{1,47}|[A-Z](?=['’]))(?:[-'’][A-Z]?[A-Za-z]{1,32}){0,2}"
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
# As in printed witness names, a terminal possessive is ambiguous:
# withhold rather than manufacturing a trimmed name. An internal
# apostrophe (O'Connor, D’Silva) is not a possessive suffix.
_POSSESSIVE = re.compile(r"['’]s(?=[ \t]|$)")
_GENERIC_COURT = re.compile(
    r"THE[ \t]+(?:(?:THIS|SAID|AFOREMENTIONED|HON(?:['’]?BLE|OU?RABLE|\.?))"
    r"(?:[ \t]+THE)?[ \t]+)+HIGH[ \t]+COURT"
)
# Reuse the existing legal lexical abstention rather than its different
# name-token grammar (native caption names can contain compact initials).
# These additional role words are not person names in a caption either.
_DESIGNATION = re.compile(
    r"(?i)\b(?:lawyer|attorney|barrister|solicitor|counsellor|counselor|"
    r"amicus|legal[ \t]+aid)\b"
)


def _invalid_name(value):
    return bool(len(value) > 100 or _NONNAME.search(value)
                or LEGAL_NONNAME.search(value) or _DESIGNATION.search(value)
                or _POSSESSIVE.search(value))



# A printed counsel listing is a relation to the printed PARTY ROLE only.
# It has no independently selected canonical proceeding identity. Limit
# admission to complete singular roles and a recognized adjacent
# designation/secondary-counsel line (which is context, never another
# person candidate). Do not rejoin a possibly wrapped name.
_COUNSEL = re.compile(
    r"(?m)^" + _INDENT + r"(?P<cue>For" + _SPACE
    + r"(?P<party>Appellant|Respondent)" + _INDENT + r":)"
    + _INDENT + r"(?i:Mr|Mrs|Ms|Dr)\.[ \t]{0,8}+" + _NAME + _INDENT + r"\r?$"
)
_COUNSEL_CONTEXT = re.compile(
    r"[ \t]{1,256}+"
    r"(?:(?i:Senior Advocate|Government Advocate(?: \(Crl\. Side\))?"
    r"|Additional Government Advocate|Public Prosecutor|Special Public Prosecutor"
    r"|Legal Aid Advocate)|for[ \t]{1,8}+[A-Z][A-Za-z.'’ -]{1,94})"
    + _INDENT
)


_CASE_HEADING = re.compile(
    r"(?i)(?:Crl\.?[ \t]{0,8}A\.?[ \t]{0,8}(?:\(MD\))?|Criminal Appeal|Case)"
    r"[ \t]{1,8}Nos?\.?[ \t]{1,8}[0-9]{1,9}"
    r"(?:[ \t,]{1,8}(?:and[ \t]{1,8})?[0-9]{1,9}){0,4}"
    r"[ \t]{0,8}(?:/|of[ \t]{1,8})[ \t]{0,8}[0-9]{4}"
)
_JUDGMENT_HEADING = re.compile(r"(?:COMMON[ \t]+)?JUDGMENT")


def _coram_boundary(text, end):
    """Do not treat a PDF line end as proof that a printed name is complete."""
    for line in text[end:].splitlines():
        line = line.strip()
        if not line:
            continue
        # Require an explicit new caption/case heading or the page end.
        # A plausible wrapped surname, role continuation or arbitrary prose
        # must not become evidence of a shorter judge name.
        return bool(_CASE_HEADING.fullmatch(line) or _JUDGMENT_HEADING.fullmatch(line)
                    or _COUNSEL.fullmatch(line))
    return True


def _counsel_bounds(text, match):
    """Return end after recognized adjacent printed context or abstain."""
    cursor = match.end()
    end = None
    # At most two continuation lines: designation and/or explicit secondary
    # counsel context. If more such lines follow, withhold rather than chop.
    for _ in range(3):
        if cursor >= len(text) or text[cursor] != "\n":
            break
        start = cursor + 1
        stop = text.find("\n", start)
        if stop < 0:
            stop = len(text)
        line = text[start:stop].removesuffix("\r")
        if _COUNSEL_CONTEXT.fullmatch(line) is None:
            break
        if _ == 2:
            return None
        end = start + len(line.rstrip(" \t"))
        cursor = stop
    return end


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


def _row(binding, page, match, relation, object_group, object_type, quote_start, quote_end, *, scope_missing):
    text = page["text"]
    if (quote_end - quote_start > 2048
            or exact_match(text, text[quote_start:quote_end]) != (quote_start, quote_end)):
        return None
    subject = {"type": "PERSON", **_span(text, *match.span("name"))}
    target = {"type": object_type, **_span(text, *match.span(object_group))}
    quote = _span(text, quote_start, quote_end)
    cue = _span(text, *match.span("cue"))
    identity = canonical_sha256([SCHEMA, binding, page["physical_page"],
                                 page["text_sha256"], relation, subject, target, quote, cue])
    return {
        **binding, "id": identity, "relation": relation,
        "subject": subject, "object": target, "evidence": quote, "cue": cue,
        "physical_page": page["physical_page"], "text_sha256": page["text_sha256"],
        "source_attribution": "judgment_caption_explicit_role", "scope": None,
        "scope_missing": scope_missing,
        "offset_basis": "unicode_codepoint_v1", "status": "provisional",
        "fact_validation_status": "not_verified", "identity_scope": None,
        "context_binding": None, "approved": False, "eligible_for_consolidation": False,
    }


def _counsel_rows(binding, page):
    text = page["text"]
    matches = list(_COUNSEL.finditer(text))
    if len(matches) > 16:
        return []
    groups = []
    for m in matches:
        if _invalid_name(m["name"]):
            continue
        end = _counsel_bounds(text, m)
        if end is None:
            continue
        start = m.start("cue")
        # Separate nonadjacent caption listings, even when the same counsel
        # or party role is printed on the page for another proceeding.
        if groups:
            gap = text[groups[-1][-1][2]:start]
            if 0 < gap.count("\n") <= 2 and len(gap) <= 1024 and not gap.strip():
                groups[-1].append((m, start, end))
                continue
        groups.append([(m, start, end)])
    rows = []
    for group in groups:
        # Reuse one contiguous printed block for directly adjacent distinct
        # role cues. A multi-listing or duplicate-role block is ambiguous
        # without actual proceeding scope and therefore withheld.
        if len(group) > 2 or len({m["party"] for m, _, _ in group}) != len(group):
            continue
        for m, _, _ in group:
            row = _row(binding, page, m, "LISTED_COUNSEL_FOR", "party",
                       "PROCEEDING_PARTY", group[0][1], group[-1][2], scope_missing=True)
            if row is not None:
                rows.append(row)
    return rows

def observations(binding, eligible):
    """Only the existing atomic-discovery validated page roster is supplied here."""
    rows = []
    for page in eligible.values():
        text = page["text"]
        matches = list(_CAPTION.finditer(text))
        # A repeated/ambiguous caption is not silently turned into a relation.
        if len(matches) == 1:
            m = matches[0]
            if (not _invalid_name(m["name"]) and not _GENERIC_COURT.fullmatch(m["court"])
                    and _coram_boundary(text, m.end())):
                row = _row(binding, page, m, "NAMED_IN_CORAM_OF", "court", "COURT",
                           m.start("heading"), m.end("name"), scope_missing=False)
                if row is not None:
                    rows.append(row)
        rows.extend(_counsel_rows(binding, page))
    return {"schema": SCHEMA, "observations": rows}
