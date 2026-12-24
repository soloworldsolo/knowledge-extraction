"""Legacy administrator approval and merge require independent current witness bytes; model-free."""
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from unittest import TestCase

from knowledge_engine.collaborative import Workspace, WorkspaceError
from knowledge_engine.collaborative_auth import Principal
from knowledge_engine.collaborative_http import create_server
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError

D,R,H,S = (c*64 for c in "abcd")
CID = "cand-" + "e"*16
CID2 = "cand-" + "f"*16
ADMIN, USER = Principal("admin-sub", "ADMINISTRATOR"), Principal("user-sub", "USER")
QUOTE = "தமிழ் evidence witness"
QUOTE2 = "Distinct evidence statement"
TEXT = "📑 " + QUOTE + "\n" + QUOTE2 + " end"


def witness(cid=CID, quote=QUOTE):
    return {"candidate_id":cid,"document_id":D,"revision_id":R,"text_sha256":sha256(TEXT.encode()).hexdigest(),
        "page_number":1,"exact_quote":quote,"char_start":TEXT.index(quote),"char_end":TEXT.index(quote)+len(quote),
        "validation_status":"verified","anchor_status":"exact_unique_text","page_extraction_status":"extracted_unverified"}


class Authority:
    """Actual strict EvidenceClient, only its transport replaced by authored fixtures."""
    def __init__(self):
        self.client = EvidenceClient("https://fixture.invalid", "synthetic-key", attempts=1)
        self.client._request = self.request
        self.roster = {"document_id":D,"revision_id":R,"source_sha256":H,"snapshot_sha256":S,"available":True}
        self.manifest = {**self.roster,"page_count":1}
        self.page = {"physical_page":1,"text":TEXT,"text_sha256":sha256(TEXT.encode()).hexdigest(),
                     "extraction_status":"extracted_unverified","redacted":False,"geometry":None}
        self.unavailable = False
        self.reads = 0

    def request(self, path, body=None):
        assert body is None, "Legacy approval must not reconcile/admit or mutate upstream"
        if path == "/documents": return {"documents":[deepcopy(self.roster)]}
        if self.unavailable: raise EvidenceError("Synthetic source unavailable")
        if path == f"/documents/{D}/revisions/{R}": return deepcopy(self.manifest)
        assert path == f"/documents/{D}/revisions/{R}/pages?offset=0&limit=25"
        self.reads += 1
        return {**self.manifest,"next_offset":None,"pages":[deepcopy(self.page)]}


