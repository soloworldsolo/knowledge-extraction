"""Unit tests use fictional short strings only, not the benchmark dataset."""
import json
from pathlib import Path
import unittest

from audit import STAGES, classify, contains, spans, strong_fields


class AuditSafetyTests(unittest.TestCase):
    def c(self, **kw):
        default=dict(correct=False,has_rag_value=True,has_parsed_witness=False,
                     split=False,projected_rejection=False,schema_drop=False)
        default.update(kw)
        return classify(**default)

    def test_original_codepoint_slice(self):
        self.assertEqual(spans("அ  மா\n here", "அ மா"), [(0, 5)])

    def test_normalization_does_not_change_values(self):
        self.assertEqual(spans("A-201", "a-201"), [])
        self.assertEqual(spans("A-201", "A201"), [])
        self.assertEqual(spans("1,100", "1100"), [])

    def test_repeated_overlap(self):
        self.assertEqual(spans("aaa", "aa"), [(0, 2), (1, 3)])

    def test_end_boundary(self):
        self.assertFalse(contains((10, 20), (18, 21)))
        self.assertTrue(contains((10, 20), (18, 20)))

    def test_explicit_attribute_only(self):
        self.assertEqual(list(strong_fields({"date":" 01 Jan ", "subject":"01 Jan"}, {"date"}, "01 Jan")), ["date"])
        self.assertEqual(list(strong_fields({"date":"on 01 Jan"}, {"date"}, "01 Jan")), [])

    def test_retained_provisional_not_loss(self):
        self.assertEqual(self.c(correct=True, schema_drop=True), STAGES[0])

    def test_source_over_projection(self):
        self.assertEqual(self.c(has_rag_value=False, projected_rejection=True), STAGES[1])

    def test_boundary_not_override_positive_witness(self):
        self.assertEqual(self.c(split=True), STAGES[2])
        self.assertEqual(self.c(split=True, has_parsed_witness=True), STAGES[6])

    def test_direct_anchor_loss_precedes_unqualified_alternative(self):
        self.assertEqual(self.c(has_parsed_witness=True, projected_rejection=True, schema_drop=True), STAGES[4])

    def test_schema_drop(self):
        self.assertEqual(self.c(has_parsed_witness=True, schema_drop=True), STAGES[3])

    def test_unknown_parse_is_not_model_omission(self):
        self.assertEqual(self.c(), STAGES[5])

    def test_published_rollup(self):
        r=json.loads((Path(__file__).parent/"aggregate.json").read_text())
        tot=r["total"]
        self.assertEqual(tot["references"],sum(tot[k] for k in STAGES))
        for k in STAGES:
            self.assertEqual(tot[k],sum(d[k] for d in r["frozen_categories"].values()))
        self.assertEqual(r["scope"]["new_model_calls"],0)
        self.assertEqual(r["requested_categories"]["relationships"]["references"],0)
        self.assertLessEqual(r["offline_recovery_candidates"]["unique_whitespace_aligned_anchor_reslices"],tot[STAGES[4]])


if __name__ == "__main__":
    unittest.main()
