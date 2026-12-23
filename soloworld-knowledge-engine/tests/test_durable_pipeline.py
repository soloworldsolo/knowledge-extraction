import hashlib
import json
import os

import pytest
import requests

from knowledge_engine.durable_extraction import DurableExtraction
from knowledge_engine.pipeline import run_pass_a, run_pass_b


def test_stock_parser_reopens_exact_a_and_b_without_transport(tmp_path, monkeypatch):
    text = "The committee approved the lease."
    page = dict(document_id="test-doc", revision_id="test-revision", page_number=1,
                physical_page=1, text=text, extraction_status="extracted_unverified",
                text_sha256=hashlib.sha256(text.encode()).hexdigest())
    calls = []
    body = json.dumps({"response": json.dumps({"extractions": [{"decision": text}]}), "done": True, "model": "gemma4:e2b"}).encode()
    phases = []
    def post(url, **kwargs):
        calls.append(kwargs["json"])
        response = requests.Response()
        response.status_code = 200
        response._content = body
        response._content_consumed = True
        response.headers["Content-Type"] = "application/json"
        return response
    monkeypatch.setattr(requests.Session, "post", lambda self, *args, **kwargs: post(*args, **kwargs))
    def run(name):
        scratch = tmp_path / name
        scratch.mkdir()
        with DurableExtraction(tmp_path / "checkpoint", {"model": "gemma4:e2b"}, phases.append) as cp:
            a = run_pass_a([page], scratch, model="gemma4:e2b", model_url="http://localhost:9", checkpoint=cp)
            b = run_pass_b([page], a, scratch, model="gemma4:e2b", model_url="http://localhost:9", checkpoint=cp)
        return a,b
    off = tmp_path / "flag-off"
    off.mkdir()
    stock_a = run_pass_a([page], off, model="gemma4:e2b", model_url="http://localhost:9")
    stock_b = run_pass_b([page], stock_a, off, model="gemma4:e2b", model_url="http://localhost:9")
    assert len(calls)==2
    stock_payloads = list(calls)
    calls.clear()
    a,b = run("first")
    assert a and b and len(calls)==2
    assert (a,b)==(stock_a,stock_b) and calls==stock_payloads
    assert run("reopen")== (a,b) and len(calls)==2
    assert { "commit", "release", "recovery"} <= set(phases)
    raw=next((tmp_path/"checkpoint").glob("*-raw"))
    assert json.loads(raw.read_bytes())["sha256"]==hashlib.sha256(body).hexdigest()


def test_real_pipeline_interrupted_provider_intent_is_not_dispatched_again(tmp_path, monkeypatch):
    text = "The committee approved the lease."
    page = dict(document_id="test-doc", revision_id="test-revision", page_number=1,
                physical_page=1, text=text, extraction_status="extracted_unverified",
                text_sha256=hashlib.sha256(text.encode()).hexdigest())
    def run(path):
        path.mkdir()
        with DurableExtraction(tmp_path/"checkpoint", {"model":"gemma4:e2b"}, lambda _phase: None) as cp:
            return run_pass_a([page],path,model="gemma4:e2b",model_url="http://localhost:9",checkpoint=cp)
    def die(*args, **kwargs):
        os._exit(41)
    monkeypatch.setattr(requests.Session,"post",lambda self,*args,**kwargs:die(*args,**kwargs))
    pid=os.fork()
    if pid==0:
        try:run(tmp_path/"child")
        finally:os._exit(42)
    assert os.waitstatus_to_exitcode(os.waitpid(pid,0)[1])==41
    attempted=[]
    def unexpected(*args,**kwargs):
        attempted.append(True)
        raise AssertionError("uncertain request repeated")
    monkeypatch.setattr(requests.Session,"post",lambda self,*args,**kwargs:unexpected(*args,**kwargs))
    with pytest.raises(Exception,match="uncertain or incompatible"):
        run(tmp_path/"reopen")
    assert not attempted


