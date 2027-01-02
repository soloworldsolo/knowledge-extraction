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


class CanonicalJobPacketTests(TestCase):
    """Shared synthetic producer/consumer fixture, never an authority receipt."""
    def setup_wire(self):
        from datetime import datetime, timezone
        from knowledge_engine.canonical_case_read import canonical_subject_sha256

        pub = {"caseId":"11111111-1111-4111-8111-111111111111",
               "documentId":"22222222-2222-4222-8222-222222222222",
               "routeGeneration":"33333333-3333-4333-8333-333333333333",
               "indexJobId":"a"*64,"sourceSha256":"b"*64,"nativePacketSha256":"c"*64,
               "pointCount":1,"pointSetSha256":"d"*64,"selectionSha256":"e"*64,
               "receiptSha256":"f"*64,"snapshotSha256":"f004f7fe8e26b075e9507b0cc400c52660c1b8491e364eac3772704ee8aead16"}
        issuer = "https://issuer.example/realms/synthetic"
        binding = {"schema":"KE_PRIVATE_CASE_CANONICAL_JOB_V2","publication":pub,
            "actorId":"55555555-5555-4555-8555-555555555555","issuer":issuer,
            "subjectSha256":canonical_subject_sha256(issuer,"பயனர்"),
            "identityEpoch":"66666666-6666-4666-8666-666666666666",
            "recoveryGeneration":"77777777-7777-4777-8777-777777777777",
            "jobId":"88888888-8888-4888-8888-888888888888","enrollmentRevision":42,
            "rosterGenerationSha256":"1"*64,"extractionConfigSha256":"2"*64}
        packet={k:pub[k] for k in ("caseId","documentId","indexJobId","sourceSha256","nativePacketSha256","snapshotSha256")}
        packet["pages"]=[{"physicalPage":1,"revisionId":"44444444-4444-4444-8444-444444444444",
            "text":"தமிழ் evidence","textSha256":"8bae5d5953dc729acf466b510aa670e6285f75bd5b8f8c1ec4532887f3b03c5a"}]
        observe={"schema":"KE_PRIVATE_CANONICAL_JOB_PACKET_V2","binding":binding,
            "attemptId":"99999999-9999-4999-8999-999999999999",
            "leaseExpiresAt":"2030-01-01T00:00:30.000001Z","nonce":"9"*64,"operation":"observe"}
        before={**observe,"operation":"packet","nonce":"0"*64,"packet":packet}
        expected=dict(expected_binding=deepcopy(binding),attempt_id=observe["attemptId"],
            lease_expires_at=observe["leaseExpiresAt"],packet_nonce=before["nonce"],observe_nonce=observe["nonce"],
            now=datetime(2030,1,1,tzinfo=timezone.utc))
        return before, observe, expected

    @staticmethod
    def wire(value):
        return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

    def test_exact_cross_language_packet_and_native_preparation(self):
        from knowledge_engine.canonical_job_packet import verify_job_packet, EXECUTION_UNQUALIFIED
        from knowledge_engine.benchmark_occurrence_capture import BenchmarkOccurrenceCapture
        from dataclasses import replace

        before,after,args=self.setup_wire()
        self.assertEqual(sha256(self.wire(before)).hexdigest(),
                         "5c2c4e43a3f98469f42131123cee5df1c51ff8c7678dc2f4f722d026aa0b1c95")
        self.assertEqual(sha256(self.wire(after)).hexdigest(),
                         "0b44d66f5d716bee8f5527c61ebc113a0cad98c0a893affe1902b733b01e8284")
        observed=verify_job_packet(packet_response=self.wire(before),observe_response=self.wire(after),**args)
        self.assertEqual(observed.binding,args["expected_binding"])
        self.assertEqual(observed.execution,EXECUTION_UNQUALIFIED)
        self.assertNotIn("தமிழ்",repr(observed))
        sink,pages=BenchmarkOccurrenceCapture.prepare_canonical_job_packet(observed)
        self.assertEqual(pages[0]["revision_id"],before["packet"]["pages"][0]["revisionId"])
        self.assertEqual(pages[0]["document_id"],before["packet"]["documentId"])
        self.assertEqual(pages[0]["text"],"தமிழ் evidence")
        self.assertEqual(pages[0]["text_sha256"],before["packet"]["pages"][0]["textSha256"])
        self.assertEqual(pages[0]["extraction_status"],"extracted_unverified")
        sink.begin("A",pages)
        with self.assertRaises(ValueError):
            sink.artifact()
        # Typed objects are not a grant; reject an independently changed
        # publication even if a forged projection remains internally integral.
        binding=observed.binding
        binding["publication"]["receiptSha256"]="0"*64
        forged=replace(observed,binding_json=json.dumps(binding,sort_keys=True,separators=(",",":")).encode("ascii"))
        with self.assertRaises(ValueError):
            BenchmarkOccurrenceCapture.prepare_canonical_job_packet(forged)

    def test_job_packet_stale_lease_nonce_binding_and_source_withheld(self):
        from datetime import datetime, timezone
        from knowledge_engine.canonical_job_packet import verify_job_packet
        before,after,args=self.setup_wire()
        mutations=[
            ("legacy",lambda b,a,x:b.update(schema="KE_PRIVATE_CANONICAL_READ_V2")),
            ("caller bool",lambda b,a,x:b.update(authorized=True)),
            ("missing observe",lambda b,a,x:a.clear()),
            ("wrong op",lambda b,a,x:a.update(operation="packet")),
            ("observe has packet",lambda b,a,x:a.update(packet=b["packet"])),
            ("replayed nonce",lambda b,a,x:a.update(nonce=b["nonce"])),
            ("same expected nonce",lambda b,a,x:x.update(observe_nonce=x["packet_nonce"])),
            ("wrong attempt",lambda b,a,x:a.update(attemptId=b["binding"]["jobId"])),
            ("changed job",lambda b,a,x:a["binding"].update(jobId=b["attemptId"])),
            ("stale identity",lambda b,a,x:a["binding"].update(identityEpoch=b["attemptId"])),
            ("wrong config",lambda b,a,x:a["binding"].update(extractionConfigSha256="9"*64)),
            ("different actor",lambda b,a,x:a["binding"].update(actorId=b["attemptId"])),
            ("wrong source",lambda b,a,x:b["packet"].update(sourceSha256="9"*64)),
            ("legacy revision",lambda b,a,x:b["packet"]["pages"][0].update(revisionId="a"*64)),
            ("text drift",lambda b,a,x:b["packet"]["pages"][0].update(text="changed")),
            ("bool rev",lambda b,a,x:a["binding"].update(enrollmentRevision=True)),
            ("expired",lambda b,a,x:x.update(now=datetime(2030,1,1,0,0,30,1,tzinfo=timezone.utc))),
            ("naive clock",lambda b,a,x:x.update(now=datetime(2030,1,1))),
            ("shifted lease",lambda b,a,x:a.update(leaseExpiresAt="2030-01-01T00:00:31.000001Z")),
            ("wrong expected expiry",lambda b,a,x:x.update(lease_expires_at="2030-01-01T00:00:30.000000Z")),
        ]
        for name,mutate in mutations:
            with self.subTest(name=name),self.assertRaises(EvidenceError):
                b,a,x=deepcopy(before),deepcopy(after),deepcopy(args)
                mutate(b,a,x)
                verify_job_packet(packet_response=self.wire(b),observe_response=self.wire(a),**x)
        for raw in (b'{"schema":0,"schema":0}',b'{"x":NaN}',b'{"x":1.0}',b'{"x":99999999999999999999999999}',b'{"x":"\xff"}'):
            with self.assertRaises(EvidenceError):
                verify_job_packet(packet_response=raw,observe_response=self.wire(after),**args)

    def test_job_packet_bigint_bound_and_microsecond_expiry_format(self):
        from knowledge_engine.canonical_job_packet import verify_job_packet
        before,after,args=self.setup_wire()
        for revision in (2**63-1,2**63,0,False):
            b,a,x=deepcopy(before),deepcopy(after),deepcopy(args)
            for binding in (b["binding"],a["binding"],x["expected_binding"]):
                binding["enrollmentRevision"]=revision
            if revision==2**63-1:
                self.assertEqual(verify_job_packet(packet_response=self.wire(b),observe_response=self.wire(a),**x).binding["enrollmentRevision"],revision)
            else:
                with self.assertRaises(EvidenceError):
                    verify_job_packet(packet_response=self.wire(b),observe_response=self.wire(a),**x)
        for expiry in ("2030-01-01T00:00:30Z","2030-01-01T00:00:30.000001+00:00",
                       "2030-02-30T00:00:30.000001Z"):
            b,a,x=deepcopy(before),deepcopy(after),deepcopy(args)
            b["leaseExpiresAt"]=a["leaseExpiresAt"]=x["lease_expires_at"]=expiry
            with self.assertRaises(EvidenceError):
                verify_job_packet(packet_response=self.wire(b),observe_response=self.wire(a),**x)


