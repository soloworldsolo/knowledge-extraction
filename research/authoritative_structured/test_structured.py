"""Synthetic holdouts authored separately from the engine; no public tender payloads."""
import unittest
from dataclasses import replace
from engine import digest,extract_html,Page,CellWitness,review_pdf_fields,voucher_identity,arithmetic_difference,scalar
from registry import REGISTRY,PROCUREMENT,BANK,LAND

RECORD="2099_DEMO_420001_1"
URL="https://tntenders.gov.in/nicgep/app?page=FrontEndViewTender"
def rows(*cells):
    return "".join(f"<tr><td>{key}</td><td>{value}</td></tr>" for key,value in cells)
def body(*cells,rid=RECORD,extra=""):
    return ("<html><table>"+rows(("Tender ID",rid),*cells)+extra+"</table></html>").encode()
def run(blob,**kw):
    return extract_html(PROCUREMENT,blob,**(dict(url=URL,expected_sha256=digest(blob),expected_record=RECORD,verified_detail_tables={(0,0)})|kw))
def f(r,k):
    return r["fields"][k]

class TestProcurement(unittest.TestCase):
    def test_01_wrong_identity(self):
        self.assertEqual(run(body(rid=RECORD[:-1]+"2"))["fields"],{})
    def test_02_session_page(self):
        self.assertEqual(run(b"<html>session expired</html>")["fields"],{})
    def test_03_nested_literal_and_distinct_amounts(self):
        r=run(body(("Tender Value in ₹","14,72,003.25"),("EMD Amount in ₹","14,720.03"),
                   ("Remarks","<span>14,720.03</span>")))
        self.assertEqual((f(r,"tender_value")["normalized"],f(r,"emd")["normalized"]),("1472003.25","14720.03"))
        self.assertEqual(f(r,"emd")["original_literal"],"14,720.03")
        self.assertNotEqual(f(r,"emd")["locator"]["path"],f(r,"tender_value")["locator"]["path"])
    def test_04_exact_repeat_withheld(self):
        self.assertEqual(f(run(body(*[("EMD Amount in ₹","14,720.03")]*2)),"emd")["value_state"],"conflict")
    def test_05_conflicting_emd_withheld(self):
        self.assertEqual(f(run(body(("EMD Amount in ₹","14,720.03"),("EMD Amount in ₹","19,430.00"))),"emd")["value_state"],"conflict")
    def test_06_revisions_not_overwritten_or_linked(self):
        a,b=[run(body(("EMD Amount in ₹",n))) for n in ("14,720.03","19,430.00")]
        self.assertNotEqual(f(a,"emd")["revision"],f(b,"emd")["revision"])
        self.assertEqual([a["automatic_associations"],b["automatic_associations"]],[[],[]])
    def test_07_corrigendum_not_new_value(self):
        r=run(body(("Latest Corrigendum","EMD Details; type Other")))
        self.assertEqual(f(r,"emd")["value_state"],"absent")
    def test_08_highest_not_award(self):
        self.assertEqual(run(body(("Highest bidder","Example A"),("Award","Example B")))["automatic_associations"],[])
    def test_09_zero(self):
        self.assertEqual(f(run(body(("Tender Fee in ₹","0.00"))),"tender_fee")["normalized"],"0.00")
        self.assertEqual(f(run(body(("Tender Fee in ₹","0.00"))),"tender_fee")["value_state"],"zero")
    def test_10_na_and_blank(self):
        r=run(body(("EMD Percentage","NA"),("Minimum Direct EMD Payment in ₹"," ")))
        self.assertEqual((f(r,"emd_percent")["value_state"],f(r,"minimum_direct_emd")["value_state"]),("na","blank"))
    def test_11_absent_redacted_invalid(self):
        r=run(body(("Tender Fee in ₹","[REDACTED]"),("EMD Amount in ₹","1,23,4.50")))
        self.assertEqual([f(r,k)["value_state"] for k in ("tender_value","tender_fee","emd")],["absent","redacted","invalid"])
        self.assertIsNone(f(r,"emd")["normalized"])
    def test_12_dates_never_from_banner(self):
        r=run(body(("Header date","09-Aug-2099"),("Published Date","04-Aug-2099 03:00 PM"),
                   ("Bid Opening Date","19-Aug-2099 10:30 AM"),("Bid Submission Start Date","04-Aug-2099 03:00 PM")))
        expected=["2099-08-04 15:00:00","2099-08-19 10:30:00","2099-08-04 15:00:00"]
        self.assertEqual([f(r,k)["normalized"] for k in ("publication","opening","submission_start")],expected)
    def test_digest_url_and_hidden(self):
        x=body(extra='<tr><td>EMD Amount in ₹</td><td hidden>123</td></tr>')
        self.assertEqual(run(x,url="https://tntenders.gov.in.example.com/nicgep/app")["fields"],{})
        self.assertEqual(run(x,expected_sha256="0"*64)["fields"],{})
        self.assertEqual(f(run(x),"emd")["value_state"],"absent")
        self.assertEqual(run(x,verified_detail_tables=set())["fields"],{})
        nested="<tr><td colspan='2'><table>"+rows(("EMD Amount in ₹","740"))+"</table></td></tr>"
        self.assertEqual(f(run(body(extra=nested)),"emd")["value_state"],"absent")

