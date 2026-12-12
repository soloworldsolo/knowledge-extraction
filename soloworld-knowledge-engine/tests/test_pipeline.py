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
