"""Literal attributes of a discovery quote, never verified factual assertions."""
from __future__ import annotations

import re


_FIELDS = {
    "name": "name", "person_name": "name", "organization_name": "name",
    "date": "date", "start_date": "start_date", "end_date": "end_date",
    "designation": "designation", "role": "designation", "party_role": "designation",
    "fir_number": "fir_number", "fir_identifier": "fir_number",
    "case_number": "case_number", "case_identifier": "case_number",
    "case_identifiers": "case_number",
    "identifier": "identifier", "identifiers": "identifier",
    "document_identifier": "identifier", "evidence_identifiers": "identifier",
}


def _attached(text: str, i: int) -> bool:
    if not 0 <= i < len(text):
        return False
    char = text[i]
    import unicodedata
    return char.isalnum() or unicodedata.category(char)[0] == "M" or char in "_/"


def literal_field_mentions(text, exact_quote, span, attributes):
    """Keep only bounded literal values inside the already unique physical quote.

    The model-supplied label is provisional, not a guarantee that an identifier
    really is a case/FIR or that a person held a role. Never infer ownership,
    normalize a value, disambiguate repetitions, or approve a fact here.
    """
    if not span or type(attributes) is not dict or type(exact_quote) is not str:
        return []
    left, right = span
    if not 0 <= left < right <= len(text) or text[left:right] != exact_quote:
        return []
    found = {}
    for key, label in _FIELDS.items():
        if key not in attributes:
            continue
        raw = attributes[key]
        values = raw if type(raw) is list else [raw]
        if len(values) > 8:
            continue
        for value in values:
            if (type(value) is not str or not 2 <= len(value) <= 192
                    or value != value.strip() or not any(c.isalnum() for c in value)
                    or any(ord(c) < 32 for c in value)):
                continue
            offsets = [m.start() for m in re.finditer(f"(?={re.escape(value)})", exact_quote)]
            if len(offsets) != 1:
                continue
            start, end = left + offsets[0], left + offsets[0] + len(value)
            if _attached(text,start - 1) or _attached(text,end):
                continue
            # Avoid reporting a truncated dotted identifier as a distinct value.
            if (label.endswith("number") or label == "identifier") and (
                (start > 1 and text[start-1] in ".-" and _attached(text,start-2))
                or (end + 1 < len(text) and text[end] in ".-" and _attached(text,end+1))
            ):
                continue
            found[(label,start,end)] = {
                "attribute": label, "literal": value, "char_start": start, "char_end": end,
                "status": "mention_only",
            }
    return sorted(found.values(), key=lambda item: (item["char_start"],item["char_end"],item["attribute"]))
