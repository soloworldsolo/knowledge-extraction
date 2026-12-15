"""Defensive workflow qualification through KE HTTP and owned synthetic authorities."""
from contextlib import contextmanager
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request,urlopen

import pytest

from knowledge_engine.collaborative_http import create_server
from knowledge_engine.evidence_client import EvidenceError,canonical_sha256
from test_affirmative_guard import Authority, observed_cid, receipt_path, review, setup
from test_collaborative import USER,ADMIN
from test_review_workspace_catalogue import client

MACHINE_KEY="synthetic_observer_key_only" * 2
ROUTE="/v1/workspace/guarded-receipt-lifecycle"


@contextmanager
def observer(workspace, *, enabled=True):
    tokens={"human-user":USER,"human-admin":ADMIN}
    service=create_server(("127.0.0.1",0),workspace,tokens.get,approved_receipts=True,
                          lifecycle_key=MACHINE_KEY if enabled else None)
    thread=threading.Thread(target=service.serve_forever)
    thread.start()
    def send(body, *, key=MACHINE_KEY, headers=None, path=ROUTE):
        outgoing={"Content-Type":"application/json", **(headers or {})}
        if key is not None:
            outgoing["X-KE-Lifecycle-Key"]=key
        request = Request(f"http://127.0.0.1:{service.server_port}{path}",method="POST",
                          headers=outgoing,data=json.dumps(body).encode())
        try:
            with urlopen(request,timeout=3) as response:
                assert response.headers["Cache-Control"]=="no-store"
                return response.status,json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code,json.load(exc)
    try:
        yield send
    finally:
        service.shutdown()
        thread.join()
        service.server_close()


class RAG(Authority):
    def __init__(self):
        super().__init__()
        self.retirement="unknown"
        self.retirement_requests=[]
        self.valid_retirement_binding=True
    def request(self,path,body=None):
        if not self.available:
            raise EvidenceError("Fixture unavailable")
        if path=="/activation-state":
            self.retirement_requests.append(dict(body))
            return {"binding":dict(body),"state":self.retirement,
                    "binding_sha256":canonical_sha256(body) if self.valid_retirement_binding else "0"*64}
        return super().request(path,body)


def approval(ws):
    assert ws.poll_once()=="complete"
    with client(ws,approved_receipts=True) as request:
        cid=observed_cid(request)
        assert review(request,cid=cid)[0]==200
        status,body,_=request(receipt_path(cid,2))
        assert status==200
        return ws._receipt_lifecycle_pins(body["receipt"])


def state(expected,decision):
    return {"schema":1,"decision":decision,"binding_sha256":canonical_sha256(expected)}


def test_machine_only_current_unknown_outage_and_offline_human_revocation(tmp_path):
    upstream=RAG()
    ws=setup(tmp_path,upstream)
    exact=approval(ws)
    with observer(ws) as send:
        assert send(exact)==(200,state(exact,"current"))
        assert send(exact,key=None)[0]==403
        assert send(exact,key="z"*40)[0]==403
        assert send(exact,headers={"Authorization":"Bearer human-admin"})[0]==403
        assert send(exact,headers={"Cookie":"browser=session"})[0]==403
        assert send(exact,headers={"Origin":"https://fixture.invalid"})[0]==403
        assert send(exact,path="/v1/admin/audit")[0] == 401
        for field in ("source_sha256","snapshot_sha256","original_id","receipt_sha256","activation_lineage"):
            wrong=dict(exact,**{field:"0"*64})
            assert send(wrong)==(200,state(wrong,"unknown"))
        assert send(dict(exact,version=True))[0]==422
        assert send(dict(exact,caller_supplied_actor="human-admin"))[0]==422
        upstream.available=False
        assert send(exact)[0]==503
    with client(ws,approved_receipts=True) as send:
        assert review(send,cid=exact["candidate_id"],version=2,action="reject",token="human-user")[0]==403
        assert review(send,cid=exact["candidate_id"],version=2,action="reject")[0]==200
    ws=setup(tmp_path,upstream)  # separate server/reload same durable fixture ledger
    with observer(ws) as send:
        assert send(exact)==(200,state(exact,"revoked"))
        wrong=dict(exact,receipt_sha256="0"*64)
        assert send(wrong)==(200,state(wrong,"unknown"))
    with observer(ws,enabled=False) as send:
        assert send(exact)[0]==404


def test_exact_retirement_binding_read_only_and_generic_stale_is_unknown(tmp_path):
    upstream=RAG()
    ws=setup(tmp_path,upstream)
    exact=approval(ws)
    upstream.lineage="4"*64
    with observer(ws) as send:
        assert send(exact)==(200,state(exact,"unknown"))
        upstream.retirement="retired"
        upstream.valid_retirement_binding=False
        assert send(exact)[0]==503
        upstream.valid_retirement_binding=True
        assert send(exact)==(200,state(exact,"retired"))
        assert upstream.retirement_requests[-1]=={k:v for k,v in exact.items()
            if k not in {"receipt_sha256","version","candidate_id"}}
        assert ws.poll_once()=="complete"  # re-enrollment archives formerly reviewed epoch
        assert send(exact)==(200,state(exact,"retired"))


def test_direct_edit_durably_withdraws_previous_review_through_successive_review(tmp_path):
    upstream=RAG()
    ws=setup(tmp_path,upstream)
    exact=approval(ws)
    with client(ws,approved_receipts=True) as send:
        from test_affirmative_guard import REVIEW_ARGS
        from test_collaborative import review_path
        edit={"action":"edit","version":2,"reason":"Updated label only","edits":{"display_title":"Fixture"}}
        assert send(review_path(exact["candidate_id"]),"human-admin",edit,**REVIEW_ARGS)[0]==200
        assert review(send,cid=exact["candidate_id"],version=3,action="approve")[0]==200
        status,body,_=send(receipt_path(exact["candidate_id"],4))
        assert status==200
        independent=ws._receipt_lifecycle_pins(body["receipt"])
    ws=setup(tmp_path,upstream)
    with observer(ws) as send:
        assert send(exact)==(200,state(exact,"revoked"))
        assert send(independent)==(200,state(independent,"current"))
        wrong=dict(exact, receipt_sha256="0"*64)
        assert send(wrong)==(200,state(wrong,"unknown"))
