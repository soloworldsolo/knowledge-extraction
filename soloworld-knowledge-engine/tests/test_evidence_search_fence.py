"""Model-free legacy RAG evidence boundary regression, using only fictional wire replies."""
from email.message import Message
from hashlib import sha256
import io
import json
from unittest import TestCase
from unittest.mock import Mock
from urllib.error import HTTPError

from knowledge_engine.evidence_client import EvidenceClient, EvidenceError

DOC, REV = "a" * 64, "b" * 64
BASE = f"/v1/evidence/documents/{DOC}/revisions/{REV}"
MANIFEST = {"document_id": DOC, "revision_id": REV, "source_sha256": "c" * 64,
            "snapshot_sha256": "d" * 64, "page_count": 2, "original_available": True}


def result(*, page=2):
    text = "Aéதமிழ்"
    return {"document_id": DOC, "revision_id": REV, "snapshot_sha256": MANIFEST["snapshot_sha256"],
            "points": [{"id": "synthetic-id", "chunk_id": "synthetic-id", "physical_page": page,
                        "text": text, "text_sha256": sha256(text.encode()).hexdigest(),
                        "score": 0.5, "start": 1, "end": 1 + len(text)}]}


def reply(value):
    stream = io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())
    stream.headers = Message()
    stream.headers["Content-Type"] = "application/json"
    return stream


def client(*replies):
    c = EvidenceClient("http://127.0.0.1:18359", "fictional-fixture", attempts=1)
    c._opener = Mock()
    c._opener.open.side_effect = replies
    return c


class EvidenceSearchFenceTests(TestCase):
    def assert_requests(self, c, expected):
        actual = [call.args[0] for call in c._opener.open.call_args_list]
        self.assertEqual([(r.get_method(), r.selector) for r in actual], expected)
        self.assertTrue(all(r.get_header("X-api-key") == "fictional-fixture" for r in actual))

    def test_exact_manifest_observed_before_and_after_one_search_post(self):
        valid = result()
        c = client(reply(MANIFEST), reply(valid), reply(MANIFEST))
        self.assertEqual(c.search(DOC, REV, "fictional query"), valid)
        self.assert_requests(c, [("GET", BASE), ("POST", "/v1/evidence/search"), ("GET", BASE)])

    def test_point_outside_initial_roster_is_withheld_before_final_read(self):
        for p in (3, 10000, 0, True, 1.0):
            with self.subTest(page=p):
                c = client(reply(MANIFEST), reply(result(page=p)))
                with self.assertRaisesRegex(EvidenceError, "Invalid evidence search point"):
                    c.search(DOC, REV, "fictional query")
                self.assert_requests(c, [("GET", BASE), ("POST", "/v1/evidence/search")])

    def test_changed_final_manifest_never_releases_hits(self):
        for change in ({"snapshot_sha256": "f" * 64}, {"source_sha256": "f" * 64},
                       {"page_count": 3}, {"original_available": False}):
            with self.subTest(change=change):
                c = client(reply(MANIFEST), reply(result()), reply({**MANIFEST, **change}))
                with self.assertRaisesRegex(EvidenceError, "changed before publication"):
                    c.search(DOC, REV, "fictional query")
                self.assert_requests(c, [("GET", BASE), ("POST", "/v1/evidence/search"), ("GET", BASE)])

    def test_empty_hits_still_require_final_manifest(self):
        empty = {**result(), "points": []}
        c = client(reply(MANIFEST), reply(empty), reply(MANIFEST))
        self.assertEqual(c.search(DOC, REV, "fictional query"), empty)
        self.assert_requests(c, [("GET", BASE), ("POST", "/v1/evidence/search"), ("GET", BASE)])
        c = client(reply(MANIFEST), reply(empty), reply({**MANIFEST, "page_count": 1}))
        with self.assertRaisesRegex(EvidenceError, "changed before publication"):
            c.search(DOC, REV, "fictional query")
        self.assert_requests(c, [("GET", BASE), ("POST", "/v1/evidence/search"), ("GET", BASE)])

    def test_final_revocation_never_replays_query_or_exposes_upstream_body(self):
        denied = HTTPError("http://127.0.0.1:18359", 403, "public", Message(),
                           io.BytesIO(b"private upstream diagnostic"))
        c = client(reply(MANIFEST), reply(result()), denied)
        with self.assertRaisesRegex(EvidenceError, "^Evidence API returned HTTP 403$"):
            c.search(DOC, REV, "fictional query")
        self.assert_requests(c, [("GET", BASE), ("POST", "/v1/evidence/search"), ("GET", BASE)])

    def test_overflow_exponents_and_nonfinite_numbers_are_rejected_on_wire(self):
        for invalid in (b"1e999", b"-1e999", b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(invalid=invalid):
                raw = json.dumps(result()).encode().replace(b'"score": 0.5', b'"score": ' + invalid)
                c = client(reply(MANIFEST), reply(raw))
                with self.assertRaisesRegex(EvidenceError, "Nonfinite value"):
                    c.search(DOC, REV, "fictional query")
                self.assert_requests(c, [("GET", BASE), ("POST", "/v1/evidence/search")])
