
"""GI-015B2 disposable application-level KE review lifecycle controls."""
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge_engine.collaborative import Workspace, WorkspaceError
from knowledge_engine.collaborative_auth import Principal
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


DOCUMENT, REVISION, SOURCE, SNAPSHOT = map(digest, ("sample document","revision","source","snapshot"))
ACTIVATION, REENROLLED = map(digest, ("first managed activation","different managed activation"))
USER=Principal("test-user","USER")
ADMIN=Principal("test-admin","ADMINISTRATOR")
FIRST,SECOND,PARTIAL = ("cand-"+c*16 for c in "abc")

P1="📑 தொடக்கம்: Iniya Raman filed a reply."
P2="Anwar Sayed presented his submission."
P3="Partial page: Rani Kumar"
NAMES=("Iniya Raman","Anwar Sayed","Rani Kumar")
TEXT=(P1,P2,P3)
QUOTES=("Iniya Raman filed a reply.",P2,"Rani Kumar")
PAGE_DIGESTS=tuple(map(digest,TEXT))

def revision_row():
    return {"available":True,"document_id":DOCUMENT,"revision_id":REVISION,
            "source_sha256":SOURCE,"snapshot_sha256":SNAPSHOT}


def discovery(_row,_path):
    rows=[]
    for page,(cid,text,quote,name) in enumerate(zip((FIRST,SECOND,PARTIAL),TEXT,QUOTES,NAMES),1):
        start=text.index(quote)
        rows.append({"candidate_id":cid,"document_id":DOCUMENT,"revision_id":REVISION,
                     "text_sha256":PAGE_DIGESTS[page-1],"page_number":page,
                     "subject":name,"exact_quote":quote,"extracted_statement":quote,
                     "char_start":start,"char_end":start+len(quote),
                     "anchor_status":"exact_unique_text","validation_status":"verified",
                     "page_extraction_status":"partial" if page==3 else "extracted_unverified",
                     "fact_validation_status":"not_verified"})
    return {"status":"complete","candidates":rows}


def endpoints():
    return tuple({"candidate_id":cid,"candidate_version":1,"field":"subject"} for cid in (FIRST,SECOND))


def decide(ws, action, *, subject=ADMIN, candidate=FIRST, version=1, **extra):
    return ws.review(subject,DOCUMENT,REVISION,candidate,action,version,"Reviewed test material",**extra)


def link(ws, *, subject=ADMIN, left=None, right=None):
    a,b=endpoints()
    return ws.link_identity(subject,DOCUMENT,REVISION,left=a if left is None else left,
                            right=b if right is None else right,reason="Reviewed test material")


def visible(ws, view):
    return ws.candidates(USER,DOCUMENT,REVISION,view)


def public_links(ws):
    return ws.identity_links(USER,DOCUMENT,REVISION)


