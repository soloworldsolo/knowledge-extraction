import unittest
import fitz
from native_amounts import val, attest, contains, frame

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
