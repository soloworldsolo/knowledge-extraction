"""Synthetic adapter-only tests. No gold files, provider or service."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest import TestCase
from uuid import UUID

from test_private_canonical_evidence import fixture
from knowledge_engine.private_canonical_evidence import verify_projection
from knowledge_engine.pipeline import raw_candidate_id
from knowledge_engine.canonical_benchmark_adapter import adapt_raw_result


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(raw):
    return sha256(raw).hexdigest()


def prepared(texts=("Aéதமிழ்", "Page two")):
    packet, pub = fixture(texts)
    projection = verify_projection(packet, publication_before=pub, publication_after=deepcopy(pub))
    page=projection.pages[0]
    row={"candidate_id":"","document_id":projection.document_id,
         "revision_id":page.revision_id,"page_number":1,"text_sha256":page.text_sha256,
         "pass":"A","exact_quote":"éத","extracted_statement":"éத","char_start":1,"char_end":3,
         "validation_status":"verified","anchor_status":"exact_unique_text",
         "attribution":"synthetic speaker","page_extraction_status":"extracted_unverified"}
    row["candidate_id"] = raw_candidate_id(row)
    rows = [row, deepcopy(row), {**row, "validation_status":"quarantined"}, {**row, "page_extraction_status":"partial"}]
    return projection, rows


def receipt_for(projection, raw):
    return {"schema":"KE_RAW_PRECONSOLIDATION_V2", "status":"COMPLETED",
            "capture_stage":"before_any_dedup_or_eligibility_filter", "arm":"semantic-only",
            "source":{k:getattr(projection,k) for k in ("case_id","document_id","index_job_id","source_sha256",
                "native_packet_sha256","snapshot_sha256","route_generation","receipt_sha256","selection_sha256","point_set_sha256","point_count")},
            "raw_candidate_count":len(raw), "candidate_artifact_sha256":digest(encode(raw)),
            "measurements":{"wall_seconds":1.5,"peak_rss_bytes":1234}, "abstentions":[]}


def adapt(projection, rows, receipt=None):
    raw=encode(rows); run=encode(receipt_for(projection,rows) if receipt is None else receipt)
    return adapt_raw_result(projection,candidates_bytes=raw,candidates_sha256=digest(raw),
                            run_receipt_bytes=run,run_receipt_sha256=digest(run))


class CanonicalBenchmarkAdapterTests(TestCase):
    def test_raw_duplicates_and_quarantine_preserved_as_distinct_scoring_occurrences(self):
        p,rows=prepared()
        prior=deepcopy(rows)
        inputs=adapt(p,rows)
        result=inputs.result
        self.assertEqual(len(result["claims"]), len(rows))
        ids=[r["id"] for r in result["claims"]]
        self.assertEqual(len(set(ids)),4)
        self.assertTrue(all(UUID(i).version==5 for i in ids))
        self.assertEqual(result["claims"][0]["evidence"],result["claims"][1]["evidence"])
        self.assertEqual(result["claims"][0]["evidence"],[{"start_utf8":1,"end_utf8":6,
                                                            "quote_sha256":digest("éத".encode())}])
        self.assertEqual(result["claims"][2]["evidence"],[])
        self.assertEqual(result["claims"][3]["evidence"],[])
        self.assertEqual(inputs.mapping[0]["source_attribution_sha256"],inputs.mapping[1]["source_attribution_sha256"])
        self.assertIsNone(inputs.mapping[3]["source_attribution_sha256"])
        self.assertEqual(inputs.mapping[0]["source_status"],"EXACT_ANCHOR_NOT_ELIGIBILITY_ATTESTED")
        self.assertEqual(result,adapt(p,rows).result)
        self.assertEqual(rows,prior)
        self.assertEqual(inputs.page_text,"Aéதமிழ்\x0cPage two\x0c".encode())
        self.assertEqual(inputs.revisions["1"]["id"],p.pages[0].revision_id)
        self.assertNotIn("தமிழ்",repr(inputs))

    def test_stale_or_incomplete_measurement_receipts_rejected(self):
        p,rows=prepared()
        base=receipt_for(p,rows)
        for changes in ({"status":"NOT_RUN"},{"status":"FAILED"},{"arm":"unknown"},
                        {"capture_stage":"after_chunk_deduplication"},
                        {"raw_candidate_count":1},{"candidate_artifact_sha256":"9"*64},
                        {"source":{**base["source"],"receipt_sha256":"9"*64}},
                        {"measurements":{"wall_seconds":0,"peak_rss_bytes":1}},
                        {"measurements":{"wall_seconds":1,"peak_rss_bytes":True}},
                        {"abstentions":["same","same"]}):
            with self.subTest(change=changes), self.assertRaises(ValueError):
                adapt(p,rows,{**base,**changes})
        raw=encode(rows)
        run=encode(base)
        with self.assertRaises(ValueError):
            adapt_raw_result(p,candidates_bytes=raw,candidates_sha256="0"*64,
                             run_receipt_bytes=run,run_receipt_sha256=digest(run))
        with self.assertRaises(ValueError):
            adapt_raw_result(p,candidates_bytes=raw,candidates_sha256=digest(raw),
                             run_receipt_bytes=run,run_receipt_sha256="0"*64)

    def test_receipt_requires_exact_current_integer_point_count_and_v2(self):
        p, rows = prepared()
        base = receipt_for(p, rows)
        packet, publication = fixture()
        other_publication = {**publication, "pointCount": p.point_count + 1}
        changed = verify_projection(packet, publication_before=other_publication,
                                    publication_after=deepcopy(other_publication))
        # Identical pages, raw candidate bytes and other scope pins do not
        # make a previous measured receipt valid against changed metadata.
        self.assertEqual(p.pages, changed.pages)
        with self.assertRaises(ValueError):
            adapt(changed, rows, base)
        self.assertTrue(adapt(changed, rows).result["claims"][0]["evidence"])
        legacy = deepcopy(base)
        del legacy["source"]["point_count"]
        for receipt in (legacy, {**legacy, "schema": "KE_RAW_PRECONSOLIDATION_V1"},
                        {**base, "schema": "KE_RAW_PRECONSOLIDATION_V1"},
                        {**base, "source": {**base["source"], "point_count": float(p.point_count)}},
                        {**base, "source": {**base["source"], "point_count": str(p.point_count)}}):
            with self.subTest(receipt=receipt["schema"]), self.assertRaises(ValueError):
                adapt(p, rows, receipt)

    def test_one_point_count_rejects_boolean_substitution(self):
        p, rows = prepared(("Aéதமிழ்",))
        base = receipt_for(p, rows)
        self.assertEqual(p.point_count, 1)
        with self.assertRaises(ValueError):
            adapt(p, rows, {**base, "source": {**base["source"], "point_count": True}})
        self.assertTrue(adapt(p, rows).result["claims"][0]["evidence"])

    def test_reused_candidate_id_with_modified_attribution_is_counted_but_unbound(self):
        p, rows = prepared()
        altered = {**rows[0], "attribution": "another synthetic speaker"}
        inputs = adapt(p, [rows[0], altered])
        self.assertEqual(len(inputs.result["claims"]), 2)
        self.assertTrue(inputs.result["claims"][0]["evidence"])
        self.assertEqual(inputs.result["claims"][1]["evidence"], [])
        self.assertIsNone(inputs.mapping[1]["source_attribution_sha256"])

    def test_invalid_occurrences_not_filtered_and_retrieval_scope_unchanged(self):
        p,rows=prepared()
        malformed={"candidate_id":"bad","page_number":True,"revision_id":"a"*64,
                   "extracted_statement":"synthetic", "attribution":"synthetic speaker"}
        inputs=adapt(p,[None,malformed,rows[0]])
        self.assertEqual(len(inputs.result["claims"]),3)
        self.assertEqual(inputs.result["claims"][0]["evidence"],[])
        self.assertEqual(inputs.result["claims"][1]["evidence"],[])
        self.assertTrue(inputs.result["claims"][2]["evidence"])
        self.assertEqual(inputs.result["document_sha256"],p.source_sha256)

    def test_oversized_or_formfeed_canonical_text_denied_not_truncated(self):
        p,rows=prepared()
        with self.assertRaises(ValueError):
            adapt(p,[rows[0]]*513)
        with self.assertRaises(ValueError):
            adapt(*prepared(("Aéதமிழ்\x0c",)))

    def test_zero_predictions_requires_explicit_complete_measured_receipt(self):
        p,_=prepared()
        self.assertEqual(adapt(p,[]).result["claims"],[])
        with self.assertRaises(ValueError):
            adapt(p,[],{**receipt_for(p,[]),"status":"NOT_RUN"})
