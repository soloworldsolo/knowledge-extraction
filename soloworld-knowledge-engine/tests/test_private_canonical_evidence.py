"""Synthetic integrity controls only; these do not qualify a producer or grant."""
from copy import deepcopy
from hashlib import sha256
from unittest import TestCase

from knowledge_engine.evidence_client import EvidenceError
from knowledge_engine.private_canonical_evidence import verify_projection


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def fixture(texts=("Aéதமிழ்", "Page two")):
    pages = [
        {"physicalPage": i, "revisionId": f"00000000-0000-4000-8000-{i:012d}",
         "text": text, "textSha256": digest(text)}
        for i, text in enumerate(texts, 1)
    ]
    snapshot = digest("SW-PG-PAGES-v1\n" + "".join(
        f"{p['physicalPage']}\t{p['revisionId']}\t{p['textSha256']}\n" for p in pages))
    manifest = {
        "caseId": "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa",
        "documentId": "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb",
        "indexJobId": "1"*64, "sourceSha256": "2"*64, "nativePacketSha256": "3"*64,
        "snapshotSha256": snapshot, "routeGeneration": "cccccccc-cccc-4ccc-cccc-cccccccccccc",
        "pointCount": 2, "pointSetSha256": "4"*64, "selectionSha256": "5"*64, "receiptSha256": "6"*64,
    }
    packet = {k: manifest[k] for k in ("caseId", "documentId", "indexJobId", "sourceSha256",
                                       "nativePacketSha256", "snapshotSha256")}
    packet["pages"] = pages
    return packet, manifest


class CanonicalProjectionTests(TestCase):
    def verify(self, packet, publication, after=None):
        return verify_projection(packet, publication_before=publication,
                                 publication_after=deepcopy(publication) if after is None else after)

    def test_exact_uuid_and_digest_projection_is_not_admission(self):
        p, m = fixture()
        result = self.verify(p, m)
        self.assertEqual(result.document_id, m["documentId"])
        self.assertEqual(result.snapshot_sha256, m["snapshotSha256"])
        self.assertEqual(result.pages[0].revision_id, p["pages"][0]["revisionId"])
        self.assertEqual(result.pages[0].text, "Aéதமிழ்")
        self.assertNotIn(result.pages[0].text, repr(result))
        self.assertNotIn(result.pages[0].text, repr(result.pages[0]))
        for forbidden in ("generation_authorized", "withhold", "guarded_activation_lineage", "read", "documents"):
            self.assertFalse(hasattr(result, forbidden))

    def test_independent_observation_changed_or_missing_withholds(self):
        p, m = fixture()
        for key, wrong in (("receiptSha256", "9"*64), ("routeGeneration", "dddddddd-dddd-4ddd-dddd-dddddddddddd"),
                           ("selectionSha256", "9"*64), ("pointCount", True), ("pointSetSha256", "9"*64)):
            with self.subTest(key=key):
                with self.assertRaises(EvidenceError):
                    self.verify(p, m, {**m, key: wrong})
        with self.assertRaises(EvidenceError):
            verify_projection(p, publication_before=m, publication_after=None)

    def test_cross_case_or_document_or_publication_withholds(self):
        p, m = fixture()
        for key, wrong in (("caseId", "dddddddd-dddd-4ddd-dddd-dddddddddddd"),
                           ("documentId", "eeeeeeee-eeee-4eee-eeee-eeeeeeeeeeee"),
                           ("indexJobId", "9"*64), ("snapshotSha256", "9"*64),
                           ("nativePacketSha256", "9"*64), ("sourceSha256", "9"*64)):
            with self.subTest(key=key), self.assertRaises(EvidenceError):
                self.verify({**p, key: wrong}, m)

    def test_changed_text_reordered_pages_and_missing_revision_withhold(self):
        p, m = fixture()
        for mutation in (
            lambda x: x["pages"][0].update(text="changed"),
            lambda x: x["pages"].reverse(),
            lambda x: x["pages"].pop(),
            lambda x: x["pages"][1].update(revisionId=x["pages"][0]["revisionId"]),
            lambda x: x["pages"][0].update(revisionId="a"*64),
            lambda x: x["pages"][0].update(physicalPage=True),
            lambda x: x["pages"][0].update(text="\x00"),
            lambda x: x["pages"][0].update(text="\ud800"),
            lambda x: x["pages"][0].update(eligibility=True),
        ):
            wrong = deepcopy(p)
            mutation(wrong)
            with self.assertRaises(EvidenceError):
                self.verify(wrong, m)

    def test_existing_ke_bounds_withhold_without_truncation(self):
        for texts in (["A"] * 33, ["é" * (32768 + 1)], ["é" * (1024*1024 + 1)]):
            with self.subTest(count=len(texts)), self.assertRaises(EvidenceError):
                self.verify(*fixture(texts))

    def test_exact_shared_page_and_total_bounds(self):
        packet, manifest = fixture(["é" * 32768] * 32)
        self.assertEqual(len(self.verify(packet, manifest).pages), 32)

    def test_multibyte_offsets_and_revision_identity(self):
        p, m = fixture()
        projection = self.verify(p, m)
        page = projection.pages[0]
        args = dict(physical_page=1, revision_id=page.revision_id, cp_start=1, cp_end=3, utf8_start=1,
                    utf8_end=len("Aéத".encode("utf-8")), span_sha256=digest("éத"))
        self.assertEqual(projection.exact_span(**args), "éத")
        for key, invalid in (("revision_id", p["pages"][1]["revisionId"]), ("physical_page", 2), ("cp_start", True),
                             ("utf8_start", 2), ("utf8_end", 3), ("span_sha256", "9"*64)):
            with self.subTest(key=key), self.assertRaises(EvidenceError):
                projection.exact_span(**{**args, key: invalid})
