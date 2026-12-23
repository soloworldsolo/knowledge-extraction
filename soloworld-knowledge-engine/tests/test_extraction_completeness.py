"""Pinned LangExtract, real chunking and parser; requests transport is fully mocked."""
from hashlib import sha256
import json
import stat
from unittest.mock import Mock

import pytest

from knowledge_engine.extraction_completeness import provider_request, run_page
from knowledge_engine.outputs import write_outputs
from knowledge_engine.pipeline import DISCOVERY_PROMPT, run_pass_a, synthetic_examples

D, R = "a" * 64, "b" * 64
EMPTY = '{"extractions":[]}'


def page(text, *, number=1, status="extracted_unverified"):
    return {"document_id": D, "revision_id": R, "physical_page": number, "page_number": number,
            "text": text, "text_sha256": sha256(text.encode()).hexdigest(), "extraction_status": status}


@pytest.fixture
def pinned():
    pytest.importorskip("langextract")


def output(text):
    return json.dumps({"extractions": [{"event": text}]})


@pytest.mark.parametrize("text,response,expected", [
    ("Ágata filed the notice.", EMPTY, "valid_empty"),
    ("Ágata filed the notice.", output("filed the notice"), "valid_nonempty"),
    ("Ágata filed the notice.", '{"extractions": [', "malformed"),
    ("Ágata filed the notice.", '{"extra":[]}', "malformed"),
    ("Ágata filed the notice.", '{"extractions":[],"extractions":[]}', "malformed"),
    ("Ágata filed the notice.", '{"extractions":[{"event":"filed","event_attributes":{"x":1e999}}]}', "malformed"),
    ("Ágata filed the notice.", '{"extractions":[{"event":""}]}', "malformed"),
    ("Ágata filed the notice.", TimeoutError("fixture message must not leak"), "timeout"),
    ("Ágata filed the notice.", OSError("fixture upstream failure"), "failed"),
])
def test_distinct_outcomes(pinned, text, response, expected):
    request = Mock(side_effect=[response])
    rows, receipt = run_page(page(text), request=request, description=DISCOVERY_PROMPT, examples=synthetic_examples())
    assert receipt["outcome"] == expected
    assert request.call_count == 1
    assert receipt["retained_count"] == len(rows) == int(expected == "valid_nonempty")
    chunk, = receipt["chunks"]
    assert chunk["attempted"] is True and chunk["outcome"] == expected
    assert chunk["char_start"] == 0 and chunk["char_end"] == len(text)
    assert "Ágata" not in json.dumps(receipt, ensure_ascii=False)
    assert "fixture" not in json.dumps(receipt)


@pytest.mark.parametrize("mutation,expected", [
    ({"text_sha256": "c"*64}, "unprocessed"),
    ({"page_number": 2}, "unprocessed"),
    ({"physical_page": True}, "unprocessed"),
    ({"revision_id": "bad"}, "unprocessed"),
    ({"extraction_status": "empty"}, "unprocessed"),
    ({"text": ""}, "unprocessed"),
])
def test_no_attempt_on_unusable_page(pinned, mutation, expected):
    request = Mock()
    p = {**page("Available here."), **mutation}
    rows, receipt = run_page(p, request=request, description=DISCOVERY_PROMPT, examples=synthetic_examples())
    assert not rows and receipt["outcome"] == expected and receipt["chunks"] == []
    request.assert_not_called()


def test_unavailable_partial_and_unsupported_runtime(pinned, monkeypatch):
    def run(p, payload=EMPTY):
        return run_page(p, request=Mock(return_value=payload),
                        description=DISCOVERY_PROMPT, examples=synthetic_examples())[1]
    assert run(page("", status="empty"))["outcome"] == "unavailable"
    receipt = run(page("Visible text.", status="partial"), output("Visible"))
    assert receipt["outcome"] == "partial" and receipt["retained_count"] == 1
    monkeypatch.setattr("knowledge_engine.extraction_completeness.version", lambda _: "0.0")
    assert run(page("Not processed."))["outcome"] == "unprocessed"


@pytest.fixture
def transport(pinned, monkeypatch):
    from requests.exceptions import ReadTimeout
    from collections import deque
    fixtures, calls = deque(), []
    def send(_session, url, *, headers, json, timeout, **kwargs):
        calls.append((url, json["prompt"]))
        reply = fixtures.popleft()
        if reply == "READ_TIMEOUT":
            raise ReadTimeout("test-only synthetic timeout")
        import requests
        import json as codec
        response = requests.Response()
        response.status_code = 200
        response._content = codec.dumps({"model": json["model"], "done": True, "response": reply}).encode()
        response._content_consumed = True
        response.headers["Content-Type"] = "application/json"
        return response
    monkeypatch.setattr("requests.Session.post", send)
    return fixtures, calls


def test_pinned_transport_localizes_wrapped_timeout_and_keeps_siblings(tmp_path, transport):
    fixtures, calls = transport
    text = "Quoted start. " + " ".join(["neutral padding sentence."] * 55) + "Quoted ending."
    replies = [output("Quoted start"), "READ_TIMEOUT", output("Quoted ending")]
    fixtures.extend(replies)
    stats = []
    rows = run_pass_a([page(text)], tmp_path, "gemma4:e2b", model_url="http://127.0.0.1:11434",
                      completeness=True, stats=stats)
    receipt_path = tmp_path/"extraction_completeness.json"
    record, = json.loads(receipt_path.read_text())["pages"]
    assert record["outcome"] == "partial"
    assert [c["outcome"] for c in record["chunks"]] == ["valid_nonempty", "timeout", "valid_nonempty"]
    assert len(calls) == len(record["chunks"]) == 3
    assert [r["exact_quote"] for r in rows] == ["Quoted start", "Quoted ending"]
    for c in record["chunks"]:
        assert text[c["char_start"]:c["char_end"]].strip()
    assert stat.S_IMODE(receipt_path.stat().st_mode) == 0o600
    assert "Quoted" not in receipt_path.read_text()
    manifest = {"source_name": "fixture", "sha256": "c"*64}
    report = write_outputs(tmp_path, manifest, [page(text)], rows, [], stats=stats)
    assert report["status"] == "incomplete" and report["pass_a_completeness"] == {"partial": 1}


