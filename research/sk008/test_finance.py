import unittest
import fitz
from native_finance import val, attest, contains, frame

class Fidelity(unittest.TestCase):
    def test_decimal_not_recreated(self):
        for old,new in [("0.00","0.00"),("1,20,000.10","120000.10"),
                        ("−720.0","-720.0"),("(1,000.000)","-1000.000")]:
            self.assertEqual(val(old),new)
        for bad in ("","-","(17","1,23,4.50","10 20","1.O0","1.00.5"):
            self.assertIsNone(val(bad))
    def test_physical_scope(self):
        qa=fitz.Rect(0,0,12,10)
        ok=[((0,0,0,0),"1",fitz.Rect(1,1,4,4),"F",True),
            ((0,0,0,1),"0",fitz.Rect(5,1,8,4),"F",True)]
        self.assertTrue(attest(qa,([],[],ok),"10")[2])
        cases=[(ok+[((0,0,0,2),"4",fitz.Rect(11,1,14,4),"F",True)],"cross_edge_or_untrusted_character"),
               ([ok[0],(ok[1][0],ok[1][1],ok[1][2],ok[1][3],False)],"cross_edge_or_untrusted_character"),
               ([ok[1],ok[0]],"non_monotonic_or_overlapping_glyphs")]
        for layers,why in cases:self.assertEqual(attest(qa,([],[],layers),"10")[3],why)
        near=ok+[((0,0,0,2),"4",fitz.Rect(13,1,16,4),"F",True)]
        self.assertTrue(attest(qa,([],[],near),"10")[2])
    def test_rotation_uses_pdf_transform(self):
        with fitz.open() as doc:
            p=doc.new_page(width=100,height=150)
            p.set_rotation(90)
            b=frame((10,20,30,50),p)
            self.assertEqual(tuple(b),(100,10,130,30))
            self.assertTrue(contains(p.rect,b))

from native_finance import assess,currency_in_header,sha,total_label

class Scope(unittest.TestCase):
    def specimen(self):
        with fitz.open() as d:
            p=d.new_page(width=650,height=280)
            p.insert_text((10,20),"Income And Expenditure Statement")
            p.insert_text((10,40),"Input Parameter: Financial Year : 2023-2024; Fund Name : Revenue Fund; From Date : 01/Apr/2023; To Date : 31/Mar/2024;")
            left=[10,95,230,410,600]
            top=[70,95,120,145,170,195]
            for x in left:p.draw_line((x,top[0]),(x,top[-1]))
            for y in top:p.draw_line((left[0],y),(left[-1],y))
            rows=[
                ("Code No","Description of items","Current Year Amount","Previous Year Amount"),
                ("1001","Fees","1,23,456.25","0.00"),
                ("2002","Costs","(1,000.75)",""),
                ("","Subtotal","122455.50","0.00"),
                ("","Unlabeled","11.00","12.00"),
            ]
            for i,row in enumerate(rows):
                for x,t in zip(left,row):
                    if t:p.insert_text((x+5,top[i]+15),t)
            return d.tobytes()

    def test_explicit_opt_in_and_currency_unknown(self):
        b=self.specimen()
        self.assertEqual(assess(b,sha(b),1)[0],[])
        rows,counters=assess(b,sha(b),1,literal_only=True)
        self.assertEqual(len(rows),5)
        self.assertEqual(sorted(x["original_literal"] for x in rows),
                         ["(1,000.75)","0.00","0.00","1,23,456.25","122455.50"])
        self.assertTrue(all(x["currency"] is None and not x["approved"] and not x["payment_assertion"]
                            and x["canonical_offsets"] is None for x in rows))
        self.assertEqual([x["normalized_decimal"] for x in rows if x["account_code"]=="2002"],["-1000.75"])
        self.assertTrue(any(x["row_kind"]=="subtotal" and x["account_code"] is None for x in rows))
        self.assertTrue(all(x["statement"]=="income_expenditure" for x in rows))
        self.assertEqual(counters["blank_amount_withheld"],1)
        with self.assertRaises(ValueError):assess(b,"0"*64,1,literal_only=True)

    def test_currency_qualifier_not_geographic(self):
        self.assertIsNone(currency_in_header("Current Year Amount, India"))
        self.assertIsNone(currency_in_header("Current Year Amount in lakhs"))
        self.assertEqual(currency_in_header("Current Year Amount (₹)"),"INR")
        self.assertEqual(currency_in_header("Previous Year Amount (INR)"),"INR")
        self.assertIsNone(currency_in_header("Previous Year Amount"))
        self.assertFalse(total_label("Amount due some person"))
