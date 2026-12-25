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
    stored = load_pages(tmp_path,actual)
    assert [(r["page_number"], r["text"], r["revision_id"]) for r in stored] == [(1, "", revision), (2, text, revision)]
    p = tmp_path / "pages.jsonl"
    p.write_text(p.read_text().replace(revision, "d"*64), encoding="utf-8")
    with pytest.raises(EvidenceError, match="committed revision"):
        load_pages(tmp_path,actual)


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
    monkeypatch.setattr(pipeline, "extract_scoped", lambda lx, **kwargs: lx.extract(**kwargs))
    monkeypatch.setattr(pipeline, "synthetic_examples", list)
    pages = [{"page_number": 1, "extraction_status": "extracted_unverified", "text":"Evidence",
              "revision_id":"b"*64, "document_id":"a"*64, "text_sha256":"c"*64}]
    pipeline.run_pass_a(pages, tmp_path, "isolated", timeout=71, model_url="http://127.0.0.1:19491")
    pipeline.run_pass_b(pages, [{**pages[0],"extracted_statement":"Evidence","validation_status":"verified",
                                 "anchor_status":"exact_unique_text","char_start":0,"char_end":8}], tmp_path,
                        "isolated", timeout=71, model_url="http://127.0.0.1:19491")
    assert extract.call_count == 2
    for call, context in zip(extract.call_args_list, [2048, 8192], strict=True):
        assert call.kwargs["model_url"] == "http://127.0.0.1:19491"
        assert call.kwargs["model_id"] == "isolated"
        assert call.kwargs["language_model_params"] == {"timeout":71,"num_ctx":context,"think":False}


def test_cli_threads_model_url_to_both_passes(tmp_path, monkeypatch):
    expected = "http://127.0.0.1:19491"
    from unittest.mock import Mock
    from knowledge_engine import cli

    monkeypatch.setenv("RAG_EVIDENCE_ORIGIN", "http://127.0.0.1:8000")
    monkeypatch.setenv("RAG_EVIDENCE_API_KEY", "fixture")
    monkeypatch.setenv("KE_LOCAL_MODEL", "fixture-only")
    tmp_path = tmp_path.resolve()
    tmp_path.chmod(0o700)
    for name, target in (("ingest_revision", Mock(return_value={"source_name":"fixture","revision_id":"b"*64,"page_count":1})),
                         ("load_pages", Mock(return_value=[])), ("write_outputs", Mock(return_value={"status":"complete","pass_counts":{}})),
                         ("run_pass_a", Mock(return_value=[])), ("run_pass_b", Mock(return_value=[]))):
        monkeypatch.setattr(cli, name, target)
    assert cli.main(["run","--document-id","a"*64,"--revision-id","b"*64,"--output",str(tmp_path),
                     "--timeout","71","--model-url",expected]) == 0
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
    monkeypatch.setattr(pipeline, "extract_scoped", lambda lx, **kwargs: lx.extract(**kwargs))
    monkeypatch.setattr(pipeline, "synthetic_examples", list)
    page = {"document_id":"a"*64,"revision_id":"b"*64,"text_sha256":"c"*64,"page_number":4,
            "text":"actor actor independent","extraction_status":"partial"}
    url = "http://127.0.0.1:19491"
    stats = []
    a=pipeline.run_pass_a([page],tmp_path,"isolated",model_url=url,stats=stats)
    b=pipeline.run_pass_b([page],a,tmp_path,"isolated",model_url=url,stats=stats)
    assert b == [] and mock_extract.call_count == 1
    assert [e["status"] for e in stats] == ["attempted","succeeded","no_eligible_anchor"]
    for candidates in (a,):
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
               "page_number":page,"anchor_status":"exact_unique_text","page_extraction_status":"extracted_unverified"}
    write_outputs(tmp_path,{"source_name":source,"sha256":"a"*64},[{"page_number":1}],[candidate],[])
    content=(tmp_path/"knowledge_visualization.html").read_text()
    for value in (statement,source,label,page):
        assert value not in content and escape(value,quote=True) in content


def test_output_private_directory_and_exact_serialized_bytes(tmp_path):
    manifest = {"document_id":"a"*64,"revision_id":"b"*64,"source_sha256":"c"*64,
                "snapshot_sha256":"d"*64,"page_count":1}
    pages=[{"physical_page":1,"text":"exact","text_sha256":hashlib.sha256(b"exact").hexdigest(),
            "extraction_status":"extracted_unverified","geometry":None}]
    client=SimpleNamespace(read=lambda *_:(manifest,pages))
    weak=tmp_path/"weak"
    weak.mkdir(mode=0o755)
    weak.chmod(0o755)
    link=tmp_path/"link"
    link.symlink_to(weak,target_is_directory=True)
    for target in (weak,link):
        with pytest.raises(EvidenceError,match="0700"):
            ingest_revision(client,"a"*64,"b"*64,target)
    new=tmp_path/"private-new"
    exact=ingest_revision(client,"a"*64,"b"*64,new)
    p=new/"pages.jsonl"
    assert new.stat().st_mode&0o777 == 0o700 and p.stat().st_mode&0o777 == 0o600
    assert load_pages(new,exact)[0]["text"]=="exact"
    p.write_bytes(p.read_bytes().replace(b'": ',b'":',1))
    with pytest.raises(EvidenceError,match="exact bytes"):
        load_pages(new,exact)