def test_strict_parser_no_false_complete_and_default_unchanged(tmp_path, transport):
    fixtures, calls = transport
    p = page("Asha filed a motion.")
    manifest = {"source_name": "fixture", "sha256": "c"*64}
    for strict in (False, True):
        target = tmp_path / str(strict)
        target.mkdir()
        fixtures.append('{"extractions": [')
        stats = []
        rows = run_pass_a([p], target, "gemma4:e2b", model_url="http://127.0.0.1:11434",
                          completeness=strict, stats=stats)
        report = write_outputs(target, manifest, [p], rows, [], stats=stats)
        assert report["status"] == ("incomplete" if strict else "complete")
        assert (target/"extraction_completeness.json").exists() is strict
    assert len(calls) == 2 and calls[0] == calls[1], "same prompts with the real pinned provider"


def test_unprocessed_smoke_scope_is_not_complete(tmp_path, transport):
    fixtures, _ = transport
    fixtures.append(EMPTY)
    pages = [page("Visible statement."), page("Omitted visible statement.", number=2)]
    stats = []
    rows = run_pass_a(pages, tmp_path, "gemma4:e2b", smoke=True, model_url="http://127.0.0.1:11434",
                      completeness=True, stats=stats)
    report = write_outputs(tmp_path, {"source_name": "fixture", "sha256": "c"*64}, pages, rows, [],
                           smoke=True, stats=stats)
    receipts = json.loads((tmp_path/"extraction_completeness.json").read_text())["pages"]
    assert report["status"] == "incomplete"
    assert [p["outcome"] for p in receipts] == ["valid_empty", "unprocessed"]
    assert receipts[1]["chunks"] == []


def test_pass_a_completed_does_not_claim_opaque_pass_b_complete(tmp_path, transport):
    fixtures, _ = transport
    fixtures.append(EMPTY)
    p = page("Visible statement.")
    stats = []
    rows = run_pass_a([p], tmp_path, "gemma4:e2b", model_url="http://127.0.0.1:11434",
                      completeness=True, stats=stats)
    assert not rows
    manifest = {"source_name": "fixture", "sha256": "c"*64}
    report = write_outputs(tmp_path, manifest, [p], [], [], stats=stats)
    assert report["status"] == "complete"
    stats.append({"pass": "B", "status": "attempted"})
    report = write_outputs(tmp_path, manifest, [p], [], [], stats=stats)
    assert report["pass_b_completeness_unclassified"] and report["status"] == "incomplete"


def test_repeat_is_counted_but_retained_once(tmp_path, transport):
    fixtures, _ = transport
    fixtures.append('{"extractions":[{"event":"Approved notice"},{"event":"Approved notice"}]}')
    stats = []
    rows = run_pass_a([page("Approved notice.")], tmp_path, "gemma4:e2b",
                      model_url="http://127.0.0.1:11434", completeness=True, stats=stats)
    receipt, = json.loads((tmp_path/"extraction_completeness.json").read_text())["pages"]
    chunk, = receipt["chunks"]
    assert len(rows) == receipt["retained_count"] == chunk["retained_count"] == 1
    assert chunk["duplicate_count"] == 1


def test_cross_chunk_quote_cannot_gain_exact_or_recovered_witness(tmp_path, transport, monkeypatch):
    from knowledge_engine.collaborative import engine_discovery
    from knowledge_engine.anchor_recovery import recover_anchor

    padding = " ".join(["Ordinary filler line."] * 56)
    p = page(f"First entry. {padding} Visible\ntext only.")
    fixtures, _ = transport
    # These were offered by the first chunk but are only located near the end.
    fixtures.extend([json.dumps({"extractions":[{"event":"Visible\ntext only"},{"event":"Visible text only"}]}),
                     EMPTY, EMPTY])
    identity = {"document_id": D, "revision_id": R, "source_sha256": "c"*64,
                "snapshot_sha256": "d"*64, "available": True, "page_count": 1, "source_name": "fixture"}
    class Evidence:
        def read(self, *args, max_pages):
            assert max_pages == 64
            return identity, [p]
    monkeypatch.setattr("knowledge_engine.collaborative.run_pass_b", lambda *_args, **_kwargs: [])
    discover = engine_discovery(Evidence(), "gemma4:e2b", "http://127.0.0.1:11434",
                                extraction_completeness=True, canonical_anchor_recovery=True,
                                numeric_fidelity=True)
    result = discover(identity, tmp_path/"output")
    exact, whitespace = sorted(result["candidates"], key=lambda c:c["exact_quote"])
    assert exact["exact_quote"] == "Visible\ntext only"
    assert recover_anchor(p, whitespace)["canonical_quote"] == "Visible\ntext only"
    assert all(c["anchor_status"] == "unresolved_text" and "canonical_anchor_recovery" not in c
               for c in (exact, whitespace))
    assert result["status"] == "incomplete"
