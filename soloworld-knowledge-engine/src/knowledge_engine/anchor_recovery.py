"""Opt-in physical witnesses for unresolved Pass A quotes, based on KE-010."""
from array import array
from hashlib import sha256
import re
import unicodedata

_SHA = re.compile(r"[0-9a-f]{64}")
_WORD = re.compile(r"\S+")
_LINE = r"\r\n|[\n\r\v\f\x85\u2028]"
_PARAGRAPH = re.compile(rf"\u2029|(?:{_LINE})[ \t\u00a0\u202f]*(?:{_LINE})")
# Treat line terminators explicitly so CRLF is one separator, not a paragraph.
_BREAK = re.compile(rf"{_LINE}|\u2029")
_OWNER = re.compile(
    r"\s*(?:(?:record|entry|பதிவு|உள்ளீடு)\s*[:#-]?\s+[^:—]{1,90}[:—]"
    r"|(?:record owner|owner|பதிவின் உரிமையாளர்|உரிமையாளர்)\s*[:=])",
    re.IGNORECASE,
)
_MAX_PAGE = 2 * 1024 * 1024
_MAX_QUOTE = 8192


def _fold(value):
    return " ".join(value.split())


def _token(c):
    return bool(c and (c.isalnum() or c == "_" or unicodedata.category(c).startswith("M")))


def _open_boundary(text, start, end):
    a = text[start - 1:start] if start else ""
    b = text[end:end + 1]
    first, last = text[start], text[end - 1]
    left, right = text[start - 2:start - 1] if start > 1 else "", text[end + 1:end + 2]
    joiners = {"-", "/", ".", ",", "‐", "‑", "'", "’", "\u200c", "\u200d"}
    return not (
        _token(a) and _token(first) or _token(b) and _token(last)
        or a in joiners and _token(left) and _token(first)
        or b in joiners and _token(right) and _token(last)
        or first.isdecimal() and a in {"-", "+", "−", "₹", "$", "€", "£"}
        or last.isdecimal() and b in {"%", "٪", "﹪", "％"}
    )


class _PageIndex:
    def __init__(self, text, document, revision, page, digest, status):
        self.text = text
        self.binding = {"document_id": document, "revision_id": revision,
                        "physical_page": page, "text_sha256": digest}
        self.status = status
        pos = array("I")
        words = []
        for word in _WORD.finditer(text):
            if pos:
                pos.append(word.start() - 1)
            words.append(word.group())
            pos.extend(range(word.start(), word.end()))
        self.folded, self.pos = " ".join(words), pos

    def _crosses_record(self, lo, hi):
        source = self.text[lo:hi]
        # Make CRLF atomic before testing repeated line boundaries.
        if _PARAGRAPH.search(source.replace("\r\n", "\n")):
            return True
        for boundary in _BREAK.finditer(source):
            next_line = _BREAK.search(source, boundary.end())
            if _OWNER.match(source, boundary.end(), next_line.start() if next_line else len(source)):
                return True
        return False

    def recover(self, candidate):
        """Get a unique original slice without replacing/exposing a legacy anchor."""
        if (candidate.get("pass") != "A" or type(candidate.get("page_number")) is not int
                or candidate["page_number"] != self.binding["physical_page"]
                or any(candidate.get(k) != self.binding[k] for k in ("document_id", "revision_id", "text_sha256"))
                or candidate.get("page_extraction_status") != self.status
                or candidate.get("anchor_status") != "unresolved_text"
                or candidate.get("validation_status") != "quarantined"
                or candidate.get("char_start") is not None or candidate.get("char_end") is not None):
            return None
        quote = candidate.get("exact_quote")
        if (type(quote) is not str or not quote.strip() or len(quote) > _MAX_QUOTE
                or candidate.get("extracted_statement") != quote or quote in self.text):
            return None
        needle = _fold(quote)
        i = self.folded.find(needle)
        if i < 0 or self.folded.find(needle, i + 1) >= 0:
            return None
        lo, hi = self.pos[i], self.pos[i + len(needle) - 1] + 1
        if hi - lo > _MAX_QUOTE:
            return None
        source = self.text[lo:hi]
        if (_fold(source) != needle or not _open_boundary(self.text, lo, hi)
                or self._crosses_record(lo, hi)):
            return None
        # KE-010 deny guard: if the explicitly supplied subject occurs on the
        # page, its occurrence inside this quotation must be unique.
        subject = candidate.get("subject")
        if type(subject) is str and subject.strip():
            actor = _fold(subject)
            if actor in self.folded:
                left = needle.find(actor)
                if left < 0 or needle.find(actor, left + 1) >= 0:
                    return None
        return {**self.binding, "canonical_quote": source,
                "canonical_quote_start": lo, "canonical_quote_end": hi,
                "model_quote": quote}


def prepare_page(page):
    """Make a reusable per-page matcher over an already revision-pinned snapshot."""
    if not isinstance(page, dict):
        return None
    text, digest = page.get("text"), page.get("text_sha256")
    number, status = page.get("physical_page"), page.get("extraction_status")
    document, revision = page.get("document_id"), page.get("revision_id")
    if (not all(type(value) is str and _SHA.fullmatch(value) for value in (document, revision, digest))
            or type(number) is not int or number < 1
            or type(page.get("page_number", number)) is not int or page.get("page_number", number) != number
            or status not in ("partial", "extracted_unverified") or type(text) is not str
            or len(text) > _MAX_PAGE):
        return None
    try:
        encoded = text.encode("utf-8")
    except UnicodeEncodeError:
        return None
    if len(encoded) > _MAX_PAGE or sha256(encoded).hexdigest() != digest:
        return None
    return _PageIndex(text, document, revision, number, digest, status)


def recover_anchor(page, candidate):
    """Pure one-candidate entry point; runtime workers reuse the page index."""
    index = prepare_page(page)
    return index.recover(candidate) if index is not None else None
