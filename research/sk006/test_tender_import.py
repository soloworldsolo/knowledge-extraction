import unittest
from tender_import import validate
GOOD=b"""<html><body><table><tr><td>Tender ID :</td><td>2099_DEMO_700001_1</td></tr>
<tr><td>Tender Reference Number</td><td>A</td></tr></table>
<h3>Work Item Details</h3><h3>Critical Dates</h3></body></html>"""
DEFAULT=dict(final_url="https://tntenders.gov.in/nicgep/app?page=FrontEndViewTender",
             expected_id="2099_DEMO_700001_1",captured_at="2026-12-14T07:25:25+05:30",
             http_status=200,content_type="text/html; charset=UTF-8",capture_method="raw_response_body")
class Tests(unittest.TestCase):
    def test_candidate(self):
        r=validate(GOOD,**DEFAULT)
        self.assertEqual(len(r["sha256"]),64)
        self.assertFalse(r["approved"])
        self.assertEqual(r["captured_at_utc"],"2026-12-14T01:55:25+00:00")
    def test_scope(self):
        for patch in (dict(http_status=403),dict(capture_method="rendered_dom"),dict(content_type="application/json"),
                      dict(captured_at="2026-01-01"),dict(expected_id="2099_DEMO_700002_1"),
                      dict(final_url="https://tntenders.gov.in/#/TenderInfoDetails"),
                      dict(final_url="https://tntenders.gov.in.invalid/nicgep/app?page=FrontEndViewTender")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):validate(GOOD,**(DEFAULT|patch))
    def test_incomplete_or_unrelated(self):
        for x in (GOOD[:-10],GOOD.replace(b"Critical Dates",b"Other"),
                 GOOD.replace(b"</body>",b"Session expired</body>"),GOOD.replace(b"</table>",b"<tr><td>Tender ID</td><td>2099_DEMO_700001_1</td></tr></table>")):
            with self.assertRaises(ValueError):validate(x,**DEFAULT)
