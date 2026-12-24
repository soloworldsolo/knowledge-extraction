import io
from hashlib import sha256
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
from knowledge_engine.collaborative_auth import IdentityUnavailable, IntrospectionVerifier, Principal
from knowledge_engine.collaborative_http import create_server
from knowledge_engine.evidence_client import EvidenceError


D,R,H,S="a"*64,"b"*64,"c"*64,"d"*64
REV={"document_id":D,"revision_id":R,"source_sha256":H,"snapshot_sha256":S,"available":True}
USER=Principal("user-sub","USER")
ADMIN=Principal("admin-sub","ADMINISTRATOR")
ROUTE=f"/v1/revisions/{D}/{R}/candidates"
AUDIT="/v1/admin/audit"
CID="cand-"+"e"*16
CID2="cand-"+"f"*16
UNRES="cand-"+"1"*16


def review_path(cid=CID):
    return f"/v1/admin/revisions/{D}/{R}/candidates/{cid}/review"


PEOPLE = {CID:("Iniya Raman","Iniya Raman recorded the event."),
          CID2:("இனியா ராமன்","இனியா ராமன் நிகழ்வைப் பதிவு செய்தார்.")}
PAGE_TEXT = "📑 " + "\n".join(quote for _,quote in PEOPLE.values()) + "\nதமிழ் evidence"
PAGE_DIGEST = sha256(PAGE_TEXT.encode()).hexdigest()


def raw(cid, eligible):
    person,quote=PEOPLE.get(cid,("Unknown","தமிழ் evidence"))
    start=PAGE_TEXT.index(quote)
    return {"candidate_id":cid,"document_id":D,"revision_id":R,"text_sha256":PAGE_DIGEST,
            "char_start":start,"char_end":start+len(quote),
            "anchor_status":"exact_unique_text" if eligible else "unresolved_text",
            "page_extraction_status":"extracted_unverified" if eligible else "partial",
            "validation_status":"verified" if eligible else "quarantined",
            "exact_quote":quote,"subject":person,"page_number":2,"fact_validation_status":"claimed",
            "debug_private_trace":"never expose"}


class Evidence:
    def documents(self):
        return {"documents":[REV]}

    def read(self, document, revision, *, max_pages):
        assert (document,revision,max_pages)==(D,R,128)
        texts=("Synthetic first page.",PAGE_TEXT)
        return dict(REV,page_count=2), [
            {"physical_page":i,"text":text,"text_sha256":sha256(text.encode()).hexdigest(),
             "extraction_status":"extracted_unverified","redacted":False,"geometry":None}
            for i,text in enumerate(texts,1)]


@pytest.fixture
def example(tmp_path):
    calls=[]
    def discover(row, path):
        calls.append(row)
        return {"status":"complete","candidates":[raw(CID,True),raw(CID2,True),raw(UNRES,False)]}
    workspace=Workspace(tmp_path/"state",Evidence(),discover)
    return workspace, calls, discover


@pytest.fixture
def request_http(example):
    workspace, _, _ = example
    verify={"verified-user-token":USER,"verified-admin-token":ADMIN,
            "new-shared-user":Principal("not-enrolled","USER")}.get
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
    assert request_http("/v1/me","new-shared-user") == (200,{"subject":"not-enrolled","role":"USER"})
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
    assert request_http("/v1/admin/users",token,{"subject":"user-sub","role":"ADMINISTRATOR","reason":"try"})[0]==404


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
    assert changed["evidence"]["exact_quote"]=="Iniya Raman recorded the event."
    assert send(review_path(),{"action":"approve","version":1,"reason":"reviewed"})[0]==409
    assert send(review_path(),{"action":"approve","version":2,"reason":"reviewed"})[0]==200
    out=request_http(ROUTE+"?view=approved","verified-user-token")[1]["candidates"]
    assert out[0]["status"]=="approved" and out[0]["evidence"]["fact_validation_status"]=="not_verified"
    history=request_http(AUDIT,admin)[1]["audit"]
    assert [event["action"] for event in history]==["edit","approve"]
    assert all(event["subject"]=="admin-sub" for event in history)


