"""Source-blind authored fixtures: no inference, private evidence, or gold edits."""
import hashlib
from unittest.mock import patch

import pytest

from knowledge_engine.collaborative import Workspace, WorkspaceError, engine_discovery
from knowledge_engine.collaborative_auth import Principal
from knowledge_engine.numeric_evidence import numeric_observation

D, R, S, H = (letter * 64 for letter in "abcd")
ADMIN = Principal("administrator", "ADMINISTRATOR")
USER = Principal("reader", "USER")
MONETARY = "monetary_amount"


def source(quote, obj=None, *, label=MONETARY, partial=False, text=None):
    if text is None:
        text = "ஆவணம்:\n" + quote + "\nEnd."
    page = {
        "page_number": 1, "physical_page": 1, "document_id": D, "revision_id": R,
        "extraction_status": "partial" if partial else "extracted_unverified", "redacted": False,
        "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
    }
    start = text.index(quote)
    candidate = {k: page[k] for k in ("page_number", "document_id", "revision_id", "text_sha256")}
    candidate.update(candidate_id="cand-" + "e" * 16, knowledge_type=label,
                     exact_quote=quote, extracted_statement=quote, subject="Account A",
                     object=obj, predicate=None, attribution="period as printed",
                     pass_="A", evidence_class="explicit_statement", validation_status="verified",
                     anchor_status="exact_unique_text", page_extraction_status=page["extraction_status"],
                     char_start=start, char_end=start + len(quote))
    candidate["pass"] = candidate.pop("pass_")
    return page, candidate


@pytest.mark.parametrize("quote,obj,literal,decimal,currency", [
    ("INR -1,25,003.0400", None, "-1,25,003.0400", "-125003.0400", "INR"),
    ("0.000 USD", "0.000", "0.000", "0.000", "USD"),
    ("EUR -0.010", "EUR -0.010", "-0.010", "-0.010", "EUR"),
    ("£0", None, "0", "0", None),
    ("₹ -19.30", None, "-19.30", "-19.30", None),
    ("€21 GBP", None, "21", "21", None),
    ("Chennai account printed 12.40", "12.40", "12.40", "12.40", None),
    ("USD 1; figure -5.010", "-5.010", "-5.010", "-5.010", None),
    ("Previous: 8; current: 8", "8", None, None, None),
    ("Malformed 1,2", "1", None, None, None),
    ("Malformed 1.20", "1", None, None, None),
    ("Unsigned interior (-42.00)", "42.00", None, None, None),
    ("Accounting (42.00)", "42.00", None, None, None),
    ("INR 1 USD", None, "1", "1", None),
    ("USD 014.900", "15.900", None, None, None),
    ("Value 9", 9, None, None, None),
    ("INR 9%","INR 9", None, None, None),
    ("USD 1e3",None, None, None, None),
])
def test_independent_numeric_controls(quote, obj, literal, decimal, currency):
    page, candidate = source(quote, obj)
    candidate["currency"] = "JPY"  # Untrusted extraction attribute.
    assert numeric_observation(candidate, page) == {
        "literal": literal, "decimal": decimal, "currency": currency,
        "currency_support": "explicit_canonical_text" if currency else "unknown",
    }


@pytest.mark.parametrize("text,quote,obj", [
    ("INR 420", "INR 42", None),
    ("INR 42.50", "INR 42", "42"),
    ("INR 42%", "INR 42", None),
    ("INR 42 %", "INR 42", None),
    ("INR 42,500", "INR 42", None),
    ("INR 1,200,000", "INR 1,200", None),
    ("INR 42 500.00", "INR 42", None),
    ("-42 INR", "42 INR", None),
    ("Minus − 42 INR", "42 INR", None),
    ("(INR 42)", "INR 42", None),
    ("( INR 42 )", "INR 42", None),
    ("USD INR 42", "INR 42", None),
    ("INR 42 USD", "INR 42", None),
    ("INR 42 JPY", "INR 42", None),
    ("Fee 420", "Fee 42", "42"),
    ("Fee 42.50", "Fee 42", "42"),
    ("Fee 42", "42", "4"),
])
def test_canonical_page_boundary_withholds_numeric_metadata(text, quote, obj):
    page, candidate = source(quote, obj, text=text)
    evidence = numeric_observation(candidate, page)
    assert evidence == {"literal": None, "decimal": None, "currency": None, "currency_support": "unknown"}


@pytest.mark.parametrize("text,quote,decimal,currency", [
    ("INR 42", "INR 42", "42", "INR"),
    ("ஆவணம்: INR 42.\nEnd.", "INR 42", "42", "INR"),
    ("Prior 12; Fee: EUR -0.050; next 2", "EUR -0.050", "-0.050", "EUR"),
    ("42.500 GBP\nUSD 18", "42.500 GBP", "42.500", "GBP"),
    ("Previous: INR 10; current: USD -1,20,045.060", "USD -1,20,045.060", "-120045.060", "USD"),
])
def test_complete_canonical_tokens_still_supported(text, quote, decimal, currency):
    page, candidate = source(quote, text=text)
    evidence = numeric_observation(candidate, page)
    assert (evidence["decimal"], evidence["currency"], evidence["currency_support"]) == (
        decimal, currency, "explicit_canonical_text",
    )


@pytest.mark.parametrize("field,value", [
    ("document_id", "z" * 64), ("revision_id", "z" * 64), ("text_sha256", "z" * 64),
    ("page_number", 2), ("char_start", 2), ("char_end", 2), ("anchor_status", "unresolved_text"),
    ("validation_status", "quarantined"),
])
def test_binding_changes_withhold_observation(field, value):
    page, candidate = source("USD 42")
    candidate[field] = value
    evidence = numeric_observation(candidate, page)
    assert evidence["literal"] is evidence["currency"] is None


