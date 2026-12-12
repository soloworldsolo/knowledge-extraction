import io
import json
import sys
import threading
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from knowledge_engine.collaborative import Workspace, WorkspaceError, engine_discovery
from knowledge_engine.collaborative_auth import IdentityUnavailable, IntrospectionVerifier
from knowledge_engine.collaborative_http import create_server
from knowledge_engine.evidence_client import EvidenceError


D,R,H,S="a"*64,"b"*64,"c"*64,"d"*64
REV={"document_id":D,"revision_id":R,"source_sha256":H,"snapshot_sha256":S,"available":True}
ROLES={"user-sub":"USER","admin-sub":"ADMINISTRATOR"}
ROUTE=f"/v1/revisions/{D}/{R}/candidates"
AUDIT="/v1/admin/audit"
CID="cand-"+"e"*16
CID2="cand-"+"f"*16
UNRES="cand-"+"1"*16


def review_path(cid=CID):
    return f"/v1/admin/revisions/{D}/{R}/candidates/{cid}/review"


def raw(cid, eligible):
    return {"candidate_id":cid,"document_id":D,"revision_id":R,
            "anchor_status":"exact_unique_text" if eligible else "unresolved_text",
            "page_extraction_status":"extracted_unverified" if eligible else "partial",
            "validation_status":"verified" if eligible else "quarantined",
            "exact_quote":"தமிழ் evidence","page_number":2,"fact_validation_status":"claimed",
            "debug_private_trace":"never expose"}


class Evidence:
    def documents(self):
        return {"documents":[REV]}


@pytest.fixture
def example(tmp_path):
    calls=[]
    def discover(row, path):
        calls.append(row)
        return {"status":"complete","candidates":[raw(CID,True),raw(CID2,True),raw(UNRES,False)]}
    workspace=Workspace(tmp_path/"state",Evidence(),discover,ROLES)
    return workspace, calls, discover


@pytest.fixture
def request_http(example):
    workspace, _, _ = example
    verify={"verified-user-token":"user-sub","verified-admin-token":"admin-sub",
            "unknown-subject":"not-enrolled"}.get
    server=create_server(("127.0.0.1",0),workspace,verify)
    worker=threading.Thread(target=server.serve_forever)
    worker.start()
    def send(path, token=None, data=None, **headers):
        headers = {"Content-Type":"application/json", **headers}
        if token is not None:
            headers["Authorization"]="Bearer "+token
        req=Request(f"http://127.0.0.1:{server.server_port}"+path,headers=headers,
                    data=None if data is None else json.dumps(data).encode())
        try:
            with urlopen(req,timeout=3) as response:
                return response.status,json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code,json.load(exc)
    try:
        yield send
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_http_role_matrix_and_provisional_scope(example,request_http):
    workspace, calls, _=example
    assert workspace.poll_once()=="complete"
    assert workspace.poll_once()=="idle" and len(calls)==1
    assert request_http("/v1/revisions", **{"X-API-Key":"service","X-Role":"ADMINISTRATOR"})[0]==401
    assert request_http("/v1/me","unknown-subject")[0]==403
    token="verified-user-token"
    assert request_http("/v1/me",token, **{"X-Role":"ADMINISTRATOR"}) == (200,{"subject":"user-sub","role":"USER"})
    assert request_http("/v1/revisions",token)[1]["revisions"][0]["snapshot_sha256"] == S
    assert len(request_http(ROUTE+"?view=provisional",token)[1]["candidates"])==2
    result=request_http(ROUTE+"?view=unresolved",token)[1]["candidates"]
    assert result[0]["evidence"]["fact_validation_status"]=="not_verified"
    assert "debug_private_trace" not in repr(result)
    assert request_http(ROUTE+"?view=approved",token)[1]["candidates"]==[]
    assert request_http(AUDIT,token)[0]==403
    assert request_http(review_path(),token,{"action":"approve","version":1,"reason":"reviewed"},
                        **{"X-Role":"ADMINISTRATOR"})[0]==403
    assert request_http("/v1/admin/users",token,{"subject":"user-sub","role":"ADMINISTRATOR","reason":"try"})[0]==403


def test_admin_edit_and_review_never_change_evidence(example,request_http):
    workspace,_,_=example
    workspace.poll_once()
    admin="verified-admin-token"
    send=lambda path,data:request_http(path,admin,data)
    assert send(review_path(UNRES),{"action":"approve","version":1,"reason":"reviewed"})[0]==409
    assert send(review_path(),{"action":"edit","version":1,"reason":"reviewed","edits":{"exact_quote":"destroy"}})[0]==422
    status,obj=send(review_path(),{"action":"edit","version":1,"reason":"reviewed","edits":{"display_title":"Review annotation"}})
    changed=obj["candidate"]
    assert status==200 and changed["display"]["display_title"]=="Review annotation"
    assert changed["evidence"]["exact_quote"]=="தமிழ் evidence"
    assert send(review_path(),{"action":"approve","version":1,"reason":"reviewed"})[0]==409
    assert send(review_path(),{"action":"approve","version":2,"reason":"reviewed"})[0]==200
    out=request_http(ROUTE+"?view=approved","verified-user-token")[1]["candidates"]
    assert out[0]["status"]=="approved" and out[0]["evidence"]["fact_validation_status"]=="not_verified"
    history=request_http(AUDIT,admin)[1]["audit"]
    assert [event["action"] for event in history]==["edit","approve"]
    assert all(event["subject"]=="admin-sub" for event in history)