def test_admin_merge_survives_reopen_without_any_local_roles(example,request_http):
    workspace,_,discover=example
    workspace.poll_once()
    admin="verified-admin-token"
    merge={"action":"merge","version":1,"reason":"same reviewed candidate","target":CID2,"target_version":1}
    assert request_http(review_path(),admin,merge)[0]==200
    assert request_http(review_path(CID2),admin,{"action":"reject","version":1,"reason":"stale"})[0]==409
    assert request_http("/v1/admin/users",admin,{"subject":"admin-sub","role":None,"reason":"remove"})[0]==404
    reopened=Workspace(workspace.directory,Evidence(),discover)
    assert reopened.poll_once()=="idle"
    with pytest.raises(WorkspaceError,match="denied"):
        reopened.principal("spoofed")
    state=json.loads((workspace.directory/"workspace.json").read_bytes())
    assert "roles" not in state
    assert [a["action"] for a in reopened.audit(ADMIN)]==["merge"]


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
        def read(self,d,r,*,max_pages):
            assert max_pages == 64
            return dict(REV,snapshot_sha256="1"*64), []
    discover=engine_discovery(Wrong(),"fixture-model","http://127.0.0.1:19491")
    target=tmp_path/"result"
    with pytest.raises(EvidenceError,match="no longer matches"):
        discover(REV,target)
    assert not target.exists()


def _response(data):
    i=io.BytesIO(json.dumps(data).encode())
    i.status=200
    i.geturl=lambda: "https://id.example/introspect"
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
    assert verifier("bearer-token") is None
    base["soloworld_role"]="USER"
    assert verifier("bearer-token")==Principal("verified","USER")
    base["soloworld_role"]="ADMINISTRATOR"
    assert verifier("bearer-token")==Principal("verified","ADMINISTRATOR")
    req,timeout=seen[0]
    assert req.full_url=="https://id.example/introspect" and req.data==b"token=bearer-token" and timeout==5
    for key,value in [("active",1),("iss","other"),("aud","rag-only"),("sub",""),("exp",100),("exp",True),("nbf",101),("nbf",False),("token_type","refresh"),("soloworld_role",None),("soloworld_role","admin"),("soloworld_role",["ADMINISTRATOR"])]:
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
    assert workspace.candidates(USER,D,R,"provisional")==[]


def test_two_instances_do_not_overlap_discovery(example):
    workspace,_,_=example
    entered, release = threading.Event(), threading.Event()
    def discover(row,path):
        entered.set()
        assert release.wait(3)
        return {"status":"complete","candidates":[]}
    workspace._discover=discover
    contender=Workspace(workspace.directory,Evidence(),discover)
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


def test_same_token_rechecks_idp_role_and_revocation_at_each_http_request(example, monkeypatch):
    workspace,_,_=example
    assert workspace.poll_once()=="complete"
    verifier=IntrospectionVerifier("https://id.example/introspect","https://id.example","shared-audience",
                                    "ke-backend","fictional-secret",clock=lambda:100)
    claims={"active":True,"iss":"https://id.example","aud":"shared-audience","exp":200,
            "sub":"new-account","soloworld_role":"USER"}
    introspected=[]
    def fake(req,timeout):
        introspected.append(req.data)
        return _response(claims)
    monkeypatch.setattr(verifier._opener,"open",fake)
    server=create_server(("127.0.0.1",0),workspace,verifier)
    worker=threading.Thread(target=server.serve_forever)
    worker.start()
    def get(path):
        req=Request(f"http://127.0.0.1:{server.server_port}"+path,
                    headers={"Authorization":"Bearer shared-token","X-Role":"ADMINISTRATOR"})
        try:
            with urlopen(req,timeout=3) as response:
                return response.status,json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code,json.load(exc)
    try:
        assert get("/v1/me")== (200,{"subject":"new-account","role":"USER"})
        assert get(AUDIT)[0]==403
        claims["soloworld_role"]="ADMINISTRATOR"
        assert get(AUDIT)[0]==200
        del claims["soloworld_role"]
        assert get(AUDIT)[0]==401
        claims["soloworld_role"]="unknown"
        assert get("/v1/me")[0]==401
        claims["active"]=False
        assert get(ROUTE+"?view=provisional")[0]==401
        assert introspected==[b"token=shared-token"]*6
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_durable_revision_timings_are_visible_and_reloaded(example,request_http):
    workspace,_,discover=example
    workspace._clock=iter([101,102,107]).__next__
    def measured(row,path):
        return {**discover(row,path),"engine_durations_ms":{"evidence_input":7.2,"pass_a":13.5,"pass_b":2.3,"report":1.0}}
    workspace._discover=measured
    assert workspace.poll_once()=="complete"
    status,result=request_http("/v1/revisions","verified-user-token")
    assert status==200
    row=result["revisions"][0]
    assert (row["discovered_at"],row["started_at"],row["completed_at"])==(101,102,107)
    assert row["engine_durations_ms"]["pass_a"]==13.5
    assert row["engine_durations_ms"]["pass_b"]==2.3
    assert row["engine_durations_ms"]["total"]>=0
    assert Workspace(workspace.directory,Evidence(),discover).revisions(USER)==[row]