def test_nonfinancial_class_unchanged():
    page, candidate = source("INR 42", label="date")
    assert numeric_observation(candidate, page) is None


@pytest.mark.parametrize("quote,enabled,partial,requested_status,text", [
    ("-9.600", True, False, "unresolved", None),
    ("₹ -9.600", True, False, "unresolved", None),
    ("USD -9.600", True, True, "unresolved", None),
    ("USD -9.600", True, False, "provisional", None),
    ("₹ -9.600", False, False, "provisional", None),
    ("INR 42", True, False, "unresolved", "ஆவணம்: INR 420"),
    ("INR 42", False, False, "provisional", "ஆவணம்: INR 420"),
    ("INR 42", True, False, "unresolved", "Revenue: INR 42 lakh."),
    ("INR 42", False, False, "provisional", "Revenue: INR 42 lakh."),
])
def test_worker_status_and_existing_approval_contract(tmp_path, quote, enabled, partial, requested_status, text):
    page, candidate = source(quote, partial=partial, text=text)
    identity = {"document_id": D, "revision_id": R, "source_sha256": H, "snapshot_sha256": S,
                "available": True, "page_count": 1, "source_name": "fixture"}
    class Evidence:
        def documents(self):
            return {"documents": [identity]}
        def read(self, *keys, max_pages):
            assert max_pages in (64,128)
            return identity, [page]

    evidence = Evidence()
    discover = engine_discovery(evidence, "mock-model", "http://127.0.0.1:19491",
                                numeric_fidelity=enabled)
    ws = Workspace(tmp_path/"state", evidence, discover)
    def pass_a(_pages, _path, _model, *, stats, **kwargs):
        stats.append({"pass": "A", "status": "succeeded"})
        return [dict(candidate)]
    with patch("knowledge_engine.collaborative.run_pass_a", side_effect=pass_a), \
         patch("knowledge_engine.collaborative.run_pass_b", return_value=[]):
        assert ws.poll_once() in ("complete", "incomplete")
    assert ws.candidates(USER, D, R, "approved") == []
    record, = ws.candidates(USER, D, R, requested_status)
    assert record["evidence"]["exact_quote"] == quote
    assert record["evidence"]["char_start"] == candidate["char_start"]
    assert record["evidence"]["text_sha256"] == page["text_sha256"]
    assert record["evidence"]["attribution"] == candidate["attribution"]
    assert record["evidence"]["fact_validation_status"] == "not_verified"
    assert ("numeric_observation" in record["evidence"]) == enabled
    if requested_status == "unresolved":
        with pytest.raises(WorkspaceError, match="Approval requires"):
            ws.review(ADMIN, D, R, candidate["candidate_id"], "approve", 1, "reviewed")
        result = ws.review(ADMIN, D, R, candidate["candidate_id"], "reject", 1, "reviewed")
        assert result["status"] == "rejected"
    else:
        result = ws.review(ADMIN, D, R, candidate["candidate_id"], "approve", 1, "reviewed")
        assert result["status"] == "approved"


@pytest.mark.parametrize("text,quote,obj", [
    ("Revenue: INR 42 lakh.", "INR 42", None),
    ("Revenue: INR 42 lakhs.", "INR 42", "42"),
    ("Revenue: INR 42 lac.", "INR 42", None),
    ("Revenue: INR 42 crore.", "INR 42", None),
    ("Revenue: INR 42 Crores.", "INR 42", None),
    ("Revenue: INR 42 million.", "INR 42", None),
    ("Revenue: INR 42 billion.", "INR 42", None),
    ("Revenue: INR 42 thousand.", "INR 42", None),
    ("Revenue: INR 42 cr.", "INR 42", None),
    ("Revenue: INR 42 L.", "INR 42", None),
    ("Revenue: INR 42 m.", "INR 42", None),
    ("Revenue: INR 42 mln.", "INR 42", None),
    ("Revenue: INR 42 bn.", "INR 42", None),
    ("Revenue: INR 42 bln.", "INR 42", None),
    ("Revenue: INR 42 k.", "INR 42", None),
    ("Revenue: INR 42\u00a0lakh.", "INR 42", None),
    ("Revenue: INR 42\u202flakh.", "INR 42", None),
    ("Revenue: INR 42 - lakh.", "INR 42", None),
    ("Revenue: INR 42\nlakh.", "INR 42", None),
    ("Revenue: INR 42\r\ncrore.", "INR 42", None),
    ("வருவாய்: INR 42 லட்சம்.", "INR 42", None),
    ("வருவாய்: INR 42 இலட்சம்.", "INR 42", None),
    ("வருவாய்: INR 42 கோடி.", "INR 42", None),
    ("Revenue: INR 42 million was noted.", "INR 42 million was noted", "INR 42"),
    ("Revenue: INR 42 million", "INR 42 million", None),
    ("Revenue: INR 42lakh.", "INR 42", None),
])
def test_abbreviated_and_written_scales_are_not_normalized(text, quote, obj):
    page, candidate = source(quote, obj, text=text)
    original = dict(candidate)
    assert numeric_observation(candidate, page) == {
        "literal": None, "decimal": None, "currency": None, "currency_support": "unknown",
    }
    assert candidate == original


@pytest.mark.parametrize("text", [
    "Revenue: INR 42.", "Revenue: INR 42 was approved.", "Revenue: INR 42; lakhs are exempt.",
    "Revenue: INR 42 mentioned above.", "Revenue: INR 42 marked below.", "Cost: INR 42\n\nMillion is another heading.",
])
def test_standalone_amount_does_not_match_scale_prefix(text):
    page, candidate = source("INR 42", text=text)
    result = numeric_observation(candidate, page)
    assert result["decimal"] == "42" and result["currency"] == "INR"
