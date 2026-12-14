import unittest

import fitz

from native_ink import Atom, OutlineWitness, identity_map
from structured_columns import extract
from test_inherited import specimen
from sk008_native_finance import sha


def atom(i, text, envelope, origin, ink=None, *, visible=True, line=0):
    return Atom((0,line,0,i),text,fitz.Rect(envelope),fitz.Point(origin),(0,line),i,
                fitz.Rect(ink) if ink else None,visible,(9,i,0,i) if ink else None)

def witness(*atoms):
    obj=OutlineWitness.__new__(OutlineWitness)
    obj.atoms=list(atoms)
    return obj

class Physical(unittest.TestCase):
    def test_neighboring_metric_exclusion_requires_contained_observed_ink(self):
        box=(0,10,20,20)
        a=atom(0,'1',(3,9.1,5,15),(3,14),(3.3,11,4.6,14))
        b=atom(1,'9',(8,4,10,11),(8,8),(8.3,5,9.6,9.5),line=1)
        self.assertEqual(witness(a,b).cell(box,"1"),[a])
        self.assertIsNone(witness(a,atom(1,'9',(8,4,10,11),(8,8),line=1)).cell(box,"1"))
        self.assertIsNone(witness(a,atom(1,'9',(8,4,10,11),(8,8),(8.3,5,9.6,11),line=1)).cell(box,"1"))
    def test_wrapped_header_is_required_to_have_two_distinct_valid_lines(self):
        a=atom(0,'A',(3,11,5,15),(3,14))
        b=atom(0,'B',(3,17,5,21),(3,20),line=1)
        self.assertEqual(witness(a,b).cell((0,10,20,22),"A\nB",rows=2),[a,b])
        self.assertIsNone(witness(a,b).cell((0,10,20,19),"A\nB",rows=2))
        self.assertIsNone(witness(a,b).cell((0,10,20,22),"AB",rows=2))
        self.assertIsNone(witness(a,atom(0,'B',(3,17,5,21),(3,20),line=1,visible=False)).cell((0,10,20,22),"A\nB",rows=2))
    def test_reject_unrelated_synthetic_display_characters(self):
        a=atom(0,'8',(3,11,5,15),(3,14))
        self.assertIsNone(witness(a).cell((0,10,20,18),"3"))
        self.assertIsNone(witness(atom(0,'8',(3,11,5,15),(3,14),visible=False)).cell((0,10,20,18),"8"))
    def test_missing_encoding_does_not_invent_embedded_outline(self):
        d=fitz.open(stream=specimen(),filetype="pdf")
        p=d[0]
        for x in p.get_fonts():
            self.assertEqual(identity_map(d,x[0]),{})

class Semantic(unittest.TestCase):
    def doc(self):
        with fitz.open() as d:
            p=d.new_page(width=750,height=340)
            p.insert_text((35,30),"FABLE MUNICIPALITY")
            p.insert_text((35,50),"Income And Expenditure Statement")
            p.insert_text((35,70),"Financial Year : 2028-2029; Fund Name : Revenue Fund; From Date : 01/Apr/2028; To Date : 31/Mar/2029;")
            p.insert_text((35,90),"Printed Date : 2030-05-01 09:00")
            p.insert_text((35,315),"Page 1 of 1")
            x=[35,125,325,405,550,690]; yy=[125,155,185,215,245,275,305]
            for v in x:p.draw_line((v,125),(v,305))
            for y in yy:p.draw_line((35,y),(690,y))
            rows=[
                ("Code No","Description of items","Schedule No.","Current Year Amount (INR)","Previous Year Amount (INR)"),
                ("","Income","","",""),
                ("110","Entry","I-1","15.00","12.00"),
                ("","Total","","15.00","12.00"),
                ("","Gross Deficit of Expenditure over Income","","2.00","1.00"),
                ("","Junk amount","","1.00","0.00"),
            ]
            for i,r in enumerate(rows):
                for j,v in enumerate(r):
                    if v:p.insert_text((x[j]+5,yy[i]+14),v,fontsize=8)
            return d.tobytes()
    def test_schedule_is_separate_and_summary_is_an_independent_arm(self):
        b=self.doc()
        c,diag=extract(b,sha(b),1)
        d,diag2=extract(b,sha(b),1,summaries=True)
        self.assertEqual(len(c),2)
        self.assertEqual(len(d),6)
        self.assertEqual({k['row_kind'] for k in d},{'account','deficit','subtotal'})
        self.assertTrue(all(k['schedule_header_printed'] for k in d))
        self.assertTrue(all(not k['approved'] and not k['payment_assertion'] for k in d))
        self.assertEqual(len({p['original_literal'] for p in d if p['row_kind']=='subtotal'}),2)
    def test_source_pin(self):
        b=self.doc()
        with self.assertRaises(ValueError):extract(b,"f"*64,1,summaries=True)

if __name__=="__main__":unittest.main()
