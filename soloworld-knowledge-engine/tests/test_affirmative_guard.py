"""Verified authorization outcomes at KE HTTP and authority-client boundaries (synthetic)."""
from hashlib import sha256

import pytest

from knowledge_engine.collaborative import Workspace
from knowledge_engine.collaborative_auth import IntrospectionVerifier, Principal
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError, canonical_sha256
from test_approved_candidate_receipts import ROUTE, REVIEW_ARGS
from test_collaborative import CID, D, H, R, REV, S, _response, raw, review_path
from test_review_workspace_catalogue import CANDIDATES, ROSTER, client

LINEAGE = "1"*64
ORIGINAL = "3"*64
ISSUER = "https://id.example/realms/fixture"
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
        self.page_count = 1
        self.calls = []
        self.transform = lambda a: a

    def request(self, path, body=None):
        if not self.available:
            raise EvidenceError("Upstream unavailable")
        if path == "/documents":
            return {"documents":[dict(REV)]}
        if path == f"/documents/{D}/revisions/{R}":
            return {**REV, "page_count":self.page_count}
        if path in (f"/documents/{D}/revisions/{R}/pages?offset=0&limit=32",
                    f"/documents/{D}/revisions/{R}/pages?offset=0&limit=25"):
            return {**REV, "next_offset":None, "pages":[{"physical_page":1,"text":TEXT,
                    "text_sha256":PAGEDIGEST,"extraction_status":self.status,"redacted":self.redacted,"geometry":None}]}
        assert path == "/reconcile"
        self.calls.append(body)
        assert (body["document_id"],body["revision_id"],body["snapshot_sha256"]) == (D,R,S)
        assert body["pages"] == [{"physical_page":1,"page_sha256":PAGEDIGEST}]
        expected = body.get("expected_activation_lineage")
        continuity = "unverified" if expected is None else "verified" if expected == self.lineage else "changed"
        admit = (body.get("source_sha256")==H and body.get("original_id")==ORIGINAL
                 and body.get("admission_schema")==1
                 and body.get("purpose")==("exact_spans" if body.get("spans") else "full_revision")
                 and continuity=="verified" and not self.withhold
                 and self.status=="extracted_unverified" and not self.redacted)
        if body.get("spans"):
            assert len(body["spans"]) <= 32
            for span in body["spans"]:
                exact = TEXT[span["char_start"]:span["char_end"]]
                assert span["physical_page"] == 1
                assert span["quote_sha256"] == sha256(exact.encode()).hexdigest()
        why = [] if admit else [{"verified":"ADMISSION_NOT_AUTHORIZED","changed":"ACTIVATION_CHANGED",
                                 "unverified":"ACTIVATION_UNVERIFIED"}[continuity]]
        return self.transform({"revision_current":True, "activation_continuity":continuity,
             "activation_lineage":self.lineage,"withhold":not admit,"pages":[{"physical_page":1,
             "extraction_eligible":self.status=="extracted_unverified", "digest_matches":True,
             "withhold":not admit, "reasons":why}], **(
                 {"binding":dict(body), "binding_sha256":canonical_sha256(body)} if admit else {"original_id":ORIGINAL})})


def setup(tmp_path, authority, witness=WITNESS):
    return Workspace(tmp_path/"workspace", authority.client,
                     lambda *_: {"status":"complete","candidates":[dict(witness)]},
                     activation_reconciliation=True, guarded_admission=True, reviewer_issuer=ISSUER)


def observed_cid(send):
    return send(CANDIDATES+"?view=provisional")[1]["candidates"][0]["candidate_id"]


def receipt_path(cid, version):
    return f"{CANDIDATES}/{cid}/approved-receipt?version={version}"