def test_cli_requires_explicit_model_url_for_inference(tmp_path, monkeypatch):
    from knowledge_engine import cli
    from unittest.mock import Mock
    monkeypatch.setenv("KE_LOCAL_MODEL", "fixture-only")
    monkeypatch.delenv("KE_LOCAL_MODEL_URL", raising=False)
    evidence = Mock(side_effect=AssertionError("No evidence access with missing model origin"))
    monkeypatch.setattr(cli, "EvidenceClient", evidence)
    assert cli.main(["run","--document-id","a"*64,"--revision-id","b"*64,"--output",str(tmp_path.resolve())]) == 1
    evidence.assert_not_called()


def test_reports_incomplete_when_no_pass_succeeds(tmp_path):
    from knowledge_engine.outputs import write_outputs
    events=[dict(pass_="A",physical_page=1,status=s) for s in ("attempted","failed")]
    for e in events:
        e["pass"]=e.pop("pass_")
    result=write_outputs(tmp_path,{"source_name":"name","sha256":"a"*64},
                         [{"page_number":1,"extraction_status":"extracted_unverified"}],[],[],stats=events)
    assert result["status"]=="incomplete"
    assert result["pages_processed"]==0
    assert result["pass_counts"]["A"]=={"attempted":1,"succeeded":0,"failed":1,"empty":0,"no_eligible_anchor":0}

def test_private_read_and_no_overwrite_keep_existing_inode_boundaries(tmp_path):
    from knowledge_engine.pipeline import _private_read, _write_atomic

    source = tmp_path / "synthetic.txt"
    _write_atomic(source, "original")
    assert _private_read(source, max_bytes=8) == b"original"
    with pytest.raises(EvidenceError, match="size limit"):
        _private_read(source, max_bytes=7)
    source.chmod(0o644)
    with pytest.raises(EvidenceError, match="mode 0600"):
        _private_read(source)
    source.chmod(0o600)
    symlink = tmp_path / "symlink"
    symlink.symlink_to(source)
    hardlink = tmp_path / "hardlink"
    hardlink.hardlink_to(source)
    with pytest.raises(OSError):
        _private_read(symlink)
    with pytest.raises(EvidenceError, match="mode 0600"):
        _private_read(tmp_path)
    for existing in (source, hardlink, symlink):
        with pytest.raises(FileExistsError):
            _write_atomic(existing, "must not replace")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["hardlink", "symlink", "synthetic.txt"]
    assert source.read_bytes() == hardlink.read_bytes() == b"original"


def test_cli_fresh_private_output_does_not_depend_on_archived_checkout(tmp_path, monkeypatch):
    from knowledge_engine import cli

    text = "Synthetic source — தமிழ்"
    page_hash = hashlib.sha256(text.encode()).hexdigest()
    manifest = {"document_id": "a"*64, "revision_id": "b"*64,
                "source_sha256": "c"*64, "snapshot_sha256": "d"*64, "page_count": 1}
    pages = [{"physical_page": 1, "text": text, "text_sha256": page_hash,
              "extraction_status": "extracted_unverified", "geometry": None}]
    monkeypatch.setattr(cli, "EvidenceClient", lambda *_: SimpleNamespace(read=lambda *_: (manifest, pages)))

    def synthetic_pass(stage):
        def run(pinned, output, *args, stats, **kwargs):
            assert pinned[0]["text_sha256"] == page_hash
            if stage == "A":
                (output / "raw_extractions.jsonl").write_text('{"synthetic": true}\n', encoding="utf-8")
            # Match the real producer's per-page attempted/terminal contract.
            statuses = ("attempted", "succeeded") if stage == "A" else ("no_eligible_anchor",)
            stats.extend({"pass": stage, "physical_page": pinned[0]["page_number"],
                          "extraction_status": pinned[0]["extraction_status"], "status": status}
                         for status in statuses)
            return []
        return run

    monkeypatch.setattr(cli, "run_pass_a", synthetic_pass("A"))
    monkeypatch.setattr(cli, "run_pass_b", synthetic_pass("B"))
    out = tmp_path.resolve() / "new-private"
    monkeypatch.setenv("KE_LOCAL_MODEL", "fixture-only")
    args = ["run", "--document-id", manifest["document_id"], "--revision-id", manifest["revision_id"],
            "--output", str(out), "--model-url", "http://127.0.0.1:19491"]
    assert cli.main(args) == 0
    names = {"claims.json", "contradictions.json", "entities.json", "knowledge_candidates.json",
             "relationships.json", "timeline.json", "unverified_candidates.json"}
    assert {p.name for p in out.iterdir()} == names | {
        "pages.jsonl", "document_manifest.json", "raw_extractions.jsonl",
        "benchmark_report.json", "knowledge_report.md", "knowledge_visualization.html",
    }
    assert out.stat().st_mode & 0o777 == 0o700
    published = json.loads((out / "document_manifest.json").read_bytes())
    assert published["pages_jsonl_sha256"] == hashlib.sha256((out / "pages.jsonl").read_bytes()).hexdigest()
    assert published["snapshot_sha256"] == manifest["snapshot_sha256"]
    assert all(json.loads((out / name).read_bytes()) == [] for name in names)
    assert cli.main(args) == 1
    assert (out / "pages.jsonl").stat().st_mode & 0o777 == 0o600
