from dataclasses import replace
import json

import langextract as lx
from langextract.core.base_model import BaseLanguageModel
from langextract.core.types import ScoredOutput
from langextract.resolver import ResolverParsingError
import pytest

from knowledge_engine.pipeline import DISCOVERY_PROMPT, synthetic_examples
from research_runner import MAX_REPLY_BYTES, Page, Reply, digest, discover

EMPTY = '{"extractions":[]}'
BAD = '{"extractions": ['
TEXT = ("The fictional Lakecrest clerk stamped file DX-041 on 12 May. "
        "தமிழ்: அலைக்கோட்டை குழு இரண்டு படிவங்களைப் பதிவு செய்தது. "
        "The Juniper registrar delivered three receipts under GL-452.")


def page(text=TEXT, status="partial"):
    return Page("fictional-case", "rev-1", 1, digest(text), status, text)


def valid(quote):
    return json.dumps({"extractions":[{"entry":quote,"entry_attributes":{"review":"fictional"}}]},ensure_ascii=False)


def invoke(p, transport, events=None, **kw):
    events=[] if events is None else events
    return discover(page=p, expected_digest=p.text_sha256,provider=transport,sink=events.append,
                    description=DISCOVERY_PROMPT, examples=synthetic_examples(),
                    run_id="synthetic", **kw)


def planned(p=page(), cap=64):
    seen=[]
    invoke(p, lambda x: seen.append(x) or Reply(x.request_id,EMPTY),max_char_buffer=cap)
    return seen


def test_actual_langextract_prompt_binding_and_silent_failure_control():
    p=page(TEXT*7+"\nFinal physical note Z-9037.")
    req=planned(p,600)
    assert len(req)>2
    class Stub(BaseLanguageModel):
        def __init__(self, payloads):
            super().__init__()
            self.set_fence_output(False)  # Ollama format-mode profile.
            self.values=iter(payloads); self.prompts=[]
        def infer(self,batch_prompts,**_):
            for prompt in batch_prompts:
                self.prompts.append(prompt)
                yield [ScoredOutput(output=next(self.values))]
    good=valid("Final physical note Z-9037.")
    payloads=[EMPTY,BAD]+[EMPTY]*(len(req)-3)+[good]
    for strict in (False,True):
        m=Stub(payloads)
        common=dict(model=m, prompt_description=DISCOVERY_PROMPT,examples=synthetic_examples(),
                    max_char_buffer=600,batch_length=1,max_workers=1,show_progress=False)
        if strict:
            with pytest.raises(ResolverParsingError):
                lx.extract(p.text,resolver_params={"suppress_parse_errors":False},**common)
            assert len(m.prompts)==2
        else:
            doc=lx.extract(p.text,**common)
            assert [x.extraction_text for x in doc.extractions]==["Final physical note Z-9037."]
            assert m.prompts==[x.prompt for x in req]


def test_failed_middle_does_not_replay_successful_siblings():
    p=page(); plan=planned(p)
    assert len(plan)>=3
    events=[]; calls=[]
    def stub(x):
        calls.append((x.chunk.ordinal,x.attempt))
        if x.chunk.ordinal==1:
            return Reply(x.request_id,BAD,"ok","unknown","attempt-private-body")
        return Reply(x.request_id,valid(x.chunk.text),"ok","end")
    out=invoke(p,stub,events,max_char_buffer=64)
    assert out["execution_status"]=="incomplete" and out["source_evidence_status"]=="partial"
    assert len(out["rows"])==len(plan)-1 and calls.count((1,2))==1
    assert all(calls.count((x.chunk.ordinal,1))==1 for x in plan)
    assert [x for x in calls if x[1]>1]==[(1,2)]
    assert len({x["request_id"] for x in events if x["event"]=="request_started"})==len(calls)
    assert all("text" not in x and "prompt" not in x and "body" not in x for x in events)
    assert "Lakecrest" not in json.dumps(events) and "attempt-private-body" not in json.dumps(events)
    assert all(x["status"]=="unverified" and x["eligibility_changed"] is False for x in out["rows"])
    assert events[-1]["eligibility_changes"]==events[-1]["approval_changes"]==0


def test_transient_then_success_with_frozen_chunk_and_prompt_hashes():
    calls=[]; events=[]
    def stub(x):
        calls.append(x)
        if x.attempt==1:
            raise TimeoutError("private-cannot-log")
        return Reply(x.request_id,valid(x.chunk.text),stop_status="end",provider_response_id="private-id")
    out=invoke(page("Fictional site record ER-333."),stub,events)
    assert out["execution_status"]=="complete" and out["retries"]==1 and len(out["rows"])==1
    assert calls[0].chunk==calls[1].chunk and calls[0].prompt==calls[1].prompt
    assert calls[0].request_id!=calls[1].request_id
    f=[x for x in events if x["event"]=="attempt_finished"]
    assert f[0]["result"]=="timeout" and f[0]["response_sha256"] is None
    assert f[1]["response_sha256"]==digest(valid(calls[1].chunk.text))
    assert f[1]["response_id_sha256"]==digest("private-id")
    assert all("private-cannot-log" not in str(x) for x in events)


def test_run_budget_applies_after_per_chunk_cap():
    asks=[]
    out=invoke(page(),lambda x: asks.append(x) or Reply(x.request_id,BAD),
               max_char_buffer=64,max_retries=2,retry_budget=1)
    assert out["retries"]==1 and out["execution_status"]=="incomplete"
    assert sum(x.attempt>1 for x in asks)==1
    assert len(asks)==len(planned())+1