class EvidenceAuthority:
    """Private no-network stand-in; retain exact request observations."""
    def __init__(self):
        self.current=revision_row()
        self.activation=ACTIVATION
        self.calls=[]
        self.failure=None
        self.page_count=3
        self.change_after_call=None
        self.ineligible=set()
        self.redacted=set()
        self.digest_mismatch=set()
        self.withhold=True
        self.client=EvidenceClient("https://evidence.invalid","test-machine-api-key",attempts=1)
        self.client._request=self._request
        self.transform=None

    def _request(self,path,body=None):
        if path=="/reconcile":
            assert type(body) is dict
            response=self.response(body["document_id"],body["revision_id"],body["snapshot_sha256"],
                                   body["pages"],body.get("expected_activation_lineage"))
            return response if self.transform is None else self.transform(response)
        revision_path=f"/documents/{DOCUMENT}/revisions/{REVISION}"
        if self.current is None or self.failure:
            raise EvidenceError("Synthetic missing immutable snapshot")
        if path==revision_path:
            return {**self.current,"page_count":self.page_count}
        assert path.startswith(revision_path+"/pages?offset=0&")
        assert self.page_count==3
        pages=[{"physical_page":n,"text":text,"text_sha256":PAGE_DIGESTS[n-1],
                "extraction_status":"partial" if n in self.ineligible else "extracted_unverified",
                "redacted":n in self.redacted,"geometry":None}
               for n,text in enumerate(TEXT,1)]
        return {"document_id":DOCUMENT,"revision_id":REVISION,
                "snapshot_sha256":self.current["snapshot_sha256"],"next_offset":None,"pages":pages}

    def reconcile(self,document_id,revision_id,snapshot_sha256,pages,*,expected_activation_lineage=None):
        return self.client.reconcile(document_id,revision_id,snapshot_sha256,pages,
                                     expected_activation_lineage=expected_activation_lineage)

    def read(self,document,revision,**limits):
        assert limits in ({"limit":32,"max_pages":32},{"max_pages":128})
        return self.client.read(document,revision,**limits)

    def documents(self):
        return {"documents":[dict(self.current)] if self.current else []}

    def response(self,document,revision,snapshot,pages,expected):
        self.calls.append((document,revision,snapshot,deepcopy(pages),expected))
        if self.failure:
            raise EvidenceError("Synthetic unavailable evidence response")
        if not self.current or (document,revision,snapshot)!=(
            self.current["document_id"],self.current["revision_id"],self.current["snapshot_sha256"]
        ):
            raise EvidenceError("Synthetic nonexistent revision")
        continuity=("unverified" if not expected or not self.activation else
                    "verified" if expected==self.activation else "changed")
        evidence=[]
        for row in pages:
            n=row["physical_page"]
            matches=(1<=n<=len(PAGE_DIGESTS) and row["page_sha256"]==PAGE_DIGESTS[n-1]
                     and n not in self.digest_mismatch)
            eligible=n not in self.ineligible
            reasons=[]
            if not matches:
                reasons.append("PAGE_DIGEST_MISMATCH")
            if not eligible:
                reasons.append("PAGE_INELIGIBLE")
            if n in self.redacted:
                reasons.append("PAGE_REDACTED")
            reasons.append({"verified":"ADMISSION_NOT_AUTHORIZED","changed":"ACTIVATION_CHANGED",
                            "unverified":"ACTIVATION_UNVERIFIED"}[continuity])
            evidence.append({"physical_page":n,"digest_matches":matches,
                             "extraction_eligible":eligible,"withhold":self.withhold,"reasons":reasons})
        result={"revision_current":True,"activation_continuity":continuity,
                "withhold":self.withhold,"pages":evidence}
        if self.activation:
            result["activation_lineage"]=self.activation
        if self.change_after_call:
            self.change_after_call(self)
        return result


@pytest.fixture
def historical(tmp_path):
    authority=EvidenceAuthority()
    discover=Mock(side_effect=discovery)
    folder=tmp_path/"private-workspace"
    ws=Workspace(folder,authority,discover)
    assert ws.poll_once()=="complete"
    return SimpleNamespace(folder=folder,ws=ws,authority=authority,discover=discover)


def test_default_off_preserves_local_human_review_and_incumbent_visibility(historical):
    h=historical
    assert {c["candidate_id"] for c in visible(h.ws,"provisional")}=={FIRST,SECOND}
    assert {c["candidate_id"] for c in visible(h.ws,"unresolved")}=={PARTIAL}
    linked=link(h.ws)
    approved=decide(h.ws,"approve")
    assert approved["status"]=="approved" and approved["version"]==2
    assert approved["evidence"]["fact_validation_status"]=="not_verified"
    assert {c["candidate_id"] for c in visible(h.ws,"approved")}=={FIRST}
    assert {row["action"] for row in h.ws.audit(ADMIN)}=={"link_identity","approve"}
    assert linked["link_id"]
    assert not h.authority.calls
    assert h.discover.call_count==1


def armed(h):
    return Workspace(h.folder,h.authority,h.discover,activation_reconciliation=True)


def unavailable_projection(fetch):
    try:
        result=fetch()
    except WorkspaceError as error:
        assert error.code in {404,409,503}
    else:
        assert result==[]


