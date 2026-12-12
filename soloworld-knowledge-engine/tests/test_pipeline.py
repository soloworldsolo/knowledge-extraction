import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from knowledge_engine.evidence_client import EvidenceError
from knowledge_engine.pipeline import exact_match, ingest_revision, load_pages


def test_exact_quote_and_offsets():
    text = "The witness stated the sequence of events."
    assert exact_match(text, "witness stated") == (4, 18)
    assert exact_match(text, "alleged sequence") is None


def test_ingestion_persists_pinned_pages_without_shifting(tmp_path):
    document, revision = "a"*64, "b"*64
    text = "பெயர்: இனியா ராமன்\u2028வரிசை"
    pages = [{"physical_page": i, "text": t, "text_sha256": hashlib.sha256(t.encode()).hexdigest(),
              "extraction_status": "extracted_unverified" if t else "empty", "geometry": None}
             for i, t in enumerate(("", text), 1)]
    manifest = {"document_id": document, "revision_id": revision, "source_sha256": "c"*64, "page_count": 2}
    client = SimpleNamespace(read=lambda d,r: (manifest, pages) if (d,r) == (document, revision) else None)
    actual = ingest_revision(client, document, revision, tmp_path)
    assert actual["missing_pages"] == [1]
    assert actual["sha256"] == manifest["source_sha256"]
    assert "source_path" not in actual
    stored = load_pages(tmp_path)
    assert [(r["page_number"], r["text"], r["revision_id"]) for r in stored] == [(1, "", revision), (2, text, revision)]
    p = tmp_path / "pages.jsonl"
    p.write_text(p.read_text().replace(revision, "d"*64), encoding="utf-8")
    with pytest.raises(EvidenceError, match="committed revision"):
        load_pages(tmp_path)


def test_no_evidence_publication_when_upstream_invalid(tmp_path):
    def fail(*_):
        raise EvidenceError("Evidence page text hash mismatch")
    with pytest.raises(EvidenceError):
        ingest_revision(SimpleNamespace(read=fail), "a"*64, "b"*64, tmp_path)
    assert not list(tmp_path.iterdir())


def test_synthetic_examples_are_cross_domain():
    pytest.importorskip("langextract")
    from knowledge_engine.pipeline import synthetic_examples
    assert len(synthetic_examples()) >= 2


def test_refuses_to_overwrite_existing_results(tmp_path):
    report = tmp_path / "report.json"
    report.write_text("accepted")
    with pytest.raises(EvidenceError, match="new or empty"):
        ingest_revision(None, "a"*64, "b"*64, tmp_path)
    assert report.read_text() == "accepted"


@pytest.mark.parametrize("endpoint", [
    "http://example.com:19491", "https://name:secret@example.com",
    "http://127.0.0.1:19491/v1", "http://127.0.0.1:0", "http://localhost\n",
])
def test_reject_unapproved_model_urls(endpoint):
    from knowledge_engine.pipeline import validated_model_url
    with pytest.raises(ValueError, match="model origin"):
        validated_model_url(endpoint)


