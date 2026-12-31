"""Characterization of the unchanged raw occurrence helpers; no provider."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest

from knowledge_engine import extraction_anchors as anchors
from knowledge_engine import pipeline


class ExtractionAnchorTests(unittest.TestCase):
    def test_old_pipeline_names_are_exact_reexports(self):
        for name in ("exact_match", "raw_candidate_id", "_anchor_provenance"):
            with self.subTest(name=name):
                self.assertIs(getattr(pipeline, name), getattr(anchors, name))

    def test_unicode_coordinates_are_code_points_not_utf8_bytes(self):
        text = "Aéதமிழ்\U0001f600!"
        quote = "éத"
        start, end = anchors.exact_match(text, quote)
        self.assertEqual((start, end), (1, 3))
        self.assertEqual(text[start:end], quote)
        self.assertEqual((len(text[:start].encode("utf-8")),
                          len(text[:end].encode("utf-8"))), (1, 6))
        self.assertEqual(anchors.exact_match(text, "\U0001f600!"),
                         (len(text)-2, len(text)))
        self.assertIsNone(anchors.exact_match("e\u0301", "é"))

    def test_unresolved_and_overlapping_literals_are_never_unique(self):
        for text, quote in (("aaa", "aa"), ("x x", "x"), ("ABC", "abc"),
                            ("a", "b"), ("a", ""), ("a", " "), ("a", None),
                            ("a", True)):
            with self.subTest(text=text, quote=quote):
                self.assertIsNone(anchors.exact_match(text, quote))

    def test_candidate_digest_exact_legacy_framing_without_mutation(self):
        row = {"candidate_id": "old", "page_number": 1, "exact_quote": "éத",
               "attribution": "speaker", "nested": {"source": ["A", True, None]}}
        before = deepcopy(row)
        expected = "cand-" + sha256(json.dumps({**row, "candidate_id": ""},
                                              sort_keys=True).encode()).hexdigest()[:16]
        self.assertEqual(anchors.raw_candidate_id(row), expected)
        self.assertEqual(anchors.raw_candidate_id(dict(reversed(list(row.items())))), expected)
        self.assertEqual(anchors.raw_candidate_id({**row, "candidate_id": "different"}), expected)
        for changed in ({**row, "attribution": "different"},
                        {**row, "page_number": 2}, {**row, "exact_quote": "other"}):
            self.assertNotEqual(anchors.raw_candidate_id(changed), expected)
        self.assertEqual(row, before)

    def test_provenance_never_promotes_source_or_fact(self):
        for page in ({}, {"extraction_status": "partial"},
                     {"extraction_status": "extracted_unverified"},
                     {"extraction_status": "foreign"}):
            before = deepcopy(page)
            for match, status in ((None, "unresolved_text"), ((1, 3), "exact_unique_text")):
                with self.subTest(page=page, match=match):
                    self.assertEqual(anchors._anchor_provenance(page, match), {
                        "page_extraction_status": page.get("extraction_status"),
                        "anchor_status": status,
                        "fact_validation_status": "not_verified",
                    })
            self.assertEqual(page, before)
