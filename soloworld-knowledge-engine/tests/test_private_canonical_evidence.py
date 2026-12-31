"""Synthetic integrity controls only; these do not qualify a producer or grant."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest import TestCase

from knowledge_engine.evidence_client import EvidenceError
from knowledge_engine.pipeline import raw_candidate_id
from knowledge_engine.private_canonical_evidence import (MAX_PACKET_WIRE_BYTES, MAX_PUBLICATION_WIRE_BYTES,
    bind_candidate_source, verify_canonical_wire, verify_projection)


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
        "pointCount": len(pages), "pointSetSha256": "4"*64, "selectionSha256": "5"*64, "receiptSha256": "6"*64,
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

    def test_point_count_cannot_be_smaller_than_complete_nonempty_page_roster(self):
        packet, pub = fixture([f"Physical page {i}" for i in range(1, 18)])
        for count in (16, 17, 18, 129, 512, 513):
            descriptor = {**pub, "pointCount": count}
            wire = dict(publication_before=self.wire(descriptor), packet=self.wire(packet),
                        publication_after=self.wire(descriptor))
            if not 17 <= count <= 512:
                with self.assertRaisesRegex(EvidenceError, "Canonical private evidence withheld"):
                    self.verify(packet, descriptor)
                with self.assertRaisesRegex(EvidenceError, "Canonical private evidence withheld"):
                    verify_canonical_wire(**wire)
            else:
                typed = self.verify(packet, descriptor)
                self.assertEqual(len(typed.pages), 17)
                self.assertEqual(typed.point_count, count)
                self.assertEqual(verify_canonical_wire(**wire), typed)
                self.assertFalse(hasattr(typed, "generation_authorized"))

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

    def raw_candidate(self, projection):
        page = projection.pages[0]
        row = {
            "candidate_id": "", "document_id": projection.document_id,
            "revision_id": page.revision_id, "page_number": page.physical_page,
            "text_sha256": page.text_sha256, "pass": "A",
            "exact_quote": "éத", "extracted_statement": "éத",
            "char_start": 1, "char_end": 3, "validation_status": "verified",
            "anchor_status": "exact_unique_text", "attribution": "synthetic speaker",
            "subject": "synthetic subject", "predicate": "states", "object": "synthetic object",
        }
        row["candidate_id"] = raw_candidate_id(row)
        return row

    def test_existing_candidate_id_binds_raw_attribution_and_relationship(self):
        projection = self.verify(*fixture())
        raw = self.raw_candidate(projection)
        before = deepcopy(raw)
        mapped = bind_candidate_source(projection, raw)
        for key, value in (("attribution", "different synthetic speaker"),
                           ("subject", "different subject"),
                           ("predicate", "denies"), ("object", "different object"),
                           ("candidate_id", "cand-"+"0"*16)):
            with self.subTest(key=key), self.assertRaises(EvidenceError):
                bind_candidate_source(projection, {**raw, key: value})
        changed = {**raw, "attribution": "different synthetic speaker"}
        changed["candidate_id"] = raw_candidate_id(changed)
        self.assertNotEqual(mapped.attribution_sha256,
                             bind_candidate_source(projection, changed).attribution_sha256)
        self.assertEqual(raw, before)

    def test_canonical_candidate_preserves_uuid_publication_and_multibyte_offsets(self):
        projection = self.verify(*fixture())
        raw = self.raw_candidate(projection)
        before = deepcopy(raw)
        digests = []
        for stage in ("A", "B"):
            stage_row = {**raw, "pass": stage}
            stage_row["candidate_id"] = raw_candidate_id(stage_row)
            result = bind_candidate_source(projection, stage_row)
            self.assertEqual(result.candidate_pass, stage)
            digests.append(result.attribution_sha256)
            self.assertEqual(result.case_id, projection.case_id)
            self.assertEqual(result.document_id, projection.document_id)
            self.assertEqual(result.index_job_id, projection.index_job_id)
            self.assertEqual(result.receipt_sha256, projection.receipt_sha256)
            self.assertEqual(result.point_count, projection.point_count)
            self.assertEqual(result.revision_id, projection.pages[0].revision_id)
            self.assertEqual((result.cp_start, result.cp_end, result.utf8_start, result.utf8_end), (1, 3, 1, 6))
            self.assertEqual(result.span_sha256, digest("éத"))
            self.assertEqual(result.attribution_sha256,
                             bind_candidate_source(projection, stage_row).attribution_sha256)
            self.assertFalse(hasattr(result, "accepted"))
            self.assertFalse(hasattr(result, "generation_authorized"))
            self.assertNotIn(raw["exact_quote"], repr(result))
        self.assertEqual(len(set(digests)), 2)
        self.assertEqual(raw, before)

    def test_canonical_candidate_rejects_stale_or_nonexact_anchor(self):
        projection = self.verify(*fixture())
        raw = self.raw_candidate(projection)
        for key, invalid in (
            ("candidate_id", "fake"), ("document_id", "d"*64),
            ("revision_id", projection.pages[1].revision_id), ("page_number", True),
            ("page_number", 2), ("text_sha256", "9"*64), ("exact_quote", "A"),
            ("extracted_statement", "not the quote"), ("char_start", True),
            ("char_start", 0), ("char_end", 2), ("pass", "C"),
            ("anchor_status", "unresolved_text"), ("validation_status", "quarantined"),
        ):
            with self.subTest(key=key), self.assertRaises(EvidenceError):
                altered = {**raw, key: invalid}
                if key != "candidate_id":
                    altered["candidate_id"] = raw_candidate_id(altered)
                bind_candidate_source(projection, altered)
        repeated = self.verify(*fixture(("Aéதமிழ் éத",)))
        with self.assertRaises(EvidenceError):
            bind_candidate_source(repeated, self.raw_candidate(repeated))
        with self.assertRaises(EvidenceError):
            bind_candidate_source(object(), raw)

    def test_attribution_digest_changes_with_current_publication(self):
        packet, manifest = fixture()
        original = self.verify(packet, manifest)
        changed = self.verify(packet, {**manifest, "receiptSha256": "e"*64})
        raw = self.raw_candidate(original)
        a = bind_candidate_source(original, raw)
        b = bind_candidate_source(changed, raw)
        self.assertNotEqual(a.attribution_sha256, b.attribution_sha256)
        self.assertEqual(a.span_sha256, b.span_sha256)

    def test_attribution_digest_binds_full_publication_count_and_version(self):
        from dataclasses import asdict
        from knowledge_engine.evidence_client import canonical_sha256
        packet, manifest = fixture()
        original = self.verify(packet, manifest)
        changed = self.verify(packet, {**manifest, "pointCount": original.point_count + 1})
        raw = self.raw_candidate(original)
        a = bind_candidate_source(original, raw)
        b = bind_candidate_source(changed, raw)
        self.assertEqual(a.candidate_id, b.candidate_id)
        self.assertEqual(a.span_sha256, b.span_sha256)
        self.assertEqual((a.point_count, b.point_count), (2, 3))
        self.assertNotEqual(a.attribution_sha256, b.attribution_sha256)
        self.assertEqual(a.attribution_sha256, canonical_sha256({
            "schema": "KE_CANONICAL_CANDIDATE_SOURCE_V2", "source": asdict(a)}))
        legacy = asdict(a)
        del legacy["point_count"]
        self.assertNotEqual(a.attribution_sha256, canonical_sha256(legacy))

    @staticmethod
    def wire(value):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode("ascii")

    def test_wire_exact_source_projection_and_candidate_mapping(self):
        packet, pub = fixture()
        projection = verify_canonical_wire(publication_before=self.wire(pub),
            packet=self.wire(packet), publication_after=self.wire(pub))
        self.assertEqual(projection, self.verify(packet, pub))
        self.assertEqual(bind_candidate_source(projection, self.raw_candidate(projection)),
                         bind_candidate_source(self.verify(packet, pub), self.raw_candidate(projection)))

    def test_wire_duplicate_malformed_float_nonfinite_and_oversized_deny(self):
        packet, pub = fixture()
        valid = dict(publication_before=self.wire(pub), packet=self.wire(packet), publication_after=self.wire(pub))
        bad = [
            ("publication_before", valid["publication_before"].replace(b'"caseId":', b'"caseId":"x","caseId":',1)),
            ("publication_after", b" " * (MAX_PUBLICATION_WIRE_BYTES + 1)),
            ("packet", valid["packet"].replace(b'"physicalPage":1', b'"physicalPage":1,"physicalPage":1',1)),
            ("packet", valid["packet"].replace(b'"physicalPage":1', b'"physicalPage":1.0',1)),
            ("packet", valid["packet"].replace(b'"physicalPage":1', b'"physicalPage":NaN',1)),
            ("packet", valid["packet"].replace(b'"physicalPage":1', b'"physicalPage":-1',1)),
            ("packet", valid["packet"].replace(b'"physicalPage":1', b'"physicalPage":1000',1)),
            ("packet", b"\xef\xbb\xbf"+valid["packet"]),
            ("packet", valid["packet"].decode("ascii").encode("utf-16")),
            ("packet", b"[" * 2048),
            ("packet", b"\xff"),
            ("packet", b"{}{}"),
            ("packet", b" " * (MAX_PACKET_WIRE_BYTES + 1)),
            ("packet", packet),
        ]
        for key, value in bad:
            with self.subTest(key=key), self.assertRaisesRegex(EvidenceError, "Canonical private evidence withheld"):
                verify_canonical_wire(**{**valid, key: value})

    def test_wire_changed_manifest_rejected_before_packet_decode(self):
        from unittest.mock import patch
        from knowledge_engine import private_canonical_evidence as module
        packet, pub = fixture()
        with patch.object(module, "_decode_wire", wraps=module._decode_wire) as decode:
            with self.assertRaises(EvidenceError):
                verify_canonical_wire(publication_before=self.wire(pub), packet=self.wire(packet),
                    publication_after=self.wire({**pub, "receiptSha256": "9"*64}))
            self.assertEqual(decode.call_count, 2)


class CanonicalCaseReadCompatibilityTests(TestCase):
    """Cross-language synthetic read descriptor; no delegated job or live source."""

    @staticmethod
    def _fixture():
        from knowledge_engine.canonical_case_read import canonical_subject_sha256
        from hashlib import sha256

        actor = "55555555-5555-4555-8555-555555555555"
        issuer = "https://issuer.example/realms/synthetic"
        subject = "பயனர்"
        subject_sha = canonical_subject_sha256(issuer, subject)
        publication = {
            "caseId": "11111111-1111-4111-8111-111111111111",
            "documentId": "22222222-2222-4222-8222-222222222222",
            "indexJobId": "a" * 64, "sourceSha256": "b" * 64,
            "nativePacketSha256": "c" * 64,
            "snapshotSha256": "f004f7fe8e26b075e9507b0cc400c52660c1b8491e364eac3772704ee8aead16",
            "routeGeneration": "33333333-3333-4333-8333-333333333333", "pointCount": 1,
            "pointSetSha256": "d" * 64, "selectionSha256": "e" * 64, "receiptSha256": "f" * 64,
        }
        page = {"physicalPage": 1, "revisionId": "44444444-4444-4444-8444-444444444444",
                "text": "தமிழ் evidence",
                "textSha256": "8bae5d5953dc729acf466b510aa670e6285f75bd5b8f8c1ec4532887f3b03c5a"}
        packet = {k: publication[k] for k in ("caseId", "documentId", "indexJobId",
                  "sourceSha256", "nativePacketSha256", "snapshotSha256")}
        packet["pages"] = [page]
        before = {"schema": "KE_PRIVATE_CANONICAL_READ_V2", "publication": publication,
                  "actorId": actor, "issuer": issuer, "subjectSha256": subject_sha,
                  "nonce": "0" * 64, "purpose": "canonical-read",
                  "execution": "DENIED_NO_DELEGATED_JOB"}
        after = {**before, "nonce": "1" * 64}
        params = dict(case_id=publication["caseId"], document_id=publication["documentId"],
                      actor_id=actor, issuer=issuer, subject_sha256=subject_sha,
                      nonce_before="0" * 64, nonce_after="1" * 64)
        assert sha256(page["text"].encode("utf-8")).hexdigest() == page["textSha256"]
        return before, packet, after, params

    @staticmethod
    def _wire(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")

    def _verify(self, before, packet, after, params):
        from knowledge_engine.canonical_case_read import verify_canonical_case_read
        return verify_canonical_case_read(observation_before=self._wire(before),
            packet=self._wire(packet), observation_after=self._wire(after), **params)

    def test_v2_cross_language_descriptor_matches_canonical_source_but_denies_execution(self):
        from hashlib import sha256
        before, packet, after, params = self._fixture()
        self.assertEqual(params["subject_sha256"],
                         "0f5aa4e6156c59f4fe50160bdb1ea70e9ce8905056b1d3a903794fc5b156e6ac")
        # Exact separately authored Java producer's sorted compact ASCII JSON.
        self.assertEqual(sha256(self._wire(before)).hexdigest(),
                         "0254c57e624be8863f8daa3a1394fa104af679e8199bafaecfc3a3436d5b07f7")
        observed = self._verify(before, packet, after, params)
        self.assertEqual(observed.execution, "DENIED_NO_DELEGATED_JOB")
        self.assertFalse(hasattr(observed, "authorized"))
        self.assertFalse(hasattr(observed, "job_id"))
        page = observed.projection.pages[0]
        self.assertEqual(page.revision_id, packet["pages"][0]["revisionId"])
        self.assertEqual(page.text, "தமிழ் evidence")
        self.assertEqual(observed.projection.exact_span(physical_page=1, revision_id=page.revision_id,
            cp_start=0, cp_end=5, utf8_start=0, utf8_end=len("தமிழ்".encode("utf-8")),
            span_sha256=sha256("தமிழ்".encode("utf-8")).hexdigest()), "தமிழ்")
        self.assertNotIn(page.text, repr(observed))

    def test_v2_observations_reject_wrong_identity_execution_and_replayed_nonce(self):
        before, packet, after, params = self._fixture()
        for key, value in (("schema", "KE_PRIVATE_CASE_CANONICAL_JOB_V2"), ("purpose", "extract"),
                           ("execution", "AUTHORIZED"), ("execution", True), ("actorId", "a"*64),
                           ("issuer", "https://other.example/realm"), ("subjectSha256", "d"*64),
                           ("nonce", before["nonce"])):
            with self.subTest(key=key, value=value), self.assertRaises(EvidenceError):
                self._verify(before, packet, {**after, key: value}, params)
        with self.assertRaises(EvidenceError):
            self._verify(before, packet, {**after, "authorized": True}, params)
        with self.assertRaises(EvidenceError):
            self._verify(before, packet, before, {**params, "nonce_after": params["nonce_before"]})
        for key, value in (("actor_id", "66666666-6666-4666-8666-666666666666"),
                           ("document_id", "a"*64), ("issuer", "https://issuer.example/realms/other"),
                           ("subject_sha256", "b"*64)):
            with self.subTest(expected=key), self.assertRaises(EvidenceError):
                self._verify(before, packet, after, {**params, key: value})

    def test_v2_changed_publication_packet_and_strict_wire_withheld(self):
        from knowledge_engine.canonical_case_read import verify_canonical_case_read
        before, packet, after, params = self._fixture()
        for key, value in (("receiptSha256", "a"*64), ("pointCount", True), ("pointCount", 2), ("pointCount", 488),
                           ("documentId", "a"*64), ("routeGeneration", "a"*64),
                           ("selectionSha256", "c"*64), ("snapshotSha256", "d"*64)):
            with self.subTest(publication=key), self.assertRaises(EvidenceError):
                self._verify(before, packet, {**after, "publication": {**after["publication"], key: value}}, params)
        for key, value in (("revisionId", "a"*64), ("text", "different"), ("physicalPage", True)):
            with self.subTest(page=key), self.assertRaises(EvidenceError):
                self._verify(before, {**packet, "pages": [{**packet["pages"][0], key: value}]}, after, params)
        raw = self._wire(before)
        for invalid in (b'{"schema":"duplicate",'+raw[1:], raw.replace(b'"pointCount":1', b'"pointCount":1,"pointCount":1'),
                        b" "*9000 + raw, b"\xff"):
            with self.assertRaises(EvidenceError):
                verify_canonical_case_read(observation_before=invalid, packet=self._wire(packet),
                    observation_after=self._wire(after), **params)