@contextmanager
def http_client(workspace, verify):
    with create_server(("127.0.0.1",0),workspace,verify,poll_interval=None) as server:
        worker=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
        worker.start()
        try:
            def send(token, payload=None):
                conn=HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                try:
                    data=json.dumps(payload or {"action":"approve","version":1,"reason":"Reviewed synthetic evidence"})
                    conn.request("POST",f"/v1/admin/revisions/{D}/{R}/candidates/{CID}/review",body=data,
                        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
                    response=conn.getresponse()
                    status=response.status
                    response.read()
                    return status
                finally: conn.close()
            yield send
        finally:
            server.shutdown()
            worker.join(2)
            assert not worker.is_alive()


class LegacyApprovalWitnessTests(TestCase):
    def seed(self, candidate=None, authority=None, additional=None):
        scratch=TemporaryDirectory(); self.addCleanup(scratch.cleanup)
        authority=authority or Authority()
        row=candidate if candidate is not None else witness()
        ws=Workspace(Path(scratch.name)/"state",authority.client,
                     lambda *_:{"status":"complete","candidates":[deepcopy(row)] + deepcopy(additional or [])})
        self.assertEqual(ws.poll_once(),"complete")
        return ws,authority

    def approve(self,ws,*,subject=ADMIN,reauthorize=None):
        return ws.review(subject,D,R,CID,"approve",1,"Reviewed synthetic evidence",reauthorize=reauthorize)

    def withheld(self,ws,call,code=409):
        before=ws._state.read_bytes()
        with self.assertRaises(WorkspaceError) as failure: call()
        self.assertEqual(failure.exception.code,code)
        self.assertEqual(ws._state.read_bytes(),before)
        self.assertEqual(ws.audit(ADMIN),[])

    def test_eligible_label_cannot_approve_invalid_or_unmatched_witness(self):
        for key,value in (("char_start",None),("char_start",True),("char_end",0),("page_number",2),
                          ("text_sha256","9"*64),("char_start",1),("exact_quote","Different quote"),("exact_quote","  ")):
            with self.subTest(key=key,value=value):
                ws,_=self.seed({**witness(),key:value})
                self.assertIs(ws.candidates(USER,D,R,"provisional")[0]["eligible"],True)
                self.withheld(ws,lambda:self.approve(ws))
                self.assertEqual(ws.review(ADMIN,D,R,CID,"reject",1,"No verified evidence")["status"],"rejected")

    def test_current_authority_must_verify_witness_before_mutation(self):
        for variant in ("unavailable","manifest","page_count","physical_page","redacted","unknown_redaction","partial","text_hash","duplicate_quote"):
            with self.subTest(variant=variant):
                row=witness();authority=Authority()
                if variant=="duplicate_quote":
                    text=TEXT+"\n"+QUOTE;digest=sha256(text.encode()).hexdigest()
                    row["text_sha256"]=digest;authority.page.update(text=text,text_sha256=digest)
                ws,_=self.seed(row,authority)
                if variant=="unavailable": authority.unavailable=True
                elif variant=="manifest": authority.manifest["snapshot_sha256"]="7"*64
                elif variant=="page_count": authority.manifest["page_count"]=2
                elif variant=="physical_page": authority.page["physical_page"]=2
                elif variant=="redacted": authority.page["redacted"]=True
                elif variant=="unknown_redaction": authority.page.pop("redacted")
                elif variant=="partial": authority.page["extraction_status"]="partial"
                elif variant=="text_hash": authority.page["text"]+=" changed"
                self.withheld(ws,lambda:self.approve(ws))

    def test_stale_roster_and_changed_principal_withhold_then_exact_approval(self):
        ws,authority=self.seed();original=authority.client.read
        def read(*args,**kwargs):
            result=original(*args,**kwargs);authority.roster["snapshot_sha256"]="7"*64;return result
        authority.client.read=read
        self.withheld(ws,lambda:self.approve(ws),code=404)
        authority.roster["snapshot_sha256"]=S;authority.client.read=original
        def demoted(): raise WorkspaceError(403,"Workspace permission changed; sign in again")
        self.withheld(ws,lambda:self.approve(ws,reauthorize=demoted),code=403)
        self.withheld(ws,lambda:self.approve(ws,subject=USER),code=403)
        result=self.approve(ws)
        self.assertEqual((result["status"],result["version"]),("approved",2))
        self.assertEqual(result["evidence"]["fact_validation_status"],"not_verified")
        self.assertEqual([event["action"] for event in ws.audit(ADMIN)],["approve"])

    def test_concurrent_edit_cannot_be_overwritten_by_legacy_approval(self):
        ws,authority=self.seed();original=authority.client.read
        def read(*args,**kwargs):
            result=original(*args,**kwargs)
            changed=ws.review(ADMIN,D,R,CID,"edit",1,"Another reviewed note",edits={"review_note":"new"})
            self.assertEqual(changed["version"],2)
            return result
        authority.client.read=read
        with self.assertRaises(WorkspaceError) as exc: self.approve(ws)
        self.assertEqual(exc.exception.code,409)
        candidate,=ws.candidates(USER,D,R,"provisional")
        self.assertEqual((candidate["version"],candidate["display"]["review_note"]),(2,"new"))
        self.assertEqual([event["action"] for event in ws.audit(ADMIN)],["edit"])

    def test_http_approve_rejects_invalid_witness_independently_of_frontend(self):
        ws,_=self.seed({**witness(),"char_start":None})
        before=ws._state.read_bytes()
        with http_client(ws,{"human-admin":ADMIN,"human-user":USER}.get) as send:
            self.assertEqual(send("human-user"),403)
            self.assertEqual(send("human-admin"),409)
        self.assertEqual(ws._state.read_bytes(),before);self.assertEqual(ws.audit(ADMIN),[])

    def test_http_reverifies_same_human_after_legacy_authority_read(self):
        ws,authority=self.seed();original=authority.client.read;current={"principal":ADMIN}
        def read(*args,**kwargs):
            result=original(*args,**kwargs);current["principal"]=USER;return result
        authority.client.read=read
        before=ws._state.read_bytes()
        with http_client(ws,lambda token:current["principal"] if token=="human-admin" else None) as send:
            self.assertEqual(send("human-admin"),403)
        self.assertEqual(ws._state.read_bytes(),before);self.assertEqual(ws.audit(ADMIN),[])


    def merge(self, ws, *, target=CID2, target_version=1, subject=ADMIN, reauthorize=None):
        return ws.review(subject,D,R,CID,"merge",1,"Reviewed synthetic duplicate",
                         target=target,target_version=target_version,reauthorize=reauthorize)

    def test_legacy_merge_verifies_both_exact_witnesses_once_before_mutation(self):
        ws,authority=self.seed(additional=[witness(CID2,QUOTE2)])
        result=self.merge(ws)
        self.assertEqual((result["status"],result["version"]),("merged",2))
        candidate,=ws.candidates(USER,D,R,"provisional")
        self.assertEqual((candidate["candidate_id"],candidate["version"]),(CID2,2))
        self.assertEqual(authority.reads,1)
        self.assertEqual([event["action"] for event in ws.audit(ADMIN)],["merge"])

    def test_legacy_merge_withholds_invalid_source_or_target_and_stale_identity(self):
        for cid,quote in ((CID,QUOTE),(CID2,QUOTE2)):
            for key,value in (("char_start",None),("char_start",True),("text_sha256","9"*64),
                              ("page_number",2),("char_end",1),("exact_quote","Different quote")):
                with self.subTest(cid=cid,key=key):
                    row=witness(cid,quote);row[key]=value
                    source=row if cid==CID else witness()
                    other=row if cid==CID2 else witness(CID2,QUOTE2)
                    ws,_=self.seed(source,additional=[other])
                    self.assertEqual(len(ws.candidates(USER,D,R,"provisional")),2)
                    self.withheld(ws,lambda:self.merge(ws))
        ws,_=self.seed(additional=[witness(CID2,QUOTE2)])
        for target,version,code in ((CID,1,409),("cand-"+"1"*16,1,409),(CID2,2,409),(CID2,True,422)):
            with self.subTest(target=target,version=version):
                self.withheld(ws,lambda:self.merge(ws,target=target,target_version=version),code)
        self.withheld(ws,lambda:self.merge(ws,subject=USER),403)
        self.withheld(ws,lambda:self.merge(ws,reauthorize=lambda:(_ for _ in ()).throw(
            WorkspaceError(403,"Workspace permission changed"))),403)

    def test_legacy_merge_refuses_stale_current_roster_and_concurrent_target_edit(self):
        ws,authority=self.seed(additional=[witness(CID2,QUOTE2)])
        original=authority.client.read
        def stale(*args,**kwargs):
            result=original(*args,**kwargs);authority.roster["snapshot_sha256"]="7"*64;return result
        authority.client.read=stale
        self.withheld(ws,lambda:self.merge(ws),404)
        authority.roster["snapshot_sha256"]=S
        def changed(*args,**kwargs):
            result=original(*args,**kwargs)
            ws.review(ADMIN,D,R,CID2,"edit",1,"Concurrent correction",edits={"review_note":"new"})
            return result
        authority.client.read=changed
        with self.assertRaises(WorkspaceError) as failure:self.merge(ws)
        self.assertEqual(failure.exception.code,409)
        rows={r["candidate_id"]:r for r in ws.candidates(USER,D,R,"provisional")}
        self.assertEqual(rows[CID]["version"],1)
        self.assertEqual((rows[CID2]["version"],rows[CID2]["display"]["review_note"]),(2,"new"))
        self.assertEqual([event["action"] for event in ws.audit(ADMIN)],["edit"])

    def test_http_merge_reverifies_same_human_after_current_witness_read(self):
        ws,authority=self.seed(additional=[witness(CID2,QUOTE2)])
        original=authority.client.read;current={"principal":ADMIN}
        def read(*args,**kwargs):
            result=original(*args,**kwargs);current["principal"]=USER;return result
        authority.client.read=read
        before=ws._state.read_bytes()
        payload={"action":"merge","version":1,"reason":"Verified synthetic","target":CID2,"target_version":1}
        with http_client(ws,lambda token:current["principal"] if token=="human-admin" else None) as send:
            self.assertEqual(send("human-admin",payload),403)
        self.assertEqual(ws._state.read_bytes(),before)
        self.assertEqual(ws.audit(ADMIN),[])
