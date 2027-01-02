"""Opt-in literal court-caption/witness observations, never accepted graph assertions."""

import re
from hashlib import sha256

from .atomic_literal import LEGAL_NONNAME, printed_witness_name_matches, valid_text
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
# Structural cardinality is independent of the accepted name/layout.
# A second incomplete or unsupported court/CORAM caption must not make
# the first successful regex match appear to be the only printed cue.
_COURT_HEADING_CUE = re.compile(
    r"(?mi)^" + _INDENT + r"BEFORE[ \t]{1,256}+(?:[^\r\n]{1,128}[ \t]{1,256}+)?"
    r"HIGH[ \t]{1,256}+COURT" + _INDENT + r":?" + _INDENT + r"\r?$"
)
_CORAM_CUE = re.compile(
    r"(?mi)^" + _INDENT + r"CORAM" + _INDENT + r":?" + _INDENT + r"\r?$"
)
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
_POSSESSIVE = re.compile(r"['’]s(?=[ \t]|$)", re.I)
_GENERIC_COURT = re.compile(
    r"THE[ \t]+(?:(?:THIS|SAID|AFOREMENTIONED|HON(?:['’]?BLE|OU?RABLE|\.?))"
    r"(?:[ \t]+THE)?[ \t]+)+HIGH[ \t]+COURT"
)
# Reuse the existing literal ambiguity and legal lexical abstention rather
# than its different name-token grammar (caption names can contain compact
# initials). Do not reinterpret an ambiguous or multi-person printed value.
# These additional role words are not person names in a caption either.
_DESIGNATION = re.compile(
    r"(?i)\b(?:lawyer|attorney|barrister|solicitor|counsellor|counselor|"
    r"amicus|legal[ \t]+aid)\b"
)


def _invalid_name(value):
    return bool(not valid_text(value, "person") or _NONNAME.search(value)
                or LEGAL_NONNAME.search(value) or _DESIGNATION.search(value)
                or _POSSESSIVE.search(value))



# A printed counsel listing is a relation to the printed PARTY ROLE only.
# It has no independently selected canonical proceeding identity. Limit
# admission to complete singular roles and a recognized adjacent
# designation/secondary-counsel line (which is context, never another
# person candidate). Do not rejoin a possibly wrapped name.
_COUNSEL_CUE_PATTERN = (r"(?m)^" + _INDENT + r"(?P<cue>For" + _SPACE
                        + r"(?P<party>Appellant|Respondent)" + _INDENT + r":)")