def test_identity_link_admin_only_and_no_factual_rewrite(example,request_http):
    workspace,_,_=example
    assert workspace.poll_once()=="complete"
    admin, ordinary="verified-admin-token","verified-user-token"
    path=f"/v1/admin/revisions/{D}/{R}/identity-links"
    read_path=f"/v1/revisions/{D}/{R}/identity-links"
    left={"candidate_id":CID,"candidate_version":1,"field":"subject"}
    right={"candidate_id":CID2,"candidate_version":1,"field":"subject"}
    decision={"left":left,"right":right,"reason":"Reviewed the two names against the cited register"}
    assert request_http(path,ordinary,decision)[0]==403
    assert request_http(path,admin,{**decision,"left":{**left,"candidate_id":UNRES}})[0]==409
    assert request_http(path,admin,{**decision,"left":{**left,"field":"object"}})[0]==409
    assert request_http(path,admin,{**decision,"right":{**right,"candidate_version":2}})[0]==409
    status,value=request_http(path,admin,decision)
    assert status==200
    link=value["identity_link"]
    assert link["status"]=="human_confirmed_same_revision"
    assert [name["source_name"] for name in (link["left"],link["right"])]==["Iniya Raman","இனியா ராமன்"]
    assert [name["physical_page"] for name in (link["left"],link["right"])]==[2,2]
    assert request_http(path,admin,{**decision,"left":right,"right":left})[0]==409
    assert request_http(read_path,ordinary)==(200,{"identity_links":[link]})
    records=request_http(ROUTE+"?view=provisional",ordinary)[1]["candidates"]
    assert len(records)==2 and all(c["version"]==1 and not c["display"] for c in records)
    assert request_http(AUDIT,admin)[1]["audit"][-1]["action"]=="link_identity"
    assert request_http(review_path(CID2),admin,{"action":"reject","version":1,"reason":"later concern"})[0]==200
    assert request_http(read_path,ordinary)==(200,{"identity_links":[]})
    workspace._evidence.documents=lambda:{"documents":[]}
    assert request_http(read_path,ordinary)[0]==404

def test_workspace_lock_checks_existing_private_regular_file(example, tmp_path):
    workspace, _, _ = example
    lock = tmp_path / "scratch-lock"
    with workspace._locked(lock) as acquired:
        assert acquired
    assert lock.stat().st_mode & 0o777 == 0o600
    lock.chmod(0o644)
    with pytest.raises(WorkspaceError, match="Unsafe workspace lock") as rejected:
        with workspace._locked(lock):
            pytest.fail("Nonprivate lock was accepted")
    assert rejected.value.code == 503
    lock.chmod(0o600)
    symlink = tmp_path / "scratch-link"
    symlink.symlink_to(lock)
    with pytest.raises(OSError):
        with workspace._locked(symlink):
            pytest.fail("A symlink became the workspace lock")
    with workspace._locked(lock) as acquired:
        assert acquired
