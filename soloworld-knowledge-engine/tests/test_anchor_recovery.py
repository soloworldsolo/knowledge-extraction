"""Fresh synthetic controls over frozen source strings; no inference."""
from hashlib import sha256
from unittest.mock import patch

import pytest

from knowledge_engine.anchor_recovery import prepare_page, recover_anchor
from knowledge_engine.collaborative import Workspace, WorkspaceError, engine_discovery
from knowledge_engine.collaborative_auth import Principal
from knowledge_engine.pipeline import exact_match

D, R, S, H = (letter * 64 for letter in "abcd")
USER = Principal("reader", "USER")
ADMIN = Principal("reviewer", "ADMINISTRATOR")


def source(text, quote, *, status="extracted_unverified", subject=None):
    page = {"text": text, "document_id": D, "revision_id": R,
            "physical_page": 1, "page_number": 1, "extraction_status": status,
            "text_sha256": sha256(text.encode("utf-8")).hexdigest()}
    candidate = {k: page[k] for k in ("document_id", "revision_id", "page_number", "text_sha256")}
    candidate.update(
        candidate_id="cand-" + "f" * 16, exact_quote=quote, extracted_statement=quote,
        char_start=None, char_end=None, subject=subject, object=None, predicate=None,
        knowledge_type="monetary_amount", attribution=None, anchor_status="unresolved_text",
        validation_status="quarantined", page_extraction_status=status,
        evidence_class="explicit_statement",
    )
    candidate["pass"] = "A"
    return page, candidate


@pytest.mark.parametrize("line_break", ["\n", "\r", "\r\n", "\u2028", "\t", "\u00a0"])
def test_exact_original_unicode_slice(line_break):
    canonical = "ஆதாரம் ₹42" + line_break + "INR"
    quote = "ஆதாரம் ₹42 INR"
    text = "🍃 Witness: " + canonical + ".\nEnd."
    page, candidate = source(text, quote)
    original = dict(candidate)
    got = recover_anchor(page, candidate)
    assert got == {
        "canonical_quote": canonical, "model_quote": quote,
        "canonical_quote_start": len("🍃 Witness: "),
        "canonical_quote_end": len("🍃 Witness: ") + len(canonical),
        "document_id": D, "revision_id": R, "physical_page": 1,
        "text_sha256": page["text_sha256"],
    }
    assert page["text"][got["canonical_quote_start"]:got["canonical_quote_end"]] == canonical
    assert candidate == original
    assert prepare_page(page).recover(candidate) == got


@pytest.mark.parametrize("text,quote,subject", [
    ("Alpha \nBeta\nAlpha\tBeta", "Alpha Beta", None),
    ("Alpha Beta\nAlpha\tBeta", "Alpha Beta", None),
    ("Alpha Beta\nAlpha Beta", "Alpha Beta", None),
    ("Alpha \tBeta", "alpha Beta", None),
    ("Alpha \nBeta", "Alpha; Beta", None),
    ("Caf\u00e9 \nnext.", "Cafe\u0301 next.", None),
    ("Iniya \npaid.", "Iniya did pay.", None),
    ("Record A \nAsha", "Asha paid", None),
    ("சாலை \nஅமைப்பு", "சாலைஅமைப்பு", None),
    ("prefixMarket \nfunding", "Market funding", None),
    ("Market \nfundingzone", "Market funding", None),
    ("INR \n42.50", "INR 42", None),
    ("INR \n42% next", "INR 42", None),
    ("Balance \n-42 INR", "Balance 42 INR", None),
    ("Cost \n42,000 INR", "Cost 42", None),
    ("x \nகம்பி", "x கம்ப", None),
    ("Alpha\r\n\r\nBeta", "Alpha Beta", None),
    ("Alpha\r \rBeta", "Alpha Beta", None),
    ("Alpha\u2029Beta", "Alpha Beta", None),
    ("Alfa\r\nEntry B: 42 INR", "Alfa Entry B: 42 INR", None),
    ("Alfa\nபதிவு B: 42 INR", "Alfa பதிவு B: 42 INR", None),
    ("Asha\nEntry B: board \npaid", "board paid", "Asha"),
    ("Asha \nAsha paid", "Asha Asha paid", "Asha"),
    ("Alpha Beta", "Alpha Beta", None),
])
def test_no_ambiguous_or_nonliteral_witness(text, quote, subject):
    page, candidate = source(text, quote, subject=subject)
    assert recover_anchor(page, candidate) is None


