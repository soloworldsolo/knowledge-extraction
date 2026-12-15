"""Verified authorization outcomes at KE HTTP and authority-client boundaries (synthetic)."""
from hashlib import sha256

import pytest

from knowledge_engine.collaborative import Workspace
from knowledge_engine.collaborative_auth import IntrospectionVerifier, Principal
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError
from test_approved_candidate_receipts import ROUTE, REVIEW_ARGS
from test_collaborative import CID, D, H, R, REV, S, _response, raw, review_path
from test_review_workspace_catalogue import CANDIDATES, ROSTER, client

LINEAGE = "1"*64
QUOTE = "Iniya Raman recorded the event."
TEXT = "தமிழ் 📑 " + QUOTE + " Later note."
PAGEDIGEST = sha256(TEXT.encode()).hexdigest()
STATEMENT = {"knowledge_type":"relationship", "extracted_statement":QUOTE, "subject":"Iniya Raman",
             "predicate":"recorded", "object":"the event", "attribution":"document author",
             "evidence_class":"reported_statement"}
WITNESS = {**raw(CID, True), **STATEMENT, "page_number":1, "text_sha256":PAGEDIGEST,
           "char_start":TEXT.index(QUOTE), "char_end":TEXT.index(QUOTE)+len(QUOTE), "exact_quote":QUOTE}


class Authority:
    def __init__(self):
        self.client = EvidenceClient("https://rag.example", "test-key", attempts=1)
        self.client._request = self.request
        self.lineage = LINEAGE
        self.status = "extracted_unverified"
        self.redacted = False
        self.withhold = False
        self.available = True
        self.calls = []
        self.transform = lambda a: a

    def request(self, path, body=None):
        if not self.available:
            raise EvidenceError("Upstream unavailable")
        if path == "/documents":
            return {"documents":[dict(REV)]}
        if path == f"/documents/{D}/revisions/{R}":
            return {**REV, "page_count":1}
        if path == f"/documents/{D}/revisions/{R}/pages?offset=0&limit=32":
            return {**REV, "next_offset":None, "pages":[{"physical_page":1,"text":TEXT,
                    "text_sha256":PAGEDIGEST,"extraction_status":self.status,"redacted":self.redacted,"geometry":None}]}
        assert path == "/reconcile"
        self.calls.append(body)
        assert (body["document_id"],body["revision_id"],body["snapshot_sha256"]) == (D,R,S)
        assert body["pages"] == [{"physical_page":1,"page_sha256":PAGEDIGEST}]
        expected = body.get("expected_activation_lineage")
        continuity = "unverified" if expected is None else "verified" if expected == self.lineage else "changed"
        admit = (body.get("source_sha256")==H and continuity=="verified" and not self.withhold
                 and self.status=="extracted_unverified" and not self.redacted)
        if body.get("spans"):
            assert body["spans"] == [{"physical_page":1,"char_start":TEXT.index(QUOTE),
                                      "char_end":TEXT.index(QUOTE)+len(QUOTE),
                                      "quote_sha256":sha256(QUOTE.encode()).hexdigest()}]
        why = [] if admit else [{"verified":"ADMISSION_NOT_AUTHORIZED","changed":"ACTIVATION_CHANGED",
                                 "unverified":"ACTIVATION_UNVERIFIED"}[continuity]]
        return self.transform({"revision_current":True, "activation_continuity":continuity,
             "activation_lineage":self.lineage,"withhold":not admit,"pages":[{"physical_page":1,
             "extraction_eligible":self.status=="extracted_unverified", "digest_matches":True,
             "withhold":not admit, "reasons":why}]})


def setup(tmp_path, authority, witness=WITNESS):
    return Workspace(tmp_path/"workspace", authority.client,
                     lambda *_: {"status":"complete","candidates":[dict(witness)]},
                     activation_reconciliation=True, guarded_admission=True)


def review(send, *, token="human-admin", action="approve", version=1):
    return send(review_path(), token, {"action":action, "version":version, "reason":"Reviewed synthetic source"},
                **REVIEW_ARGS)


def test_guarded_positive_roles_approval_receipt_revocation_restart(tmp_path):
    authority = Authority()
    ws = setup(tmp_path, authority)
    assert ws.poll_once() == "complete"
    assert "source_sha256" not in authority.calls[0]
    assert authority.calls[1]["expected_activation_lineage"] == LINEAGE
    with client(ws, approved_receipts=True) as send:
        assert send(ROSTER, token=None)[0] == 401
        assert send(ROSTER)[1]["total"] == 1
        assert send(CANDIDATES+"?view=provisional")[1]["candidates"][0]["evidence"]["exact_quote"] == QUOTE
        assert review(send, token="human-user")[0] == 403
        assert send(ROUTE+"?version=1")[0] == 409
        assert review(send)[0] == 200
        assert review(send)[0] == 409
        assert send("/v1/admin/audit")[0] == 403
        assert send("/v1/admin/audit", "human-admin")[1]["audit"][0]["action"] == "approve"
        status, payload, size = send(ROUTE+"?version=2")
        assert status == 200 and size < 48*1024
        r = payload["receipt"]
        assert r["schema"] == 2 and r["activation_lineage"] == LINEAGE
        assert r["semantic"] == STATEMENT
        assert r["approval"]["audit_sequence"] == 1
        assert r["evidence"]["char_start"] == 8
        assert authority.calls[-1]["spans"][0]["quote_sha256"] == sha256(QUOTE.encode()).hexdigest()
    with client(setup(tmp_path, authority), approved_receipts=True) as send:
        assert send(ROUTE+"?version=2")[0] == 200
        authority.lineage = "2"*64  # same document/revision/snapshot and exact PDF bytes
        assert send(ROUTE+"?version=2")[0] == 409
        assert send(CANDIDATES+"?view=approved")[0] == 409
        authority.available = False
        assert review(send, action="reject", version=2)[0] == 200
        assert [r["action"] for r in send("/v1/admin/audit", "human-admin")[1]["audit"]] == ["approve","reject"]


