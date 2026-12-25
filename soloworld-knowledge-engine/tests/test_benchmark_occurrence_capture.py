"""Synthetic parser rows only; no real model or provider branch invoked."""
import json
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from knowledge_engine import pipeline
from knowledge_engine.benchmark_occurrence_capture import BenchmarkOccurrenceCapture
from knowledge_engine.private_canonical_evidence import verify_projection
from test_private_canonical_evidence import fixture


def synthetic_extract(lx, **kwargs):
    return lx.extract(**kwargs)


def prepared(texts=("Unique statement.", "Other page.")):
    packet, pub = fixture(texts)
    projection=verify_projection(packet,publication_before=pub,publication_after=dict(pub))
    pages=[{"document_id":projection.document_id,"revision_id":p.revision_id,
            "physical_page":p.physical_page,"page_number":p.physical_page,
            "text":p.text,"text_sha256":p.text_sha256,"extraction_status":"extracted_unverified"}
           for p in projection.pages]
    return projection,pages


def extraction(quote="Unique statement."):
    return SimpleNamespace(extraction_text=quote,extraction_class="statement",
        attributes={"attribution":"synthetic speaker"},char_interval=None)


class RawOccurrenceCaptureTests(TestCase):
    def setUp(self):
        transport = patch.object(pipeline, "extract_scoped", side_effect=synthetic_extract)
        transport.start()
        self.addCleanup(transport.stop)

    model="fixture:tag"
    url="http://127.0.0.1:9"

    def test_stock_a_b_capture_all_raw_occurrences_and_ordinary_outputs_unchanged(self):
        p,pages=prepared()
        def mocked(**kwargs):
            return SimpleNamespace(extractions=[extraction(),extraction()])
        with TemporaryDirectory() as scratch, patch.dict(sys.modules,
                {"langextract":SimpleNamespace(extract=mocked)}), patch.object(pipeline,"synthetic_examples",list):
            root=Path(scratch)
            captured=root/"capture"; captured.mkdir(mode=0o700)
            normal=root/"normal"; normal.mkdir(mode=0o700)
            sink=BenchmarkOccurrenceCapture(p)
            a=pipeline.run_pass_a(pages,captured,self.model,model_url=self.url,benchmark_capture=sink)
            b=pipeline.run_pass_b(pages,a,captured,self.model,model_url=self.url,benchmark_capture=sink)
            raw=json.loads(sink.artifact())
            ordinary_a=pipeline.run_pass_a(pages,normal,self.model,model_url=self.url)
            ordinary_b=pipeline.run_pass_b(pages,ordinary_a,normal,self.model,model_url=self.url)
            self.assertEqual((a,b),(ordinary_a,ordinary_b))
            self.assertEqual(raw,a+b)
            self.assertEqual(sink.observed_count,6)
            self.assertEqual(raw[0],raw[1])
            self.assertEqual(raw[2]["validation_status"],"quarantined")
            self.assertEqual(raw[-1]["pass"],"B")
            # Actual producer output has the historical raw-ID framing;
            # verify independently, then exercise the inert mapper on the
            # actual captured Pass A/B rows rather than invented IDs.
            from knowledge_engine.private_canonical_evidence import bind_candidate_source
            for row in raw:
                legacy_id = "cand-" + sha256(json.dumps({**row, "candidate_id": ""},
                    sort_keys=True).encode()).hexdigest()[:16]
                self.assertEqual(row["candidate_id"], legacy_id)
                if row["validation_status"] == "verified":
                    self.assertEqual(bind_candidate_source(p, row).candidate_id, legacy_id)
            self.assertEqual({f.name for f in captured.iterdir()},{f.name for f in normal.iterdir()})

    def test_legacy_completeness_rejects_verified_canonical_uuid_before_provider(self):
        from knowledge_engine.extraction_completeness import run_page

        _, pages = prepared(("Unique statement.",))
        canonical, = pages
        # Real canonical UUIDs are an integrity-only projection, not a legacy
        # shared-document extraction admission. Check each identity separately
        # as well as the intact projection; a valid text digest is retained.
        for page in (canonical, {**canonical, "document_id": "a" * 64},
                     {**canonical, "revision_id": "b" * 64}):
            with self.subTest(document_id=page["document_id"], revision_id=page["revision_id"]):
                request = Mock(side_effect=AssertionError("provider must not run"))
                with patch("knowledge_engine.extraction_completeness.version",
                           side_effect=AssertionError("must deny before provider preparation")) as version:
                    rows, receipt = run_page(page, request=request, description="synthetic", examples=[])
                request.assert_not_called()
                version.assert_not_called()
                self.assertEqual(rows, [])
                self.assertEqual(receipt, {
                    "document_id": page["document_id"], "revision_id": page["revision_id"],
                    "physical_page": page["physical_page"], "text_sha256": page["text_sha256"],
                    "source_status": page["extraction_status"], "outcome": "unprocessed",
                    "retained_count": 0, "chunks": [],
                })

    def test_completeness_hook_observes_duplicate_before_suppression_and_unclassified_b_denies(self):
        p,pages=prepared(("Unique statement.",))
        page=pages[0]
        scope=(0,len(page["text"]))
        fake_rows=[(extraction(),scope),(extraction(),scope)]
        fake_receipt={"outcome":"valid_nonempty","chunks":[{"char_start":scope[0],"char_end":scope[1]}]}
        unexpected=Mock(side_effect=AssertionError("model must not run"))
        with TemporaryDirectory() as scratch, patch.dict(sys.modules,{"langextract":SimpleNamespace(extract=unexpected)}), \
             patch.object(pipeline,"synthetic_examples",list), \
             patch("knowledge_engine.extraction_completeness.run_page",return_value=(fake_rows,fake_receipt)), \
             patch("knowledge_engine.extraction_completeness.provider_request",return_value=unexpected):
            path=Path(scratch); sink=BenchmarkOccurrenceCapture(p)
            # Mock parser receipt only: current legacy completeness parser
            # cannot admit canonical UUIDs from the real producer.
            a=pipeline.run_pass_a(pages,path,self.model,model_url=self.url,completeness=True,benchmark_capture=sink)
            self.assertEqual(len(a),1)
            self.assertEqual(sink.observed_count,2)
            with self.assertRaises(ValueError):
                pipeline.run_pass_b(pages,a,path,self.model,model_url=self.url,benchmark_capture=sink)
            with self.assertRaises(ValueError):
                sink.artifact()
            unexpected.assert_not_called()

    def test_partial_smoke_insecure_or_mismatched_roster_denied_before_model(self):
        p,pages=prepared()
        unexpected=Mock(side_effect=AssertionError("model must not run"))
        with TemporaryDirectory() as scratch, patch.dict(sys.modules,{"langextract":SimpleNamespace(extract=unexpected)}):
            path=Path(scratch)
            for bad, extra in (([{**pages[0],"extraction_status":"partial"},pages[1]],{}),
                               ([{**pages[0],"revision_id":pages[1]["revision_id"]},pages[1]],{}),
                               (pages,{"smoke":True}), (pages[:1],{})):
                sink=BenchmarkOccurrenceCapture(p)
                with self.subTest(extra=extra), self.assertRaises(ValueError):
                    pipeline.run_pass_a(bad,path,self.model,model_url=self.url,benchmark_capture=sink,**extra)
                with self.assertRaises(ValueError):
                    sink.artifact()
            insecure=path/"insecure"; insecure.mkdir(mode=0o755)
            with self.assertRaises(ValueError):
                pipeline.run_pass_a(pages,insecure,self.model,model_url=self.url,benchmark_capture=BenchmarkOccurrenceCapture(p))
            unexpected.assert_not_called()

    def test_failed_pass_aborts_benchmark_without_release_or_later_dispatch(self):
        p,pages=prepared()
        failed=Mock(side_effect=RuntimeError("synthetic failed parser"))
        with TemporaryDirectory() as scratch, patch.dict(sys.modules,{"langextract":SimpleNamespace(extract=failed)}),patch.object(pipeline,"synthetic_examples",list):
            sink=BenchmarkOccurrenceCapture(p)
            with self.assertRaises(RuntimeError):
                pipeline.run_pass_a(pages,Path(scratch),self.model,model_url=self.url,benchmark_capture=sink)
            self.assertEqual(failed.call_count,1)
            with self.assertRaises(ValueError):
                sink.artifact()

    def test_bound_caps_and_incomplete_passes_never_release_partial_artifact(self):
        p,pages=prepared(("Unique statement.",))
        row={"document_id":p.document_id,"revision_id":pages[0]["revision_id"],"text_sha256":pages[0]["text_sha256"],
             "page_number":1,"pass":"A","exact_quote":"synthetic"}
        for bound, limit in (("_MAX_CANDIDATES",1),("_MAX_INPUT",8)):
            sink=BenchmarkOccurrenceCapture(p)
            sink.begin("A",pages)
            with patch("knowledge_engine.benchmark_occurrence_capture."+bound,limit), self.assertRaises(ValueError):
                sink.record(row)
                sink.record(row)
            with self.assertRaises(ValueError):
                sink.artifact()
        sink=BenchmarkOccurrenceCapture(p);sink.begin("A",pages);sink.record(row)
        with self.assertRaises(ValueError):
            sink.finish("A")
        with self.assertRaises(ValueError):
            sink.artifact()

    def test_ready_stage_cannot_fabricate_completion_without_both_passes(self):
        projection,pages=prepared(("Unique statement.",))
        sink=BenchmarkOccurrenceCapture(projection)
        with self.assertRaises(ValueError):
            sink.page_complete("READY_A",1)
        with self.assertRaises(ValueError):
            sink.finish("READY_A")
        with self.assertRaises(ValueError):
            sink.artifact()
