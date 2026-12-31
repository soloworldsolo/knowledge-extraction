"""Characterization of the existing canonical JSON hash and exception identity."""
from copy import deepcopy
from hashlib import sha256
import pickle
import unittest

from knowledge_engine import evidence_client, evidence_wire, regional_admission


class EvidenceWireTests(unittest.TestCase):
    def test_old_public_symbols_and_regional_leaf_match(self):
        for module in evidence_client, regional_admission:
            self.assertIs(module.EvidenceError, evidence_wire.EvidenceError)
            self.assertIs(module.canonical_sha256, evidence_wire.canonical_sha256)
        self.assertEqual(evidence_wire.EvidenceError.__module__, "knowledge_engine.evidence_client")
        self.assertEqual(evidence_wire.canonical_sha256.__module__, "knowledge_engine.evidence_client")
        self.assertTrue(issubclass(evidence_client.EvidenceError, ValueError))
        self.assertIs(pickle.loads(pickle.dumps(evidence_wire.canonical_sha256)),
                      evidence_client.canonical_sha256)
        previous = evidence_wire.EvidenceError("synthetic withheld")
        restored = pickle.loads(pickle.dumps(previous))
        self.assertIs(type(restored), evidence_client.EvidenceError)
        self.assertEqual(str(restored), str(previous))

    def test_exact_canonical_unicode_and_order_without_mutation(self):
        value = {"z": "éத", "a": [True, None, 0, {"b": "x", "a": "\U0001f600"}]}
        before = deepcopy(value)
        wire = '{"a":[true,null,0,{"a":"\U0001f600","b":"x"}],"z":"éத"}'.encode("utf-8")
        expected = sha256(wire).hexdigest()
        self.assertEqual(evidence_wire.canonical_sha256(value), expected)
        self.assertEqual(evidence_client.canonical_sha256(dict(reversed(list(value.items())))),
                         expected)
        self.assertEqual(value, before)
        self.assertNotEqual(evidence_wire.canonical_sha256("e\u0301"),
                            evidence_wire.canonical_sha256("é"))

    def test_nonfinite_or_nonserializable_values_still_denied(self):
        for bad in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                evidence_wire.canonical_sha256({"nested": [bad]})
        with self.assertRaises(TypeError):
            evidence_wire.canonical_sha256(object())
        with self.assertRaises(UnicodeEncodeError):
            evidence_wire.canonical_sha256("\ud800")
        # Existing primitive accepts finite JSON numbers; protocol validators
        # independently reject values outside their allowed typed subset.
        self.assertEqual(evidence_wire.canonical_sha256(1.25),
                         sha256(b"1.25").hexdigest())

    def test_regional_denials_keep_exact_legacy_exception(self):
        with self.assertRaises(evidence_client.EvidenceError) as caught:
            regional_admission.need(False)
        self.assertIs(type(caught.exception), evidence_wire.EvidenceError)
        self.assertEqual(str(caught.exception), "Regional evidence is withheld")
        with self.assertRaises(evidence_wire.EvidenceError):
            evidence_client._require(False, "synthetic withheld")

