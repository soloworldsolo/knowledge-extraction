import unittest
from service import discover, locate, valid_relation

class Tests(unittest.TestCase):
    def test_spans(self):
        self.assertEqual(locate("a\n b","a b")["quote"],"a\n b")
        self.assertIsNone(locate("x x","x"))
        self.assertEqual(locate("x x","x",(2,3))["start"],2)
        self.assertIsNone(locate("abc","invented"))
    def test_domain_independence_and_graph(self):
        def extract(source,guidance):
            return [{"class":"event","text":source,"attributes":{},"interval":None},
                    {"class":"event","text":"invented","attributes":{},"interval":None}]
        def propose(rows,guidance):
            return [{"subject":"Acme","predicate":"SUPPLIES","object":"widgets",
                     "scope":"explicit_statement","evidence_ids":[rows[0]["id"]]},
                    {"subject":"Acme","predicate":"SUPPLIES","object":"invented",
                     "scope":"explicit_statement","evidence_ids":[rows[0]["id"]]}]
        result=discover(["Acme supplies widgets."],extractor=extract,proposer=propose)
        self.assertEqual(result["summary"]["source_matched"],1)
        self.assertEqual(len(result["relationships"]),1)
        self.assertEqual(len(result["rejected"]),1)
        self.assertEqual(result["summary"]["accepted_facts"],0)
        ids={n["id"] for n in result["graph"]["nodes"]}
        self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in result["graph"]["edges"]))
    def test_scope_and_evidence(self):
        evidence={"a":{"quote":"Acme supplies widgets"}}
        r=dict(subject="Acme",predicate="SUPPLIES",object="widgets",scope="unresolved",evidence_ids=["a"])
        self.assertTrue(valid_relation(r,evidence))
        self.assertFalse(valid_relation(dict(r,evidence_ids=["unknown"]),evidence))
        self.assertFalse(valid_relation(dict(r,object="Acme"),evidence))
    def test_empty(self):
        with self.assertRaises(ValueError):
            discover([" "])
if __name__=="__main__":
    unittest.main()