def no_effect(h,ws,operation,*,codes=(404,409,503)):
    state_file=h.folder/"workspace.json"
    before=state_file.read_bytes()
    before_audit=deepcopy(ws.audit(ADMIN))
    with pytest.raises(WorkspaceError) as caught:
        operation()
    assert caught.value.code in codes
    assert state_file.read_bytes()==before and ws.audit(ADMIN)==before_audit


def assert_pinned_call(call,required_pages):
    document,revision,snapshot,pages,expected=call
    assert (document,revision,snapshot)==(DOCUMENT,REVISION,SNAPSHOT)
    assert [x["physical_page"] for x in pages]==required_pages
    assert [x["page_sha256"] for x in pages]==[PAGE_DIGESTS[n-1] for n in required_pages]
    assert expected is None or expected==ACTIVATION


def test_enabled_review_guard_never_overrides_auth_or_upstream_withhold(historical):
    h=historical
    ws=armed(h)
    # Authorization runs before the machine evidence request or any private write.
    no_effect(h,ws,lambda: decide(ws,"approve",subject=USER),codes=(403,))
    no_effect(h,ws,lambda: link(ws,subject=USER),codes=(403,))
    assert not h.authority.calls
    no_effect(h,ws,lambda: decide(ws,"approve"))
    assert h.authority.calls
    assert_pinned_call(h.authority.calls[-1],[1,2,3])
    unavailable_projection(lambda:visible(ws,"provisional"))
    unavailable_projection(lambda:visible(ws,"unresolved"))
    assert ws.revisions(USER)==[]
    assert h.discover.call_count==1


@pytest.mark.parametrize("action",["merge","identity"])
def test_multi_endpoint_review_requires_both_exact_pages_but_never_admits(historical,action):
    h=historical
    ws=armed(h)
    if action=="merge":
        op=lambda: decide(ws,"merge",target=SECOND,target_version=1)
    else:
        op=lambda: link(ws)
    no_effect(h,ws,op)
    assert h.authority.calls
    assert_pinned_call(h.authority.calls[-1],[1,2,3])
    unavailable_projection(lambda:public_links(ws))
    unavailable_projection(lambda:visible(ws,"provisional"))
    assert all(x["version"]==1 for x in visible(h.ws,"provisional"))


@pytest.mark.parametrize("failure",["unavailable","malformed","forged-permit","partial","redacted","wrong-digest","missing-token"])
def test_failure_or_ineligible_page_cannot_admit_a_local_decision(historical,failure):
    h=historical
    if failure=="unavailable":
        h.authority.failure=True
    elif failure=="malformed":
        h.authority.transform=lambda response:{**response,"activation_continuity":"certain"}
    elif failure=="forged-permit":
        h.authority.withhold=False
    elif failure=="partial":
        h.authority.ineligible.add(1)
    elif failure=="redacted":
        h.authority.redacted.add(1)
    elif failure=="wrong-digest":
        h.authority.digest_mismatch.add(1)
    else:
        h.authority.activation=None
    ws=armed(h)
    no_effect(h,ws,lambda: decide(ws,"approve"))
    unavailable_projection(lambda:visible(ws,"approved"))
    if failure in {"unavailable","partial","redacted"}:
        assert not h.authority.calls  # entire snapshot must meet current policy
    else:
        assert h.authority.calls
        assert_pinned_call(h.authority.calls[-1],[1,2,3])


def test_existing_approved_and_identity_records_stay_historical_on_same_byte_reenrollment(historical):
    h=historical
    approved=decide(h.ws,"approve")
    left,_=endpoints()
    identity=link(h.ws,left={**left,"candidate_version":approved["version"]})
    baseline=h.ws.audit(ADMIN)
    assert len(visible(h.ws,"approved"))==1 and public_links(h.ws)==[identity]

    # An exact historical tuple cannot restore approval or identity at either activation.
    ws=armed(h)
    unavailable_projection(lambda:visible(ws,"approved"))
    unavailable_projection(lambda:public_links(ws))
    assert h.authority.calls
    h.authority.activation=REENROLLED
    reopened=armed(h)
    unavailable_projection(lambda:visible(reopened,"approved"))
    unavailable_projection(lambda:public_links(reopened))
    assert reopened.audit(ADMIN)==baseline
    assert h.discover.call_count==1
    for document,revision,snapshot,pages,expected in h.authority.calls:
        assert (document,revision,snapshot)==(DOCUMENT,REVISION,SNAPSHOT)
        assert all(p["page_sha256"]==PAGE_DIGESTS[p["physical_page"]-1] for p in pages)
        # A legacy record must not be quietly rebound to the current token.
        assert expected!=REENROLLED