class CanonicalDispatchFixtureTests(TestCase):
    bearer = "fixture.payload.signature"
    capability = "7"*64

    def fixture(self, mutate=None):
        from knowledge_engine.canonical_dispatch import CanonicalDispatchFixture, DISPATCH_SCHEMA
        before,after,args = CanonicalJobPacketTests().setup_wire()
        dispatch = dict(schema=DISPATCH_SCHEMA,binding=args["expected_binding"],
                        attemptId=args["attempt_id"],leaseExpiresAt=args["lease_expires_at"])
        observed=[]
        def fake(operation, request_bytes, headers):
            request=json.loads(request_bytes)
            self.assertEqual(set(request),{"jobId","attemptId","nonce"})
            self.assertEqual(request["jobId"],args["expected_binding"]["jobId"])
            self.assertEqual(request["attemptId"],args["attempt_id"])
            self.assertEqual(headers,{"Authorization":"Bearer "+self.bearer,
                                      "X-KE-Job-Capability":self.capability})
            self.assertNotIn(request["nonce"],[n for _,n in observed])
            observed.append((operation,request["nonce"]))
            response=deepcopy(before if operation=="packet" else after)
            response["nonce"]=request["nonce"]
            if mutate is not None:
                mutate(operation,response,args)
            return CanonicalJobPacketTests.wire(response)
        kwargs=dict(dispatch=CanonicalJobPacketTests.wire(dispatch),expected_binding=args["expected_binding"],
                    attempt_id=args["attempt_id"],lease_expires_at=args["lease_expires_at"],
                    bearer=self.bearer,capability=self.capability,transport=fake,clock=lambda:args["now"])
        return CanonicalDispatchFixture, kwargs, observed, args

    def test_fixture_native_packet_then_fresh_existing_checkpoint_observations_no_credentials(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import pickle
        from knowledge_engine.canonical_dispatch import require_enrolled_dispatch
        from knowledge_engine.canonical_job_packet import EXECUTION_UNQUALIFIED
        from knowledge_engine.durable_extraction import DurableExtraction, DurableHold
        revoked=False
        def mutate(operation,response,args):
            if revoked:
                response["binding"]["enrollmentRevision"]+=1
        cls,kwargs,observed,_=self.fixture(mutate)
        with self.assertRaises(EvidenceError):
            require_enrolled_dispatch()
        with cls(**kwargs) as session:
            self.assertEqual(session.execution,EXECUTION_UNQUALIFIED)
            self.assertNotIn(self.bearer,repr(session)); self.assertNotIn(self.capability,repr(session))
            with self.assertRaises(TypeError):
                pickle.dumps(session)
            sink,pages=session.prepare()
            self.assertEqual([op for op,_ in observed],["packet","observe"])
            self.assertEqual(pages[0]["revision_id"],"44444444-4444-4444-8444-444444444444")
            self.assertEqual(pages[0]["text"],"தமிழ் evidence")
            with self.assertRaises(EvidenceError):
                session.prepare()
            self.assertEqual(len(observed),2)
            # Actual existing checkpoint stage protocol, no provider call.
            with TemporaryDirectory() as root:
                path=Path(root)/"checkpoint"
                with DurableExtraction(path,session.checkpoint_binding(),session.reconcile_checkpoint) as cp:
                    cp.stage("EVIDENCE_BOUND",{"page_sha256s":[pages[0]["text_sha256"]]})
                    self.assertEqual(cp.binding_data["job_binding"],kwargs["expected_binding"])
                    files={p.name:p.read_bytes() for p in path.iterdir()}
                    self.assertGreater(len(files),1)
                    for raw in files.values():
                        self.assertNotIn(self.bearer.encode(),raw)
                        self.assertNotIn(self.capability.encode(),raw)
                    self.assertTrue(all(op=="observe" for op,_ in observed[2:]))
                    revoked=True
                    with self.assertRaises(DurableHold) as exc:
                        cp.stage("INPUT_BOUND",{"synthetic":"withheld"})
                    self.assertIsNone(exc.exception.__context__)
                    self.assertIsNone(exc.exception.__cause__)
                    self.assertEqual(files,{p.name:p.read_bytes() for p in path.iterdir()})
                    count=len(observed)
                    with self.assertRaises(DurableHold):
                        session.reconcile_checkpoint("commit")
                    self.assertEqual(len(observed),count)
            self.assertIsNone(session._capability); self.assertIsNone(session._bearer)
        with self.assertRaises(EvidenceError):
            session.prepare()

    def test_dispatch_wrong_expected_scope_expiry_or_header_denied_before_transport(self):
        cls,base,observed,args=self.fixture()
        value=json.loads(base["dispatch"])
        for name,changes in (
            ("wrong attempt",{"dispatch":CanonicalJobPacketTests.wire({**value,"attemptId":value["binding"]["jobId"]})}),
            ("wrong binding",{"dispatch":CanonicalJobPacketTests.wire({**value,"binding":{**value["binding"],"actorId":value["attemptId"]}})}),
            ("caller authorization",{"dispatch":CanonicalJobPacketTests.wire({**value,"authorized":True})}),
            ("legacy",{"dispatch":CanonicalJobPacketTests.wire({**value,"schema":"KE_PRIVATE_CANONICAL_READ_V2"})}),
            ("wrong expiry",{"lease_expires_at":"2030-01-01T00:00:31.000001Z"}),
            ("no transport",{"transport":None}),("bad bearer",{"bearer":"Bearer x"}),
            ("bad capability",{"capability":"7"*63}),("missing capability",{"capability":None}),
        ):
            with self.subTest(name=name),self.assertRaises(EvidenceError):
                cls(**{**base,**changes})
        self.assertEqual(observed,[])

    def test_stale_or_replayed_observation_and_secret_exception_fail_closed_no_retry(self):
        from datetime import datetime, timezone
        from unittest.mock import patch
        for name,mutate in (
            ("wrong packet",lambda op,r,a:r["packet"].update(sourceSha256="9"*64) if op=="packet" else None),
            ("wrong observe",lambda op,r,a:r.update(nonce="0"*64) if op=="observe" else None),
            ("expired after call",lambda op,r,a:a.update(now=datetime(2030,1,1,0,0,31,tzinfo=timezone.utc))),
            ("secret transport exception",lambda op,r,a:(_ for _ in ()).throw(RuntimeError(self.capability))),
        ):
            cls,kwargs,observed,_=self.fixture(mutate)
            with self.subTest(name=name),cls(**kwargs) as session:
                with self.assertRaisesRegex(EvidenceError,"Canonical dispatch withheld") as exc:
                    session.prepare()
                self.assertNotIn(self.capability,str(exc.exception))
                self.assertIsNone(exc.exception.__context__)
                self.assertIsNone(exc.exception.__cause__)
                self.assertIsNone(session._capability);self.assertIsNone(session._bearer)
                count=len(observed)
                self.assertLessEqual(count,2)
                with self.assertRaises(EvidenceError):
                    session.prepare()
                self.assertEqual(len(observed),count)
        cls,kwargs,observed,_=self.fixture()
        with cls(**kwargs) as session,patch("knowledge_engine.canonical_dispatch.secrets.token_hex",return_value="1"*64):
            with self.assertRaises(EvidenceError):
                session.prepare()
        self.assertEqual([op for op,_ in observed],["packet"])


    def test_transport_and_clock_exception_chain_cannot_carry_secret(self):
        from knowledge_engine.durable_extraction import DurableHold
        cls,kwargs,observed,_=self.fixture()
        def secret_failure():
            raise RuntimeError(self.bearer + self.capability)
        with self.assertRaises(EvidenceError) as exc:
            cls(**{**kwargs,"clock":secret_failure})
        self.assertIsNone(exc.exception.__context__)
        self.assertIsNone(exc.exception.__cause__)
        self.assertEqual(observed,[])
        fail=False
        def mutate(operation,response,args):
            if fail:
                secret_failure()
        cls,kwargs,observed,_=self.fixture(mutate)
        with cls(**kwargs) as session:
            session.prepare()
            fail=True
            with self.assertRaises(DurableHold) as exc:
                session.reconcile_checkpoint("commit")
            self.assertIsNone(exc.exception.__context__)
            self.assertIsNone(exc.exception.__cause__)
            self.assertNotIn(self.capability,str(exc.exception))
            self.assertIsNone(session._capability)
        self.assertEqual([operation for operation,_ in observed],["packet","observe","observe"])


class CanonicalMachineJwtTests(TestCase):
    """Actual optional JOSE dependency, locally pinned synthetic keys only."""
    @classmethod
    def setUpClass(cls):
        try:
            import jwt
            from cryptography.hazmat.primitives.asymmetric import rsa
        except ImportError:
            from unittest import SkipTest
            raise SkipTest("Optional machine-auth dependency not installed")
        from knowledge_engine.canonical_machine_auth import MachineJwtProfile
        import time
        cls.jwt=jwt
        cls.private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cls.other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cls.profile=MachineJwtProfile("https://127.0.0.1:19448/realms/synthetic",
                                      "synthetic-bff-subject","synthetic-bff-client","synthetic-ke-audience","ke-dispatch")
        cls.key=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.private.public_key()))
        cls.key.update(alg="RS256",use="sig",kid="fixture-key")
        cls.jwks=json.dumps({"keys":[cls.key]}).encode()
        now=int(time.time())
        cls.claims=dict(iss=cls.profile.issuer,sub=cls.profile.subject,azp=cls.profile.client,
                        aud=[cls.profile.audience],typ="Bearer",scope=cls.profile.scope,iat=now-1,exp=now+120,nbf=now-1)

    def signed(self, claims=None, *, key=None, headers=None):
        return self.jwt.encode(self.claims if claims is None else claims,key or self.private,
                               algorithm="RS256",headers=headers or {"kid":"fixture-key"})

    def test_signed_machine_identity_exact_current_and_singleton_audience(self):
        from knowledge_engine.canonical_machine_auth import _verify_signed, MachineIdentity
        identity=_verify_signed(self.signed(),self.jwks,self.profile)
        self.assertEqual(identity,MachineIdentity(self.profile.issuer,self.profile.subject,
                                                   self.profile.client,self.profile.audience,self.claims["exp"]))
        self.assertEqual(_verify_signed(self.signed({**self.claims,"aud":self.profile.audience}),
                                         self.jwks,self.profile),identity)
        self.assertNotIn(self.profile.subject,repr(identity))

    def test_signed_identity_time_and_signature_negatives(self):
        from knowledge_engine.canonical_machine_auth import _verify_signed
        from unittest.mock import patch
        import time
        now=int(time.time())
        for field,value in (("iss",self.profile.issuer+"-other"),("sub","other-machine"),
                            ("azp","other-client"),("aud","wrong-audience"),
                            ("aud",[self.profile.audience,"extra"]),("aud",[self.profile.audience]*2),
                            ("typ","ID"),("scope","ke-packet"),("scope","ke-dispatch ke-result-pull"),("scope",None),("soloworld_role","ADMINISTRATOR"),
                            ("client_id","wrong-client"),("grant_type","password"),
                            ("exp",now),("exp",str(now+100)),("exp",True),
                            ("iat",now+31),("iat",True),("nbf",now+10),("nbf",False)):
            with self.subTest(field=field),patch("knowledge_engine.canonical_machine_auth.time.time",return_value=now), \
                 self.assertRaises(EvidenceError) as exc:
                _verify_signed(self.signed({**self.claims,field:value}),self.jwks,self.profile)
            self.assertIsNone(exc.exception.__context__)
            self.assertIsNone(exc.exception.__cause__)
        cases=[self.signed(key=self.other),
               self.signed(headers={"kid":"wrong"}),self.signed(headers={"kid":"fixture-key","jku":"https://wrong.invalid/jwks"}),
               self.jwt.encode(self.claims,"x"*32,algorithm="HS256",headers={"kid":"fixture-key"})]
        good=self.signed()
        a,b,c=good.split(".")
        cases.append(a+"."+b+"."+("A" if c[0]!="A" else "B")+c[1:])
        # Cryptographically sign duplicate claim bytes using the vetted JWS library.
        duplicate=json.dumps(self.claims,separators=(",",":")).encode()[:-1]+b',"iss":"wrong"}'
        cases.append(self.jwt.api_jws.encode(duplicate,self.private,algorithm="RS256",headers={"kid":"fixture-key"}))
        for token in cases:
            with self.assertRaises(EvidenceError):
                _verify_signed(token,self.jwks,self.profile)
        for keys in ([self.key,self.key],[{**self.key,"use":"enc"}],[{**self.key,"alg":"HS256"}],
                     [{**self.key,"d":"private-not-allowed"}],[{**self.key,"key_ops":["sign"]}]):
            with self.assertRaises(EvidenceError):
                _verify_signed(good,json.dumps({"keys":keys}).encode(),self.profile)

    def test_machine_profile_and_pinned_ca_are_explicit_without_fetch(self):
        from knowledge_engine.canonical_machine_auth import MachineJwtProfile, MachineJwtVerifier
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.x509.oid import NameOID
        from datetime import datetime,timedelta,timezone
        identity=self.profile
        for issuer,client,aud in (("http://127.0.0.1:19448/realms/synthetic",identity.client,identity.audience),
                                  ("https://external.invalid:19448/realm",identity.client,identity.audience),
                                  (identity.issuer+"/",identity.client,identity.audience),
                                  (identity.issuer,identity.client,identity.client)):
            with self.assertRaises(EvidenceError):
                MachineJwtProfile(issuer,identity.subject,client,aud,identity.scope)
        now=datetime.now(timezone.utc)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Synthetic test CA")])
        ca=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(self.private.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
            .not_valid_after(now+timedelta(minutes=5))
            .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
            .sign(self.private,hashes.SHA256()).public_bytes(serialization.Encoding.PEM))
        with self.assertRaises(EvidenceError):
            MachineJwtVerifier(identity,ca_pem=ca,ca_sha256="0"*64)
        try:
            import aiohttp
        except ImportError:
            self.skipTest("Optional protected-transport dependency not installed")
        verifier=MachineJwtVerifier(identity,ca_pem=ca,ca_sha256=sha256(ca).hexdigest())
        self.assertEqual(verifier._profile.jwks_url,identity.issuer+"/protocol/openid-connect/certs")
        # Synthetic key-set bytes only, no actual Keycloak or network.
        from unittest.mock import patch
        with patch("knowledge_engine.canonical_machine_auth.version",return_value="wrong"), \
             patch("knowledge_engine.canonical_machine_auth.ProtectedHttps",side_effect=AssertionError("must not open client")) as opener:
            with self.assertRaises(EvidenceError):
                MachineJwtVerifier(identity,ca_pem=ca,ca_sha256=sha256(ca).hexdigest())
            opener.assert_not_called()
        with patch.object(verifier,"_fetch_jwks",return_value=self.jwks):
            self.assertEqual(verifier.verify(self.signed()).subject,identity.subject)


    def test_actual_loopback_tls_pinned_jwks_and_redirect_refusal(self):
        from knowledge_engine.canonical_machine_auth import MachineJwtProfile, MachineJwtVerifier
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
        from datetime import datetime,timedelta,timezone
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from http.server import BaseHTTPRequestHandler,HTTPServer
        from ipaddress import ip_address
        import os,ssl,threading,time,socket
        from unittest.mock import patch
        from knowledge_engine.protected_https import ProtectedHttps

        try:
            import aiohttp
        except ImportError:
            self.skipTest("Optional protected-transport dependency not installed")
        now=datetime.now(timezone.utc)
        def name(value):return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,value)])
        def common(subject,issuer,key):
            return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=5)))
        def ca(value,key):
            n=name(value)
            return (common(n,n,key)
                .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
                .add_extension(x509.KeyUsage(digital_signature=False,content_commitment=False,key_encipherment=False,
                    data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,
                    encipher_only=False,decipher_only=False),critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()),critical=False)
                .sign(key,hashes.SHA256()))
        root=ca("Synthetic JWKS CA",self.private)
        wrong=ca("Other synthetic CA",self.other)
        leaf=(common(name("127.0.0.1"),root.subject,self.other)
            .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=True,
                data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,
                encipher_only=False,decipher_only=False),critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1")),x509.DNSName("localhost")]),critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(self.other.public_key()),critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.private.public_key()),critical=False)
            .sign(self.private,hashes.SHA256()))
        calls=[]; accepts=[]; mode=["ok"]; wire=self.jwks
        class CountedHTTPServer(HTTPServer):
            def get_request(self):
                request=super().get_request();accepts.append(1);return request
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*_):pass
            def do_GET(self):
                calls.append((self.path,self.headers.get("Authorization"),self.headers.get("X-KE-Job-Capability")))
                if mode[0]=="redirect":
                    self.send_response(302);self.send_header("Location","/never-follow");self.end_headers();return
                behavior=mode[0]
                if behavior=="disconnect":
                    self.connection.shutdown(socket.SHUT_RDWR);self.connection.close();return
                try:
                    if behavior=="slow-header":
                        for piece in (b"HTTP/1.1 200 OK\r\n",b"Content-Type: application/json\r\n",
                                      b"Content-Length: "+str(len(wire)).encode()+b"\r\n",b"\r\n",wire):
                            self.wfile.write(piece);self.wfile.flush();time.sleep(.07)
                        return
                    self.send_response(200)
                    self.send_header("Content-Type","text/plain" if behavior=="wrong-type" else "application/json")
                    self.send_header("Content-Length",str(65537 if behavior=="oversize" else len(wire)))
                    if behavior=="duplicate":self.send_header("Content-Type","application/json")
                    if behavior=="large-headers":
                        for index in range(10):self.send_header("X-Synthetic-"+str(index),"a"*5000)
                    self.end_headers()
                    if behavior=="slow-body":
                        for i in range(0,len(wire),max(1,len(wire)//6)):
                            self.wfile.write(wire[i:i+max(1,len(wire)//6)]);self.wfile.flush();time.sleep(.07)
                    elif behavior=="truncated":
                        self.wfile.write(wire[:3]);self.close_connection=True
                    elif behavior!="oversize":
                        self.wfile.write(wire)
                except (BrokenPipeError,ConnectionResetError,ssl.SSLError,OSError):
                    pass
            def do_POST(self):
                content=self.rfile.read(int(self.headers["Content-Length"]))
                calls.append((self.path,self.headers.get("Authorization"),self.headers.get("X-KE-Job-Capability"),content))
                if mode[0]=="disconnect":
                    self.connection.shutdown(socket.SHUT_RDWR);self.connection.close();return
                self.send_response(200);self.send_header("Content-Type","application/json")
                self.send_header("Transfer-Encoding","chunked");self.end_headers()
                if mode[0]=="chunk-overflow":
                    self.wfile.write(b"4400\r\n"+b"x"*0x4400+b"\r\n0\r\n\r\n")
                else:self.wfile.write(b"2\r\n{}\r\n0\r\n\r\n")
        with TemporaryDirectory() as scratch:
            cert=Path(scratch)/"cert.pem";key=Path(scratch)/"key.pem"
            cert.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
            fd=os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:
                f.write(self.other.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()))
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_3
            ctx.load_cert_chain(cert,key)
            with CountedHTTPServer(("127.0.0.1",0),Handler) as server:
                server.socket=ctx.wrap_socket(server.socket,server_side=True)
                thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
                thread.start()
                try:
                    profile=MachineJwtProfile(f"https://127.0.0.1:{server.server_port}/realms/fixture",
                        self.profile.subject,self.profile.client,self.profile.audience,self.profile.scope)
                    root_pem=root.public_bytes(serialization.Encoding.PEM)
                    verifier=MachineJwtVerifier(profile,ca_pem=root_pem,ca_sha256=sha256(root_pem).hexdigest())
                    token=self.signed({**self.claims,"iss":profile.issuer})
                    self.assertEqual(verifier.verify(token).subject,profile.subject)
                    self.assertEqual(calls,[("/realms/fixture/protocol/openid-connect/certs",None,None)])
                    mode[0]="wrong-type"
                    with self.assertRaises(EvidenceError):verifier.verify(token)
                    mode[0]="redirect"
                    with self.assertRaises(EvidenceError):verifier.verify(token)
                    self.assertEqual(len(calls),3)
                    self.assertTrue(all(path==calls[0][0] and auth is None and cap is None for path,auth,cap in calls))
                    wrong_pem=wrong.public_bytes(serialization.Encoding.PEM)
                    with self.assertRaises(EvidenceError):
                        MachineJwtVerifier(profile,ca_pem=wrong_pem,ca_sha256=sha256(wrong_pem).hexdigest()).verify(token)
                    self.assertEqual(len(calls),3)
                    for behavior in ("slow-header","slow-body"):
                        with self.subTest(behavior=behavior):
                            mode[0]=behavior;before=len(calls)
                            with patch("knowledge_engine.protected_https._DEADLINE",.18):
                                started=time.monotonic()
                                with self.assertRaises(EvidenceError) as caught:verifier.verify(token)
                                elapsed=time.monotonic()-started
                                self.assertGreaterEqual(elapsed,.10);self.assertLess(elapsed,.65)
                                self.assertIsNone(caught.exception.__context__)
                                self.assertIsNone(caught.exception.__cause__)
                            self.assertEqual(len(calls),before+1)
                            # Owned fixture handler has a finite artificial schedule.
                            time.sleep(.45)
                    for behavior in ("truncated","oversize","duplicate","large-headers","disconnect"):
                        with self.subTest(behavior=behavior):
                            mode[0]=behavior;before=len(calls);connections=len(accepts)
                            with self.assertRaises(EvidenceError):verifier.verify(token)
                            self.assertEqual(len(calls),before+1)
                            self.assertEqual(len(accepts),connections+1)
                    # Hostname certificate identity remains exact, while
                    # the socket connects to numeric loopback without DNS.
                    mode[0]="ok"
                    local=MachineJwtProfile(f"https://localhost:{server.server_port}/realms/fixture",
                        self.profile.subject,self.profile.client,self.profile.audience,self.profile.scope)
                    local_verifier=MachineJwtVerifier(local,ca_pem=root_pem,ca_sha256=sha256(root_pem).hexdigest())
                    with patch("socket.getaddrinfo",side_effect=AssertionError("DNS forbidden")):
                        self.assertEqual(local_verifier.verify(self.signed({**self.claims,"iss":local.issuer})).subject,local.subject)
                    # Protected POST path uses separate fixed BFF origin and
                    # accepts bounded HTTP-library chunk framing without replay.
                    origin=f"https://127.0.0.1:{server.server_port}"
                    transport=ProtectedHttps(origin,ca_pem=root_pem,ca_sha256=sha256(root_pem).hexdigest())
                    payload=b'{"jobId":"11111111-1111-4111-8111-111111111111","attemptId":"22222222-2222-4222-8222-222222222222","nonce":"' + b"0"*64 + b'"}'
                    mode[0]="ok"
                    for operation in ("packet","observe"):
                        self.assertEqual(transport.job(operation,payload,bearer="a.b.c",capability="1"*64),b"{}")
                        self.assertEqual(calls[-1],("/internal/private-ke/v2/"+operation,"Bearer a.b.c","1"*64,payload))
                    mode[0]="chunk-overflow";before=len(calls)
                    with self.assertRaises(EvidenceError):transport.job("observe",payload,bearer="a.b.c",capability="1"*64)
                    self.assertEqual(len(calls),before+1)
                    mode[0]="disconnect";before=len(calls);connections=len(accepts)
                    with self.assertRaises(EvidenceError) as caught:
                        transport.job("observe",payload,bearer="a.b.c",capability="1"*64)
                    self.assertEqual(len(calls),before+1)
                    self.assertEqual(len(accepts),connections+1)
                    self.assertIsNone(caught.exception.__context__);self.assertIsNone(caught.exception.__cause__)
                    with self.assertRaises(EvidenceError):transport.job("other",payload,bearer="a.b.c",capability="1"*64)
                    self.assertEqual(len(calls),before+1)
                    final_count=len(calls)
                finally:
                    server.shutdown();thread.join(2);self.assertFalse(thread.is_alive())
            # The fixed issuer supports the actual TLS1.2 relay using ECDHE
            # AEAD; a KE packet client still refuses that same TLS1.2 peer.
            legacy=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            legacy.minimum_version=legacy.maximum_version=ssl.TLSVersion.TLSv1_2
            legacy.load_cert_chain(cert,key)
            legacy.set_ciphers("ECDHE-RSA-AES256-GCM-SHA384")
            mode[0]="ok"
            with HTTPServer(("127.0.0.1",0),Handler) as server:
                server.socket=legacy.wrap_socket(server.socket,server_side=True)
                thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
                thread.start()
                try:
                    profile=MachineJwtProfile(f"https://127.0.0.1:{server.server_port}/realms/fixture",
                        self.profile.subject,self.profile.client,self.profile.audience,self.profile.scope)
                    verifier=MachineJwtVerifier(profile,ca_pem=root_pem,ca_sha256=sha256(root_pem).hexdigest())
                    token=self.signed({**self.claims,"iss":profile.issuer})
                    self.assertEqual(verifier.verify(token).subject,profile.subject)
                    self.assertEqual(len(calls),final_count+1)
                    issuer_transport=ProtectedHttps(f"https://127.0.0.1:{server.server_port}",
                        ca_pem=root_pem,ca_sha256=sha256(root_pem).hexdigest(),
                        token_path="/realms/fixture/protocol/openid-connect/token")
                    self.assertEqual(issuer_transport.client_credentials("fixture-client","synthetic-secret",
                        deadline=time.monotonic()+3.,scope="ke-packet"),b"{}")
                    self.assertEqual(len(calls),final_count+2)
                    self.assertIn(b"scope=ke-packet",calls[-1][3])
                    packet_transport=ProtectedHttps(f"https://127.0.0.1:{server.server_port}",
                        ca_pem=root_pem,ca_sha256=sha256(root_pem).hexdigest())
                    with self.assertRaises(EvidenceError):
                        packet_transport.job("packet",payload,bearer="a.b.c",capability="1"*64)
                    with self.assertRaises(EvidenceError):
                        MachineJwtVerifier(profile,ca_pem=wrong_pem,ca_sha256=sha256(wrong_pem).hexdigest()).verify(token)
                    self.assertEqual(len(calls),final_count+2)
                finally:
                    server.shutdown();thread.join(2);self.assertFalse(thread.is_alive())
            # No RSA/CBC-only TLS1.2 issuer (even with matching pinned CA).
            weak=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            weak.minimum_version=weak.maximum_version=ssl.TLSVersion.TLSv1_2
            weak.set_ciphers("AES256-SHA:@SECLEVEL=0");weak.load_cert_chain(cert,key)
            with HTTPServer(("127.0.0.1",0),Handler) as server:
                server.socket=weak.wrap_socket(server.socket,server_side=True)
                thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
                thread.start()
                try:
                    profile=MachineJwtProfile(f"https://127.0.0.1:{server.server_port}/realms/fixture",
                        self.profile.subject,self.profile.client,self.profile.audience,self.profile.scope)
                    before=len(calls)
                    with self.assertRaises(EvidenceError):
                        MachineJwtVerifier(profile,ca_pem=root_pem,ca_sha256=sha256(root_pem).hexdigest()).verify(
                            self.signed({**self.claims,"iss":profile.issuer}))
                    self.assertEqual(len(calls),before)
                finally:
                    server.shutdown();thread.join(2);self.assertFalse(thread.is_alive())
            # TLS handshake peer accepts TCP and receives ClientHello but never
            # responds. Client must close the exact owned connection on deadline.
            peer_closed=threading.Event()
            with socket.socket() as listener:
                listener.bind(("127.0.0.1",0));listener.listen(1);listener.settimeout(1.5)
                def stall():
                    conn,_=listener.accept()
                    with conn:
                        conn.settimeout(1.5)
                        try:
                            while conn.recv(8192):pass
                        except ConnectionResetError:
                            peer_closed.set()
                        else:
                            peer_closed.set()
                thread=threading.Thread(target=stall);thread.start()
                try:
                    port=listener.getsockname()[1]
                    held=ProtectedHttps(f"https://127.0.0.1:{port}",ca_pem=root_pem,
                                       ca_sha256=sha256(root_pem).hexdigest(),jwks_path="/realms/fixture/protocol/openid-connect/certs")
                    with patch("knowledge_engine.protected_https._DEADLINE",.18):
                        started=time.monotonic()
                        with self.assertRaises(EvidenceError):held.jwks()
                        self.assertLess(time.monotonic()-started,.65)
                    self.assertTrue(peer_closed.wait(.6))
                finally:
                    thread.join(2);self.assertFalse(thread.is_alive())


    def test_actual_provider_free_literal_dispatch_result(self):
        self.test_actual_protected_dispatch_rest_admits_once_before_ack_and_withholds_stale(literal_only=True)

    def test_actual_literal_launcher(self):
        self.test_actual_protected_dispatch_rest_admits_once_before_ack_and_withholds_stale(literal_only=True,launcher_only=True)

    def test_actual_protected_dispatch_rest_admits_once_before_ack_and_withholds_stale(self, literal_only=False,launcher_only=False):
        from contextlib import contextmanager
        from datetime import datetime, timedelta, timezone
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
        from ipaddress import ip_address
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs
        from http.client import HTTPSConnection
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from uuid import uuid4
        import os, ssl, threading, socket, time
        from unittest.mock import patch
        from knowledge_engine.canonical_dispatch import CanonicalDispatchAdmission, DISPATCH_SCHEMA
        from knowledge_engine.canonical_machine_auth import MachineJwtProfile, MachineJwtVerifier, MachineClientGrant
        from knowledge_engine.collaborative_http import create_server
        from knowledge_engine.native_extraction_configuration import derive_native_config
        from knowledge_engine.evidence_wire import canonical_sha256
        from knowledge_engine.private_canonical_evidence import _uuid
        from knowledge_engine.protected_https import ProtectedHttps
        from knowledge_engine.tls_trust import client_tls_context
        try:
            import aiohttp
        except ImportError:
            self.skipTest("Optional protected-transport dependency not installed")
        now=datetime.now(timezone.utc)
        name=lambda value:x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,value)])
        def common(subject,issuer,key):
            return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=5)))
        ca=(common(name("Synthetic KE receiver CA"),name("Synthetic KE receiver CA"),self.private)
            .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
            .add_extension(x509.KeyUsage(digital_signature=False,content_commitment=False,key_encipherment=False,
                data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,
                encipher_only=False,decipher_only=False),critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(self.private.public_key()),critical=False)
            .sign(self.private,hashes.SHA256()))
        leaf=(common(name("127.0.0.1"),ca.subject,self.other)
            .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=True,
                data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,
                encipher_only=False,decipher_only=False),critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(self.other.public_key()),critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.private.public_key()),critical=False)
            .sign(self.private,hashes.SHA256()))
        ca_pem=ca.public_bytes(serialization.Encoding.PEM)
        sha=sha256(ca_pem).hexdigest()
        secret,capability="synthetic-ke-client-secret","a"*64
        grants=[]; packet_calls=[]; statuses={}; scopes={}; credentials={}
        interop_command=json.loads(os.environ.get("KE_RESULT_INTEROP_COMMAND_JSON","[]"))
        assert isinstance(interop_command,list) and all(isinstance(x,str) for x in interop_command)
        interop_state={}
        sql_bridge=os.environ.get("KE_RESULT_SQL_BRIDGE_DIR")
        assert not sql_bridge or interop_command
        assert not (literal_only and sql_bridge), "Existing native paired SQL fixture uses stock config"
        bff_forms=[]
        def native_packet(value,presented,op):
            # Only the one owned synthetic TLS PostgreSQL role from the exact
            # native harness; no credential content or current service.
            import subprocess, re
            from stat import S_IMODE
            native=interop_state["native"]
            _root=interop_state["base"]
            exe=Path(native["pgBin"])/"psql"
            assert exe==Path("/opt/homebrew/Cellar/postgresql@18/18.6/bin/psql").resolve()
            assert sha256(exe.read_bytes()).hexdigest()=="3bfbbf9630870013684bcdfff6b51f9ffa86a141c94e142a538557340f0017e0"
            assert native["database"]=="fixture_ke_packet"
            assert type(native["port"]) is int and 1024<native["port"]<65536 and native["port"]!=5432
            certs=[Path(native[k]) for k in ("ca","packetCert","packetKey")]
            assert all(x.is_absolute() and x.resolve()==x and x.is_file() and x.stat().st_uid==os.getuid() for x in certs)
            assert len({x.parent for x in certs})==1 and S_IMODE(certs[-1].stat().st_mode)==0o600
            assert presented and re.fullmatch("[a-f0-9]{64}",presented)
            assert op in ("packet","observe") and set(value)=={"jobId","attemptId","nonce"}
            assert _uuid(value["jobId"]) and _uuid(value["attemptId"])
            assert re.fullmatch("[a-f0-9]{64}",value["nonce"])
            from knowledge_engine.canonical_case_read import canonical_subject_sha256
            args=(value["jobId"],value["attemptId"],op,sha256(presented.encode()).hexdigest(),
                  work_profile.issuer,canonical_subject_sha256(work_profile.issuer,work_profile.subject),
                  work_profile.client,work_profile.audience)
            quote=lambda x:"'"+x.replace("'","''")+"'"
            query="BEGIN ISOLATION LEVEL SERIALIZABLE; SELECT swi_case_index.ke_machine_job_observe_v1("+",".join(map(quote,args))+"); COMMIT;"
            env={"PATH":"/usr/bin:/bin","HOME":str(_root),"LC_ALL":"C","TZ":"UTC",
                 "PGPASSFILE":str(_root/"absent-passfile"),"PGSSLMODE":"verify-full",
                 "PGSSLROOTCERT":str(certs[0]),"PGSSLCERT":str(certs[1]),"PGSSLKEY":str(certs[2]),
                 "PGGSSENCMODE":"disable"}
            call=subprocess.run([str(exe),"-X","-qAt","-w","-v","ON_ERROR_STOP=1",
                                 "-h","127.0.0.1","-p",str(native["port"]),
                                 "-U","swi_ke_packet_connector","-d",native["database"]],
                                 input=query.encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=10)
            if call.returncode or len(call.stdout)+len(call.stderr)>2*1024*1024:
                raise ValueError("Native fixture packet withheld")
            actual=json.loads(call.stdout)
            assert set(actual)==({"binding","attemptId","leaseExpiresAt","packet"} if op=="packet" else
                                 {"binding","attemptId","leaseExpiresAt"})
            assert actual["binding"]=={**interop_state["binding"],"jobId":value["jobId"]}
            assert actual["attemptId"]==value["attemptId"]
            actual["leaseExpiresAt"]=datetime.fromisoformat(actual["leaseExpiresAt"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            if op=="packet":
                assert actual["packet"]==interop_state["packet"]
                scopes[value["jobId"]]=({"schema":DISPATCH_SCHEMA,"binding":actual["binding"],
                    "attemptId":actual["attemptId"],"leaseExpiresAt":actual["leaseExpiresAt"]},actual["packet"])
            return {"schema":"KE_PRIVATE_CANONICAL_JOB_PACKET_V2","operation":op,"nonce":value["nonce"],**actual}

        class Reply(BaseHTTPRequestHandler):
            def log_message(self,*_):pass
            def reply(self,code,body):
                raw=json.dumps(body,separators=(",",":")).encode()
                self.send_response(code)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(raw)))
                self.end_headers();self.wfile.write(raw)
        class Issuer(Reply):
            def do_GET(self):
                if self.path!="/realms/fixture/protocol/openid-connect/certs":
                    return self.reply(404,{})
                self.reply(200,json.loads(credentials["jwks"]))
            def do_POST(self):
                form=parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode(),strict_parsing=True)
                grants.append(self.path)
                expected={"grant_type":["client_credentials"],"client_id":["fixture-ke-client"],"client_secret":[secret]}
                if self.path!="/realms/fixture/protocol/openid-connect/token":
                    return self.reply(403,{})
                bff={"grant_type":["client_credentials"],"client_id":["fixture-bff-client"],
                     "client_secret":["synthetic-bff-client-secret"]}
                if interop_command and form=={**bff,"scope":["ke-dispatch"]}:
                    bff_forms.append("dispatch")
                    issued=token(send_profile)
                elif interop_command and form=={**bff,"scope":["ke-result-pull"]}:
                    bff_forms.append("result")
                    issued=token(result_send_profile)
                elif form=={**expected,"scope":["ke-packet"]}:
                    issued=(token(work_profile,scope_override="ke-result-response")
                            if credentials.get("bad_packet_scope") else credentials["machine"])
                elif form=={**expected,"scope":["ke-result-response"]}:
                    # The actual standard scope parameter selects the signed
                    # RESULT-only audience, never out-of-band fixture state.
                    issued=(credentials["machine"] if credentials.get("bad_result_response")
                            else token(result_work_profile))
                    credentials["result_response"]=issued
                else:
                    return self.reply(403,{})
                self.reply(200,{"access_token":issued,"token_type":"Bearer",
                                "expires_in":120,"refresh_expires_in":0})
        class Packet(Reply):
            def do_POST(self):
                value=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                op=self.path.rsplit("/",1)[-1];job=value.get("jobId")
                packet_calls.append((job,op))
                presented=self.headers.get("X-KE-Job-Capability")
                if interop_state.get("native"):
                    if self.headers.get("Authorization")!="Bearer "+credentials["machine"]:
                        return self.reply(403,{})
                    try:result=native_packet(value,presented,op)
                    except (ValueError,AssertionError,TypeError,KeyError,OSError):
                        return self.reply(403,{})
                    return self.reply(200,result)
                if (job not in scopes and interop_state and
                        self.headers.get("Authorization")=="Bearer "+credentials["machine"] and
                        isinstance(presented,str)):
                    reserve=json.loads((interop_state["base"]/"reserve.json").read_bytes())
                    metadata=reserve["dispatch"]
                    if (set(reserve)=={"dispatch","capabilitySha256"} and
                            set(metadata)=={"schema","binding","attemptId","leaseExpiresAt"} and
                            metadata["schema"]==DISPATCH_SCHEMA and
                            metadata["binding"]=={**interop_state["binding"],"jobId":job} and
                            reserve["capabilitySha256"]==sha256(presented.encode()).hexdigest()):
                        scopes[job]=(metadata,interop_state["packet"])
                        statuses[job]=dict(consumed=False,stale=False,interrupt=False,slow=False,
                                           capabilitySha256=reserve["capabilitySha256"])
                cap_sha=statuses.get(job,{}).get("capabilitySha256",sha256(capability.encode()).hexdigest())
                if (self.headers.get("Authorization")!="Bearer "+credentials["machine"]
                        or not isinstance(presented,str) or sha256(presented.encode()).hexdigest()!=cap_sha or
                        set(value)!={"jobId","attemptId","nonce"} or not _uuid(job)
                        or job not in scopes or op not in ("packet","observe")):
                    return self.reply(403,{})
                dispatch,packet=scopes[job]
                if value["attemptId"]!=dispatch["attemptId"]:
                    return self.reply(403,{})
                if op=="packet":
                    if statuses[job]["consumed"]:return self.reply(403,{})
                    statuses[job]["consumed"]=True
                elif not statuses[job]["consumed"]:
                    return self.reply(403,{})
                if statuses[job]["interrupt"] and op=="observe":
                    self.connection.shutdown(socket.SHUT_RDWR);self.connection.close();return
                if statuses[job]["slow"] and op=="observe":
                    time.sleep(.4)
                binding=dict(dispatch["binding"])
                if statuses[job]["stale"] and op=="observe":
                    binding["enrollmentRevision"]+=1
                response={"schema":"KE_PRIVATE_CANONICAL_JOB_PACKET_V2","binding":binding,
                    "attemptId":value["attemptId"],"nonce":value["nonce"],"operation":op,
                    "leaseExpiresAt":dispatch["leaseExpiresAt"]}
                if op=="packet":response["packet"]=packet
                try:self.reply(200,response)
                except OSError:pass

        with TemporaryDirectory() as root:
            base=Path(root).resolve();cert=base/"cert.pem";key=base/"key.pem"
            cert.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
            fd=os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:
                f.write(self.other.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()))
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_3
            ctx.load_cert_chain(cert,key)
            issuer_ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            issuer_ctx.minimum_version=issuer_ctx.maximum_version=ssl.TLSVersion.TLSv1_2
            issuer_ctx.set_ciphers("ECDHE-RSA-AES256-GCM-SHA384")
            issuer_ctx.load_cert_chain(cert,key)
            @contextmanager
            def serving(server, *, wrap=False, issuer_tls=False):
                with server:
                    if wrap:server.socket=(issuer_ctx if issuer_tls else ctx).wrap_socket(server.socket,server_side=True)
                    thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
                    thread.start()
                    try:yield server.server_port
                    finally:
                        server.shutdown();thread.join(2);self.assertFalse(thread.is_alive())
            with serving(HTTPServer(("127.0.0.1",0),Issuer),wrap=True,issuer_tls=True) as ip,                  serving(HTTPServer(("127.0.0.1",0),Packet),wrap=True) as bp:
                issuer=f"https://127.0.0.1:{ip}/realms/fixture";origin=f"https://127.0.0.1:{bp}"
                send_profile=MachineJwtProfile(issuer,"fixture-bff-subject","fixture-bff-client","fixture-ke-audience","ke-dispatch")
                work_profile=MachineJwtProfile(issuer,"fixture-ke-subject","fixture-ke-client","fixture-bff-audience","ke-packet")
                result_send_profile=MachineJwtProfile(issuer,send_profile.subject,send_profile.client,
                                                      "fixture-ke-result-pull","ke-result-pull")
                result_work_profile=MachineJwtProfile(issuer,work_profile.subject,work_profile.client,
                                                      "fixture-bff-result-response","ke-result-response")
                def token(profile,*,scope_override=None):
                    claims={**self.claims,"iss":issuer,"sub":profile.subject,
                            "azp":profile.client,"aud":[profile.audience]}
                    scope=profile.scope
                    if scope_override is not None:scope=scope_override
                    if scope:claims["scope"]=scope
                    else:claims.pop("scope",None)
                    return self.signed(claims)
                credentials.update(jwks=self.jwks,machine=token(work_profile))
                sender_token=token(send_profile)
                config=derive_native_config({"model":"synthetic-fixture","modelOrigin":"http://127.0.0.1:11434",
                    "packetOrigin":origin,"modelManifestSha256":"a"*64,"modelRuntimeSha256":"b"*64,
                    "parserSha256":"c"*64,"runtimeClosureSha256":"d"*64,"timeoutSeconds":90,
                    "passAMaxOutputTokens":768,"passBMaxOutputTokens":1536})
                if literal_only:
                    from knowledge_engine.native_extraction_configuration import derive_literal_config
                    source=Path(__file__).resolve().parent.parent/"src/knowledge_engine"
                    hashes=lambda names:canonical_sha256([sha256((source/n).read_bytes()).hexdigest() for n in names])
                    config=derive_literal_config({"packetOrigin":origin,
                        "rulesSha256":hashes(["atomic_literal.py","structured_probe.py","occurrence_compatibility.py"]),
                        "parserSha256":sha256((source/"private_canonical_evidence.py").read_bytes()).hexdigest(),
                        "runtimeClosureSha256":hashes(["canonical_dispatch.py","canonical_worker.py","durable_extraction.py","native_extraction_configuration.py"])})
                if launcher_only:
                    from knowledge_engine.literal_launcher import observe_literal_config
                    config=observe_literal_config(origin)
                def dispatch(stale=False,interrupt=False,slow=False,legal=False):
                    before,_,_=CanonicalJobPacketTests().setup_wire()
                    if legal:
                        packet,pub=fixture(("தமிழ் evidence\nJudge: Justice A. Cedar\n"
                                            "Advocate: Ms. Rowan Field\n"
                                            "FIR Number: 143/2024\nCrime No. 9/2023\n"
                                            "CNR: TNMD000000012024\n"
                                            "நீதிபதி: திரு. அ. மலர்\n"
                                            "முதல் தகவல் அறிக்கை எண்: ௧௨/௨௦௨௪\n"
                                            "P.W-41 Mr. Willow stated that.\n",))
                        if launcher_only:
                            from test_legal_caption_relationships import CAPTION, COUNSEL_A, COUNSEL_B
                            caption = ("தமிழ் ⚖️\n" + CAPTION + "\nCase No. 11 of 2024\n\n"
                                       + COUNSEL_A + "\n\n" + COUNSEL_B)
                            packet,pub=fixture((packet["pages"][0]["text"],caption))
                        before["binding"]["publication"]=pub
                        before["packet"]=packet
                    binding=before["binding"];binding.update(jobId=str(uuid4()),issuer=issuer,
                                                             extractionConfigSha256=canonical_sha256(config))
                    result={"schema":DISPATCH_SCHEMA,"binding":binding,"attemptId":str(uuid4()),
                            "leaseExpiresAt":(datetime.now(timezone.utc)+timedelta(seconds=100)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")}
                    scopes[binding["jobId"]]=(result,before["packet"])
                    statuses[binding["jobId"]]=dict(consumed=False,stale=stale,interrupt=interrupt,slow=slow)
                    return result
                checkpoints=base/"checkpoints";checkpoints.mkdir(mode=0o700)
                receiver=CanonicalDispatchAdmission(
                    sender=MachineJwtVerifier(send_profile,ca_pem=ca_pem,ca_sha256=sha),
                    grant=MachineClientGrant(work_profile,secret=secret,ca_pem=ca_pem,ca_sha256=sha),
                    packet_transport=ProtectedHttps(origin,ca_pem=ca_pem,ca_sha256=sha),
                    checkpoint_root=checkpoints,native_config=config,
                    result_sender=MachineJwtVerifier(result_send_profile,ca_pem=ca_pem,ca_sha256=sha),
                    result_grant=MachineClientGrant(result_work_profile,secret=secret,ca_pem=ca_pem,ca_sha256=sha))
                def post(port,value,*,bearer=sender_token,cap=capability,path="/internal/private-ke/v2/dispatch"):
                    conn=HTTPSConnection("127.0.0.1",port,context=client_tls_context(pinned_ca=ca_pem.decode()),timeout=5)
                    try:
                        conn.request("POST",path,json.dumps(value),{"Authorization":"Bearer "+bearer,
                            "X-KE-Job-Capability":cap,"Content-Type":"application/json"})
                        response=conn.getresponse()
                        return response.status,json.loads(response.read())
                    finally:conn.close()
                def pull(port,value,*,bearer=None,cap=None):
                    conn=HTTPSConnection("127.0.0.1",port,context=client_tls_context(pinned_ca=ca_pem.decode()),timeout=5)
                    try:
                        headers={"Authorization":"Bearer "+(bearer or token(result_send_profile)),
                                 "Content-Type":"application/json"}
                        if cap is not None:headers["X-KE-Job-Capability"]=cap
                        conn.request("POST","/internal/private-ke/v2/result",json.dumps(value),headers)
                        response=conn.getresponse()
                        return response.status,json.loads(response.read()),response.headers.get_all("Authorization",[])
                    finally:conn.close()
                def challenge(dispatch):
                    return {"schema":"KE_PRIVATE_CANONICAL_RESULT_PULL_V1",
                            "jobId":dispatch["binding"]["jobId"],"attemptId":dispatch["attemptId"],
                            "leaseExpiresAt":dispatch["leaseExpiresAt"],"nonce":str(uuid4())}
                if launcher_only:
                    import signal, subprocess, sys
                    from knowledge_engine.occurrence_compatibility import encode
                    ca_file=base/"ca.pem";ca_file.write_bytes(ca_pem);ca_file.chmod(0o600)
                    cert.chmod(0o600)
                    secret_file=base/"worker-secret";secret_file.write_text(secret);secret_file.chmod(0o600)
                    launcher_manifest=base/"literal-launch.json"
                    pinned=lambda path: {"path":str(path),"sha256":sha256(path.read_bytes()).hexdigest()}
                    profile=lambda a,b: {"subject":a.subject,"client":a.client,"audience":a.audience,"resultAudience":b.audience}
                    manifest={"schema":"KE_PRIVATE_LITERAL_LAUNCH_V1","configSha256":canonical_sha256(config),
                        "packetOrigin":origin,"issuer":issuer,"sender":profile(send_profile,result_send_profile),
                        "worker":profile(work_profile,result_work_profile),"issuerCa":pinned(ca_file),
                        "packetCa":pinned(ca_file),"tlsCert":pinned(cert),"tlsKey":pinned(key),
                        "workerSecretFile":str(secret_file),"checkpointRoot":str(checkpoints)}
                    with socket.socket() as reserved:
                        reserved.bind(("127.0.0.1",0));port=reserved.getsockname()[1]
                    env={k:v for k,v in os.environ.items() if k in ("PATH","HOME","PYTHONPATH","PYTHONDONTWRITEBYTECODE")}
                    env.update(KE_CANONICAL_MACHINE_DISPATCH="1",KE_COLLABORATIVE_PORT=str(port),
                               KE_LITERAL_LAUNCH_FILE=str(launcher_manifest))
                    marker=base/"forbidden-provider"
                    command=[sys.executable,"-B","-c",
                        "from pathlib import Path\nfrom knowledge_engine import pipeline\n"
                        "from knowledge_engine.durable_extraction import DurableExtraction\n"
                        "from knowledge_engine.collaborative_http import main\n"
                        f"def forbidden(*a,**k):\n Path({str(marker)!r}).touch()\n raise AssertionError()\n"
                        "pipeline.run_pass_a=pipeline.run_pass_b=DurableExtraction.extract=forbidden\n"
                        "raise SystemExit(main())"]
                    def save_manifest(value):
                        launcher_manifest.write_bytes(encode(value));launcher_manifest.chmod(0o600)
                        return {**env,"KE_LITERAL_LAUNCH_SHA256":sha256(launcher_manifest.read_bytes()).hexdigest()}
                    for invalid,overrides in ((manifest,{"KE_LITERAL_LAUNCH_SHA256":"0"*64}),
                            ({**manifest,"configSha256":"0"*64},{}),
                            ({**manifest,"packetCa":{**manifest["packetCa"],"sha256":"0"*64}},{}),
                            ({**manifest,"worker":manifest["sender"]},{}),
                            ({**manifest,"checkpointRoot":str(base/"absent")},{}),
                            (manifest,{"KE_GUARDED_EVIDENCE_ADMISSION":"1"})):
                        rejected=subprocess.run(command,env={**save_manifest(invalid),**overrides},capture_output=True,timeout=10)
                        self.assertNotEqual(rejected.returncode,0)
                        self.assertIn(b"Incomplete or invalid private Knowledge Extraction configuration",rejected.stderr)
                        with socket.socket() as probe:
                            probe.settimeout(.1);self.assertNotEqual(probe.connect_ex(("127.0.0.1",port)),0)
                    actual=dispatch(legal=True);requested=challenge(actual)
                    with (base/"launcher.log").open("wb") as output:
                        process=subprocess.Popen(command,env=save_manifest(manifest),stdout=output,stderr=subprocess.STDOUT)
                        try:
                            deadline=time.monotonic()+10
                            while process.poll() is None and time.monotonic()<deadline:
                                try:
                                    conn=HTTPSConnection("127.0.0.1",port,context=client_tls_context(pinned_ca=ca_pem.decode()),timeout=.5)
                                    try:
                                        conn.request("GET","/health")
                                        status=conn.getresponse()
                                        self.assertEqual(status.status,200);status.read()
                                        break
                                    finally:conn.close()
                                except OSError:time.sleep(.03)
                            else:self.fail((base/"launcher.log").read_text())
                            self.assertEqual(post(port,actual)[0],202)
                            deadline=time.monotonic()+12
                            outcomes=[]
                            while time.monotonic()<deadline:
                                ready={**requested,"schema":"KE_PRIVATE_CANONICAL_RESULT_READY_V1","nonce":str(uuid4())}
                                code,value,_=pull(port,ready)
                                self.assertEqual(code,200);outcomes.append(value["outcome"])
                                if value["outcome"]=="READY":break
                                time.sleep(.05)
                            self.assertEqual(outcomes[-1],"READY")
                            self.assertIn("PENDING",outcomes)
                            code,response,_=pull(port,requested);self.assertEqual(code,200)
                            material=encode(response["material"])
                            proposals=response["material"]["proposals"]
                            self.assertEqual(len(proposals),10)
                            page_two=[p for p in proposals if p["physicalPage"]==2]
                            self.assertEqual({(p["literal"],p["ruleId"]) for p in page_two},{
                                ("A.CEDAR","ke013.printed_judge_slot"),
                                ("A. Cedar","ke013.printed_advocate_slot"),
                                ("D.Rowan","ke013.printed_advocate_slot")})
                            caption=scopes[actual["binding"]["jobId"]][1]["pages"][1]["text"]
                            for p in page_two:
                                self.assertEqual(caption[p["start"]:p["end"]],p["literal"])
                                self.assertEqual(caption.encode()[p["utf8Start"]:p["utf8End"]].decode(),p["literal"])
                                self.assertEqual(sha256(caption[p["quoteStart"]:p["quoteEnd"]].encode()).hexdigest(),p["quoteSha256"])
                            self.assertEqual(response["material"]["binding"],actual["binding"])
                            self.assertFalse(marker.exists())
                            self.assertFalse((checkpoints/actual["binding"]["jobId"]/"stock").exists())
                            self.assertEqual(pull(port,requested)[0],503)
                            self.assertEqual(post(port,actual)[0],503)
                            print("LITERAL_LAUNCHER_PASS",sha256(material).hexdigest(),len(material),"10 proposals; 0 provider calls")
                        finally:
                            if process.poll() is None:
                                process.send_signal(signal.SIGINT)
                            process.wait(timeout=15)
                            self.assertEqual(process.returncode,0,(base/"launcher.log").read_text())
                    # New process observes the same reviewed configuration,
                    # but the durable job directory forbids automatic replay.
                    observed_calls=list(packet_calls)
                    with (base/"launcher-restart.log").open("wb") as output:
                        process=subprocess.Popen(command,env=save_manifest(manifest),stdout=output,stderr=subprocess.STDOUT)
                        try:
                            deadline=time.monotonic()+10
                            while process.poll() is None and time.monotonic()<deadline:
                                try:
                                    conn=HTTPSConnection("127.0.0.1",port,context=client_tls_context(pinned_ca=ca_pem.decode()),timeout=.5)
                                    try:
                                        conn.request("GET","/health");status=conn.getresponse()
                                        self.assertEqual(status.status,200);status.read();break
                                    finally:conn.close()
                                except OSError:time.sleep(.03)
                            else:self.fail((base/"launcher-restart.log").read_text())
                            self.assertEqual(post(port,actual)[0],503)
                            self.assertEqual(pull(port,requested)[0],503)
                            self.assertEqual(packet_calls,observed_calls)
                        finally:
                            if process.poll() is None:process.send_signal(signal.SIGINT)
                            process.wait(timeout=15)
                            self.assertEqual(process.returncode,0,(base/"launcher-restart.log").read_text())
                    self.assertFalse(marker.exists())
                    return
                with serving(create_server(("127.0.0.1",0),None,None,
                    protected_dispatch=receiver,dispatch_tls=ctx)) as port:
                    if literal_only:
                        from knowledge_engine.canonical_worker import CanonicalNativeWorker
                        from knowledge_engine.durable_extraction import DurableExtraction
                        from knowledge_engine import pipeline
                        from knowledge_engine.occurrence_compatibility import encode
                        with patch.object(DurableExtraction,"extract",side_effect=AssertionError("provider forbidden")) as provider, \
                             patch.object(pipeline,"run_pass_a",side_effect=AssertionError("model forbidden")) as pass_a, \
                             patch.object(pipeline,"run_pass_b",side_effect=AssertionError("model forbidden")) as pass_b:
                            bad_sender=dispatch(legal=True)
                            for invalid in (token(send_profile,scope_override=""),
                                            token(send_profile,scope_override="ke-result-pull"),
                                            token(send_profile,scope_override="ke-dispatch ke-result-pull"),
                                            token(work_profile)):
                                self.assertEqual(post(port,bad_sender,bearer=invalid)[0],503)
                                self.assertFalse((checkpoints/bad_sender["binding"]["jobId"]).exists())
                            self.assertFalse(grants);self.assertFalse(packet_calls)
                            bad_worker=dispatch(legal=True)
                            credentials["bad_packet_scope"]=True
                            try:self.assertEqual(post(port,bad_worker)[0],503)
                            finally:credentials.pop("bad_packet_scope",None)
                            self.assertFalse(packet_calls)
                            actual=dispatch(legal=True); requested=challenge(actual)
                            self.assertEqual(post(port,actual)[0],202)
                            ready={**requested,"schema":"KE_PRIVATE_CANONICAL_RESULT_READY_V1","nonce":str(uuid4())}
                            self.assertEqual(pull(port,ready)[1]["outcome"],"PENDING")
                            result,material=CanonicalNativeWorker(receiver,lambda:dict(config))._run_once_pending()
                            self.assertEqual(result,"incomplete")
                            value=json.loads(material)
                            self.assertEqual(value["binding"],actual["binding"])
                            expected={"A. Cedar","Rowan Field","FIR Number: 143/2024","Crime No. 9/2023","TNMD000000012024","அ. மலர்","முதல் தகவல் அறிக்கை எண்: ௧௨/௨௦௨௪"}
                            self.assertEqual({p["literal"] for p in value["proposals"]},expected)
                            packet=scopes[actual["binding"]["jobId"]][1]
                            for p in value["proposals"]:
                                pg=packet["pages"][p["physicalPage"]-1]; text=pg["text"]
                                self.assertEqual(p["revisionId"],pg["revisionId"])
                                self.assertEqual(p["pageTextSha256"],pg["textSha256"])
                                self.assertEqual(text[p["start"]:p["end"]],p["literal"])
                                self.assertEqual(text.encode()[p["utf8Start"]:p["utf8End"]].decode(),p["literal"])
                            directory=checkpoints/actual["binding"]["jobId"]
                            self.assertFalse((directory/"stock").exists())
                            self.assertEqual(pull(port,{**ready,"nonce":str(uuid4())})[1]["outcome"],"READY")
                            self.assertEqual(pull(port,{**requested,"attemptId":str(uuid4())})[0],503)
                            code,response,auth=pull(port,requested)
                            self.assertEqual(code,200);self.assertEqual(encode(response["material"]),material)
                            self.assertEqual(len(auth),1)
                            self.assertEqual(pull(port,requested)[0],503)
                            with self.assertRaises(EvidenceError):CanonicalNativeWorker(receiver,lambda:dict(config)).run_once()
                            # Actual signed scope with changed runtime proof must never stage a result.
                            bad=dispatch(legal=True);self.assertEqual(post(port,bad)[0],202)
                            self.assertEqual(CanonicalNativeWorker(receiver,lambda:{**config,"rulesSha256":"0"*64}).run_once(),"withheld")
                            self.assertEqual(pull(port,challenge(bad))[0],503)
                            mismatched=dispatch(legal=True)
                            mismatched["binding"]["extractionConfigSha256"]="0"*64
                            self.assertEqual(post(port,mismatched)[0],503)
                            self.assertFalse((checkpoints/mismatched["binding"]["jobId"]).exists())
                            tampered=dispatch(legal=True);self.assertEqual(post(port,tampered)[0],202)
                            admission_file=checkpoints/tampered["binding"]["jobId"]/"checkpoint"/("stage-"+sha256(b"DISPATCH_ADMITTED").hexdigest())
                            original=admission_file.read_bytes(); altered=json.loads(original)
                            altered["payload"]["pageCount"]+=1
                            altered["sha256"]=sha256(encode(altered["payload"])).hexdigest()
                            admission_file.write_bytes(encode(altered))
                            self.assertEqual(CanonicalNativeWorker(receiver,lambda:dict(config)).run_once(),"withheld")
                            self.assertEqual(pull(port,challenge(tampered))[0],503)
                            for extra_name in ("INPUT_BOUND","UNRECOGNIZED_STAGE"):
                                extra=dispatch(legal=True);self.assertEqual(post(port,extra)[0],202)
                                extra_dir=checkpoints/extra["binding"]["jobId"]/"checkpoint"
                                predecessor=json.loads((extra_dir/("stage-"+sha256(b"BINDING").hexdigest())).read_bytes())
                                payload={"unexpected":True}
                                extra_file=extra_dir/("stage-"+sha256(extra_name.encode()).hexdigest())
                                extra_file.write_bytes(encode({"binding":predecessor["binding"],"name":extra_name,
                                    "sha256":sha256(encode(payload)).hexdigest(),"predecessor":predecessor["sha256"],
                                    "payload":payload}));extra_file.chmod(0o600)
                                self.assertEqual(CanonicalNativeWorker(receiver,lambda:dict(config)).run_once(),"withheld")
                                self.assertEqual(pull(port,challenge(extra))[0],503)
                            if interop_command:
                                import subprocess
                                seeded=dispatch(legal=True);seeded_job=seeded["binding"]["jobId"]
                                _,seeded_packet=scopes.pop(seeded_job);statuses.pop(seeded_job)
                                interop_dir=base/"literal-interop";interop_dir.mkdir(mode=0o700)
                                ca_file=interop_dir/"ca.pem";ca_file.write_bytes(ca_pem);ca_file.chmod(0o600)
                                manifest=interop_dir/"interop.json"
                                manifest.write_bytes(encode({"issuer":issuer,"origin":f"https://127.0.0.1:{port}",
                                    "caPem":str(ca_file),"caSha256":sha,"binding":seeded["binding"]}));manifest.chmod(0o600)
                                interop_state.update(base=interop_dir,binding=seeded["binding"],packet=seeded_packet)
                                env={**os.environ,"SWI_KE_CROSS_LANGUAGE_FIXTURE":str(manifest)}
                                with (interop_dir/"java.log").open("wb") as output:
                                    proc=subprocess.Popen(interop_command,env=env,stdout=output,stderr=subprocess.STDOUT)
                                    try:
                                        end=time.monotonic()+40
                                        while not (interop_dir/"acked").exists() and proc.poll() is None and time.monotonic()<end:time.sleep(.03)
                                        self.assertTrue((interop_dir/"acked").exists(),(interop_dir/"java.log").read_text()[-12000:])
                                        reserve=json.loads((interop_dir/"reserve.json").read_bytes())
                                        result,paired=CanonicalNativeWorker(receiver,lambda:dict(config))._run_once_pending()
                                        self.assertEqual(result,"incomplete")
                                        self.assertEqual({p["literal"] for p in json.loads(paired)["proposals"]},expected)
                                        tmp=interop_dir/"ready.tmp";tmp.write_bytes(paired);tmp.chmod(0o600);tmp.rename(interop_dir/"ready.json")
                                        self.assertEqual(proc.wait(timeout=35),0,(interop_dir/"java.log").read_text()[-12000:])
                                        print((interop_dir/"java.log").read_text()[-12000:],flush=True)
                                        self.assertEqual(bff_forms,["dispatch","result","result","result"])
                                        self.assertEqual(pull(port,challenge(reserve["dispatch"]))[0],503)
                                        print("PROVIDER_FREE_CROSS_LANGUAGE_PASS",sha256(paired).hexdigest(),len(paired),flush=True)
                                    finally:
                                        if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
                            provider.assert_not_called();pass_a.assert_not_called();pass_b.assert_not_called()
                            print("PROVIDER_FREE_LITERAL_PASS",sha256(material).hexdigest(),len(material),"7 proposals; 0 provider calls",flush=True)
                        return
                    # One incomplete TCP/TLS handshake and one dripped
                    # request header must both expire on their accepted
                    # deadline, not an indefinitely renewed inactivity clock.
                    with patch.object(CanonicalDispatchAdmission,"ACK_BUDGET_SECONDS",.25):
                        with socket.create_connection(("127.0.0.1",port),timeout=1) as raw_handshake:
                            trust=client_tls_context(pinned_ca=ca_pem.decode())
                            with trust.wrap_socket(socket.create_connection(("127.0.0.1",port),timeout=1),
                                                   server_hostname="127.0.0.1") as slow_header:
                                slow_header.sendall(b"POST /internal/private-ke/v2/dispatch HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Slow:")
                                # A third independent connection still
                                # receives genuine liveness while both
                                # earlier connections are incomplete.
                                health=HTTPSConnection("127.0.0.1",port,context=trust,timeout=1)
                                try:
                                    health.request("GET","/health")
                                    resp=health.getresponse()
                                    self.assertEqual(resp.status,200);resp.read()
                                finally:health.close()
                                start=time.monotonic()
                                for _ in range(6):
                                    time.sleep(.05)
                                    try:slow_header.sendall(b"x")
                                    except OSError:break
                                self.assertLess(time.monotonic()-start,.6)
                                for connection in (raw_handshake,slow_header):
                                    connection.settimeout(.4)
                                    try:self.assertEqual(connection.recv(1),b"")
                                    except (ConnectionResetError,ssl.SSLEOFError):pass
                    self.assertEqual(grants,[]);self.assertEqual(packet_calls,[])
                    good=dispatch();jid=good["binding"]["jobId"]
                    code,_=post(port,good,bearer=credentials["machine"])
                    self.assertEqual(code,503);self.assertFalse((checkpoints/jid).exists())
                    self.assertEqual(grants,[]);self.assertEqual(packet_calls,[])
                    code,_=post(port,good,cap="bad")
                    self.assertEqual(code,403);self.assertEqual(grants,[])
                    code,ack=post(port,good)
                    self.assertEqual((code,ack),(202,{"schema":"KE_PRIVATE_CANONICAL_DISPATCH_ACK_V2",
                         "jobId":jid,"attemptId":good["attemptId"],"outcome":"ACKNOWLEDGED"}))
                    path=checkpoints/jid/"checkpoint"
                    self.assertTrue((path/("stage-"+sha256(b"DISPATCH_ADMITTED").hexdigest())).is_file())
                    self.assertEqual(sum(op=="packet" for _,op in packet_calls),1)
                    for persisted in path.iterdir():
                        raw=persisted.read_bytes()
                        for credential in (sender_token,credentials["machine"],secret,capability):
                            self.assertNotIn(credential.encode(),raw)
                    job=receiver.take();self.assertEqual(job.pages[0]["text"],"தமிழ் evidence")
                    with self.assertRaises(EvidenceError):receiver.take()
                    receiver.finish(job)
                    counts=(len(grants),len(packet_calls))
                    self.assertEqual(post(port,good)[0],503)
                    self.assertEqual((len(grants),len(packet_calls)),counts)
                    for stale,interrupt in ((True,False),(False,True)):
                        bad=dispatch(stale=stale,interrupt=interrupt)
                        self.assertEqual(post(port,bad)[0],503)
                        held=checkpoints/bad["binding"]["jobId"];self.assertTrue(held.is_dir())
                        self.assertFalse((held/"checkpoint"/("stage-"+sha256(b"DISPATCH_ADMITTED").hexdigest())).exists())
                        prior=(len(grants),len(packet_calls))
                        self.assertEqual(post(port,bad)[0],503)
                        self.assertEqual((len(grants),len(packet_calls)),prior)
                        with self.assertRaises(EvidenceError):receiver.take()
                    delayed=dispatch(slow=True)
                    with patch.object(CanonicalDispatchAdmission,"ACK_BUDGET_SECONDS",.2):
                        begin=time.monotonic()
                        self.assertEqual(post(port,delayed)[0],503)
                        self.assertLess(time.monotonic()-begin,.6)
                    delayed_dir=checkpoints/delayed["binding"]["jobId"]
                    self.assertTrue(delayed_dir.is_dir())
                    self.assertFalse((delayed_dir/"checkpoint"/("stage-"+sha256(b"DISPATCH_ADMITTED").hexdigest())).exists())
                    count=len(packet_calls)
                    self.assertEqual(post(port,delayed)[0],503)
                    self.assertEqual(len(packet_calls),count)
                    # Deterministically expire between durable receive and
                    # the HTTP handler's pre-ACK check. The pending job must
                    # be invisible before ACK and withdrawn after timeout.
                    pending=dispatch(); original_receive=receiver.receive
                    def delay_after_seal(*args,**kwargs):
                        reply=original_receive(*args,**kwargs)
                        with self.assertRaises(EvidenceError):receiver.take()
                        remaining=kwargs["deadline"]-time.monotonic()
                        time.sleep(max(0,remaining)+.02)
                        return reply
                    with patch.object(receiver,"receive",side_effect=delay_after_seal), \
                         patch.object(CanonicalDispatchAdmission,"ACK_BUDGET_SECONDS",.5):
                        self.assertEqual(post(port,pending)[0],503)
                    pending_dir=checkpoints/pending["binding"]["jobId"]
                    self.assertTrue((pending_dir/"checkpoint"/("stage-"+sha256(b"DISPATCH_ADMITTED").hexdigest())).is_file())
                    with self.assertRaises(EvidenceError):receiver.take()
                    prior=(len(grants),len(packet_calls))
                    self.assertEqual(post(port,pending)[0],503)
                    self.assertEqual((len(grants),len(packet_calls)),prior)
                    mismatch=dispatch();mismatch["binding"]["extractionConfigSha256"]="0"*64
                    self.assertEqual(post(port,mismatch)[0],503)
                    self.assertFalse((checkpoints/mismatch["binding"]["jobId"]).exists())
                    self.assertEqual(post(port,good,path="/internal/private-ke/v2/observe")[0],404)
                    # Existing actual admitted handoff feeds the stock A/B
                    # pipeline and exact native Workspace ledger. The
                    # provider output is deliberately fictional; this is
                    # composition qualification, not model-quality credit.
                    from knowledge_engine.canonical_worker import CanonicalNativeWorker
                    from knowledge_engine.durable_extraction import DurableExtraction
                    from knowledge_engine import pipeline
                    from types import SimpleNamespace
                    import sys
                    calls=[]
                    def fake_extract(cp,lx,scope,**kwargs):
                        stage,page=scope
                        cp._provider_current(kwargs["language_model_params"]["timeout"])
                        label="statement" if stage=="A" else "speaks_at"
                        attrs={"subject":"synthetic","predicate":"states","object":"fixture",
                               "attribution":"court","evidence_class":"explicit_statement"}
                        quote="A. Cedar" if stage=="A" else "தமிழ்"
                        objects=[{label:quote,label+"_attributes":attrs}]
                        raw=json.dumps({"model":config["model"],"done":True,"done_reason":"stop",
                            "response":json.dumps({"extractions":objects},ensure_ascii=False)},
                            ensure_ascii=False).encode()
                        cp._groups.append({"group":len(cp._groups)+1,"stage":stage,"page":page,
                                           "sha256":sha256(raw).hexdigest(),"raw":raw})
                        calls.append(tuple(scope))
                        return SimpleNamespace(extractions=[SimpleNamespace(extraction_text=quote,
                            extraction_class=label,attributes=attrs,char_interval=None)])
                    worker_dispatch=dispatch(legal=True)
                    self.assertEqual(post(port,worker_dispatch)[0],202)
                    requested=challenge(worker_dispatch)
                    self.assertEqual(pull(port,requested)[0],503)  # not finalized
                    ready={**requested,"schema":"KE_PRIVATE_CANONICAL_RESULT_READY_V1","nonce":str(uuid4())}
                    code,metadata,auth=pull(port,ready)
                    self.assertEqual(code,200)
                    self.assertEqual(metadata,{**ready,"schema":"KE_PRIVATE_CANONICAL_RESULT_READY_RESPONSE_V1","outcome":"PENDING"})
                    self.assertEqual(len(auth),1)
                    self.assertEqual(pull(port,{**ready,"jobId":str(uuid4())})[0],503)
                    self.assertEqual(pull(port,{**ready,"attemptId":str(uuid4())})[0],503)
                    self.assertEqual(pull(port,{**ready,"leaseExpiresAt":"2020-01-01T00:00:00.000000Z"})[0],503)
                    self.assertEqual(pull(port,ready,bearer=sender_token)[0],503)
                    self.assertEqual(pull(port,ready,bearer=credentials["machine"])[0],503)
                    self.assertEqual(pull(port,ready,cap=capability)[0],403)
                    from knowledge_engine.collaborative import Workspace
                    from knowledge_engine.durable_extraction import DurableHold
                    from knowledge_engine.occurrence_compatibility import encode,digest as raw_digest
                    original_stage=Workspace.stage_admitted_native
                    original_commit=Workspace._commit_occurrence_final
                    original_ack=Workspace._ack_occurrence_final
                    witnessed=[]
                    material_pins=[]
                    def check_prepared(workspace,key,item):
                        with self.assertRaises(DurableHold):workspace._native_final_custody()
                        with self.assertRaises(DurableHold):workspace._native_final_custody(pending_material=True)
                        return original_commit(workspace,key,item)
                    def check_ack_pending(workspace,key,item):
                        with self.assertRaises(DurableHold):workspace._native_final_custody()
                        with self.assertRaises(DurableHold):workspace._native_final_custody(pending_material=True)
                        return original_ack(workspace,key,item)
                    def check_custody(workspace,capture):
                        result=original_stage(workspace,capture)
                        self.assertEqual(result,"incomplete")
                        custody=workspace._native_final_custody()
                        self.assertRegex(custody,r"^[a-f0-9]{64}$")
                        self.assertEqual(workspace._native_final_custody(),custody)
                        # Coherently rehashed admission sibling is not in the
                        # old final-payload predecessor branch; must deny.
                        cp=workspace._native_fixture.checkpoint
                        actual_records,_=cp._native_final_records()
                        material_pins.append((custody,dict(actual_records)))
                        path=cp.directory/("stage-"+sha256(b"DISPATCH_ADMITTED").hexdigest())
                        original=path.read_bytes();broken=json.loads(original)
                        broken["payload"]["pageCount"]+=1;broken["sha256"]=raw_digest(encode(broken["payload"]))
                        try:
                            path.write_bytes(encode(broken))
                            with self.assertRaises(DurableHold):workspace._native_final_custody()
                        finally:path.write_bytes(original)
                        path=cp.directory/("stage-"+sha256(b"B_INPUT_PLAN/1").hexdigest())
                        original=path.read_bytes();broken=json.loads(original);broken["predecessor"]="0"*64
                        try:
                            path.write_bytes(encode(broken))
                            with self.assertRaises(DurableHold):workspace._native_final_custody()
                        finally:path.write_bytes(original)
                        # Changed committed candidate and a forged workspace
                        # digest cannot substitute for the original sealed final.
                        original=workspace._state.read_bytes();broken=json.loads(original)
                        item=next(iter(broken["revisions"].values()));item["candidates"]={}
                        item["occurrence_final"]["candidate_sha256"]=canonical_sha256({})
                        try:
                            workspace._state.write_bytes(encode(broken))
                            with self.assertRaises(DurableHold):workspace._native_final_custody()
                        finally:workspace._state.write_bytes(original)
                        # A changed private roster cannot be hidden by the
                        # unchanged original bundle and regenerated final.
                        for roster in ("provisional_occurrence_ids","quarantined_occurrence_ids"):
                            original=workspace._state.read_bytes();broken=json.loads(original)
                            item=next(iter(broken["revisions"].values()))
                            private=item["occurrence_final"]["private"]
                            private[roster].append("forged-occurrence-id")
                            try:
                                workspace._state.write_bytes(encode(broken))
                                with self.subTest(private_roster=roster),self.assertRaises(DurableHold):
                                    workspace._native_final_custody()
                                with self.subTest(pending_roster=roster),self.assertRaises(DurableHold):
                                    workspace._native_final_custody(pending_material=True)
                            finally:workspace._state.write_bytes(original)
                            self.assertEqual(workspace._native_final_custody(),custody)
                        self.assertEqual(workspace._native_final_custody(),custody)
                        # Revocation closes the live session, so its negative
                        # control uses a separate admitted job below.
                        witnessed.append(workspace)
                        return result
                    with patch.dict(sys.modules,{"langextract":SimpleNamespace()}), \
                         patch.object(pipeline,"synthetic_examples",list), \
                         patch.object(DurableExtraction,"extract",fake_extract), \
                         patch.object(Workspace,"stage_admitted_native",check_custody), \
                         patch.object(Workspace,"_commit_occurrence_final",check_prepared), \
                         patch.object(Workspace,"_ack_occurrence_final",check_ack_pending):
                        worker=CanonicalNativeWorker(receiver,lambda:dict(config))
                        status,material=worker._run_once_pending()
                        self.assertEqual(status,"incomplete")
                        self.assertIs(type(material),bytes)
                        handoff=json.loads(material)
                        self.assertEqual(encode(handoff),material)
                        self.assertEqual(set(handoff),{"schema","binding","attemptId","leaseExpiresAt","workload",
                            "custodySha256","admissionSha256","checkpointSha256","proposals"})
                        self.assertEqual(handoff["schema"],"KE_NATIVE_PENDING_RESULT_MATERIAL_V1")
                        self.assertEqual(handoff["binding"],worker_dispatch["binding"])
                        self.assertEqual(handoff["attemptId"],worker_dispatch["attemptId"])
                        self.assertEqual(handoff["leaseExpiresAt"],worker_dispatch["leaseExpiresAt"])
                        from knowledge_engine.canonical_case_read import canonical_subject_sha256
                        self.assertEqual(handoff["workload"],{"issuer":work_profile.issuer,
                            "subjectSha256":canonical_subject_sha256(work_profile.issuer,work_profile.subject),
                            "client":work_profile.client,"audience":work_profile.audience})
                        self.assertEqual(len(material_pins),1)
                        custody,records=material_pins[0]
                        self.assertEqual(handoff["custodySha256"],custody)
                        self.assertEqual(handoff["admissionSha256"],records["DISPATCH_ADMITTED"])
                        self.assertEqual(handoff["checkpointSha256"],records["NATIVE_FINAL_PREPARED"])
                        for credential in (secret,capability,credentials["machine"],sender_token):
                            self.assertNotIn(credential.encode(),material)
                        self.assertEqual(len(witnessed),1)
                        with self.assertRaises(DurableHold):witnessed[0]._native_final_custody()
                        with self.assertRaises(DurableHold):witnessed[0]._native_final_custody(pending_material=True)
                        self.assertEqual(calls,[("A",1),("B",1)])
                        # Real pinned TLS, distinct signed pull and response
                        # audiences, exact one-shot material scope. Wrong
                        # audience/capability/lease/attempt must not consume.
                        code,metadata,auth=pull(port,{**ready,"nonce":str(uuid4())})
                        self.assertEqual(code,200)
                        self.assertEqual(set(metadata),{"schema","jobId","attemptId","leaseExpiresAt","nonce","outcome"})
                        self.assertEqual(metadata["outcome"],"READY")
                        self.assertEqual(metadata["schema"],"KE_PRIVATE_CANONICAL_RESULT_READY_RESPONSE_V1")
                        self.assertEqual(len(auth),1)
                        before_grants=len(grants);before_packets=len(packet_calls)
                        for bad in ({**requested,"jobId":str(uuid4())},
                                    {**requested,"attemptId":str(uuid4())},
                                    {**requested,"leaseExpiresAt":"2020-01-01T00:00:00.000000Z"},
                                    {**requested,"nonce":"not-a-uuid"}):
                            self.assertEqual(pull(port,bad)[0],503)
                        self.assertEqual(pull(port,requested,bearer=sender_token)[0],503)
                        self.assertEqual(pull(port,requested,bearer=credentials["machine"])[0],503)
                        self.assertEqual(pull(port,requested,cap=capability)[0],403)
                        self.assertEqual(len(grants),before_grants)
                        self.assertEqual(pull(port,requested,bearer=token(result_send_profile,scope_override=""))[0],503)
                        self.assertEqual(pull(port,requested,bearer=token(result_send_profile,scope_override="ke-result-response"))[0],503)
                        code,response,auth=pull(port,requested)
                        self.assertEqual(code,200)
                        self.assertEqual(response,{"schema":"KE_PRIVATE_CANONICAL_RESULT_RESPONSE_V1",
                            "jobId":requested["jobId"],"attemptId":requested["attemptId"],
                            "nonce":requested["nonce"],"material":handoff})
                        self.assertEqual(encode(response["material"]),material)
                        self.assertEqual(len(auth),1)
                        returned=auth[0].removeprefix("Bearer ")
                        self.assertEqual(returned,credentials["result_response"])
                        self.assertNotEqual(returned,credentials["machine"])
                        identity=MachineJwtVerifier(result_work_profile,ca_pem=ca_pem,ca_sha256=sha).verify(
                            returned)
                        self.assertEqual((identity.issuer,identity.subject,identity.client,identity.audience),
                            (result_work_profile.issuer,result_work_profile.subject,result_work_profile.client,
                             result_work_profile.audience))
                        self.assertEqual(pull(port,requested)[0],503)
                        self.assertEqual(pull(port,{**requested,"nonce":str(uuid4())})[0],503)
                        self.assertEqual(pull(port,ready)[0],503)
                        self.assertEqual(len(grants),before_grants+1)
                        self.assertEqual(len(packet_calls),before_packets)
                        worker_path=checkpoints/worker_dispatch["binding"]["jobId"]
                        state=json.loads((worker_path/"workspace.json").read_text())
                        revision=next(iter(state["revisions"].values()))
                        self.assertEqual(revision["native_binding"]["job_binding"],worker_dispatch["binding"])
                        self.assertEqual(revision["occurrence_final"]["stage"],"WORKSPACE_COMMITTED")
                        self.assertFalse(revision["occurrence_final"]["ack_pending"])
                        self.assertEqual(revision["status"],"incomplete")
                        self.assertTrue(revision["candidates"])
                        self.assertTrue(all(c.get("status")=="provisional" for c in revision["candidates"].values()))
                        private=revision["occurrence_final"]["private"]
                        literals=private["provisional_legal_literals"]
                        self.assertEqual(literals["schema"],"KE_NATIVE_LEGAL_LITERAL_V1")
                        self.assertEqual(len(literals["observations"]),7)
                        expected={"A. Cedar","Rowan Field","FIR Number: 143/2024","Crime No. 9/2023",
                                  "TNMD000000012024","அ. மலர்","முதல் தகவல் அறிக்கை எண்: ௧௨/௨௦௨௪"}
                        self.assertEqual({r["literal"] for r in literals["observations"]},expected)
                        packet=scopes[worker_dispatch["binding"]["jobId"]][1]
                        text=packet["pages"][0]["text"]
                        # The standalone witness rule discovers this exact
                        # sentinel, but the protected native roster above is
                        # deliberately unchanged until separately qualified.
                        from knowledge_engine.atomic_literal import printed_witness_names
                        self.assertEqual({text[a:b] for a,b,_ in printed_witness_names(text)},{"Willow"})
                        from knowledge_engine.occurrence_compatibility import native_legal_literals
                        from knowledge_engine.private_canonical_evidence import _uuid
                        for row in literals["observations"]:
                            a,b=row["codepoints"]
                            qa,qb=row["quoteCodepoints"]
                            self.assertEqual(text[a:b],row["literal"])
                            self.assertEqual(text[qa:qb],row["exactQuote"])
                            self.assertEqual(row["quoteSha256"],sha256(row["exactQuote"].encode()).hexdigest())
                            self.assertEqual(row["quoteUtf8"],[len(text[:qa].encode()),len(text[:qb].encode())])
                            self.assertEqual(row["utf8"],[len(text[:a].encode()),len(text[:b].encode())])
                            self.assertEqual(row["literalSha256"],sha256(row["literal"].encode()).hexdigest())
                            self.assertTrue(_uuid(row["revisionId"]))
                            self.assertFalse(row["approved"])
                            self.assertFalse(row["eligibleForConsolidation"])
                            self.assertIsNone(row["identityScope"]);self.assertIsNone(row["contextBinding"])
                        cedar=next(r for r in literals["observations"] if r["literal"]=="A. Cedar")
                        self.assertFalse(cedar["newSourceSpanCandidate"])
                        self.assertEqual(len(cedar["sameSpanRawStockIds"]),1)
                        self.assertEqual(sum(r["newSourceSpanCandidate"] for r in literals["observations"]),6)
                        # Tampering the real native page UUID or bytes denies
                        # the typed projection, even with a valid-looking row.
                        raw=private["bundle"]["rows"][0]["engine"]
                        native_page={"document_id":packet["documentId"],"revision_id":packet["pages"][0]["revisionId"],
                            "physical_page":1,"page_number":1,"text":text,
                            "text_sha256":packet["pages"][0]["textSha256"],"char_length":len(text),
                            "extraction_status":"extracted_unverified"}
                        for changed in ({**native_page,"revision_id":str(uuid4())},
                                        {**native_page,"text":text+"!","char_length":len(text)+1}):
                            with self.assertRaises((ValueError,EvidenceError)):
                                native_legal_literals(revision["native_binding"],[changed],[raw])
                        with self.assertRaises(ValueError):
                            native_legal_literals({**revision["native_binding"],
                                "schema":"KE_CANONICAL_DISPATCH_FIXTURE_CHECKPOINT_V2"},[native_page],[raw])
                        # Derive SQL50's closed pending-only wire from the
                        # actual sealed fixture frame; no DB call or result grant.
                        from knowledge_engine.occurrence_compatibility import pending_native_literal_proposals
                        native_binding=revision["native_binding"]
                        unchanged=deepcopy(private)
                        pending=pending_native_literal_proposals(native_binding,[native_page],private)
                        self.assertEqual(handoff["proposals"],pending)
                        self.assertEqual(len(pending),7)
                        self.assertEqual(private,unchanged)
                        self.assertEqual(pending_native_literal_proposals(native_binding,[native_page],private),pending)
                        for row,native_row in zip(pending,literals["observations"],strict=True):
                            self.assertEqual(set(row),set("occurrenceId category ruleId revisionId physicalPage pageTextSha256 start end utf8Start utf8End literal literalSha256 quoteStart quoteEnd quoteUtf8Start quoteUtf8End quoteSha256".split()))
                            self.assertEqual(row["occurrenceId"],native_row["occurrenceId"])
                            self.assertEqual(row["revisionId"],native_page["revision_id"])
                            self.assertEqual(row["physicalPage"],1)
                            self.assertEqual(row["pageTextSha256"],native_page["text_sha256"])
                            self.assertEqual(text[row["start"]:row["end"]],row["literal"])
                            self.assertEqual(text.encode()[row["utf8Start"]:row["utf8End"]],row["literal"].encode())
                            self.assertEqual(sha256(text[row["quoteStart"]:row["quoteEnd"]].encode()).hexdigest(),row["quoteSha256"])
                            self.assertEqual(sha256(text.encode()[row["quoteUtf8Start"]:row["quoteUtf8End"]]).hexdigest(),row["quoteSha256"])
                        for key,value in (("utf8",[0,1]),("literalSha256","0"*64),("quoteSha256","0"*64),
                                          ("revisionId",str(uuid4())),("approved",True),
                                          ("identityScope","unknown"),("contextBinding","unknown"),
                                          ("ruleId","ke013.printed_witness_name")):
                            modified=deepcopy(private)
                            modified["provisional_legal_literals"]["observations"][0][key]=value
                            with self.subTest(alter=key),self.assertRaises(ValueError):
                                pending_native_literal_proposals(native_binding,[native_page],modified)
                        modified=deepcopy(private)
                        modified["provisional_legal_literals"]["observations"].append(literals["observations"][0])
                        with self.assertRaises(ValueError):
                            pending_native_literal_proposals(native_binding,[native_page],modified)
                        for altered in ({**native_page,"revision_id":str(uuid4())},
                                        {**native_page,"text_sha256":"0"*64}):
                            with self.assertRaises((ValueError,EvidenceError)):
                                pending_native_literal_proposals(native_binding,[altered],private)
                        altered=deepcopy(native_binding)
                        altered["job_binding"]["publication"]["selectionSha256"]="0"*64
                        with self.assertRaises(ValueError):
                            pending_native_literal_proposals(altered,[native_page],private)
                        expired={**native_binding,"leaseExpiresAt":"2020-01-01T00:00:00Z"}
                        with self.assertRaises(ValueError):
                            pending_native_literal_proposals(expired,[native_page],private)
                        # One persisted frame, hashed by existing final commit
                        # and ACK, not another persistence service.
                        before=len(calls)
                        with self.assertRaises(EvidenceError):worker._run_once_pending()
                        self.assertEqual(len(calls),before)
                        # A separate signed real admission becomes stale only
                        # after its Workspace final is acknowledged. The
                        # worker must drop material, close, and never replay.
                        stale_dispatch=dispatch(legal=True)
                        self.assertEqual(post(port,stale_dispatch)[0],202)
                        def revoke_after_final(workspace,capture):
                            result=original_stage(workspace,capture)
                            self.assertEqual(result,"incomplete")
                            statuses[stale_dispatch["binding"]["jobId"]]["stale"]=True
                            return result
                        with patch.object(Workspace,"stage_admitted_native",revoke_after_final):
                            stale_worker=CanonicalNativeWorker(receiver,lambda:dict(config))
                            self.assertEqual(stale_worker._run_once_pending(),("withheld",None))
                        self.assertEqual(len(calls),before+2)
                        with self.assertRaises(EvidenceError):stale_worker._run_once_pending()
                        before=len(calls)
                        # Runtime proof runs after a live authenticated
                        # observe. Advance the session's controlled clock to
                        # its *actual signed lease deadline* inside only the
                        # final runtime proof, not at admission or provider
                        # call. A completed proof cannot release late bytes.
                        late_dispatch=dispatch(legal=True)
                        self.assertEqual(post(port,late_dispatch)[0],202)
                        from knowledge_engine.occurrence_compatibility import NativeAdmittedWorkspace
                        from knowledge_engine.canonical_job_packet import _expiry
                        original_current=NativeAdmittedWorkspace.current
                        armed=[];releasing=[];crossed=[]
                        def arm_after_final(workspace,capture):
                            result=original_stage(workspace,capture)
                            self.assertEqual(result,"incomplete")
                            armed.append(workspace._native_fixture)
                            return result
                        def marked_current(scope,phase):
                            if armed and scope is armed[0] and phase=="release":
                                releasing.append(scope)
                                try:return original_current(scope,phase)
                                finally:releasing.pop()
                            return original_current(scope,phase)
                        def delayed_runtime_proof():
                            if releasing:
                                scope=releasing[0]
                                expiry=_expiry(late_dispatch["leaseExpiresAt"])
                                self.assertEqual(scope.binding["leaseExpiresAt"],late_dispatch["leaseExpiresAt"])
                                self.assertLess(scope._session._now(),expiry)
                                scope._session._clock=lambda:expiry
                                crossed.append(expiry)
                            return dict(config)
                        with patch.object(Workspace,"stage_admitted_native",arm_after_final), \
                             patch.object(NativeAdmittedWorkspace,"current",marked_current):
                            late_worker=CanonicalNativeWorker(receiver,delayed_runtime_proof)
                            self.assertEqual(late_worker._run_once_pending(),("withheld",None))
                        self.assertEqual(len(crossed),1)
                        self.assertEqual(len(calls),before+2)
                        with self.assertRaises(EvidenceError):late_worker._run_once_pending()
                        before=len(calls)
                        # A different result gets consumed even when the
                        # issuer returns the wrong response audience. Never
                        # retry ambiguous or failed response authorization.
                        lost_dispatch=dispatch(legal=True)
                        self.assertEqual(post(port,lost_dispatch)[0],202)
                        with patch.object(Workspace,"stage_admitted_native",original_stage):
                            lost_worker=CanonicalNativeWorker(receiver,lambda:dict(config))
                            self.assertEqual(lost_worker.run_once(),"incomplete")
                        self.assertEqual(len(calls),before+2)
                        lost=challenge(lost_dispatch)
                        before_grants=len(grants)
                        credentials["bad_result_response"]=True
                        try:self.assertEqual(pull(port,lost)[0],503)  # misissued packet audience
                        finally:credentials.pop("bad_result_response",None)
                        self.assertEqual(pull(port,lost)[0],503)
                        self.assertEqual(len(grants),before_grants+1)
                        before=len(calls)
                        # Expiry after successful local capture but before
                        # RESULT pull destroys the slot without grant/replay.
                        expired_dispatch=dispatch(legal=True)
                        self.assertEqual(post(port,expired_dispatch)[0],202)
                        with patch.object(Workspace,"stage_admitted_native",original_stage):
                            expired_worker=CanonicalNativeWorker(receiver,lambda:dict(config))
                            self.assertEqual(expired_worker.run_once(),"incomplete")
                        self.assertEqual(len(calls),before+2)
                        expired_request=challenge(expired_dispatch)
                        class ExpiredClock(datetime):
                            @classmethod
                            def now(cls,tz=None):
                                return _expiry(expired_dispatch["leaseExpiresAt"])
                        before_grants=len(grants)
                        with patch("knowledge_engine.canonical_dispatch.datetime",ExpiredClock):
                            self.assertEqual(pull(port,expired_request)[0],503)
                        self.assertEqual(pull(port,expired_request)[0],503)
                        self.assertEqual(len(grants),before_grants)
                        before=len(calls)
                        # Actual TLS headers can be sent just before expiry.
                        # After their controlled delay no response body is
                        # allowed, and the exclusively consumed slot is gone.
                        delayed_dispatch=dispatch(legal=True)
                        self.assertEqual(post(port,delayed_dispatch)[0],202)
                        with patch.object(Workspace,"stage_admitted_native",original_stage):
                            delayed_worker=CanonicalNativeWorker(receiver,lambda:dict(config))
                            self.assertEqual(delayed_worker.run_once(),"incomplete")
                        delayed=challenge(delayed_dispatch)
                        original_headers=BaseHTTPRequestHandler.end_headers
                        def delayed_headers(handler):
                            original_headers(handler)
                            if handler.path=="/internal/private-ke/v2/result":
                                time.sleep(max(0,handler.connection._ke_dispatch_deadline-time.monotonic())+.02)
                        from http.client import IncompleteRead
                        with patch.object(CanonicalDispatchAdmission,"ACK_BUDGET_SECONDS",1.0), \
                             patch.object(BaseHTTPRequestHandler,"end_headers",delayed_headers):
                            with self.assertRaises(IncompleteRead) as partial:
                                pull(port,delayed)
                        self.assertEqual(partial.exception.partial,b"")
                        self.assertEqual(pull(port,delayed)[0],503)
                        self.assertEqual(len(calls),before+2)
                        before=len(calls)
                        withheld_dispatch=dispatch()
                        self.assertEqual(post(port,withheld_dispatch)[0],202)
                        withheld_worker=CanonicalNativeWorker(receiver,lambda:{**config,"model":"other"})
                        self.assertEqual(withheld_worker.run_once(),"withheld")
                        self.assertEqual(len(calls),before)
                        self.assertFalse((checkpoints/withheld_dispatch["binding"]["jobId"]/"workspace.json").exists())
                        self.assertEqual(post(port,withheld_dispatch)[0],503)
                        if interop_command:
                            # Cross-language bridge: retain the same actual synthetic
                            # issuer, packet reader, TLS receiver and stock checkpoint.
                            # The Java client reserves a fresh job and sends the raw
                            # capability only over the existing TLS connection.
                            import subprocess
                            if sql_bridge:
                                from stat import S_IMODE
                                from knowledge_engine.canonical_case_read import canonical_subject_sha256
                                interop_dir=Path(sql_bridge)
                                assert interop_dir.is_absolute() and interop_dir.resolve()==interop_dir
                                assert S_IMODE(interop_dir.stat().st_mode)==0o700 and interop_dir.stat().st_uid==os.getuid()
                                native=json.loads((interop_dir/"native.json").read_bytes())
                                assert set(native)=={"pgBin","port","ca","issuerCert","issuerKey","packetCert","packetKey","database"}
                                context={"issuer":issuer,"extractionConfigSha256":canonical_sha256(config),
                                    "machineSubjectSha256":canonical_subject_sha256(work_profile.issuer,work_profile.subject),
                                    "machineClient":work_profile.client,"machineAudience":work_profile.audience}
                                tmp=interop_dir/"issuer.tmp";tmp.write_bytes(encode(context));tmp.chmod(0o600)
                                tmp.rename(interop_dir/"issuer.json")
                                end=time.monotonic()+40
                                while not (interop_dir/"seed.json").exists() and time.monotonic()<end:time.sleep(.03)
                                assert (interop_dir/"seed.json").exists(),"Native current seed withheld"
                                seed=json.loads((interop_dir/"seed.json").read_bytes())
                                assert set(seed)=={"binding","packet"} and seed["binding"]["issuer"]==issuer
                                assert seed["binding"]["extractionConfigSha256"]==canonical_sha256(config)
                                seeded={"binding":seed["binding"]}
                                seeded_packet=seed["packet"]
                                interop_state["native"]=native
                            else:
                                seeded=dispatch(legal=True)
                                seeded_job=seeded["binding"]["jobId"]
                                _,seeded_packet=scopes.pop(seeded_job)
                                statuses.pop(seeded_job)
                                interop_dir=base/"interop";interop_dir.mkdir(mode=0o700)
                            ca_file=interop_dir/("https-ca.pem" if sql_bridge else "ca.pem");ca_file.write_bytes(ca_pem);ca_file.chmod(0o600)
                            manifest=interop_dir/"interop.json"
                            manifest.write_bytes(encode({"issuer":issuer,"origin":f"https://127.0.0.1:{port}",
                                "caPem":str(ca_file),"caSha256":sha,"binding":seeded["binding"]}))
                            manifest.chmod(0o600)
                            interop_state.update(base=interop_dir,binding=seeded["binding"],packet=seeded_packet)
                            env={**os.environ,"SWI_KE_CROSS_LANGUAGE_FIXTURE":str(manifest)}
                            if sql_bridge:env["SWI_KE_SQL_BRIDGE_DIR"]=str(interop_dir)
                            else:env.pop("SWI_KE_SQL_BRIDGE_DIR",None)
                            java_log=interop_dir/"java.log"
                            before_grants=len(grants);before_calls=len(calls)
                            with java_log.open("wb") as output:
                                proc=subprocess.Popen(interop_command,env=env,stdout=output,stderr=subprocess.STDOUT)
                                try:
                                    end=time.monotonic()+40
                                    while not (interop_dir/"acked").exists() and proc.poll() is None and time.monotonic()<end:
                                        time.sleep(.03)
                                    self.assertTrue((interop_dir/"acked").exists(),java_log.read_text()[-12000:])
                                    reserve=json.loads((interop_dir/"reserve.json").read_bytes())
                                    actual_dispatch=reserve["dispatch"]
                                    self.assertIn(actual_dispatch["binding"]["jobId"],scopes)
                                    with patch.object(Workspace,"stage_admitted_native",original_stage):
                                        actual_worker=CanonicalNativeWorker(receiver,lambda:dict(config))
                                        result,actual_material=actual_worker._run_once_pending()
                                    self.assertEqual(result,"incomplete")
                                    self.assertEqual(len(json.loads(actual_material)["proposals"]),7)
                                    self.assertEqual(len(calls),before_calls+2)
                                    # Atomic publication of actual captured bytes; Java
                                    # independently decodes exact result and current
                                    # readback. Never write the raw packet token.
                                    ready_tmp=interop_dir/"ready.tmp";ready_tmp.write_bytes(actual_material);ready_tmp.chmod(0o600)
                                    ready_tmp.rename(interop_dir/"ready.json")
                                    self.assertEqual(proc.wait(timeout=35),0,java_log.read_text()[-12000:])
                                    print(java_log.read_text()[-12000:],flush=True)
                                    self.assertEqual(bff_forms,["dispatch","result","result","result"])
                                    self.assertEqual(len(grants),before_grants+8)
                                    if sql_bridge:
                                        verified=json.loads((interop_dir/"result-verified.json").read_bytes())
                                        assert set(verified)=={"nonce","materialSha256"} and _uuid(verified["nonce"])
                                        assert verified["materialSha256"]==sha256(actual_material).hexdigest()
                                    self.assertEqual(pull(port,challenge(actual_dispatch))[0],503)
                                    self.assertEqual(len(grants),before_grants+8)
                                    print("CROSS_LANGUAGE_RESULT_PASS",sha256(actual_material).hexdigest(),
                                          "bytes",len(actual_material),"proposals",len(json.loads(actual_material)["proposals"]),flush=True)
                                finally:
                                    if proc.poll() is None:
                                        proc.terminate()
                                        try:proc.wait(timeout=3)
                                        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=3)


class NativeWorkspaceLedgerTests(TestCase):
    """Real checkpoint/state CAS and stock parser path with fictional transport only."""

    def open_fixture(self, root, *, mutate=None, attempt=None):
        from contextlib import contextmanager
        from knowledge_engine.canonical_dispatch import CanonicalDispatchFixture,DISPATCH_SCHEMA
        from knowledge_engine.durable_extraction import DurableExtraction
        from knowledge_engine.occurrence_compatibility import NativeWorkspaceFixture
        from knowledge_engine.collaborative import Workspace
        before,after,args=CanonicalJobPacketTests().setup_wire()
        packet,pub=fixture(("தமிழ் evidence","தமிழ் தமிழ்"))
        for value in (before,after):
            value["binding"]["publication"]=deepcopy(pub)
        args["expected_binding"]["publication"]=deepcopy(pub)
        before["packet"]=packet
        if attempt is not None:
            before["attemptId"]=after["attemptId"]=args["attempt_id"]=attempt
        dispatch=dict(schema=DISPATCH_SCHEMA,binding=args["expected_binding"],attemptId=args["attempt_id"],
                      leaseExpiresAt=args["lease_expires_at"])
        def fake(operation,body,headers):
            value=deepcopy(before if operation=="packet" else after)
            value["nonce"]=json.loads(body)["nonce"]
            if mutate is not None:mutate(value)
            return CanonicalJobPacketTests.wire(value)
        @contextmanager
        def context():
            with CanonicalDispatchFixture(dispatch=CanonicalJobPacketTests.wire(dispatch),
                expected_binding=args["expected_binding"],attempt_id=args["attempt_id"],
                lease_expires_at=args["lease_expires_at"],bearer="fixture.payload.signature",
                capability="7"*64,transport=fake,clock=lambda:args["now"]) as session:
                capture,pages=session.prepare()
                binding={**session.checkpoint_binding(),"model":"fixture-only",
                         "model_manifest_sha256":"3"*64,"parser_sha256":"4"*64}
                with DurableExtraction(root/"checkpoint",binding,session.reconcile_checkpoint) as cp:
                    native=NativeWorkspaceFixture(session,cp,pages)
                    workspace=Workspace(root,None,None,native_fixture=native)
                    yield workspace,cp,capture,pages
        return context()

    def stock_fixture(self, root, cp, capture, pages):
        from knowledge_engine import pipeline
        from hashlib import sha256
        from types import SimpleNamespace
        from unittest.mock import patch
        import sys
        outputs=root/"stock";outputs.mkdir(mode=0o700)
        cp.stage("EVIDENCE_BOUND",{"page_sha256s":[p["text_sha256"] for p in pages]})
        calls=[]
        def fake_extract(lx,scope,**kwargs):
            stage,page=scope
            label="statement" if stage=="A" else "speaks_at"
            attrs={"subject":"synthetic","predicate":"states","object":"fixture",
                   "attribution":"court","evidence_class":"explicit_statement"}
            number=2 if page==2 else 1
            objects=[{label:"தமிழ்",label+"_attributes":attrs} for i in range(number)]
            raw=json.dumps({"model":"fixture-only","done":True,
                            "response":json.dumps({"extractions":objects},ensure_ascii=False)},
                           ensure_ascii=False).encode()
            cp._groups.append({"group":len(cp._groups)+1,"stage":stage,"page":page,
                               "sha256":sha256(raw).hexdigest(),"raw":raw})
            calls.append(tuple(scope))
            return SimpleNamespace(extractions=[SimpleNamespace(extraction_text="தமிழ்",
                extraction_class=label,attributes=attrs,char_interval=None) for _ in range(number)])
        with patch.dict(sys.modules,{"langextract":SimpleNamespace()}),patch.object(pipeline,"synthetic_examples",list), \
             patch.object(cp,"extract",side_effect=fake_extract):
            a=pipeline.run_pass_a(pages,outputs,"fixture-only",model_url="http://127.0.0.1:9",
                                  checkpoint=cp,benchmark_capture=capture)
            b=pipeline.run_pass_b(pages,a,outputs,"fixture-only",model_url="http://127.0.0.1:9",
                                  checkpoint=cp,benchmark_capture=capture)
        self.assertEqual(calls,[("A",1),("A",2),("B",1)])
        self.assertEqual(json.loads(capture.artifact()),a+b)
        return a+b

    def test_native_same_ledger_final_commit_ack_and_review_resume(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from knowledge_engine.collaborative import Workspace,WorkspaceError,Principal
        who=Principal("பயனர்","ADMINISTRATOR")
        with TemporaryDirectory() as scratch:
            root=Path(scratch).resolve()
            with self.open_fixture(root) as (w,cp,capture,pages):
                rows=self.stock_fixture(root,cp,capture,pages)
                self.assertEqual(rows[1]["candidate_id"],rows[2]["candidate_id"])
                with patch.object(w,"_commit_occurrence_final",return_value="withheld"):
                    self.assertEqual(w.stage_native_fixture(capture),"withheld")
                original=json.loads((root/"workspace.json").read_bytes())
                key=next(iter(original["revisions"]))
                item=original["revisions"][key]
                self.assertEqual(key,w._native_key)
                self.assertTrue(key.startswith("native-v2:"))
                self.assertNotIn("revision_id",item)
                self.assertEqual(item["occurrence_final"]["stage"],"FINAL_PREPARED")
                self.assertEqual(item["candidates"],{})
                self.assertEqual(cp.require_stage("NATIVE_FINAL_PREPARED"),item["occurrence_final"]["sha256"])
                with self.assertRaises(WorkspaceError):w.native_fixture_candidates(who)
            with self.open_fixture(root) as (w,cp,capture,pages):
                # Fresh fixture process scope; no synthetic parser replay.
                with patch.object(w,"_ack_occurrence_final",return_value="withheld"):
                    self.assertEqual(w.resume_native_fixture(),"withheld")
                item=json.loads((root/"workspace.json").read_bytes())["revisions"][key]
                self.assertEqual(item["occurrence_final"]["stage"],"WORKSPACE_COMMITTED")
                self.assertTrue(item["occurrence_final"]["ack_pending"])
                with self.assertRaises(WorkspaceError):w.native_fixture_candidates(who)
            with self.open_fixture(root) as (w,cp,capture,pages):
                self.assertEqual(w.resume_native_fixture(),"incomplete")
                body=json.loads((root/"workspace.json").read_bytes());item=body["revisions"][key]
                private=item["occurrence_final"]["private"]
                self.assertEqual([r["engine"] for r in private["bundle"]["rows"]],rows)
                self.assertEqual([r["stock_id"] for r in private["bundle"]["rows"]],[r["candidate_id"] for r in rows])
                self.assertEqual(len(private["bundle"]["raw_provider_groups"]),3)
                self.assertEqual(len(private["quarantined_occurrence_ids"]),2)
                self.assertEqual(len(private["provisional_occurrence_ids"]),2)
                self.assertEqual([r["revision"] for r in private["bundle"]["rows"]],
                                 [pages[0]["revision_id"],pages[1]["revision_id"],pages[1]["revision_id"],pages[0]["revision_id"]])
                self.assertEqual(private["bundle"]["rows"][0]["utf8"][:2],[0,len("தமிழ்".encode())])
                self.assertIsNone(private["bundle"]["rows"][1]["utf8"])
                self.assertEqual(w.poll_once(),"withheld")
                from knowledge_engine.collaborative_http import create_server
                with self.assertRaises(ValueError):create_server(("127.0.0.1",0),w,None)
                with self.assertRaises(WorkspaceError):w.revisions(who)
                entries=w.native_fixture_candidates(who)
                self.assertEqual(len(entries),2)
                first,second=[c["candidate_id"] for c in entries]
                for c in entries:
                    self.assertEqual(c["evidence"]["revision_id"],pages[0]["revision_id"])
                    self.assertEqual(c["evidence"]["fact_validation_status"],"not_verified")
                with self.assertRaises(WorkspaceError):w.review_native_fixture(who,first,"approve",1,"not permitted")
                with self.assertRaises(WorkspaceError):w.native_fixture_candidates(Principal("other","ADMINISTRATOR"))
                edited=w.review_native_fixture(who,first,"edit",1,"fixture display",edits={"display_title":"Synthetic title"})
                self.assertEqual((edited["version"],edited["status"]),(2,"provisional"))
                with self.assertRaises(WorkspaceError):w.review_native_fixture(who,first,"reject",1,"stale")
                rejected=w.review_native_fixture(who,second,"reject",1,"fixture reject")
                self.assertEqual((rejected["version"],rejected["status"]),(2,"rejected"))
                saved=(root/"workspace.json").read_bytes()
                self.assertNotIn(b"fixture.payload.signature",saved)
                self.assertNotIn(b"7"*64,saved)
            with self.open_fixture(root) as (w,_,_,_):
                self.assertEqual((root/"workspace.json").read_bytes(),saved)
                self.assertEqual(w.resume_native_fixture(),"withheld")
                recovered={c["candidate_id"]:c for c in w.native_fixture_candidates(who)}
                self.assertEqual(recovered[first],edited);self.assertEqual(recovered[second],rejected)
                audit=json.loads(saved)["audit"]
                self.assertEqual([e["action"] for e in audit],["edit","reject"])
                self.assertTrue(all(e["revision"]==key for e in audit))
            with self.assertRaises(WorkspaceError):Workspace(root,None,None)
            from knowledge_engine.durable_extraction import DurableHold
            with self.assertRaises(DurableHold):
                with self.open_fixture(root,attempt="11111111-1111-4111-8111-111111111119"):
                    self.fail("foreign attempt reopened checkpoint")
            self.assertEqual((root/"workspace.json").read_bytes(),saved)
            from knowledge_engine.collaborative import _save
            stripped=json.loads(saved);stripped.pop("native_scope_sha256")
            _save(root/"workspace.json",stripped)
            with self.assertRaises(WorkspaceError):Workspace(root,None,None)
            (root/"workspace.json").write_bytes(saved)

            # A coherently rehashed raw group in the committed Workspace still
            # cannot change the independently sealed original checkpoint.
            from knowledge_engine.collaborative import _save
            changed=json.loads(saved)
            group=changed["revisions"][key]["occurrence_final"]["private"]["bundle"]["raw_provider_groups"][0]
            payload=json.loads(group["raw"]);payload["extra"]="tampered"
            group["raw"]=json.dumps(payload,ensure_ascii=False)
            group["sha256"]=sha256(group["raw"].encode()).hexdigest()
            _save(root/"workspace.json",changed)
            with self.open_fixture(root) as (w,_,_,_):
                with self.assertRaises(WorkspaceError):w.native_fixture_candidates(who)

    def test_native_tampered_projection_and_revocation_withheld_without_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from knowledge_engine.collaborative import _save,canonical_sha256
        from knowledge_engine.occurrence_compatibility import project_native_fixture
        with TemporaryDirectory() as scratch:
            root=Path(scratch).resolve()
            with self.open_fixture(root) as (w,cp,capture,pages):
                self.stock_fixture(root,cp,capture,pages)
                with patch.object(w,"_commit_occurrence_final",return_value="withheld"):
                    self.assertEqual(w.stage_native_fixture(capture),"withheld")
                pristine=(root/"workspace.json").read_bytes()
                body=json.loads(pristine);key=w._native_key
                bundle=body["revisions"][key]["occurrence_final"]["data"]["private"]["bundle"]
                bad=deepcopy(bundle);bad["rows"][0]["revision"]=pages[1]["revision_id"]
                with self.assertRaises(ValueError):
                    project_native_fixture(bad,[r["engine"] for r in bundle["rows"]],bundle["binding"],pages)
                frame=body["revisions"][key]["occurrence_final"]
                next(iter(frame["data"]["candidates"].values()))["evidence"]["attribution"]="changed"
                frame["sha256"]=canonical_sha256(frame["data"])
                _save(root/"workspace.json",body)
            with self.open_fixture(root) as (w,_,_,_):
                self.assertEqual(w.resume_native_fixture(),"withheld")
                self.assertEqual(json.loads((root/"workspace.json").read_bytes())["revisions"][key]["candidates"],{})
            # Restore exact prior *synthetic* bytes for independent revocation control.
            (root/"workspace.json").write_bytes(pristine)
            denied=False
            def mutate(value):
                if denied:value["binding"]["enrollmentRevision"]+=1
            with self.open_fixture(root,mutate=mutate) as (w,_,_,_):
                denied=True
                self.assertEqual(w.resume_native_fixture(),"withheld")
                self.assertEqual((root/"workspace.json").read_bytes(),pristine)
            with self.open_fixture(root) as (w,_,_,_):
                self.assertEqual(w.resume_native_fixture(),"incomplete")
