"""SK-018: isolated Workspace + LangExtract worker matrix, no live model transport."""
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
from itertools import product
import json
import logging
from pathlib import Path
import tempfile
from unittest.mock import patch

from langextract import chunking
from langextract.core.tokenizer import RegexTokenizer
from langextract.core.exceptions import InferenceRuntimeError
from langextract.providers.ollama import OllamaLanguageModel
import requests

from knowledge_engine.collaborative import Workspace, WorkspaceError, engine_discovery
from knowledge_engine.collaborative_auth import Principal
from knowledge_engine.evidence_client import EvidenceError

D,R,S,H = ("a"*64,"b"*64,"c"*64,"d"*64)
USER = Principal("fixture-user","USER")
ADMIN = Principal("fixture-admin","ADMINISTRATOR")
REV = dict(document_id=D,revision_id=R,source_sha256=S,snapshot_sha256=H,available=True,
           page_count=3,source_name="Authored release controls")
KNOWN = "INR 14.25"
UNKNOWN = "₹ 17.500"
TRUNCATED = "INR 42"
STANDALONE = "USD 7.25"
WRAPPED = "அறிக்கை\nஇன்று பதிவானது"
ACTION = "அறிக்கை இன்று பதிவானது"
A = "Juniper filing code A17"
B = "Cedar docket code B29"
C = "Maple\nhearing code C37"
C_FOLDED = "Maple hearing code C37"
PARTIAL = "முழுமையற்ற பதிவு"
EMPTY = '{"extractions":[]}'

def data(text,n,status="extracted_unverified"):
    return dict(physical_page=n,extraction_status=status,text=text,text_sha256=sha256(text.encode()).hexdigest())

def fixtures():
    p1 = data(f"Financial controls:\nAmount: {KNOWN}.\nUnknown amount: {UNKNOWN}.\n"
              f"Future estimate: {TRUNCATED} lakh.\nAnother amount: {STANDALONE}.\nReport:\n{WRAPPED}.", 1)
    p2 = data("\n\n".join(f"{q} " + "ordinary form description " * 13 + "ends." for q in (A,B,C)), 2)
    p3 = data(PARTIAL+".",3,"partial")
    assert len(list(chunking.ChunkIterator(p1["text"],600,RegexTokenizer())))==1
    assert [next(q for q in (A,B,C) if q in c.chunk_text)
            for c in chunking.ChunkIterator(p2["text"],600,RegexTokenizer())]==[A,B,C]
    return p1,p2,p3

def reply(rows):
    return json.dumps({"extractions":[{kind:quote} for kind,quote in rows]},ensure_ascii=False)

class OfflineViolation(BaseException):
    pass

class EvidenceFixture:
    def __init__(self,pages,*,stale=False):
        self.pages=list(pages)
        self.rev={**REV,"page_count":len(pages)}
        self.stale=stale
    def documents(self):
        return {"documents":[self.rev]}
    def read(self,document,revision):
        assert (document,revision)==(D,R)
        return self.rev if not self.stale else {**self.rev,"snapshot_sha256":"f"*64}, self.pages

@contextmanager
def scripted(pages):
    # B uses a separate prompt section. No response is ever sent to a live model.
    calls=[]
    script={
        "page1":reply([("amount",q) for q in (KNOWN,UNKNOWN,TRUNCATED,STANDALONE)]+[("action",ACTION)]),
        "a":reply([("case",A),("wrong_scope",C),("wrong_scope_variant",C_FOLDED)]),
        "c":reply([("case",C)]),
        "p3":reply([("action",PARTIAL)]),
    }
    def send(self,url,payload,request_timeout,num_threads,model):
        prompt=payload["prompt"]
        if "Discovered statements:" in prompt:
            calls.append("pass_b")
            return {"response":EMPTY}
        if "Financial controls:" in prompt:
            key="page1"
        elif A in prompt:
            key="a"
        elif B in prompt:
            key="b"
        elif C in prompt:
            key="c"
        elif PARTIAL in prompt:
            key="p3"
        else:
            raise OfflineViolation("unrecognized mock extraction request")
        if key in calls:
            raise OfflineViolation("duplicate or retry in Pass A")
        calls.append(key)
        if key=="b":
            e=requests.exceptions.ReadTimeout("scripted timeout")
            raise InferenceRuntimeError("timeout",original=e,provider="Ollama") from e
        return {"response":script[key]}
    def forbid(*args,**kwargs):
        raise OfflineViolation("live network blocked")
    with patch.object(OllamaLanguageModel,"_post_ollama_json",send), patch.object(requests.sessions.Session,"request",forbid):
        yield calls

def rejected(workspace,row,principal,expected):
    try:
        workspace.review(principal,D,R,row["candidate_id"],"approve",row["version"],"Fixture only")
    except WorkspaceError as exc:
        assert exc.code==expected,(exc.code,expected)
    else:
        raise AssertionError("unexpected approval")