_COUNSEL_CUE = re.compile(_COUNSEL_CUE_PATTERN)
_COUNSEL = re.compile(
    _COUNSEL_CUE_PATTERN + _INDENT + r"(?i:Mr|Mrs|Ms|Dr)\.[ \t]{0,8}+"
    + _NAME + _INDENT + r"\r?$"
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


# Recognize the printed court portal footer only as a complete structural
# separator, never as counsel text. An underscore line or arbitrary URL
# by itself is not a supported boundary.
_COUNSEL_PAGE_FOOTER = re.compile(
    r"[ \t]{0,256}_{3,64}[ \t]*\r?\n"
    r"[ \t]{0,256}Page [0-9]{1,5} of [0-9]{1,5}[ \t]*\r?\n"
    r"https://www\.mhc\.tn\.gov\.in/judis[ \t]+"
    r"\([ \t]*Uploaded on:[ \t]*[0-9/]{8,10}[ \t]+"
    r"[0-9:]{5,8}[ \t]+(?:AM|PM)[ \t]*\)[ \t]*\r?(?:\n|$)", re.I
)


def _counsel_bounds(text, cue):
    """Extent, completeness and next unseparated role cue."""
    cursor = text.find("\n", cue.end())
    if cursor < 0:
        cursor = len(text)
    end = cue.end() + len(text[cue.end():cursor].rstrip(" \t\r"))
    count = 0
    # Only consecutive supported context lines may become evidence. Scan
    # beyond them to prove a safe boundary. Unknown material invalidates
    # this listing and does not separate adjacent roles into new blocks.
    unsupported = False
    blank = False
    next_role = None
    while cursor < len(text):
        start = cursor + 1
        stop = text.find("\n", start)
        if stop < 0:
            stop = len(text)
        line = text[start:stop].removesuffix("\r")
        stripped = line.strip()
        if _COUNSEL_CUE.match(text, start):
            next_role = start
            break
        if (_CASE_HEADING.fullmatch(stripped) or _JUDGMENT_HEADING.fullmatch(stripped)
                or _COUNSEL_PAGE_FOOTER.match(text, start)):
            break
        if not stripped:
            blank = True
        elif not blank and not unsupported and _COUNSEL_CONTEXT.fullmatch(line):
            count += 1
            end = start + len(line.rstrip(" \t"))
        else:
            unsupported = True
        cursor = stop
    return end, 1 <= count <= 2 and not unsupported, next_role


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


def _row(binding, page, match, relation, object_group, object_type, quote_start, quote_end, *, scope_missing,
         source_attribution="judgment_caption_explicit_role", cue_group="cue",
         subject_group="name", subject_type="PERSON"):
    text = page["text"]
    if (quote_end - quote_start > 2048
            or exact_match(text, text[quote_start:quote_end]) != (quote_start, quote_end)):
        return None
    subject = {"type": subject_type, **_span(text, *match.span(subject_group))}
    target = {"type": object_type, **_span(text, *match.span(object_group))}
    quote = _span(text, quote_start, quote_end)
    cue = _span(text, *match.span(cue_group))
    identity = canonical_sha256([SCHEMA, binding, page["physical_page"],
                                 page["text_sha256"], relation, subject, target, quote, cue])
    return {
        **binding, "id": identity, "relation": relation,
        "subject": subject, "object": target, "evidence": quote, "cue": cue,
        "physical_page": page["physical_page"], "text_sha256": page["text_sha256"],
        "source_attribution": source_attribution, "scope": None,
        "scope_missing": scope_missing,
        "offset_basis": "unicode_codepoint_v1", "status": "provisional",
        "fact_validation_status": "not_verified", "identity_scope": None,
        "context_binding": None, "approved": False, "eligible_for_consolidation": False,
    }


def _counsel_rows(binding, page):
    text = page["text"]
    # Discover all explicit role cues before deciding whether a person
    # name or continuation is valid. Dropping an incomplete adjacent cue
    # would falsely make a duplicate or ambiguous block look unique.
    cues = list(_COUNSEL_CUE.finditer(text))
    if len(cues) > 16:
        return []
    groups = []
    for cue in cues:
        m = _COUNSEL.match(text, cue.start())
        end, complete, next_role = _counsel_bounds(text, cue)
        if m is None or _invalid_name(m["name"]) or not complete:
            m = None
        start = cue.start("cue")
        entry = (cue, m, start, end, next_role)
        # Do not join across nonadjacent or unrelated proceeding text.
        if groups and groups[-1][-1][4] == cue.start():
            gap = text[groups[-1][-1][3]:start]
            if not (0 < gap.count("\n") <= 2 and len(gap) <= 1024 and not gap.strip()):
                # An unsupported or excessive gap is not a legitimate
                # case separator; keep both roles in the withheld block.
                entry = (cue, None, start, end, next_role)
            groups[-1].append(entry)
            continue
        groups.append([entry])
    rows = []
    for group in groups:
        # Every adjacent cue must be complete and unique in role. An
        # incomplete, duplicate or larger block is ambiguous as a whole.
        if (len(group) > 2 or any(m is None for _, m, _, _, _ in group)
                or len({cue["party"] for cue, _, _, _, _ in group}) != len(group)):
            continue
        for _, m, _, _, _ in group:
            row = _row(binding, page, m, "LISTED_COUNSEL_FOR", "party",
                       "PROCEEDING_PARTY", group[0][2], group[-1][3], scope_missing=True)
            if row is not None:
                rows.append(row)
    return rows


def _witness_rows(binding, page):
    # Only an already admitted literal pairing identifies a printed witness
    # designation. Never infer a speaker, title, proceeding or judicial fact.
    matches = list(printed_witness_name_matches(page["text"]))
    groups = {}
    for match in matches:
        number = int(re.search(r"[0-9]+$", match["marker"])[0])
        groups.setdefault(number, []).append(match)
    for group in groups.values():
        # Different printed names for the same number on one physical page
        # are ambiguous, not evidence that these names are equivalent.
        if len({m["name"] for m in group}) != 1:
            continue
        for m in group:
            row = _row(binding, page, m, "DESIGNATED_AS", "marker",
                       "WITNESS_DESIGNATION", *m.span(), scope_missing=True,
                       source_attribution="judgment_printed_witness_designation",
                       cue_group="marker")
            if row is not None:
                yield row


# Printed judgment reference only; the narrator is not inferred. The exact phrase is a
# literal relation, not proof that registration actually happened.
_FIR_EXHIBIT = re.compile(
    r"(?i)\b(?P<cue>registered)[ \t]+(?P<exhibit>Ex\.P-?[0-9]{1,4})[ \t]+"
    r"First[ \t]*+(?:\r?\n[ \t]*+){0,2}Information[ \t]+Report[ \t]+in[ \t]+"
    r"(?P<crime>Crime[ \t]+No\.?[ \t]*[0-9]{1,8}/[0-9]{4})(?![\w/-]|\.\d)"
)
_FIR_AMBIGUOUS = re.compile(
    r"(?i)\b(?:not|no|nor|never|cannot|without|if|whether|would|could|should|might|"
    r"denied|disputed|disputes|alleged|claimed|instead|purported|hypothetical|\w+n['’]t)\b"
)


def _fir_exhibit_rows(binding, page):
    text = page["text"]
    matches = list(_FIR_EXHIBIT.finditer(text))
    if len(matches) > 16:
        return
    exhibits, crimes = {}, {}
    for m in matches:
        exhibit = re.sub(r"[-\s]", "", m["exhibit"]).casefold()
        crime = re.sub(r"[.\s]", "", m["crime"]).casefold()
        exhibits.setdefault(exhibit, []).append(m)
        crimes.setdefault(crime, []).append(m)
    for m in matches:
        exhibit = re.sub(r"[-\s]", "", m["exhibit"]).casefold()
        crime = re.sub(r"[.\s]", "", m["crime"]).casefold()
        # Withhold duplicate/conflicting pairings and nearby uncertainty;
        # never borrow certainty or context from a second page. Context
        # is a conservative rejection check, not an enlarged evidence span.
        if len(exhibits[exhibit]) != 1 or len(crimes[crime]) != 1:
            continue
        before = text[max(0, m.start()-160):m.start()]
        after = text[m.end():min(len(text), m.end()+80)]
        if _FIR_AMBIGUOUS.search(before) or _FIR_AMBIGUOUS.search(after):
            continue
        row = _row(binding, page, m, "FIR_EXHIBIT_REFERENCES_CRIME", "crime",
                   "CRIME_REFERENCE", *m.span(), scope_missing=True,
                   subject_group="exhibit", subject_type="EXHIBIT",
                   source_attribution="judgment_printed_fir_exhibit_reference")
        if row is not None:
            yield row


def _caption_rows(binding, page):
    text = page["text"]
    matches = list(_CAPTION.finditer(text))
    # A repeated/ambiguous caption is not silently turned into a relation.
    if (len(matches) == 1
            and sum(1 for _ in _COURT_HEADING_CUE.finditer(text)) == 1
            and sum(1 for _ in _CORAM_CUE.finditer(text)) == 1):
        m = matches[0]
        if (not _invalid_name(m["name"]) and not _GENERIC_COURT.fullmatch(m["court"])
                and _coram_boundary(text, m.end())):
            row = _row(binding, page, m, "NAMED_IN_CORAM_OF", "court", "COURT",
                       m.start("heading"), m.end("name"), scope_missing=False)
            if row is not None:
                yield row


def printed_role_literals(binding, page):
    """Project existing exact caption/name observations as literal slots only."""
    for role, rows in (("judge", _caption_rows(binding, page)),
                       ("advocate", _counsel_rows(binding, page))):
        for row in rows:
            name, quote = row["subject"], row["evidence"]
            yield ("person", name["char_start"], name["char_end"],
                   "ke013.printed_" + role + "_slot",
                   (quote["char_start"], quote["char_end"]), None)


def observations(binding, eligible):
    """Only the existing atomic-discovery validated page roster is supplied here."""
    rows = []
    for page in eligible.values():
        rows.extend(_caption_rows(binding, page))
        rows.extend(_counsel_rows(binding, page))
        rows.extend(_witness_rows(binding, page))
        rows.extend(_fir_exhibit_rows(binding, page))
    return {"schema": SCHEMA, "observations": rows}
