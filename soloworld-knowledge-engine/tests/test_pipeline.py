import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from knowledge_engine.pipeline import exact_match, ingest_pdf


def test_exact_quote_and_offsets():
    text = "The witness stated the sequence of events."
    assert exact_match(text, "witness stated") == (4, 18)
    assert exact_match(text, "alleged sequence") is None


def test_ingestion_writes_manifest_and_pages(tmp_path):
    pdf = Path(__file__).parents[1] / "data" / "rajkumar.pdf"
    output = tmp_path / "output"
    manifest = ingest_pdf(pdf, output)
    pages = [json.loads(line) for line in (output / "pages.jsonl").read_text().splitlines()]
    assert manifest["page_count"] == 22
    assert len(pages) == 22
    assert manifest["missing_pages"] == []
    assert manifest["sha256"] == "601defbb8b389fafde01b02a375ea2d23f55940cd0a32b9b61a61fde1148c595"


def test_synthetic_examples_are_cross_domain():
    from knowledge_engine.pipeline import synthetic_examples
    examples = synthetic_examples()
    assert len(examples) >= 2