def test_both_langextract_passes_send_explicit_model_url(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from knowledge_engine import pipeline

    extract = Mock(return_value=SimpleNamespace(extractions=[]))
    monkeypatch.setitem(sys.modules, "langextract", SimpleNamespace(extract=extract))
    monkeypatch.setattr(pipeline, "synthetic_examples", list)
    pages = [{"page_number": 1, "extraction_status": "extracted_unverified", "text":"Evidence"}]
    pipeline.run_pass_a(pages, tmp_path, "isolated", timeout=71, model_url="http://127.0.0.1:19491")
    pipeline.run_pass_b(pages, [{"page_number":1,"extracted_statement":"Evidence"}], tmp_path,
                        "isolated", timeout=71, model_url="http://127.0.0.1:19491")
    assert extract.call_count == 2
    for call, context in zip(extract.call_args_list, [2048, 8192], strict=True):
        assert call.kwargs["model_url"] == "http://127.0.0.1:19491"
        assert call.kwargs["model_id"] == "isolated"
        assert call.kwargs["language_model_params"] == {"timeout":71,"num_ctx":context,"think":False}


@pytest.mark.parametrize("args,expected", [([], "http://127.0.0.1:11434"),
                                           (["--model-url","http://127.0.0.1:19491"], "http://127.0.0.1:19491")])
def test_cli_threads_model_url_to_both_passes(args, expected, tmp_path, monkeypatch):
    from unittest.mock import Mock
    from knowledge_engine import cli

    monkeypatch.setenv("RAG_EVIDENCE_ORIGIN", "http://127.0.0.1:8000")
    monkeypatch.setenv("RAG_EVIDENCE_API_KEY", "fixture")
    for name, target in (("ingest_revision", Mock(return_value={"source_name":"fixture","revision_id":"b"*64,"page_count":1})),
                         ("load_pages", Mock(return_value=[])), ("write_outputs", Mock()),
                         ("run_pass_a", Mock(return_value=[])), ("run_pass_b", Mock(return_value=[]))):
        monkeypatch.setattr(cli, name, target)
    assert cli.main(["run","--document-id","a"*64,"--revision-id","b"*64,"--output",str(tmp_path),
                     "--timeout","71",*args]) == 0
    for pass_ in (cli.run_pass_a, cli.run_pass_b):
        assert pass_.call_args.kwargs["model_url"] == expected
        assert pass_.call_args.kwargs["timeout"] == 71


@pytest.mark.parametrize("text,quote,expected", [
    ("அதே; அதே", "அதே", None),
    ("aaaa", "aaa", None),
    ("unrelated", "", None),
    ("literal   gap", " ", None),
    ("அ😀கால்", "😀கால்", (1, 6)),
    ("cafe\u0301", "café", None),
])
def test_exact_quote_requires_unique_nonblank_unicode_source(text,quote,expected):
    assert exact_match(text,quote) == expected


def test_partial_page_candidates_remain_semantically_unverified(monkeypatch,tmp_path):
    from unittest.mock import Mock
    from knowledge_engine import pipeline
    rows = [SimpleNamespace(extraction_text=q, extraction_class="test", attributes={}, char_interval=None)
            for q in ("actor", "independent", "")]
    mock_extract = Mock(return_value=SimpleNamespace(extractions=rows))
    monkeypatch.setitem(sys.modules, "langextract", SimpleNamespace(extract=mock_extract))
    monkeypatch.setattr(pipeline, "synthetic_examples", list)
    page = {"document_id":"a"*64,"revision_id":"b"*64,"text_sha256":"c"*64,"page_number":4,
            "text":"actor actor independent","extraction_status":"partial"}
    a=pipeline.run_pass_a([page],tmp_path)
    b=pipeline.run_pass_b([page],a,tmp_path)
    for candidates in (a,b):
        assert [(c["validation_status"],c["anchor_status"],c["char_start"]) for c in candidates] == [
            ("quarantined","unresolved_text",None),("verified","exact_unique_text",12),
            ("quarantined","unresolved_text",None)]
        assert all(c["fact_validation_status"] == "not_verified" and c["page_extraction_status"] == "partial"
                   for c in candidates)


def test_visualization_escapes_every_dynamic_value(tmp_path):
    from html import escape
    from knowledge_engine.outputs import write_outputs
    statement = "<b>&'\" untrusted</b>"
    source = "<input><custom>"
    label = "<i>proposed</i>"
    page = "a' & b"
    candidate={"knowledge_type":label,"subject":None,"predicate":None,"object":None,"extracted_statement":statement,
               "candidate_id":"fixture","validation_status":"verified","pass":"A","evidence_class":"explicit_statement",
               "page_number":page}
    write_outputs(tmp_path,{"source_name":source,"sha256":"a"*64},[{}],[candidate],[])
    content=(tmp_path/"knowledge_visualization.html").read_text()
    for value in (statement,source,label,page):
        assert value not in content and escape(value,quote=True) in content
