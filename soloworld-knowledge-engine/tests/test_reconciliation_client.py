"""Offline client controls for the authority-owned reconciliation diagnostics."""
from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock
import http.client
import json

import pytest

from knowledge_engine.evidence_client import EvidenceClient, EvidenceError

D, R, S, H, T = (letter * 64 for letter in "abcde")
OTHER = "f" * 64
PAGES = [{"physical_page": 2, "page_sha256": H},
         {"physical_page": 1, "page_sha256": T}]


def reply(continuity="verified", lineage=T):
    reason = {"verified": "ADMISSION_NOT_AUTHORIZED", "changed": "ACTIVATION_CHANGED",
              "unverified": "ACTIVATION_UNVERIFIED"}[continuity]
    result = {"revision_current": True, "activation_continuity": continuity,
              "withhold": True, "pages": [
                  {"physical_page": 2, "digest_matches": True, "extraction_eligible": True,
                   "withhold": True, "reasons": [reason]},
                  {"physical_page": 1, "digest_matches": False, "extraction_eligible": False,
                   "withhold": True,
                   "reasons": ["PAGE_DIGEST_MISMATCH", "PAGE_INELIGIBLE", "PAGE_REDACTED", reason]}]}
    if lineage is not None:
        result["activation_lineage"] = lineage
    return result


def client(result):
    c = EvidenceClient("https://evidence.invalid", "fixture-key")
    c._request = Mock(return_value=result)
    return c


@pytest.mark.parametrize(("state", "returned", "expected"), [
    ("verified", T, T), ("changed", OTHER, T),
    ("unverified", None, T), ("unverified", T, None)])
def test_reconciliation_valid_strict_shapes(state, returned, expected):
    result = reply(state, returned)
    c = client(result)
    assert c.reconcile(D, R, S, PAGES, expected_activation_lineage=expected) == result
    payload = {"document_id": D, "revision_id": R, "snapshot_sha256": S, "pages": PAGES}
    if expected is not None:
        payload["expected_activation_lineage"] = expected
    c._request.assert_called_once_with("/reconcile", payload)
    assert result["withhold"] is True
    assert all(page["withhold"] is True for page in result["pages"])


@pytest.mark.parametrize("pages", [[], PAGES + PAGES, [dict(PAGES[0], physical_page=True)],
                                  [dict(PAGES[0], text="forbidden")], [dict(PAGES[0], page_sha256="x")]])
def test_reject_bad_page_references_before_transport(pages):
    c = client(reply())
    with pytest.raises(EvidenceError):
        c.reconcile(D, R, S, pages, expected_activation_lineage=T)
    c._request.assert_not_called()


@pytest.mark.parametrize("fault", [
    "missing-token", "wrong-token", "changed-equal", "unverified-token", "false-withhold",
    "false-current", "unknown-root", "page-order", "page-count", "page-withhold", "wrong-reasons",
    "missing-withhold", "bool-page", "unknown-page", "missing-page-false-binding"])
def test_reject_malformed_or_inconsistent_authority(fault):
    result = deepcopy(reply())
    row = result["pages"][0]
    if fault == "missing-token":
        del result["activation_lineage"]
    elif fault == "wrong-token":
        result["activation_lineage"] = OTHER
    elif fault == "changed-equal":
        result["activation_continuity"] = "changed"
    elif fault == "unverified-token":
        result["activation_continuity"] = "unverified"
    elif fault == "false-withhold":
        result["withhold"] = 1
    elif fault == "false-current":
        result["revision_current"] = False
    elif fault == "unknown-root":
        result["admitted"] = True
    elif fault == "page-order":
        result["pages"].reverse()
    elif fault == "page-count":
        result["pages"].pop()
    elif fault == "page-withhold":
        row["withhold"] = False
    elif fault == "wrong-reasons":
        row["reasons"].append("PAGE_INELIGIBLE")
    elif fault == "missing-withhold":
        del row["withhold"]
    elif fault == "bool-page":
        row["physical_page"] = True
    elif fault == "unknown-page":
        row["quote"] = "unexpected"
    elif fault == "missing-page-false-binding":
        row["reasons"] = ["PAGE_NOT_FOUND", "ADMISSION_NOT_AUTHORIZED"]
    c = client(result)
    with pytest.raises(EvidenceError):
        c.reconcile(D, R, S, PAGES, expected_activation_lineage=T)


@pytest.mark.parametrize(("expected", "state", "lineage", "reasons"), [
    (None, "unverified", T, ["PAGE_NOT_FOUND"]),
    (T, "verified", T, ["PAGE_NOT_FOUND", "ADMISSION_NOT_AUTHORIZED"])])
def test_page_not_found_remains_explicitly_withheld(expected, state, lineage, reasons):
    result = reply(state, lineage)
    result["pages"][0].update(digest_matches=False, extraction_eligible=False, reasons=reasons)
    assert client(result).reconcile(D, R, S, PAGES, expected_activation_lineage=expected) == result


class Response(BytesIO):
    def __init__(self, raw, *, status=200):
        super().__init__(raw)
        self.status = status
        self.headers = http.client.HTTPMessage()
        self.headers["Content-Type"] = "application/json; charset=utf-8"


def test_uses_single_authenticated_post_without_proxy_or_redirect():
    c = EvidenceClient("https://evidence.invalid", "fixture-key")
    c._opener = SimpleNamespace(open=Mock(return_value=Response(json.dumps(reply()).encode())))
    c.reconcile(D, R, S, PAGES, expected_activation_lineage=T)
    assert c._opener.open.call_count == 1
    request = c._opener.open.call_args.args[0]
    assert request.get_method() == "POST"
    assert request.full_url == "https://evidence.invalid/v1/evidence/reconcile"
    assert request.headers["X-api-key"] == "fixture-key"


@pytest.mark.parametrize(("body", "status"), [
    (b"{}" + b" " * (16 * 1024), 200), (b'{"withhold":true,"withhold":true}', 200), (b"{}", 202)])
def test_transport_rejects_oversize_duplicate_keys_or_non_200(body, status):
    c = EvidenceClient("https://evidence.invalid", "fixture-key")
    c._opener = SimpleNamespace(open=Mock(return_value=Response(body, status=status)))
    with pytest.raises(EvidenceError):
        c.reconcile(D, R, S, PAGES, expected_activation_lineage=T)
    assert c._opener.open.call_count == 1

