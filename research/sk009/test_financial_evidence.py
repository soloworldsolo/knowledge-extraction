import unittest
from types import SimpleNamespace as N
import fitz
from financial_evidence import sha, try_page, summary_role

def specimen(*, change=None):
    with fitz.open() as d:
        for i in range(2):
            p=d.new_page(width=750,height=350)
            x=[35,135,355,500,680]
            if i==1 and change=="geometry":x[3]+=16
            p.insert_text((35,30),"FABLE MUNICIPALITY")
            p.insert_text((35,50),"Income And Expenditure Statement")
            year="2029-2030" if i and change=="year" else "2028-2029"
            fund="Other Fund" if i and change=="fund" else "Revenue Fund"
            p.insert_text((35,70),f"Financial Year : {year}; Fund Name : {fund}; From Date : 01/Apr/2028; To Date : 31/Mar/2029;")
            stamp="2030-05-01 09:01" if i and change=="timestamp" else "2030-05-01 09:00"
            p.insert_text((35,90),f"Printed Date : {stamp}")
            p.insert_text((35,315),f"Page {3 if i and change=='pagination' else i+1} of 3")
            r=[("Code No","Description of items","Current Year Amount (INR)","Previous Year Amount (INR)"),
               ("","Income","",""),("1234001","Entry","-12.00","0.00")] if not i else [
               ("1234003" if change!="hierarchy" else "2134001","Entry","5.40","4.30"),
               ("","Total","-1000.25","1.00"),("","Gross Deficit of Expenditure over Income","7.75","0.00")]
            top=[125+30*i for i in range(len(r)+1)]
            for t in top:p.draw_line((x[0],t),(x[-1],t))
            for j in x:p.draw_line((j,top[0]),(j,top[-1]))
            for j,row in enumerate(r):
                for k,v in enumerate(row):
                    if v:p.insert_text((x[k]+4,top[j]+16),v,fontsize=8)
        return d.tobytes()

class Rules(unittest.TestCase):
    def test_supported_continuity_and_distinct_result_scope(self):
        b=specimen()
        out,diag=try_page(b,sha(b),2,literal_only=True)
        self.assertEqual(diag["continuation_header"],1)
        self.assertEqual({x["row_kind"] for x in out},{"account","subtotal","deficit"})
        self.assertEqual(len(out),6)
        self.assertEqual({x["summary_scope"] for x in out if x["row_kind"]=="subtotal"},{"income"})
        self.assertIn("-1000.25",[x["original_literal"] for x in out])  # no arithmetic rewrite
        self.assertTrue(all(x["revision"]==sha(b) and x["physical_page"]==2 and x["currency"]=="INR" for x in out))
        self.assertTrue(all(not x["approved"] and not x["payment_assertion"] for x in out))
    def test_adversarial_continuation_abstains(self):
        for change in ("geometry","year","fund","timestamp","pagination","hierarchy"):
            with self.subTest(change=change):
                b=specimen(change=change);out,diag=try_page(b,sha(b),2,literal_only=True)
                self.assertEqual(out,[])
                self.assertTrue(diag.get("abstention"))
    def test_source_revision(self):
        b=specimen()
        with self.assertRaises(ValueError):try_page(b,"0"*64,2)
    def test_roles_are_not_collapsed(self):
        for label,typ in (("Grand Total","grand_total"),("Opening Balance","opening_balance"),("Closing Balance","closing_balance"),("Carried Forward","carried_forward"),("3109002-Gross Surplus of Income over Expenditure","surplus")):
            with self.subTest(label=label): self.assertEqual(summary_role(label,"income_expenditure","income")[0],typ)
        self.assertIsNone(summary_role("Total","income_expenditure",None)[0])
        self.assertIsNone(summary_role("Total Liabilities","balance_sheet","assets")[0])
        self.assertIsNone(summary_role("Deficit","balance_sheet","liabilities")[0])

if __name__=="__main__":unittest.main()