def scenario(root,numeric,anchor,complete):
    pages=fixtures()
    evidence=EvidenceFixture(pages)
    config={"numeric_fidelity":numeric,"canonical_anchor_recovery":anchor,"extraction_completeness":complete}
    pipeline=engine_discovery(evidence,"qwen3.5:latest","http://127.0.0.1:9",
                              **({key: True for key,value in config.items() if value}))
    ws=Workspace(root,evidence,pipeline)
    with scripted(pages) as calls:
        assert ws.poll_once()=="incomplete"
        assert ws.poll_once()=="idle"
    state=json.loads((root/"workspace.json").read_text())
    rev,=state["revisions"].values()
    rows=list(rev["candidates"].values())
    def view(q,predicate=lambda _:True):
        row,=[x for x in rows if x["evidence"]["exact_quote"]==q and predicate(x)]
        return row
    known=view(KNOWN)
    unknown=view(UNKNOWN)
    scaled=view(TRUNCATED)
    assert known["status"]=="provisional"
    assert known["evidence"]["char_end"]-known["evidence"]["char_start"]==len(KNOWN)
    assert unknown["status"]==("unresolved" if numeric else "provisional")
    assert scaled["status"]==("unresolved" if numeric else "provisional")
    if numeric:
        assert unknown["evidence"]["numeric_observation"]["currency"] is None
        assert scaled["evidence"]["numeric_observation"]["decimal"] is None
        assert view(STANDALONE)["evidence"]["numeric_observation"]["currency"]=="USD"
        rejected(ws,scaled,ADMIN,409)
        rejected(ws,unknown,ADMIN,409)
    else:
        assert "numeric_observation" not in unknown["evidence"]
    witness_row=view(ACTION)
    assert witness_row["status"]=="unresolved"
    assert ("canonical_anchor_recovery" in witness_row["evidence"]) is anchor
    if anchor:
        w=witness_row["evidence"]["canonical_anchor_recovery"]
        assert (w["canonical_quote"],w["model_quote"])==(WRAPPED,ACTION)
        assert pages[0]["text"][w["canonical_quote_start"]:w["canonical_quote_end"]]==WRAPPED
    rejected(ws,witness_row,ADMIN,409)
    rejected(ws,known,USER,403)
    assert view(PARTIAL)["status"]=="unresolved"
    assert all(row["status"]!="approved" for row in rows)
    model_scoped=[row for row in rows if row["evidence"]["page_number"]==2]
    if complete:
        assert "c" in calls
        assert view(A)["status"]=="provisional"
        assert view(C,lambda x:x["evidence"]["knowledge_type"]=="case")["status"]=="provisional"
        exact=view(C,lambda x:x["evidence"]["knowledge_type"]=="wrong_scope")
        variant=view(C_FOLDED)
        for row in (exact,variant):
            assert row["status"]=="unresolved" and row["evidence"]["char_start"] is None
            assert "canonical_anchor_recovery" not in row["evidence"]
        # Locate exactly the one worker artifact rather than assuming how Workspace builds keys.
        receipt_file,=root.glob("*/extraction_completeness.json")
        report=json.loads(receipt_file.read_text())
        p2=report["pages"][1]
        assert p2["outcome"]=="partial"
        assert [c["outcome"] for c in p2["chunks"]]==["valid_nonempty","timeout","valid_nonempty"]
        assert p2["retained_count"]==4
    else:
        assert "c" not in calls and not model_scoped
        assert not list(root.glob("*/extraction_completeness.json"))
    for item in rows:
        raw=item["evidence"]
        p=pages[raw["page_number"]-1]
        assert raw["document_id"]==D and raw["revision_id"]==R and raw["text_sha256"]==p["text_sha256"]
        start,end=raw["char_start"],raw["char_end"]
        if start is not None:
            assert p["text"][start:end]==raw["exact_quote"]
    evidence.rev={**evidence.rev,"revision_id":"9"*64}
    rejected(ws,known,ADMIN,404)
    return dict(flags=list(config.values()),status=rev["status"],
                exact=sum(row["evidence"]["anchor_status"]=="exact_unique_text" for row in rows),
                provisional=sum(row["status"]=="provisional" for row in rows),
                unresolved=sum(row["status"]=="unresolved" for row in rows),
                whitespace_witnesses=sum("canonical_anchor_recovery" in row["evidence"] for row in rows),
                successful_page2_siblings=2 if complete else 0,
                incorrect_bindings=0,semantic_accuracy=None)

def stale(root):
    pages=fixtures()
    evidence=EvidenceFixture(pages,stale=True)
    discover=engine_discovery(evidence,"qwen3.5:latest","http://127.0.0.1:9",
                              numeric_fidelity=True,canonical_anchor_recovery=True,
                              extraction_completeness=True)
    with scripted(pages) as calls:
        try:
            discover(evidence.rev,root)
        except EvidenceError as e:
            assert "no longer matches" in str(e)
        else:
            raise AssertionError("stale snapshot accepted")
        assert not calls and not root.exists()

if __name__=="__main__":
    assert version("langextract")=="1.7.2"
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory(prefix="sk018-matrix-") as d:
        root=Path(d)
        outcomes=[scenario(root/("cell-"+str(i)),*flags)
                  for i,flags in enumerate(product([False,True],repeat=3))]
        stale(root/"stale")
        print(json.dumps(dict(cells=outcomes,stale_before_processing="blocked_without_writes_or_calls",
                              stale_review="blocked_in_all_cells",model_calls=0,approved=0),indent=2))