def test_guarded_cold_poll_withholds_inference_and_stored_token_is_not_rebound(tmp_path):
    upstream=EvidenceAuthority()
    discovery_forbidden=Mock(side_effect=AssertionError("withheld source triggered discovery"))
    root=tmp_path/"new-workspace"
    ws=Workspace(root,upstream,discovery_forbidden,activation_reconciliation=True)
    assert ws.poll_once()=="withheld"
    assert not discovery_forbidden.called
    assert len(upstream.calls)==1
    assert_pinned_call(upstream.calls[0],[1,2,3])
    assert upstream.calls[0][-1] is None
    assert ws.audit(ADMIN)==[] and ws.revisions(USER)==[]
    state=root/"workspace.json"
    held=state.read_bytes()
    assert ACTIVATION.encode() in held
    assert P1.encode() not in held and QUOTES[0].encode() not in held

    upstream.activation=REENROLLED  # identical bytes, document, revision and snapshot
    reopened=Workspace(root,upstream,discovery_forbidden,activation_reconciliation=True)
    unavailable_projection(lambda:visible(reopened,"approved"))
    assert upstream.calls[-1][-1]==ACTIVATION
    assert state.read_bytes()==held
    assert reopened.revisions(USER)==[] and reopened.audit(ADMIN)==[]
    assert not discovery_forbidden.called


@pytest.mark.parametrize("case",["unavailable","over-limit","malformed","no-eligible-page"])
def test_cold_upstream_failure_never_runs_discovery_or_creates_an_active_candidate(tmp_path,case):
    upstream=EvidenceAuthority()
    forbid=Mock(side_effect=AssertionError("guarded upstream failure ran discovery"))
    ws=Workspace(tmp_path/"failure",upstream,forbid,activation_reconciliation=True)
    if case=="unavailable":
        upstream.failure=True
    elif case=="over-limit":
        upstream.page_count=33
    elif case=="malformed":
        upstream.transform=lambda response:{**response,"withhold":"true"}
    else:
        upstream.ineligible={1,2,3}
    assert ws.poll_once() in {"upstream_unavailable","withheld"}
    assert not forbid.called
    assert ws.revisions(USER)==[] and ws.audit(ADMIN)==[]
    if case in {"over-limit","no-eligible-page"}:
        assert not upstream.calls


def test_local_revocation_works_while_rag_is_down_and_never_returns_source(historical):
    h=historical
    result=decide(h.ws,"approve")
    ws=armed(h)
    before=deepcopy(ws.audit(ADMIN))
    h.authority.failure=True
    revoked=decide(ws,"reject",version=result["version"])
    assert revoked=={"candidate_id":FIRST,"version":3,"status":"rejected"}
    after=ws.audit(ADMIN)
    assert after[:-1]==before and after[-1]["action"]=="reject"
    assert not h.authority.calls
    h.authority.failure=False
    assert visible(h.ws,"approved")==[]
    assert h.discover.call_count==1


def test_replace_between_upstream_observation_and_ke_decision_cannot_write(historical):
    h=historical
    ws=armed(h)
    def replace_after_response_is_constructed(source):
        source.current={**revision_row(),"revision_id":digest("new document revision")}
        source.activation=REENROLLED
        source.change_after_call=None

    h.authority.change_after_call=replace_after_response_is_constructed
    no_effect(h,ws,lambda:decide(ws,"approve"))
    assert h.authority.calls and h.authority.current["revision_id"]!=REVISION
    assert_pinned_call(h.authority.calls[0],[1,2,3])
    unavailable_projection(lambda:visible(ws,"approved"))
    assert h.discover.call_count==1



