"""Configuration-only tests; no network requests are made."""
import unittest
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError

class EvidenceOriginValidation(unittest.TestCase):
    def test_rejects_invalid_raw_origins(self):
        for origin in (
            " https://evidence.example", "https://evidence.example ",
            "https://evi\tdence.example", "https://evidence.example\n",
            "https://evi\x00dence.example", "https://evi\x7fdence.example",
            "https://evi\x85dence.example", "https://evi\u2003dence.example",
            "https://evidence.example:0", "http://127.0.0.1:0",
            "https://evidence.example?", "https://evidence.example/#",
        ):
            with self.subTest(origin=origin), self.assertRaises(EvidenceError):
                EvidenceClient(origin, "fixture-key")
    def test_preserves_supported_origins(self):
        for origin in (
            "https://evidence.example", "https://evidence.example:8443/",
            "http://127.0.0.1:8765", "http://[::1]:8765", "http://localhost/",
        ):
            with self.subTest(origin=origin):
                self.assertEqual(EvidenceClient(origin, "fixture-key")._origin, origin.rstrip("/"))
