"""Narrow model-output safeguard, not a financial field extractor."""
from decimal import Decimal
import re
import unicodedata

from knowledge_engine.extraction_anchors import exact_match

_FINANCIAL_CLASSES = frozenset({
    "amount", "monetary_amount", "currency_amount", "financial_amount", "money",
    "price", "fee", "fine", "payment", "cost", "tender_amount", "contract_value",
})
_RELATION_AMOUNTS = frozenset({"amount", "has_amount", "paid", "cost", "fee", "priced_at"})
# ASCII decimal syntax only, with independently well-formed western or Indian grouping.
_NUMBER = r"[+-]?(?:[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
_CURRENCY = "INR|USD|EUR|GBP"
_AMOUNT = re.compile(
    rf"(?:(?P<prefix>{_CURRENCY})[ \t]+|(?P<symbol>[₹$€£])[ \t]*)?"
    rf"(?P<literal>{_NUMBER})(?:[ \t]+(?P<suffix>{_CURRENCY}))?"
)


def _label(value):
    return value.lower().replace("-", "_").replace(" ", "_") if type(value) is str else ""


# Uppercase three-letter code-like neighbors are deliberately ambiguous even
# when not in the small supported set. A code-like label may also make us hold.
_LEFT_CODE = re.compile(r"(?<!\w)[A-Z]{3}$")
_RIGHT_CODE = re.compile(r"^[A-Z]{3}(?!\w)")
_HORIZONTAL = " \t\u00a0\u202f"

# A suffix that may scale a number is a deny signal only. Lexically block
# common scales without interpreting their value, currency or abbreviations.
_SCALE_HSPACE = r"[^\S\r\n\v\f\x85\u2028\u2029]*"
_RIGHT_SCALE = re.compile(
    rf"{_SCALE_HSPACE}(?:(?:\r\n|[\r\n\u2028]){_SCALE_HSPACE})?"
    rf"(?:[-‐‑–]{_SCALE_HSPACE})?"
    r"(?:thousands?|lakhs?|lacs?|lakshs?|crores?|millions?|billions?|"
    r"k|l|crs?|m|mn|mln|mm|b|bn|bln|"
    r"ஆயிரம்|லட்சம்|இலட்சம்|லக்க்ஷம்|கோடி|கோடிகள்|மில்லியன்|பில்லியன்)"
    r"(?![\w\u0bbe-\u0bcd])",
    re.IGNORECASE,
)


def _complete_token(text, start, end):
    """Check the existing physical page offsets without repairing the quote."""
    before = text[start - 1] if start else ""
    after = text[end:end + 1]
    if (before and not before.isspace() and before not in ":;([{“\"="
            or after and not after.isspace() and after not in ".:;,)]}”\""):
        return False
    # Bound adjacent context; a wide whitespace gap or line break does not
    # bind a different field to this amount. Never take the next line's code.
    left = text[max(0, start - 32):start].rstrip(_HORIZONTAL)
    right = text[end:end + 32].lstrip(_HORIZONTAL)
    prior, following = left[-1:], right[:1]
    if (prior in {"+", "-", "−", "–", "—"}
            or prior == "(" and following == ")"
            or following in {"%", "٪", "﹪", "％"}
            or following.isdigit()
            or after in {".", ","} and right[1:].lstrip(_HORIZONTAL)[:1].isdigit()
            or unicodedata.category(prior or " ") == "Sc"
            or unicodedata.category(following or " ") == "Sc"
            or _LEFT_CODE.search(left)
            or _RIGHT_CODE.match(right)
            or _RIGHT_SCALE.match(text, end, end + 32)):
        return False
    return True


def numeric_observation(raw, page):
    """Attach evidence only to explicitly typed, already discovered candidates.

    Currency status means support in the exact canonical text, not rendered-glyph
    verification or a validated monetary claim. Never trust model currency metadata.
    """
    category = _label(raw.get("knowledge_type"))
    if category not in _FINANCIAL_CLASSES and not (
        category == "relationship" and _label(raw.get("predicate")) in _RELATION_AMOUNTS
    ):
        return None
    unresolved = {
        "literal": None, "decimal": None, "currency": None,
        "currency_support": "unknown",
    }
    quote = raw.get("exact_quote")
    if page is None or any(
        raw.get(k) != page.get(k) for k in ("document_id", "revision_id", "page_number", "text_sha256")
    ) or raw.get("anchor_status") != "exact_unique_text" or raw.get("validation_status") != "verified":
        return unresolved
    anchor = exact_match(page["text"], quote)
    if anchor is None or anchor != (raw.get("char_start"), raw.get("char_end")):
        return unresolved

    # Select just the existing typed object, or a self-contained quote when no
    # object was proposed. Never search the page/register for a nearby amount.
    expression = raw.get("object")
    complete = _AMOUNT.fullmatch(quote) if len(quote) <= 160 else None
    if expression is None or complete is not None and expression == complete["literal"]:
        expression = quote
    if type(expression) is not str or len(expression) > 160:
        return unresolved
    match = _AMOUNT.fullmatch(expression)
    local = exact_match(quote, expression)
    if match is None or local is None:
        return unresolved
    start, end = (anchor[0] + offset for offset in local)
    if not _complete_token(page["text"], start, end):
        return unresolved

    literal = match["literal"]
    result = {**unresolved, "literal": literal, "decimal": format(Decimal(literal.replace(",", "")), "f")}
    # Only the canonical token can supply currency. The strict whole-quote
    # condition holds mixed/competing expressions and semantic attribution.
    if (expression == quote and match["symbol"] is None
            and bool(match["prefix"]) != bool(match["suffix"])):
        result["currency"] = match["prefix"] or match["suffix"]
        result["currency_support"] = "explicit_canonical_text"
    return result


def currency_unresolved(candidate):
    evidence = candidate.get("numeric_observation")
    return evidence is not None and evidence["currency_support"] != "explicit_canonical_text"
