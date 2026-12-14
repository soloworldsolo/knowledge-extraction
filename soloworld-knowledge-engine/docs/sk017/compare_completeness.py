"""Independent SK-017 mock-transport comparison on real LangExtract 1.7.2."""
import hashlib
import importlib.metadata
import json
import logging
import statistics
import tempfile
import sys
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from langextract import chunking
from langextract.core.tokenizer import RegexTokenizer
from langextract.providers.ollama import OllamaLanguageModel
import requests

from knowledge_engine.outputs import write_outputs
from knowledge_engine.pipeline import DISCOVERY_PROMPT, run_pass_a, synthetic_examples

DOC, REV, SOURCE = "a" * 64, "b" * 64, "c" * 64
QUOTES = ("Juniper filing code A17", "Cedar docket code B29", "Maple hearing code C37")
EMPTY = '{"extractions":[]}'
MALFORMED = '{"extractions":['

def tagged(text, *, number=1, status="extracted_unverified", stale=False):
    value = hashlib.sha256(text.encode()).hexdigest()
    return dict(document_id=DOC, revision_id=REV, physical_page=number, page_number=number,
                text=text, extraction_status=status, text_sha256="f" * 64 if stale else value)

def valid(quote):
    return json.dumps({"extractions":[{"record":quote}]})

def one_plan():
    text = "\n\n".join(f"{quote} " + "ordinary form metadata " * 16 + "ends." for quote in QUOTES)
    return tagged(text)

def page_with(quote, **opts):
    return tagged(quote, **opts)

def scenarios():
    plan = one_plan()
    chunks = list(chunking.ChunkIterator(plan["text"],600,RegexTokenizer()))
    assert len(chunks)==3 and all(q in c.chunk_text for q,c in zip(QUOTES,chunks,strict=True)), [
        len(c.chunk_text) for c in chunks]
    a,b,c = [valid(q) for q in QUOTES]
    duplicate = json.dumps({"extractions":[{"record":QUOTES[0]},{"record":QUOTES[0]}]})
    return [
        ("valid", [page_with(QUOTES[0])], [a], False, True, 1),
        ("valid_empty", [page_with(QUOTES[0])], [EMPTY], False, True, 0),
        ("malformed", [page_with(QUOTES[0])], [MALFORMED], False, False, 0),
        ("malformed_sibling", [plan], [a,MALFORMED,c], False, False, 2),
        ("timeout_sibling", [plan], [a,"!timeout!",c], False, False, 2),
        ("failed_sibling", [plan], [a,"!failure!",c], False, False, 2),
        ("cross_chunk", [plan], [c,EMPTY,EMPTY], False, False, 1),
        ("duplicate", [page_with(QUOTES[0])], [duplicate], False, True, 1),
        ("partial_evidence", [page_with(QUOTES[0],status="partial")], [a], False, False, 1),
        ("unavailable_after_valid", [page_with(QUOTES[0]),tagged("",number=2,status="empty")], [a], False, False, 1),
        ("unprocessed_after_valid", [page_with(QUOTES[0]),page_with(QUOTES[1],number=2)], [a], True, False, 1),
        ("stale_direct_page", [page_with(QUOTES[0],stale=True)], [a], False, False, 0),
    ]

class MockGuardViolation(BaseException):
    """Never convert an unexpected transport call to an ordinary extraction failure."""

def forbidden(*args,**kwargs):
    raise MockGuardViolation("live network blocked")

def once(scenario, enabled, root):
    name,pages,script,smoke,expect_complete,expect_count=scenario
    calls=[]
    def mock_post(self, endpoint, payload, request_timeout, num_threads, model):
        if len(calls)>=len(script):
            raise MockGuardViolation("unexpected duplicate, retry, or source-scope request")
        reply=script[len(calls)]
        calls.append(endpoint.rsplit("/",1)[-1])
        if reply=="!timeout!":
            from langextract.core.exceptions import InferenceRuntimeError
            e=requests.exceptions.ReadTimeout("scripted timeout")
            raise InferenceRuntimeError("mock runtime failure", original=e,provider="Ollama") from e
        if reply=="!failure!":
            from langextract.core.exceptions import InferenceRuntimeError
            raise InferenceRuntimeError("scripted provider failure",provider="Ollama")
        return {"response":reply}
    stats=[]
    with patch.object(OllamaLanguageModel,"_post_ollama_json",mock_post), patch.object(requests.sessions.Session,"request",forbidden):
        options=({"completeness":True} if enabled else {})
        candidates=run_pass_a(pages,root,model="qwen3.5:latest",model_url="http://127.0.0.1:9",smoke=smoke,stats=stats,**options)
        manifest=dict(source_name="Fictional controls",sha256=SOURCE,document_id=DOC,revision_id=REV)
        report=write_outputs(root,manifest,pages,candidates,[],smoke=smoke,stats=stats)
    unique=len({c["candidate_id"] for c in candidates})
    integrity=0
    for c in candidates:
        p=pages[c["page_number"]-1]
        correct=(p["text_sha256"]==c["text_sha256"]==hashlib.sha256(p["text"].encode()).hexdigest()
                 and all(c[k]==p[k] for k in ("document_id","revision_id"))
                 and (p["text"][c["char_start"]:c["char_end"]]==c["exact_quote"]
                      if c["anchor_status"]=="exact_unique_text"
                      else c["char_start"] is None and c["char_end"] is None))
        integrity+=not correct
    return dict(case=name,status=report["status"],retained=len(candidates),unique=unique,
                digest_offset_errors=integrity,requests=len(calls),expected_complete=expect_complete,
                expected_unique=expect_count,
                grounded=sum(c["anchor_status"]=="exact_unique_text" for c in candidates),receipts=get_receipts(stats, root, enabled))