def test_actual_child_exit_after_raw_before_parser_reuses_durable_response(tmp_path, monkeypatch):
    text = "The committee approved the lease."
    page = dict(document_id="test-doc", revision_id="test-revision", page_number=1,
                physical_page=1, text=text, extraction_status="extracted_unverified",
                text_sha256=hashlib.sha256(text.encode()).hexdigest())
    body = json.dumps({"response": json.dumps({"extractions": [{"decision": text}]}), "done": True, "model": "gemma4:e2b"}).encode()
    def supply(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = body
        response._content_consumed = True
        response.headers["Content-Type"] = "application/json"
        return response
    def run(path, cls):
        path.mkdir()
        with cls(tmp_path/"raw-checkpoint", {"model":"gemma4:e2b"}, lambda phase: None) as cp:
            return run_pass_a([page],path,model="gemma4:e2b",model_url="http://localhost:9",checkpoint=cp)
    class Child(DurableExtraction):
        def _put(self, name, content):
            super()._put(name,content)
            if name.endswith("-raw"):
                os._exit(51)
    monkeypatch.setattr(requests.Session,"post",lambda self,*args,**kwargs:supply(*args,**kwargs))
    pid=os.fork()
    if pid==0:
        try:run(tmp_path/"before-parser",Child)
        finally:os._exit(52)
    assert os.waitstatus_to_exitcode(os.waitpid(pid,0)[1])==51
    calls=[]
    def forbidden(*args,**kwargs):
        calls.append(True)
        raise AssertionError("durable response redispatched")
    monkeypatch.setattr(requests.Session,"post",lambda self,*args,**kwargs:forbidden(*args,**kwargs))
    rows=run(tmp_path/"after-parser",DurableExtraction)
    assert len(rows)==1 and rows[0]["exact_quote"]==text and not calls


@pytest.mark.parametrize("body", [
    b'{"done":false,"model":"gemma4:e2b","response":"not terminal"}',
    b'{"done":true,"model":"wrong","response":"wrong model"}',
    b'{"done":true,"done":false,"response":"duplicate"}',
    b'{"done":true,'
])
def test_terminal_transport_rejects_unreusable_body(tmp_path, monkeypatch, body):
    from knowledge_engine.durable_extraction import DurableHold, _Transport
    calls = []
    def post(*args, **kwargs):
        calls.append(True)
        answer = requests.Response()
        answer.status_code = 200
        answer._content = body
        return answer
    monkeypatch.setattr(requests, "post", post)
    args = dict(headers={}, json={"model":"gemma4:e2b"}, timeout=1)
    root = tmp_path/"checkpoint"
    with DurableExtraction(root, {"model":"gemma4:e2b"}, lambda phase: None) as cp:
        with pytest.raises(DurableHold, match="terminal response invalid"):
            _Transport(cp,["A",1],requests).post("http://localhost:9", **args)
    assert len(calls)==1 and len(list(root.glob("*-intent")))==1
    assert len(list(root.glob("*-diagnostic")))==1 and not list(root.glob("*-raw"))
    with DurableExtraction(root, {"model":"gemma4:e2b"}, lambda phase: None) as cp:
        with pytest.raises(DurableHold, match="uncertain"):
            _Transport(cp,["A",1],requests).post("http://localhost:9", **args)
    assert len(calls)==1



def test_replay_revalidates_terminal_even_when_local_digests_match(tmp_path, monkeypatch):
    from knowledge_engine.durable_extraction import DurableHold, _Transport, _digest, _encode
    import base64
    calls=[]
    body=b'{"done":true,"model":"gemma4:e2b","response":"complete"}'
    def post(*args, **kwargs):
        calls.append(True)
        answer=requests.Response()
        answer.status_code=200
        answer._content=body
        return answer
    monkeypatch.setattr(requests,"post",post)
    args=dict(headers={},json={"model":"gemma4:e2b"},timeout=1)
    root=tmp_path/"checkpoint"
    with DurableExtraction(root,{"model":"gemma4:e2b"},lambda phase:None) as cp:
        _Transport(cp,["A",1],requests).post("http://localhost:9",**args)
    path=next(root.glob("*-raw"))
    receipt=json.loads(path.read_bytes())
    incomplete=b'{"done":false,"model":"gemma4:e2b","response":"incomplete"}'
    receipt.update(sha256=_digest(incomplete),response=base64.b64encode(incomplete).decode())
    path.write_bytes(_encode(receipt))
    with DurableExtraction(root,{"model":"gemma4:e2b"},lambda phase:None) as cp:
        with pytest.raises(DurableHold,match="terminal response invalid"):
            _Transport(cp,["A",1],requests).post("http://localhost:9",**args)
    assert len(calls)==1

@pytest.mark.parametrize("code",[307,308])
def test_scoped_actual_requests_declines_redirect_before_body_or_second_send(monkeypatch,code):
    from unittest.mock import Mock
    from knowledge_engine.ollama_transport import ScopedOllamaTransport
    calls=[]
    raw=Mock()
    raw._original_response=None
    raw.read.side_effect=AssertionError("redirect body must not be read")
    def send(_adapter,req,**kwargs):
        calls.append(req.url)
        response=requests.Response()
        response.status_code=code
        response.headers["Location"]="https://unexpected.invalid/"
        response.request=req
        response.url=req.url
        response.raw=raw
        return response
    monkeypatch.setattr(requests.adapters.HTTPAdapter,"send",send)
    url="http://127.0.0.1:9"
    scoped=ScopedOllamaTransport(url,"fixture:tag",1)
    with pytest.raises(requests.exceptions.RequestException):
        scoped.post(url+"/api/generate",headers={"Content-Type":"application/json","Accept":"application/json"},
                    json={"model":"fixture:tag","stream":False},timeout=1)
    assert calls==[url+"/api/generate"]
    raw.read.assert_not_called()
    raw.close.assert_called_once()
