import unittest
from uuid import UUID
from score_grounded_extraction import candidate_digest, semantic
from score_grounded_extraction import matched, score, sha, verify_gold


class TestBenchmark(unittest.TestCase):
    def test_private_candidate_matching_does_not_count_wrong_attribution_or_revision(self):
        page="évidence".encode()
        anchor=dict(start=0,end=8,quote="évidence",quote_sha256=sha(page))
        gold=verify_gold(dict(source=dict(physical_pages=1),facts=[
            dict(id="a",physical_page=1,page_text_sha256=sha(page),evidence=[anchor],
                 expected_claim="one claim",attribution="court")]),[page])
        rev=str(UUID(int=100))
        claim=dict(claim="one claim",attribution="court",page=1,revision_id=rev,
                   evidence=[dict(start_utf8=0,end_utf8=len(page),quote_sha256=sha(page))])
        rows=[claim,claim,{**claim,"revision_id":"stale"},{**claim,"attribution":"witness"},
              {**claim,"claim":"one  claim"}]
        for n,row in enumerate(rows):
            rows[n]={**row,"id":str(UUID(int=n+1))}
        r=score(gold,[page],dict(document_sha256="fixture",arm="combined",claims=rows,
                abstentions=[],measurements=dict(wall_seconds=2,peak_rss_bytes=1000)),
                "fixture",{"1":dict(id=rev,text_sha256=sha(page))})
        self.assertEqual(r["strict"]["matches"],1)
        self.assertEqual(r["strict"]["duplicate_or_competing"],1)
        self.assertEqual(r["whitespace"]["duplicate_or_competing"],2)
        self.assertEqual(r["invalid_evidence"],1)

    def test_maximum_matching_does_not_reuse_claim(self):
        self.assertEqual(len(matched([["a","b"],["a"]])),2)

    def test_semantic_review_requires_exact_digest_attribution_and_one_to_one(self):
        first,second=str(UUID(int=1)),str(UUID(int=2))
        a,b={"id":first},{"id":second}
        anchor=(0,2,"digest")
        gold={"fact":(1,"gold","court",{anchor,(2,4,"other")})}
        good=dict(candidate_id=first,candidate_sha256=candidate_digest(a),gold_id="fact",decision="SUPPORTED")
        second_review=dict(candidate_id=second,candidate_sha256=candidate_digest(b),gold_id=None,decision="ABSTAIN")
        pins=("reference","result","revisions")
        review=dict(reviewer_id=str(UUID(int=3)), reference_sha256=pins[0],
                    result_sha256=pins[1],revisions_sha256=pins[2],decisions=[good,second_review])
        verified={first:(1,"court",{anchor}),second:(1,"court",{anchor})}
        metrics=semantic(gold,[a,b],verified,[],review,pins)
        self.assertEqual((metrics["anchors_covered"],metrics["reference_anchors"],metrics["fully_witnessed"]),(1,2,0))
        for decisions in ([{**good,"candidate_sha256":"wrong"},second_review],
                          [good,{**second_review,"gold_id":"fact","decision":"SUPPORTED"}]):
            with self.assertRaises(ValueError):
                semantic(gold,[a,b],verified,[],{**review,"decisions":decisions},pins)
        with self.assertRaises(ValueError):
            semantic(gold,[a,b],{**verified,first:(1,"party",{anchor})},[],review,pins)


    def test_rejects_duplicate_json_keys(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from score_grounded_extraction import load
        raw=b'{"x":1,"x":2}'
        with TemporaryDirectory() as root:
            p=Path(root)/"synthetic.json"
            p.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,"duplicate JSON key"):
                load(p,sha(raw))

    def test_rejects_noninteger_rss_nonfinite_wall_and_invalid_revision(self):
        r=dict(document_sha256="fixture",arm="combined",claims=[],abstentions=[],
               measurements=dict(wall_seconds=1,peak_rss_bytes=4))
        revisions={"1":dict(id=str(UUID(int=1)),text_sha256=sha(b"a"))}
        for measurements in (dict(wall_seconds=float("nan"),peak_rss_bytes=4),
                             dict(wall_seconds=1,peak_rss_bytes=4.5)):
            with self.assertRaises(ValueError):
                score({},[b"a"],{**r,"measurements":measurements},"fixture",revisions)
        with self.assertRaises(ValueError):
            score({},[b"a"],r,"fixture",{"1":{**revisions["1"],"id":"not-a-uuid"}})