@pytest.mark.parametrize("payload,why",[
    ("", "malformed"), ("[]","schema"), ("{}", "schema"),
    ('{"extractions":[{}]}',"schema"),
    ('{"extractions":[{"x_attributes":{}}]}',"schema"),
    ('{"extractions":[{"x":" " }]}',"schema"),
    ('{"extractions":[{"x":1}]}',"schema"),
    ('{"extractions":[{"x":"a","x":"b"}]}',"malformed"),
    ('{"extractions":[{"x":"\u200b"}]}',"schema"),
    ('{"extractions":[{"x":"text","x_attributes":{"y":NaN}}]}',"malformed"),
    ("x"*(MAX_REPLY_BYTES+1),"reply_too_large"),
])
def test_explicit_empty_distinguished_from_malformed_or_schema(payload,why):
    events=[]
    result=invoke(page("Fictional note."),lambda x:Reply(x.request_id,payload),events,max_retries=0)
    assert result["execution_status"]=="incomplete"
    assert events[-2]["result"] in {why,"parse_loss"} if payload.find("\u200b")>=0 else events[-2]["result"]==why
    assert not result["rows"]


def test_valid_empty_vs_physical_empty():
    p=page("A real fictional line.")
    out=invoke(p,lambda x:Reply(x.request_id,EMPTY))
    assert out["execution_status"]=="complete" and out["chunks"]=={"parsed_empty":1}
    out=invoke(page(" \n","empty"),lambda _:pytest.fail("empty page must not submit"))
    assert out["execution_status"]=="empty_page"


def test_response_length_is_not_complete_even_with_valid_json():
    calls=[]
    out=invoke(page("Fictional record."),lambda x:calls.append(x) or Reply(x.request_id,EMPTY,stop_status="length"))
    assert out["execution_status"]=="incomplete" and out["chunks"]=={"truncated":1}
    assert len(calls)==2


def test_wrong_request_and_permanent_error_never_retry():
    for mock in (lambda x: Reply("different",EMPTY),lambda x: Reply(x.request_id,EMPTY,"permanent")):
        calls=[]
        out=invoke(page("Fictional key."),lambda x:calls.append(x) or mock(x))
        assert len(calls)==1 and out["execution_status"]=="incomplete"


def test_canonical_offsets_english_and_tamil():
    p=page(TEXT)
    events=[]
    out=invoke(p,lambda x:Reply(x.request_id,valid(x.chunk.text)),events,max_char_buffer=64)
    rows=out["rows"]
    assert len(rows)>=3
    for r in rows:
        assert p.text[r["canonical_start"]:r["canonical_end"]]==r["model_quote"]
    for e in [x for x in events if x["event"]=="chunk_planned"]:
        assert e["chunk_sha256"]==digest(p.text[e["char_start"]:e["char_end"]])


def test_repeated_or_off_chunk_quote_stays_unanchored():
    p=page(TEXT+" "+TEXT)
    out=invoke(p,lambda x:Reply(x.request_id,valid("GL-452")),max_char_buffer=64)
    assert all(x["canonical_start"] is None for x in out["rows"])
    assert out["execution_status"]=="complete"


def test_changed_digest_fails_before_prompt_or_receipt():
    events=[]
    q=replace(page(),text_sha256="0"*64)
    with pytest.raises(ValueError,match="page evidence mismatch"):
        invoke(q,lambda _:pytest.fail("bad digest must not submit"),events)
    assert not events


def test_sink_failure_cannot_emit_unrecorded_request():
    p=page("Fictional key.")
    seen=[]
    def stopped(event):
        seen.append(event)
        if event["event"]=="request_started":
            raise OSError("fictional disk gone")
    with pytest.raises(OSError):
        discover(page=p,expected_digest=p.text_sha256,provider=lambda _:pytest.fail("unexpected submit"),
                 sink=stopped,description=DISCOVERY_PROMPT,examples=synthetic_examples())
    assert seen[-1]["event"]=="request_started"


def test_unmodeled_error_does_not_create_false_terminal_success():
    seen=[]
    def crash(_): raise RuntimeError("unknown error")
    with pytest.raises(RuntimeError):
        invoke(page("Fictional key."),crash,seen)
    assert seen[-1]["event"]=="request_started"
    assert not any(x["event"]=="page_finished" for x in seen)


def test_durable_journal_status_and_refusal_to_overwrite(tmp_path):
    from journal import local_coverage, new_journal
    p=page("Synthetic control receipt.")
    path=tmp_path/"trace.jsonl"
    with new_journal(path) as sink:
        discover(page=p,expected_digest=p.text_sha256,provider=lambda x:Reply(x.request_id,EMPTY),
                 sink=sink,description=DISCOVERY_PROMPT,examples=synthetic_examples())
    assert local_coverage(path)=="complete"
    assert (path.stat().st_mode & 0o777)==0o600
    assert "Synthetic control receipt" not in path.read_text()
    with pytest.raises(FileExistsError):
        with new_journal(path): pass


def test_durable_journal_detects_incomplete_and_torn_writes(tmp_path):
    from journal import local_coverage,new_journal
    p=page("Synthetic control receipt.")
    path=tmp_path/"damaged.jsonl"
    with new_journal(path) as sink:
        discover(page=p,expected_digest=p.text_sha256,provider=lambda x:Reply(x.request_id,BAD),
                 sink=sink,description=DISCOVERY_PROMPT,examples=synthetic_examples(),max_retries=0)
    assert local_coverage(path)=="incomplete"
    path.write_text(path.read_text()[:-1])
    assert local_coverage(path)=="incomplete_receipt"
