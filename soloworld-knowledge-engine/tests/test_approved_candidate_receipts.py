"""Regression boundaries for the provisional KE review receipt, local synthetic only."""
from hashlib import sha256

import pytest

from test_collaborative import ADMIN, CID, CID2, D, R, H, S, Evidence, review_path
from test_review_workspace_catalogue import CANDIDATES, client, seed

from knowledge_engine.collaborative import Workspace, _save

ROUTE = f"{CANDIDATES}/{CID}/approved-receipt"
REVIEW_ARGS = {"Content-Type":"application/json"}


def approve(send):
    body = {"action":"approve", "version":1, "reason":"synthetic administrator review"}
    assert send(review_path(), "human-admin", body, **REVIEW_ARGS)[0] == 200


def test_receipts_default_off_independently_and_ke_review_unchanged(tmp_path):
    with client(seed(tmp_path/"state")) as send:
        approve(send)
        assert send(ROUTE+"?version=2")[0] == 404
        assert send(CANDIDATES+"?view=approved")[1]["candidates"][0]["candidate_id"] == CID


def test_stock_review_builds_exact_metadata_receipt_never_an_admission(tmp_path):
    workspace = seed(tmp_path/"state")
    with client(workspace, enabled=False, approved_receipts=True) as send:
        assert send(ROUTE+"?version=1")[0] == 409
        assert send(ROUTE+"?version=1", token=None, **{"X-API-Key":"fixture-machine"})[0] == 401
        approve(send)
        assert send(ROUTE+"?version=1")[0] == 409
        for invalid in ("", "?version=0", "?version=02", "?version=true", "?version=2&version=2", "?version=2147483648"):
            assert send(ROUTE+invalid)[0] == 422
        status, body, size = send(ROUTE+"?version=2")
        assert status == 200 and size < 48*1024
        value = body["receipt"]
        assert value.keys() == {"schema","document_id","revision_id","source_sha256","snapshot_sha256",
                                "candidate_id","version","status","approval","evidence"}
        assert {k:value[k] for k in ("document_id","revision_id","source_sha256","snapshot_sha256",
                                     "candidate_id","version","status")} == {
            "document_id":D,"revision_id":R,"source_sha256":H,"snapshot_sha256":S,
            "candidate_id":CID,"version":2,"status":"approved"}
        assert value["approval"]["audit_sequence"] == 1
        assert value["approval"]["reviewer_subject_sha256"] == sha256(ADMIN.subject.encode()).hexdigest()
        assert "synthetic administrator review" not in repr(body) and ADMIN.subject not in repr(body)
        evidence = value["evidence"]
        assert evidence["anchor_status"] == "exact_unique_text"
        assert evidence["page_extraction_status"] == "extracted_unverified"
        assert evidence["char_end"] - evidence["char_start"] == len(evidence["exact_quote"])
        assert "admitted" not in repr(body) and "fact_validation_status" not in repr(body)
        assert send(review_path(), "human-admin", {"action":"reject","version":2,"reason":"revoked"},
                    **REVIEW_ARGS)[0] == 200
        assert send(ROUTE+"?version=2")[0] == send(ROUTE+"?version=3")[0] == 409


def test_guarded_ke_never_exposes_even_an_existing_human_approval(tmp_path):
    path = tmp_path/"state"
    with client(seed(path)) as send:
        approve(send)
    class ForbiddenAuthority:
        def documents(self):
            pytest.fail("Guarded receipt must not invoke source authorities")
        def reconcile(self, *_):
            pytest.fail("Continuity cannot admit a source receipt")
    guarded = Workspace(path, ForbiddenAuthority(), lambda *_: None, activation_reconciliation=True)
    with client(guarded, approved_receipts=True) as send:
        status, body, _ = send(ROUTE+"?version=2")
        assert status == 409 and body == {"error":"Reviewed source receipt withheld"}


@pytest.mark.parametrize("mutation", ["no-audit", "duplicate-audit", "non-supervised-audit", "wrong-anchor",
                                       "wrong-version", "stale-source"])
def test_approval_label_alone_never_recreates_malformed_receipt(tmp_path, mutation):
    workspace = seed(tmp_path/"state")
    with client(workspace, approved_receipts=True) as send:
        approve(send)
        with workspace._transaction() as state:
            candidate = state["revisions"][f"{D}:{R}"]["candidates"][CID]
            if mutation == "no-audit":
                state["audit"].clear()
            elif mutation == "duplicate-audit":
                state["audit"].append(dict(state["audit"][0], sequence=2))
            elif mutation == "non-supervised-audit":
                state["audit"][0]["action"] = "edit"
            elif mutation == "wrong-anchor":
                candidate["evidence"]["candidate_id"] = CID2
            elif mutation == "wrong-version":
                state["audit"][0]["target"]["version"] = 1
            elif mutation == "stale-source":
                state["revisions"][f"{D}:{R}"]["snapshot_sha256"] = "1"*64
            _save(workspace._state, state)
        status, body, _ = send(ROUTE+"?version=2")
        assert status == 409 and body == {"error":"Reviewed source receipt withheld"}


def test_candidate_revocation_during_source_recheck_is_withheld(tmp_path, monkeypatch):
    workspace = seed(tmp_path/"state", Evidence())
    with client(workspace, approved_receipts=True) as send:
        approve(send)
        upstream = workspace._active
        count = 0
        def active():
            nonlocal count
            count += 1
            if count == 2:
                workspace.review(ADMIN, D, R, CID, "reject", 2, "revocation during receipt")
            return upstream()
        monkeypatch.setattr(workspace,"_active",active)
        assert send(ROUTE+"?version=2")[0] == 409
        assert count == 3