def test_utf8_byte_offsets_and_locally_partial_candidates_fail_before_reconciliation(tmp_path):
    authority=EvidenceAuthority()
    def byte_offsets(row,path):
        fixture=discovery(row,path)
        first=fixture["candidates"][0]
        start=len(P1[:first["char_start"]].encode())
        first["char_start"],first["char_end"]=start,start+len(QUOTES[0].encode())
        return fixture
    discover=Mock(side_effect=byte_offsets)
    folder=tmp_path/"bad-offsets"
    initial=Workspace(folder,authority,discover)
    assert initial.poll_once()=="complete"
    historical=SimpleNamespace(folder=folder,authority=authority,discover=discover)
    ws=armed(historical)
    for name in (FIRST,PARTIAL):
        no_effect(historical,ws,lambda:decide(ws,"approve",candidate=name))
    assert not authority.calls


def test_guarded_poll_superseded_during_exchange_writes_no_private_observation(tmp_path):
    upstream=EvidenceAuthority()
    forbid=Mock(side_effect=AssertionError("superseded evidence ran discovery"))
    root=tmp_path/"superseded"
    ws=Workspace(root,upstream,forbid,activation_reconciliation=True)
    upstream.change_after_call=lambda remote:setattr(remote,"current",None)
    assert ws.poll_once()=="superseded"
    assert not forbid.called
    assert ws.audit(ADMIN)==[] and ws.revisions(USER)==[]
    state=root/"workspace.json"
    assert not state.exists() or not json.loads(state.read_bytes())["revisions"]



def test_http_current_views_and_mutations_keep_withholding(historical):
    from io import BytesIO
    from threading import Thread
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen
    from knowledge_engine.collaborative_http import create_server

    h = historical
    approved = decide(h.ws, "approve")
    a, b = endpoints()
    link(h.ws, left={**a, "candidate_version": approved["version"]}, right=b)
    ws = armed(h)
    server = create_server(("127.0.0.1", 0), ws, lambda token: ADMIN if token == "test-admin" else USER)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def request(path, *, admin=False, detail=None):
        req = Request(f"http://127.0.0.1:{server.server_port}" + path,
            headers={"Authorization": "Bearer " + ("test-admin" if admin else "test-user"),
                     "Content-Type": "application/json"},
            data=None if detail is None else json.dumps(detail).encode())
        try:
            response = urlopen(req, timeout=2)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            assert response.headers["Cache-Control"] == "no-store"
            assert P1.encode() not in raw and QUOTES[0].encode() not in raw
            return response.code, json.load(BytesIO(raw))

    try:
        rev = f"/v1/revisions/{DOCUMENT}/{REVISION}"
        assert request("/v1/revisions") == (200, {"revisions": []})
        assert request(rev + "/candidates?view=approved")[0] == 409
        assert request(rev + "/identity-links")[0] == 409
        review = f"/v1/admin/revisions/{DOCUMENT}/{REVISION}/candidates/{FIRST}/review"
        assert request(review, detail={"action": "reject", "version": 2, "reason": "local review"})[0] == 403
        h.authority.failure = True
        assert request(review, admin=True, detail={"action": "reject", "version": 2, "reason": "local review"}) == (
            200, {"candidate": {"candidate_id": FIRST, "version": 3, "status": "rejected"}})
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    assert not thread.is_alive()


def test_concurrent_historical_revocation_does_not_transfer_approval(historical):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    h = historical
    assert decide(h.ws, "approve")["version"] == 2
    wa, wb = armed(h), armed(h)
    h.authority.activation = REENROLLED
    at = Barrier(2)

    def revoke(ws):
        at.wait(timeout=2)
        try:
            return decide(ws, "reject", version=2)["status"]
        except WorkspaceError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = (pool.submit(revoke, ws) for ws in (wa, wb))
        assert {a.result(timeout=5), b.result(timeout=5)} == {"rejected", 409}
    assert [row["action"] for row in wa.audit(ADMIN)] == ["approve", "reject"]
    assert wa.revisions(USER) == []
    assert h.discover.call_count == 1