@pytest.mark.parametrize("defect", ["denied","partial","redacted","unavailable","incorrect-positive-page","other-activation"])
def test_no_discovery_or_release_on_invalid_grant(tmp_path, defect):
    a = Authority()
    ws = setup(tmp_path, a)
    if defect == "denied":
        a.withhold = True
    elif defect == "partial":
        a.status = "partial"
    elif defect == "redacted":
        a.redacted = True
    elif defect == "unavailable":
        a.available = False
    elif defect == "incorrect-positive-page":
        def damaged(result):
            if not result["withhold"]:
                result["pages"][0]["digest_matches"]=False
            return result
        a.transform = damaged
    else:
        def damaged(result):
            if not result["withhold"]:
                result["activation_lineage"]="2"*64
            return result
        a.transform = damaged
    ws._discover = lambda *_: pytest.fail("Discovery ran without affirmative authorization")
    assert ws.poll_once() in ("withheld","upstream_unavailable")
    with client(ws, approved_receipts=True) as send:
        assert send(ROUTE+"?version=2")[0] in (409,503)


@pytest.mark.parametrize("style", ["activation-change-during-discovery", "missing-context", "unknown-context",
                                    "unknown-discourse", "paraphrase", "downgrade", "old-approval"])
def test_no_authority_or_semantic_inheritance(tmp_path, style):
    a = Authority()
    if style == "old-approval":
        legacy = Workspace(tmp_path/"workspace", a.client, lambda *_:{"status":"complete","candidates":[WITNESS]})
        assert legacy.poll_once()=="complete"
        with client(legacy, approved_receipts=True) as send:
            assert review(send)[0] == 200 and send(ROUTE+"?version=2")[1]["receipt"]["schema"]==1
        with client(setup(tmp_path, a), approved_receipts=True) as send:
            assert send(ROUTE+"?version=2")[0] == 409
        return
    mutation = {"missing-context":{"attribution":None}, "unknown-context":{"attribution":"  Undetermined "},
                "unknown-discourse":{"evidence_class":"verified_fact"},
                "paraphrase":{"extracted_statement":"A different statement."}}.get(style,{})
    ws = setup(tmp_path, a, dict(WITNESS, **mutation))
    if style=="activation-change-during-discovery":
        current = ws._discover
        def replace(*args):
            a.lineage="2"*64
            return current(*args)
        ws._discover = replace
        assert ws.poll_once()=="withheld"
        return
    assert ws.poll_once()=="complete"
    with client(ws, approved_receipts=True) as send:
        assert review(send)[0] == 200
        if mutation:
            assert send(ROUTE+"?version=2")[0] == 409
            return
    legacy = Workspace(tmp_path/"workspace", a.client, lambda *_: {})
    with client(legacy, approved_receipts=True) as send:
        assert send(ROUTE+"?version=2")[0] == 409
        assert send(CANDIDATES+"?view=approved")[0]==404


def test_guarded_strict_human_client_and_explicit_role(monkeypatch):
    verifier=IntrospectionVerifier("https://id.example/introspect","https://id.example","ke-aud",
                                  "ke-introspect","private-fixture",clock=lambda:100,human_client_id="bff-login")
    baseline={"active":True,"iss":"https://id.example","sub":"reviewer","exp":200,
              "aud":["ke-aud","ke-introspect"],"azp":"bff-login","client_id":"bff-login","soloworld_role":"USER"}
    claims=dict(baseline)
    monkeypatch.setattr(verifier._opener, "open", lambda *_a, **_kw: _response(claims))
    assert verifier("test-token")==Principal("reviewer","USER")
    claims["soloworld_role"]="ADMINISTRATOR"
    assert verifier("test-token")==Principal("reviewer","ADMINISTRATOR")
    for key, wrong in (("azp", "unrelated-client"), ("client_id","other"), ("grant_type","client_credentials"),
                       ("soloworld_role",None), ("exp",100)):
        claims.clear()
        claims.update(baseline)
        claims[key]=wrong
        assert verifier("test-token") is None
    claims.clear()
    claims.update(baseline)
    del claims["soloworld_role"]
    assert verifier("test-token") is None


def test_edit_cannot_silently_replace_versioned_semantic_payload(tmp_path):
    ws = setup(tmp_path, Authority())
    assert ws.poll_once() == "complete"
    with client(ws, approved_receipts=True) as send:
        edit = {"action":"edit","version":1,"reason":"Review notes","edits":{"display_title":"Other label"}}
        assert send(review_path(), "human-admin", edit, **REVIEW_ARGS)[0] == 200
        assert review(send, version=1)[0] == 409
        assert review(send, version=2)[0] == 200
        assert send(ROUTE+"?version=2")[0] == 409
        status, payload, _ = send(ROUTE+"?version=3")
        assert status == 200
        assert payload["receipt"]["semantic"] == STATEMENT
        assert payload["receipt"]["approval"]["audit_sequence"] == 2
        assert "Other label" not in repr(payload)
