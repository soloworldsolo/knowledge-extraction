"""KE005 model-free probes for real LangExtract 1.7.2 and exact segment custody."""
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from knowledge_engine import pipeline
from knowledge_engine.segment_exact import segments


URL = "http://127.0.0.1:19491"
EN = "The Juniper committee recorded a temporary lease. "
TA = "மீரா ஆவணத்தைப் பதிவு செய்தார்."
TEXT = EN * 12 + "\r\n\r\n" + TA + "\n\n" + "seal " * 135 + "\nThe end marker is J-18."
TEXT_HASH = hashlib.sha256(TEXT.encode()).hexdigest()


def source(text):
    return {"document_id": "d" * 64, "revision_id": "a" * 64,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "page_number": 1, "extraction_status": "partial", "text": text}


def test_candidate_preserves_every_code_point_and_short_segments():
    parts = segments(TEXT)
    assert "".join(p.text for p in parts) == TEXT
    assert [(p.start, p.end, p.text) for p in parts] == [
        (p.start, p.end, TEXT[p.start:p.end]) for p in parts
    ]
    assert all(0 < len(p.text) <= 600 for p in parts)
    assert all(a.end == b.start for a, b in zip(parts, parts[1:]))
    assert parts[0].start == 0 and parts[-1].end == len(TEXT)
    assert sum(TA in p.text for p in parts) == 1


def test_actual_langextract_native_chunks_already_prefer_sentences():
    pytest.importorskip("langextract")
    from langextract.chunking import ChunkIterator
    from langextract.core.tokenizer import RegexTokenizer

    tokenizer = RegexTokenizer()
    native = lambda text: list(ChunkIterator(text, 600, tokenizer))
    assert [chunk.chunk_text for chunk in native("Rose. " * 98 + "Blue. " * 8)] == [
        "Rose. " * 98 + "Blue. Blue.",
        "Blue. " * 5 + "Blue.",
    ]
    # Native single token can exceed the nominal char budget.
    long = "x" * 641
    assert len(native(long)[0].chunk_text) == 641
    assert max(len(x.text) for x in segments(long)) == 600


def test_actual_langextract_extraction_suppression_vs_strict():
    lx = pytest.importorskip("langextract")
    from importlib.metadata import version
    assert version("langextract") == "1.7.2"
    from langextract.core.base_model import BaseLanguageModel
    from langextract.core.types import ScoredOutput
    from langextract.resolver import ResolverParsingError

    class Stub(BaseLanguageModel):
        def __init__(self, outputs):
            super().__init__()
            self.outputs = iter(outputs)
            self.prompts = []

        def infer(self, batch_prompts, **_):
            for prompt in batch_prompts:
                self.prompts.append(prompt)
                yield [ScoredOutput(output=next(self.outputs))]

    sentence = "The clerk recorded the date. "
    fixture = sentence * 29 + TA
    good = json.dumps({"extractions": [{"fact": TA}]}, ensure_ascii=False)
    empty = '{"extractions":[]}'
    bad = '{"extractions": ['
    for flag in (True, False):
        model = Stub([bad, good])
        args = dict(model=model, max_char_buffer=600, batch_length=1,
                    max_workers=1, show_progress=False,
                    prompt_description=pipeline.DISCOVERY_PROMPT,
                    examples=pipeline.synthetic_examples())
        if flag:
            with pytest.raises(ResolverParsingError):
                lx.extract(fixture, resolver_params={"suppress_parse_errors": False}, **args)
            assert len(model.prompts) == 1
        else:
            returned = lx.extract(fixture, **args)
            assert len(model.prompts) == 2
            assert [e.extraction_text for e in returned.extractions] == [TA]
    model = Stub([empty])
    returned = lx.extract("No retained observation here.", model=model,
                          prompt_description=pipeline.DISCOVERY_PROMPT,
                          examples=pipeline.synthetic_examples(),
                          resolver_params={"suppress_parse_errors": False}, show_progress=False)
    assert not returned.extractions


def test_candidate_cannot_anchor_quote_from_different_segment(monkeypatch, tmp_path):
    text = "Alice " + ("abcdefgh " * 75) + ". " + TA
    baseline = tmp_path / "baseline"
    candidate = tmp_path / "candidate"
    baseline.mkdir()
    candidate.mkdir()
    seen = []

    def extract(text_or_documents, **_):
        first = text_or_documents.startswith("Alice ")
        seen.append(text_or_documents)
        return SimpleNamespace(extractions=[SimpleNamespace(
            extraction_text=TA, extraction_class="test",
            attributes={}, char_interval=None,
        )] if first or TA in text_or_documents else [])

    monkeypatch.setitem(sys.modules, "langextract", SimpleNamespace(extract=extract))
    monkeypatch.setattr(pipeline, "synthetic_examples", list)
    pages = [source(text)]
    base = pipeline.run_pass_a(pages, baseline, model_url=URL)
    runs = pipeline.run_pass_a(pages, candidate, model_url=URL, segmentation="sentence_exact")
    assert [c["validation_status"] for c in base] == ["verified"]
    assert [c["validation_status"] for c in runs] == ["quarantined", "verified"]
    assert (runs[1]["char_start"], runs[1]["char_end"]) == (text.index(TA), len(text))
    assert all(c["fact_validation_status"] == "not_verified" for c in runs)
    assert seen[0] == text and "".join(seen[1:]) == text
    assert not pipeline.run_pass_b(pages, runs, candidate, model_url=URL)


def test_strict_failed_page_rolls_back_prior_segments(monkeypatch, tmp_path):
    text = "A violet clerk filed the list. " + "padding " * 80 + TA
    seen = []

    def extract(text_or_documents, resolver_params, **_):
        assert resolver_params == {"suppress_parse_errors": False}
        seen.append(text_or_documents)
        if len(seen) > 1:
            raise ValueError("Synthetic malformed output")
        return SimpleNamespace(extractions=[SimpleNamespace(
            extraction_text="A violet clerk filed the list.", extraction_class="test",
            attributes={}, char_interval=None,
        )])

    monkeypatch.setitem(sys.modules, "langextract", SimpleNamespace(extract=extract))
    monkeypatch.setattr(pipeline, "synthetic_examples", list)
    stats = []
    assert not pipeline.run_pass_a([source(text)], tmp_path, model_url=URL,
                                   segmentation="sentence_exact", strict_parsing=True, stats=stats)
    assert [x["status"] for x in stats] == ["attempted", "failed"]
    rows = [json.loads(line) for line in (tmp_path / "raw_extractions.jsonl").read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["submitted_segments"] == 2
    assert rows[0]["discovered_count"] == 0 and rows[0]["failure"].startswith("ValueError:")