def review(send, *, token="human-admin", action="approve", version=1, cid=CID):
    return send(review_path(cid), token, {"action":action, "version":version, "reason":"Reviewed synthetic source"},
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
        cid = observed_cid(send)
        assert cid != CID
        assert review(send, token="human-user", cid=cid)[0] == 403
        assert send(receipt_path(cid,1))[0] == 409
        assert review(send,cid=cid)[0] == 200
        assert review(send,cid=cid)[0] == 409
        assert send("/v1/admin/audit")[0] == 403
        assert send("/v1/admin/audit", "human-admin")[1]["audit"][0]["action"] == "approve"
        status, payload, size = send(receipt_path(cid,2))
        assert status == 200 and size < 48*1024
        r = payload["receipt"]
        assert r["schema"] == 2 and r["activation_lineage"] == LINEAGE
        assert r["semantic"] == STATEMENT
        assert r["original_id"] == ORIGINAL
        assert r["receipt_sha256"] == canonical_sha256({k:v for k,v in r.items() if k!="receipt_sha256"})
        assert r["approval"]["reviewer_issuer"] == ISSUER
        assert type(r["approval"]["reviewed_at_unix_ms"]) is int
        assert r["approval"]["audit_sequence"] == 1
        assert r["evidence"]["char_start"] == 8
        assert authority.calls[-1]["spans"][0]["quote_sha256"] == sha256(QUOTE.encode()).hexdigest()
    with client(setup(tmp_path, authority), approved_receipts=True) as send:
        assert send(receipt_path(cid,2))[0] == 200
        authority.lineage = "2"*64  # same document/revision/snapshot and exact PDF bytes
        assert send(receipt_path(cid,2))[0] == 409
        assert send(CANDIDATES+"?view=approved")[0] == 409
        authority.available = False
        assert review(send, action="reject", version=2, cid=cid)[0] == 200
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
        cid = observed_cid(send)
        assert review(send,cid=cid)[0] == 200
        if mutation:
            assert send(receipt_path(cid,2))[0] == 409
            return
    legacy = Workspace(tmp_path/"workspace", a.client, lambda *_: {})
    with client(legacy, approved_receipts=True) as send:
        assert send(receipt_path(cid,2))[0] == 409
        assert send(CANDIDATES+"?view=approved")[0]==404


def test_guarded_strict_human_client_and_explicit_role(monkeypatch):
    verifier=IntrospectionVerifier("https://id.example/introspect","https://id.example","ke-aud",
                                  "ke-introspect","private-fixture",clock=lambda:100,human_client_id="bff-login")
    baseline={"active":True,"iss":"https://id.example","sub":"reviewer","exp":200,
              "aud":["ke-aud","ke-introspect"],"azp":"bff-login","client_id":"bff-login","soloworld_role":"USER","token_type":"Bearer"}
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
        cid = observed_cid(send)
        edit = {"action":"edit","version":1,"reason":"Review notes","edits":{"display_title":"Other label"}}
        assert send(review_path(cid), "human-admin", edit, **REVIEW_ARGS)[0] == 200
        assert review(send, version=1,cid=cid)[0] == 409
        assert review(send, version=2,cid=cid)[0] == 200
        assert send(receipt_path(cid,2))[0] == 409
        status, payload, _ = send(receipt_path(cid,3))
        assert status == 200
        assert payload["receipt"]["semantic"] == STATEMENT
        assert payload["receipt"]["approval"]["audit_sequence"] == 2
        assert "Other label" not in repr(payload)


def test_K06_new_same_byte_activation_requires_new_identity_and_review(tmp_path):
    a = Authority()
    ws = setup(tmp_path,a)
    assert ws.poll_once()=="complete"
    with client(ws,approved_receipts=True) as send:
        old = observed_cid(send)
        assert review(send,cid=old)[0]==200
        assert send(receipt_path(old,2))[0]==200
        a.lineage = "7"*64
        assert send(receipt_path(old,2))[0]==409
        assert ws.poll_once()=="complete"
        new = observed_cid(send)
        assert old!=new and send(receipt_path(new,2))[0]==409
        assert review(send,cid=new)[0]==200
        assert send(receipt_path(new,2))[1]["receipt"]["activation_lineage"]=="7"*64
        a.available=False
        assert review(send,cid=old,version=2,action="reject")[0]==200
        assert len(send("/v1/admin/audit","human-admin")[1]["audit"])==3


@pytest.mark.parametrize("problem", ["bound-request-changed", "binding-digest-changed", "semantic-bytes-changed",
                                     "latest-invalidated", "new-scope", "unsupported-kind"])
def test_K03_K04_K08_bound_receipts_withhold_changed_review(tmp_path,problem):
    a=Authority()
    state=setup(tmp_path,a,dict(WITNESS,knowledge_type="entity") if problem=="unsupported-kind" else WITNESS)
    assert state.poll_once()=="complete"
    with client(state,approved_receipts=True) as send:
        cid=observed_cid(send)
        assert review(send,cid=cid)[0]==200
        if problem=="semantic-bytes-changed":
            from knowledge_engine.collaborative import _save
            with state._transaction() as store:
                store["revisions"][f"{D}:{R}"]["candidates"][cid]["evidence"]["subject"]="Different subject"
                _save(state._state,store)
        elif problem=="latest-invalidated":
            from knowledge_engine.collaborative import _save
            with state._transaction() as store:
                store["audit"].append(dict(store["audit"][-1], sequence=2, action="reject"))
                _save(state._state,store)
        elif problem=="new-scope":
            state._reviewer_issuer = "https://elsewhere.example"
        elif problem in {"bound-request-changed","binding-digest-changed"}:
            def change(row):
                if row.get("binding",{}).get("purpose")=="exact_spans":
                    if problem=="bound-request-changed":
                        row["binding"]["purpose"]="full_revision"
                        row["binding_sha256"]=canonical_sha256(row["binding"])
                    else:
                        row["binding_sha256"]="0"*64
                return row
            a.transform=change
        assert send(receipt_path(cid,2))[0] in (409,503)


def test_K07_catalogue_not_provisioned_stale_and_unavailable_not_empty(tmp_path):
    a=Authority()
    state=setup(tmp_path,a)
    with client(state) as send:
        assert send(ROSTER)[1]["state"]=="not_provisioned"
        a.page_count=33
        assert state.poll_once()=="withheld" and send(ROSTER)[1]["state"]=="ineligible"
        a.page_count=1
        assert state.poll_once()=="complete"
        assert send(ROSTER)[1]["state"]=="available"
        a.lineage="9"*64
        response=send(ROSTER)[1]
        assert response["state"]=="stale" and response["withheld"] and response["total"]==0
        a.available=False
        assert send(ROSTER)[0]==503


def test_K10_upstream_approval_no_ledger_lock_and_role_demotion(tmp_path):
    from contextlib import contextmanager
    from time import perf_counter
    a=Authority()
    workspace=setup(tmp_path,a)
    assert workspace.poll_once()=="complete"
    with client(workspace,approved_receipts=True) as send:
        cid=observed_cid(send)
    original_transaction=workspace._transaction
    durations=[]
    held=0

    @contextmanager
    def tracked():
        nonlocal held
        with original_transaction() as data:
            started=perf_counter()
            held+=1
            try:
                yield data
            finally:
                held-=1
                durations.append(perf_counter()-started)
    workspace._transaction=tracked

    def ensure_unlocked(observation):
        assert held==0, "Remote evidence admission ran under the durable ledger lock"
        return observation
    a.transform=ensure_unlocked
    from knowledge_engine.collaborative import WorkspaceError
    from test_collaborative import ADMIN
    def demote():
        raise WorkspaceError(403,"Workspace permission changed")
    with pytest.raises(WorkspaceError) as denied:
        workspace.review(ADMIN,D,R,cid,"approve",1,"Role changed during authority check",reauthorize=demote)
    assert denied.value.code==403
    assert workspace.audit(ADMIN)==[]
    assert durations and max(durations)<3


def test_guarded_candidate_catalogue_exact_span_denial_cannot_fall_back(tmp_path):
    from test_collaborative import ROUTE as DIRECT
    a=Authority()
    ws=setup(tmp_path,a)
    assert ws.poll_once()=="complete"
    with client(ws,approved_receipts=True) as send:
        assert send(CANDIDATES+"?view=provisional")[0]==200
        assert a.calls[-1]["purpose"]=="exact_spans"
        assert send(DIRECT+"?view=provisional")[0]==200
        assert a.calls[-1]["purpose"]=="exact_spans"
        prior=a.transform
        def mismatch(proof):
            if proof.get("binding",{}).get("purpose")=="exact_spans":
                return dict(proof,binding_sha256="f"*64)
            return prior(proof)
        a.transform=mismatch
        for route in (CANDIDATES,DIRECT):
            status,body,_=send(route+"?view=provisional")
            assert status==503 and body=={"error":"Current evidence unavailable"}


def test_guarded_historical_audit_reauth_demotion_while_source_unavailable(tmp_path,monkeypatch):
    from contextlib import contextmanager
    from test_collaborative import USER, ADMIN
    from test_review_workspace_catalogue import create_server
    import test_review_workspace_catalogue as http_fixture
    import knowledge_engine.collaborative_http as http
    a=Authority()
    ws=setup(tmp_path,a)
    assert ws.poll_once()=="complete"
    with client(ws,approved_receipts=True) as send:
        cid=observed_cid(send)
        assert review(send,cid=cid)[0]==200
    a.available=False
    calls=[]
    principals={"human-admin":ADMIN, "human-user":USER}
    def verifier(token):
        calls.append(token)
        return principals.get(token)
    def fixture_server(addr, workspace, _verify, **options):
        return create_server(addr,workspace,verifier,**options)
    monkeypatch.setattr(http_fixture,"create_server",fixture_server)
    instrumented=ws.audit
    with client(ws,approved_receipts=True) as send:
        assert send("/v1/admin/audit",token="human-user")[0]==403
        assert send("/v1/admin/audit",token="human-admin")[1]["audit"][0]["action"]=="approve"
        def demotion(subject):
            history=instrumented(subject)
            principals["human-admin"]=USER
            return history
        monkeypatch.setattr(ws,"audit",demotion)
        status,body,_=send("/v1/admin/audit",token="human-admin")
        assert status==403 and "audit" not in body
        principals["human-admin"]=ADMIN
        assert review(send,cid=cid,version=2,action="reject")[0]==200
        assert calls.count("human-admin")>=6


def test_guarded_multibatch_witness_proofs_share_the_exact_activation(tmp_path):
    from knowledge_engine.collaborative import WorkspaceError
    a=Authority()
    ws=setup(tmp_path,a)
    assert ws.poll_once()=="complete"
    with ws._transaction() as store:
        item=store["revisions"][f"{D}:{R}"]
    witnesses = [{"evidence":dict(WITNESS,char_start=0,char_end=n,exact_quote=TEXT[:n])}
                 for n in range(1,34)]
    a.calls.clear()
    assert ws._require_admission(item,witnesses,exact_spans=True)==LINEAGE
    assert [(p["purpose"],len(p["spans"])) for p in a.calls]==[
        ("full_revision",0),("exact_spans",32),("exact_spans",1)]
    assert all(p["expected_activation_lineage"]==LINEAGE for p in a.calls)
    def replace_after_first_batch(response):
        if len(response.get("binding",{}).get("spans",[]))==32:
            a.lineage="2"*64
        return response
    a.transform=replace_after_first_batch
    with pytest.raises(WorkspaceError,match="withheld"):
        ws._require_admission(item,witnesses,exact_spans=True)
