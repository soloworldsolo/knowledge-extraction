"""Synthetic report display: attribution is not equivalent wording."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from knowledge_engine.outputs import deduplicate, write_outputs


class AttributionReportTests(TestCase):
    def row(self, ordinal, **fields):
        return {"candidate_id": f"cand-{ordinal:016x}", "document_id": "a" * 64,
                "revision_id": "b" * 64, "text_sha256": "c" * 64,
                "knowledge_type": "event", "pass": "A", "page_number": 1,
                "subject": "Ada", "predicate": "spoke", "object": "court",
                "extracted_statement": "Ada spoke.", "exact_quote": "Ada spoke.",
                "attribution": "fixture witness 1", "evidence_class": "witness_statement",
                "char_start": 0, "char_end": 10, "validation_status": "verified",
                "anchor_status": "exact_unique_text", "fact_validation_status": "not_verified",
                "page_extraction_status": "extracted_unverified", "supporting_candidate_references": [],
                **fields}

    def test_exact_class_actor_and_source_scope_never_collapsed(self):
        original = self.row(1)
        rows = [original, self.row(2, evidence_class="judicial_finding"),
                self.row(3, attribution="fixture witness 2"),
                self.row(4, attribution=None), self.row(5, document_id="d" * 64),
                self.row(6, revision_id="e" * 64)]
        before = deepcopy(rows)
        consolidated = deduplicate(rows)
        self.assertEqual([r["candidate_id"] for r in consolidated], [r["candidate_id"] for r in rows])
        self.assertEqual([r["supporting_candidate_references"] for r in consolidated], [[r["candidate_id"]] for r in rows])
        self.assertEqual(rows, before)
        self.assertEqual([r["candidate_id"] for r in deduplicate(list(reversed(rows)))],
                         [r["candidate_id"] for r in reversed(rows)])

    def test_equivalent_cross_page_rows_and_repeated_occurrences_keep_existing_coalescence(self):
        first = self.row(1)
        second = self.row(2, page_number=2, text_sha256="d" * 64, char_start=2, char_end=12)
        third = self.row(3, extracted_statement="Ada  SPOKE.", exact_quote="Ada  SPOKE.", **{"pass": "B"})
        # An exact duplicate occurrence retains repeated supporting reference;
        # no raw rows are mutated/discarded by this display-only helper.
        rows = [first, second, second, third]
        before = deepcopy(rows)
        [combined] = deduplicate(rows)
        self.assertEqual(combined["candidate_id"], first["candidate_id"])
        self.assertEqual(combined["exact_quote"], first["exact_quote"])
        self.assertEqual(combined["page_number"], 1)
        self.assertEqual(combined["supporting_candidate_references"], [r["candidate_id"] for r in rows])
        self.assertEqual(rows, before)

    def test_report_retains_allegation_and_finding_in_stable_order_without_fact_promotion(self):
        witness = self.row(1)
        finding = self.row(2, evidence_class="judicial_finding", attribution="fixture tribunal")
        duplicate = self.row(3, page_number=2, text_sha256="d" * 64)
        quarantined = self.row(4, validation_status="quarantined", anchor_status="unresolved_text",
                               char_start=None, char_end=None)
        rows = [witness, finding, duplicate, quarantined]
        manifest = {"source_name": "synthetic-only", "sha256": "a" * 64}
        pages = [{"page_number": n, "extraction_status": "extracted_unverified"} for n in (1, 2)]
        stats = [{"pass": "A", "status": "succeeded", "physical_page": n} for n in (1, 2)]
        with TemporaryDirectory() as directory:
            output = Path(directory)
            report = write_outputs(output, manifest, pages, rows, [], stats=stats)
            claims = json.loads((output / "claims.json").read_text())
            self.assertEqual([c["evidence_class"] for c in claims], ["witness_statement", "judicial_finding"])
            self.assertEqual([c["attribution"] for c in claims], ["fixture witness 1", "fixture tribunal"])
            self.assertEqual(claims[0]["supporting_candidate_references"], [witness["candidate_id"], duplicate["candidate_id"]])
            self.assertTrue(all(c["fact_validation_status"] == "not_verified" for c in claims))
            self.assertEqual(report["raw_candidate_count"], 4)
            self.assertEqual(report["consolidated_candidate_count"], 2)
            self.assertEqual(report["quarantined_candidate_count"], 1)
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(json.loads((output / "unverified_candidates.json").read_text()), [quarantined])

    def test_human_reports_display_proposed_class_actor_and_literal_citation(self):
        witness = self.row(1)
        finding = self.row(2, evidence_class="judicial_finding", attribution="fixture tribunal")
        missing = self.row(3, attribution=None, evidence_class=None)
        unknown = self.row(4, attribution={"malformed": "do not infer actor"}, evidence_class=None)
        with TemporaryDirectory() as directory:
            output = Path(directory)
            write_outputs(output, {"source_name": "synthetic-only", "sha256": "a" * 64},
                          [{"page_number": 1}], [witness, finding, missing, unknown], [])
            md = (output / "knowledge_report.md").read_text()
            html = (output / "knowledge_visualization.html").read_text()
            for report, rendered_unknown in ((md, "Not specified"), (html, "Not specified")):
                # Markdown underscore entities decode to identical visible class labels.
                from html import unescape
                visible = unescape(report)
                self.assertIn("witness_statement", visible)
                self.assertIn("judicial_finding", visible)
                self.assertIn("fixture witness 1", visible)
                self.assertIn("fixture tribunal", visible)
                self.assertIn(rendered_unknown, visible)
                self.assertIn("Ada spoke.", visible)
                self.assertIn("not independently verified", visible)
                self.assertNotIn("do not infer actor", visible)
            self.assertNotIn("href='#p", html)
            self.assertIn("(p. 1)", html)
            self.assertIn("(page 1", md)
            raw = json.loads((output / "knowledge_candidates.json").read_text())
            self.assertEqual([c["attribution"] for c in raw],
                             [witness["attribution"], finding["attribution"], None, unknown["attribution"]])

    def test_untrusted_markup_and_link_text_are_inert_in_both_reports(self):
        from html import escape, unescape
        hostile = "![fetch](https://fixture.invalid/x)\n# <script>bad</script> `\\` & www.fixture.invalid synthetic@fixture.invalid Tamil தமிழ்"
        row = self.row(1, extracted_statement=hostile, exact_quote=hostile,
                       knowledge_type=hostile, evidence_class=hostile, attribution=hostile)
        with TemporaryDirectory() as directory:
            output = Path(directory)
            write_outputs(output, {"source_name": hostile, "sha256": "a" * 64},
                          [{"page_number": 1}], [row], [])
            md = (output / "knowledge_report.md").read_text()
            html = (output / "knowledge_visualization.html").read_text()
            self.assertNotIn("![fetch](https://", md)
            self.assertNotIn("\n# <script>", md)
            self.assertNotIn("<script>", md)
            self.assertNotIn("https://fixture.invalid", md)
            self.assertNotIn("www.fixture.invalid", md)
            self.assertNotIn("synthetic@fixture.invalid", md)
            self.assertIn(hostile, unescape(md))
            self.assertNotIn("<script>", html)
            self.assertNotIn("<img", html)
            self.assertIn(escape(hostile, quote=True), html)
            self.assertEqual(json.loads((output / "knowledge_candidates.json").read_text())[0]["exact_quote"], hostile)


class ProcessingRosterReportTests(TestCase):
    """Fictional telemetry completeness only, never model/semantic acceptance."""
    manifest = {"source_name": "synthetic-only", "sha256": "a" * 64}

    def pages(self, *statuses):
        return [{"page_number": n, "extraction_status": status} for n, status in enumerate(statuses, 1)]

    def events(self, stage, number, source_status, *statuses):
        return [{"pass": stage, "physical_page": number, "status": status,
                 "extraction_status": source_status} for status in statuses]

    def render(self, pages, stats, *, smoke=False):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            report = write_outputs(output, self.manifest, pages, [], [], smoke=smoke, stats=iter(stats))
            persisted = json.loads((output / "benchmark_report.json").read_text())
            self.assertEqual(persisted["page_outcomes"], stats)
            self.assertEqual(report, persisted)
            self.assertEqual(report["fact_validation_status"], "not_verified")
            return report

    def test_fully_accounted_normal_and_empty_pages_remain_complete(self):
        pages = self.pages("extracted_unverified", "empty")
        stats = self.events("A", 1, "extracted_unverified", "attempted", "succeeded") + \
            self.events("A", 2, "empty", "empty") + \
            self.events("B", 1, "extracted_unverified", "no_eligible_anchor") + \
            self.events("B", 2, "empty", "empty")
        report = self.render(pages, stats)
        self.assertTrue(report["page_outcomes_complete"])
        self.assertEqual((report["status"], report["pages_processed"], report["pages_total"]), ("complete", 1, 2))

    def test_missing_later_page_or_pass_b_cannot_be_complete(self):
        pages = self.pages("extracted_unverified", "extracted_unverified")
        a1 = self.events("A", 1, "extracted_unverified", "attempted", "succeeded")
        a2 = self.events("A", 2, "extracted_unverified", "attempted", "succeeded")
        b1 = self.events("B", 1, "extracted_unverified", "no_eligible_anchor")
        for stats, processed in ((a1, 1), (a1+a2, 2), (a1+a2+b1, 2)):
            with self.subTest(observations=len(stats)):
                report = self.render(pages, stats)
                self.assertFalse(report["page_outcomes_complete"])
                self.assertEqual((report["status"], report["pages_processed"]), ("incomplete", processed))

    def test_duplicate_unexpected_out_of_order_or_wrong_scope_events_are_incomplete(self):
        pages = self.pages("extracted_unverified")
        a = self.events("A", 1, "extracted_unverified", "attempted", "succeeded")
        b = self.events("B", 1, "extracted_unverified", "no_eligible_anchor")
        for stats in (a+[a[-1]]+b, b+a, a+b+self.events("A", 2, "extracted_unverified", "succeeded"),
                      [{**a[0], "physical_page": True}, a[1]]+b, a+[{**b[0], "extraction_status": "empty"}],
                      [a[1]]+b):
            with self.subTest(stats=stats):
                report = self.render(pages, stats)
                self.assertFalse(report["page_outcomes_complete"])
                self.assertEqual(report["status"], "incomplete")
                self.assertLessEqual(report["pages_processed"], len(pages))
        self.assertEqual(self.render(pages, a+[a[-1]]+b)["pages_processed"], 0)
        self.assertEqual(self.render(pages, [{**a[0], "extraction_status": "partial"}, a[1]]+b)["pages_processed"], 0)

    def test_smoke_requires_only_selected_first_page_but_never_promotes_full_run(self):
        pages = self.pages("extracted_unverified", "extracted_unverified")
        a = self.events("A", 1, "extracted_unverified", "attempted", "succeeded")
        smoke = self.render(pages, a, smoke=True)
        self.assertTrue(smoke["smoke_test"] and smoke["page_outcomes_complete"])
        self.assertEqual((smoke["status"], smoke["pages_processed"], smoke["pages_total"]), ("complete", 1, 2))
        self.assertEqual(self.render(pages, a)["status"], "incomplete")
        extra = self.events("B", 1, "extracted_unverified", "no_eligible_anchor")
        self.assertEqual(self.render(pages, a+extra, smoke=True)["status"], "incomplete")

    def test_complete_telemetry_does_not_promote_failed_or_partial_runs(self):
        for status, a_status in (("extracted_unverified", "failed"), ("partial", "succeeded")):
            with self.subTest(status=status):
                stats = self.events("A", 1, status, "attempted", a_status) + \
                    self.events("B", 1, status, "no_eligible_anchor")
                report = self.render(self.pages(status), stats)
                self.assertTrue(report["page_outcomes_complete"])
                self.assertEqual(report["status"], "incomplete")

    def test_cli_run_reports_nonzero_for_missing_telemetry_and_zero_for_complete_fixture(self):
        from contextlib import redirect_stdout
        from hashlib import sha256
        import io
        from unittest.mock import patch
        from knowledge_engine import cli

        manifest = dict(document_id="a"*64, revision_id="b"*64, source_sha256="c"*64,
                        snapshot_sha256="d"*64, page_count=2)
        pages = [{"physical_page": number, "text": text, "text_sha256": sha256(text.encode()).hexdigest(),
                  "extraction_status": "extracted_unverified", "geometry": None}
                 for number, text in enumerate(("Fictional first page.", "Fictional second page."), 1)]
        settings = {"KE_LOCAL_MODEL": "fixture-only", "KE_LOCAL_MODEL_URL": "http://127.0.0.1:9"}
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            for complete in (False, True):
                out = root / ("complete" if complete else "incomplete")
                def pass_a(pinned, output, *args, stats, **kwargs):
                    for page in (pinned if complete else pinned[:1]):
                        stats.extend(self.events("A", page["page_number"], page["extraction_status"],
                                                 "attempted", "succeeded"))
                    return []
                def pass_b(pinned, candidates, output, *args, stats, **kwargs):
                    if complete:
                        for page in pinned:
                            stats.extend(self.events("B", page["page_number"], page["extraction_status"],
                                                     "no_eligible_anchor"))
                    return []
                with patch.dict("os.environ", settings, clear=True), patch.object(cli, "EvidenceClient") as client, \
                        patch.object(cli, "run_pass_a", side_effect=pass_a), patch.object(cli, "run_pass_b", side_effect=pass_b), \
                        redirect_stdout(io.StringIO()):
                    client.return_value.read.return_value = (manifest, pages)
                    self.assertEqual(cli.main(["run", "--document-id", manifest["document_id"],
                        "--revision-id", manifest["revision_id"], "--output", str(out)]), 0 if complete else 2)
                    client.return_value.read.assert_called_once()
                report = json.loads((out / "benchmark_report.json").read_text())
                self.assertEqual(report["status"], "complete" if complete else "incomplete")
                self.assertIs(report["page_outcomes_complete"], complete)
                self.assertEqual(report["pages_processed"], 2 if complete else 1)