@pytest.mark.parametrize("target,field,value", [
    ("page", "text", "Iniya\tpaid twice."),
    ("page", "physical_page", True),
    ("page", "page_number", 2),
    ("page", "extraction_status", "empty"),
    ("page", "text_sha256", "z" * 64),
    ("candidate", "document_id", "c" * 64),
    ("candidate", "revision_id", "c" * 64),
    ("candidate", "page_number", True),
    ("candidate", "page_number", 2),
    ("candidate", "text_sha256", "c" * 64),
    ("candidate", "page_extraction_status", "partial"),
    ("candidate", "pass", "B"),
    ("candidate", "extracted_statement", "Different wording"),
    ("candidate", "anchor_status", "exact_unique_text"),
    ("candidate", "char_start", 0),
    ("candidate", "char_end", 11),
    ("candidate", "validation_status", "verified"),
])
def test_binding_rejections(target, field, value):
    page, candidate = source("Iniya \npaid", "Iniya paid", subject="Iniya")
    (page if target == "page" else candidate)[field] = value
    assert recover_anchor(page, candidate) is None


@pytest.mark.parametrize("flag,status,numeric", [
    (None, "extracted_unverified", False),
    (True, "extracted_unverified", False),
    (True, "extracted_unverified", True),
    (True, "partial", True),
])
def test_worker_witness_cannot_seed_relationship_or_bypass_review(tmp_path, flag, status, numeric):
    page, candidate = source("Source: INR\n42.", "INR 42", status=status)
    identity = {"document_id": D, "revision_id": R, "source_sha256": H, "snapshot_sha256": S,
                "available": True, "page_count": 1, "source_name": "frozen fixture"}
    class Evidence:
        def documents(self):
            return {"documents": [identity]}
        def read(self, *args, max_pages):
            assert max_pages == 64
            return identity, [page]

    evidence = Evidence()
    settings = {"canonical_anchor_recovery": flag} if flag is not None else {}
    discover = engine_discovery(evidence, "mock", "http://127.0.0.1:19491",
                                numeric_fidelity=numeric, **settings)
    workspace = Workspace(tmp_path / "state", evidence, discover)
    def pass_a(_pages, _path, _model, *, stats, **kwargs):
        stats.append({"pass": "A", "status": "succeeded"})
        return [dict(candidate)]
    def pass_b(_pages, discoveries, *_args, **_kwargs):
        assert discoveries == [candidate], "no changed candidate/anchor enters Pass B"
        return []
    with patch("knowledge_engine.collaborative.run_pass_a", side_effect=pass_a), \
         patch("knowledge_engine.collaborative.run_pass_b", side_effect=pass_b):
        assert workspace.poll_once() == "incomplete"
    record, = workspace.candidates(USER, D, R, "unresolved")
    evidence = record["evidence"]
    assert evidence["exact_quote"] == "INR 42"
    assert evidence["extracted_statement"] == "INR 42"
    assert evidence["char_start"] is None and evidence["char_end"] is None
    assert record["eligible"] is False
    assert workspace.candidates(USER, D, R, "approved") == []
    if flag:
        assert evidence["canonical_anchor_recovery"]["canonical_quote"] == "INR\n42"
    else:
        assert "canonical_anchor_recovery" not in evidence
    if numeric:
        assert evidence["numeric_observation"]["currency"] is None
    with pytest.raises(WorkspaceError, match="Approval requires"):
        workspace.review(ADMIN, D, R, candidate["candidate_id"], "approve", 1, "reviewed")
    assert workspace.review(ADMIN, D, R, candidate["candidate_id"], "reject", 1, "reviewed")["status"] == "rejected"


def test_legacy_exact_with_folded_repeat_unchanged():
    text, quote = "Blue sky and Blue \nsky", "Blue sky"
    page, candidate = source(text, quote)
    assert exact_match(text, quote) == (0, 8)
    assert recover_anchor(page, candidate) is None


def test_recovery_does_not_duplicate_unbounded_whitespace():
    page, candidate = source("Blue" + " " * 8300 + "sky", "Blue sky")
    assert recover_anchor(page, candidate) is None