def test_admin_merge_and_revoke_survive_reopen(example,request_http):
    workspace,_,discover=example
    workspace.poll_once()
    admin="verified-admin-token"
    merge={"action":"merge","version":1,"reason":"same reviewed candidate","target":CID2,"target_version":1}
    assert request_http(review_path(),admin,merge)[0]==200
    assert request_http(review_path(CID2),admin,{"action":"reject","version":1,"reason":"stale"})[0]==409
    assert request_http("/v1/admin/users",admin,{"subject":"admin-sub","role":None,"reason":"remove"})[0]==409
    assert request_http("/v1/admin/users",admin,{"subject":"user-sub","role":None,"reason":"remove"})[0]==200
    assert request_http("/v1/me","verified-user-token")[0]==403
    reopened=Workspace(workspace.directory,Evidence(),discover,ROLES)
    assert reopened.poll_once()=="idle"
    with pytest.raises(WorkspaceError,match="denied"):
        reopened.principal("user-sub")
    assert [a["action"] for a in reopened.audit("admin-sub")]==["merge","set_user"]


def test_discovery_failure_not_replayed_and_next_revision_eligible(example):
    workspace,_,_=example
    later=dict(REV,revision_id="9"*64)
    workspace._evidence.documents=lambda:{"documents":[REV,later]}
    seen=[]
    def fail_then_pass(row,path):
        seen.append(row["revision_id"])
        if row==REV:
            raise EvidenceError("bad witness")
        return {"status":"complete","candidates":[]}
    workspace._discover=fail_then_pass
    assert [workspace.poll_once() for _ in range(3)]==["failed","complete","idle"]
    assert seen==[R,later["revision_id"]]


def test_engine_rechecks_scheduled_snapshot_before_writing(tmp_path):
    class Wrong:
        def read(self,d,r):
            return dict(REV,snapshot_sha256="1"*64), []
    discover=engine_discovery(Wrong(),"fixture-model","http://127.0.0.1:19491")
    target=tmp_path/"result"
    with pytest.raises(EvidenceError,match="no longer matches"):
        discover(REV,target)
    assert not target.exists()


def _response(data):
    i=io.BytesIO(json.dumps(data).encode())
    i.headers=Message()
    i.headers["Content-Type"]="application/json"
    return i


def test_introspection_claims_and_transport(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY","http://127.0.0.1:9999")
    verifier=IntrospectionVerifier("https://id.example/introspect","https://id.example","ke-audience","cl","secret",clock=lambda:100)
    assert not any(hasattr(h,"proxies") and h.proxies for h in verifier._opener.handlers)
    base={"active":True,"iss":"https://id.example","aud":["ke-audience"],"exp":200,"sub":"verified","role":"ADMINISTRATOR"}
    seen=[]
    def response(req,timeout):
        seen.append((req,timeout))
        return _response(base)
    monkeypatch.setattr(verifier._opener,"open",response)
    assert verifier("bearer-token")=="verified"
    req,timeout=seen[0]
    assert req.full_url=="https://id.example/introspect" and req.data==b"token=bearer-token" and timeout==5
    for key,value in [("active",1),("iss","other"),("aud","rag-only"),("sub",""),("exp",100),("exp",True),("nbf",101),("nbf",False),("token_type","refresh")]:
        monkeypatch.setattr(verifier._opener,"open",lambda *_a,**_k:_response(dict(base,**{key:value})))
        assert verifier("bearer-token") is None
    def redirect(*_a,**_kw):
        raise HTTPError("https://id.example",302,"redirect",Message(),io.BytesIO())
    monkeypatch.setattr(verifier._opener,"open",redirect)
    with pytest.raises(IdentityUnavailable):
        verifier("bearer-token")


def test_replaced_or_deleted_revisions_never_look_current(example,request_http):
    workspace,_,_=example
    assert workspace.poll_once()=="complete"
    assert request_http(ROUTE+"?view=provisional","verified-user-token")[0]==200
    workspace._evidence.documents=lambda:{"documents":[dict(REV,revision_id="9"*64)]}
    assert request_http(ROUTE+"?view=provisional","verified-user-token")[0]==404
    assert request_http("/v1/revisions","verified-user-token")[1]=={"revisions":[]}
    assert request_http(review_path(),"verified-admin-token",
                        {"action":"approve","version":1,"reason":"stale"})[0]==404
    workspace._evidence.documents=lambda:{"documents":[]}
    assert request_http(ROUTE+"?view=unresolved","verified-user-token")[0]==404


def test_stale_release_during_discovery_does_not_publish(example):
    workspace,_,_=example
    def discover(row,path):
        workspace._evidence.documents=lambda:{"documents":[]}
        return {"status":"complete","candidates":[raw(CID,True)]}
    workspace._discover=discover
    assert workspace.poll_once()=="superseded"
    workspace._evidence.documents=lambda:{"documents":[REV]}
    assert workspace.candidates("user-sub",D,R,"provisional")==[]


def test_two_instances_do_not_overlap_discovery(example):
    workspace,_,_=example
    entered, release = threading.Event(), threading.Event()
    def discover(row,path):
        entered.set()
        assert release.wait(3)
        return {"status":"complete","candidates":[]}
    workspace._discover=discover
    contender=Workspace(workspace.directory,Evidence(),discover,ROLES)
    outcome=[]
    thread=threading.Thread(target=lambda:outcome.append(workspace.poll_once()))
    thread.start()
    try:
        assert entered.wait(3)
        assert contender.poll_once()=="busy"
    finally:
        release.set()
        thread.join()
    assert outcome==["complete"] and contender.poll_once()=="idle"
