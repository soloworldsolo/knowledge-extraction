"""Narrow model-output safeguard, not a financial field extractor."""
from decimal import Decimal
import re

from knowledge_engine.pipeline import exact_match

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


def _unique_token(quote, expression):
    where = exact_match(quote, expression)
    if where is None:
        return False
    start, end = where
    before = quote[start - 1] if start else ""
    after = quote[end] if end < len(quote) else ""
    return not (
        before and (not before.isspace() and before not in ":;([{“\"=")
        or after and (not after.isspace() and after not in ".:;,)]}”\"")
        or before == "(" and after == ")"
        or after == "." and quote[end + 1:end + 2].isdigit()
        or after == "," and quote[end + 1:end + 2].isdigit()
    )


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
    if exact_match(page["text"], quote) != (raw.get("char_start"), raw.get("char_end")):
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
    if match is None or not _unique_token(quote, expression):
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