class TestPDF(unittest.TestCase):
    def setUp(self):
        self.text="₹25.25|₹25.25|0.02.30"
        self.page=Page("fictional", "b"*64,"R1",9,digest(self.text.encode()),self.text,"complete",True)
        self.a=CellWitness("b"*64,"R1",9,self.page.text_sha256,BANK.key,BANK.version,"receipt-5","receipts/5",
                           0,6,"₹25.25","fixture attestation",scope_verified=True)
    def test_equal_on_both_halves_not_joined(self):
        b=replace(self.a,record="payment-5",location="payments/11",start=7,end=13)
        out=review_pdf_fields(BANK,self.page,[self.a,b])
        self.assertEqual([r["field"] for r in out],["receipt_bank_amount","payment_bank_amount"])
        self.assertTrue(all(not r["approved"] and r["normalized"]=="25.25" for r in out))
    def test_merged_stale_redacted_wrong_page_wrong_literal(self):
        for changes in (dict(merged=True),dict(version="old"),dict(revision="old"),dict(redacted=True),
                        dict(physical_page=8),dict(literal="₹26.25"),dict(scope_verified=False),
                        dict(cell_state="blank"),dict(source_sha256="c"*64)):
            self.assertEqual(review_pdf_fields(BANK,self.page,[replace(self.a,**changes)]),[])
    def test_partial_and_duplicates_held(self):
        self.assertEqual(review_pdf_fields(BANK,replace(self.page,extraction_status="partial"),[self.a]),[])
        self.assertEqual(review_pdf_fields(BANK,self.page,[self.a,self.a]),[])
    def test_extent_literal_and_wrong_scope(self):
        w=replace(self.a,schema=LAND.key,location="row/4",literal="0.02.30",start=14,end=21)
        self.assertEqual(review_pdf_fields(LAND,self.page,[w])[0]["original_literal"],"0.02.30")
        self.assertEqual(review_pdf_fields(LAND,self.page,[replace(w,location="row/7",record="")]),[])
    def test_financial_identity_and_decimal(self):
        def key(y):return voucher_identity(authority="C1",year=y,voucher_type="BPV",fund="F1",account="A1",number="0007")
        self.assertNotEqual(key("2024-25"),key("2025-26"))
        self.assertIsNone(key("2024-27"))
        self.assertEqual(arithmetic_difference("1,20,000.10","1,19,999.99")["difference"],"0.11")
        self.assertFalse(arithmetic_difference("10","10")["payment_asserted"])
        self.assertIsNone(arithmetic_difference("NA","0"))
        self.assertEqual(scalar("0.02.30","extent_literal")[1],"0.02.30")

if __name__=="__main__":unittest.main()