def get_receipts(stats,root,enabled):
    return (json.loads((root/"extraction_completeness.json").read_text())["pages"]
            if enabled else [e for e in stats if e["pass"]=="A" and e["status"]!="attempted"])

def panel(enabled,root):
    rows=[]
    for s in scenarios():
        with tempfile.TemporaryDirectory(dir=root) as work:
            rows.append(once(s,enabled,Path(work)))
    return rows

def measure(enabled,root):
    fresh=panel(enabled,root)
    windows=[]
    for _ in range(5):
        start=time.perf_counter()
        panel(enabled,root)
        windows.append(time.perf_counter()-start)
    tracemalloc.start()
    panel(enabled,root)
    _,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return dict(cases=fresh,false_complete=sum(x["status"]=="complete" and not x["expected_complete"] for x in fresh),
                retained_unique=sum(x["unique"] for x in fresh),
                duplicate_rows=sum(x["retained"]-x["unique"] for x in fresh),
                incorrect_digest_or_offsets=sum(x["digest_offset_errors"] for x in fresh),
                median_panel_ms=round(statistics.median(windows)*1000,2),
                peak_traced_python_bytes=peak)

def validate(legacy,feature):
    rows={row["case"]:row for row in feature["cases"]}
    assert legacy["false_complete"] >= 1
    assert feature["false_complete"] == feature["duplicate_rows"] == feature["incorrect_digest_or_offsets"] == 0
    assert all(row["unique"] == row["expected_unique"] for row in rows.values())
    for key,outcome in (("malformed_sibling","malformed"),("timeout_sibling","timeout"),("failed_sibling","failed")):
        row=rows[key]
        assert row["grounded"]==2 and row["requests"]==3
        chunks=row["receipts"][0]["chunks"]
        assert [c["outcome"] for c in chunks]==["valid_nonempty",outcome,"valid_nonempty"]
    for key,outcome in (("unavailable_after_valid","unavailable"),("unprocessed_after_valid","unprocessed")):
        receipt=rows[key]["receipts"][1]
        assert receipt["outcome"]==outcome and receipt["chunks"]==[]
    assert rows["cross_chunk"]["grounded"]==0
    assert rows["stale_direct_page"]["requests"]==0

def invalid_boundaries():
    from knowledge_engine.extraction_completeness import run_page

    source=page_with(QUOTES[0])
    # The planned chunk skips an initial non-whitespace character. Never
    # record it as attempted and never infer a replacement interval.
    chunk=SimpleNamespace(char_interval=SimpleNamespace(start_pos=1,end_pos=len(source["text"])),
                          chunk_text=source["text"][1:])
    with patch.object(chunking,"ChunkIterator",return_value=[chunk]):
        rows,receipt=run_page(source,request=forbidden,description=DISCOVERY_PROMPT,
                              examples=synthetic_examples())
    assert rows==[] and receipt["outcome"]=="unprocessed" and receipt["chunks"]==[]
    return {"outcome":"unprocessed","invocations":0,"invented_intervals":0}

if __name__=="__main__":
    assert importlib.metadata.version("langextract")=="1.7.2"
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory(prefix="sk017-control-") as d:
        root=Path(d)
        baseline=measure(False,root)
        result={"legacy":baseline}
        if "--legacy-only" not in sys.argv:
            result["feature"]=measure(True,root)
            validate(baseline,result["feature"])
            result["unsupported_chunk_boundary"]=invalid_boundaries()
        print(json.dumps(result,indent=2))
