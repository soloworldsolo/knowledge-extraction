"""Synthetic report display: attribution is not equivalent wording."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from knowledge_engine.outputs import deduplicate, write_outputs


def _incumbent_partition(rows):
    # Exact previous implementation: membership compared entire dictionaries.
    from knowledge_engine.numeric_evidence import currency_unresolved
    verified = [c for c in rows if c["validation_status"] == "verified"]
    eligible = [c for c in verified if c.get("anchor_status") == "exact_unique_text"
                and c.get("page_extraction_status") == "extracted_unverified"
                and not currency_unresolved(c)]
    return verified, eligible, [c for c in rows if c not in eligible]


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

    def test_report_partition_preserves_native_equal_rows_and_all_report_bytes(self):
        from unittest.mock import patch
        from knowledge_engine.outputs import _partition_report_candidates

        first = self.row(1, numeric_observation=None, synthetic_value=True)
        equal_copy = deepcopy(first)
        equal_copy["synthetic_value"] = 1  # native JSON numeric/bool Python equality
        self.assertEqual(first, equal_copy)
        denied = self.row(2, numeric_observation={"currency_support": "unresolved"},
                          synthetic_value=False)
        denied_copy = deepcopy(denied)
        denied_copy["synthetic_value"] = 0
        self.assertEqual(denied, denied_copy)
        rows = [first, denied, first, equal_copy,
                self.row(3, numeric_observation={"currency_support": "explicit_canonical_text"}),
                denied_copy, self.row(4, validation_status="quarantined", numeric_observation={}),
                self.row(5, page_extraction_status=None), self.row(6, anchor_status=None),
                self.row(7, evidence_class=None, attribution={"fixture": [None, True, 1.5]}),
                denied, self.row(8, **{"pass": "B"}, knowledge_type="relationship")]
        before = deepcopy(rows)
        for order in (rows, list(reversed(rows)), []):
            old = _incumbent_partition(order)
            new = _partition_report_candidates(order)
            # Compare reference order, not merely equal dict values.
            self.assertEqual([[id(c) for c in partition] for partition in new],
                             [[id(c) for c in partition] for partition in old])
        manifest = {"source_name": "Unicode fixture தமிழ் <&>", "sha256": "a" * 64}
        pages = [{"page_number": 1, "extraction_status": "extracted_unverified"}]
        stats = [{"pass": "A", "status": "succeeded", "physical_page": 1}]
        with TemporaryDirectory() as previous, TemporaryDirectory() as current:
            old_dir, new_dir = Path(previous), Path(current)
            with patch("knowledge_engine.outputs._partition_report_candidates", side_effect=_incumbent_partition):
                old_report = write_outputs(old_dir, manifest, pages, rows[:-1], rows[-1:], stats=stats)
            new_report = write_outputs(new_dir, manifest, pages, rows[:-1], rows[-1:], stats=stats)
            self.assertEqual(old_report, new_report)
            self.assertEqual({p.name: p.read_bytes() for p in old_dir.iterdir()},
                             {p.name: p.read_bytes() for p in new_dir.iterdir()})
            self.assertEqual(len(list(new_dir.iterdir())), 10)
        self.assertEqual(rows, before)

    def test_report_partition_retains_malformed_failure_order(self):
        from knowledge_engine.outputs import _partition_report_candidates

        malformed_currency = self.row(1, numeric_observation={})
        missing_status = self.row(2)
        del missing_status["validation_status"]
        for rows in ([malformed_currency, missing_status], [malformed_currency],
                     [self.row(3, numeric_observation="malformed")], [None]):
            outcomes = []
            for partition in (_incumbent_partition, _partition_report_candidates):
                try:
                    partition(rows)
                except (KeyError, TypeError) as error:
                    outcomes.append((type(error), error.args))
                else:
                    self.fail("malformed native row unexpectedly accepted")
            self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(outcomes[-1][0], TypeError)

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
