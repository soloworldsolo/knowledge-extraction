import unittest
from score_grounded_extraction import matched, score, sha, verify_gold


class TestBenchmark(unittest.TestCase):
    def test_private_candidate_matching_does_not_count_wrong_attribution_or_revision(self):
        page="évidence".encode()
        anchor=dict(start=0,end=8,quote="évidence",quote_sha256=sha(page))
        gold=verify_gold(dict(source=dict(physical_pages=1),facts=[
            dict(id="a",physical_page=1,page_text_sha256=sha(page),evidence=[anchor],
                 expected_claim="one claim",attribution="court")]),[page])
        claim=dict(claim="one claim",attribution="court",page=1,revision_id="rev",
                   evidence=[dict(start_utf8=0,end_utf8=len(page),quote_sha256=sha(page))])
        rows=[claim,claim,{**claim,"revision_id":"stale"},{**claim,"attribution":"witness"},
              {**claim,"claim":"one  claim"}]
        r=score(gold,[page],dict(document_sha256="fixture",arm="combined",claims=rows,
                abstentions=[],measurements=dict(wall_seconds=2,peak_rss_bytes=1000)),
                "fixture",{"1":dict(id="rev",text_sha256=sha(page))})
        self.assertEqual(r["strict"]["matches"],1)
        self.assertEqual(r["strict"]["duplicate_or_competing"],1)
        self.assertEqual(r["whitespace"]["duplicate_or_competing"],2)
        self.assertEqual(r["invalid_evidence"],1)

    def test_maximum_matching_does_not_reuse_claim(self):
        self.assertEqual(len(matched([["a","b"],["a"]])),2)
