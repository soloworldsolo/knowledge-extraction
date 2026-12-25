"""Model-free #196 regression; no import of provider, worker, HTTP server or credentials."""
import importlib.util
import json
from pathlib import Path
import unittest
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("export_ke_contracts",ROOT/"tools/export_ke_contracts.py")
M=importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

class ContractControls(unittest.TestCase):
    def setUp(self):
        self.raw=M.read(M.SPEC);self.spec=M.parse(self.raw);self.tool=M.read(ROOT/"tools/export_ke_contracts.py")
    def build(self,s=None):
        return M.produce(self.spec if s is None else s,self.raw,self.tool)
    def test_deterministic_exact_golden_and_source_pins(self):
        first=M.export();second=M.export()
        self.assertEqual(first,second)
        self.assertEqual(set(first),{p.name for p in M.OUT.iterdir()})
        for name,raw in first.items():self.assertEqual(raw,M.read(M.OUT/name))
    def test_exact_active_and_read_only_http_roster(self):
        files=self.build();active=json.loads(files["openapi-active-source.json"]);read=json.loads(files["openapi-read-only.json"])
        self.assertEqual(sum(len(p) for p in active["paths"].values()),12)
        self.assertEqual(set(read["paths"]),{"/health"})
        self.assertEqual(set(read["components"]["securitySchemes"]),set())
        self.assertEqual(read["paths"]["/health"]["get"]["security"],[])
        self.assertNotIn("/docs",active["paths"])
        for path,methods in active["paths"].items():
            for method,row in methods.items():
                self.assertEqual(row["operationId"],M.stable_id(method.upper(),path))
        self.assertEqual(active["paths"]["/v1/workspace/guarded-receipt-lifecycle"]["post"]["security"],[{"lifecycleKey":[]}])
        self.assertEqual(active["paths"]["/v1/admin/audit"]["get"]["x-swi-access"],"ADMIN")
        self.assertFalse(active["x-swi-executeAllowed"])
    def test_non_http_schema_and_authority_limitation(self):
        files=self.build();schemes=json.loads(files["non-http.schema.json"]);defs=schemes["$defs"]
        self.assertEqual(defs["CanonicalPublication"]["properties"]["pointCount"]["maximum"],512)
        self.assertEqual(defs["CanonicalPacket"]["properties"]["pages"]["maxItems"],32)
        self.assertEqual(defs["CanonicalCandidateSource"]["properties"]["physical_page"]["maximum"],32)
        self.assertEqual(defs["CanonicalAssociation"]["properties"]["schema"]["const"],"KE_CANONICAL_CANDIDATE_SOURCE_V2")
        self.assertEqual(defs["CollaborativeTimeout"]["maximum"],120)
        self.assertEqual(defs["StandaloneTimeout"]["maximum"],600)
        self.assertEqual(defs["BenchmarkRawReceipt"]["properties"]["schema"]["const"],"KE_RAW_PRECONSOLIDATION_V2")
        self.assertFalse(schemes["x-swi-executeAllowed"])
        inv=json.loads(files["inventory.json"])
        self.assertTrue(all("method" not in row for row in inv["nonHttp"]))
        self.assertTrue(all(row["qualification"]=="SOURCE_ONLY_RUNTIME_HOLD" for row in inv["http"]+inv["nonHttp"]))
        self.assertTrue(any(row["schemaStatus"]=="PARTIAL_HOLD" for row in inv["nonHttp"]))
    def test_duplicate_route_and_external_or_unresolved_ref_rejected(self):
        for changed in ("duplicate","external","unresolved"):
            s=deepcopy(self.spec)
            if changed=="duplicate": s["http"].append(s["http"][0])
            else: s["schemas"]["IdentityLinkRequest"]["properties"]["left"]["$ref"]="https://invalid.example/schema" if changed=="external" else "#/$defs/missing"
            with self.subTest(changed=changed),self.assertRaises(ValueError): self.build(s)
    def test_source_pin_and_route_omission_fail(self):
        s=deepcopy(self.spec);s["sourcePins"]["src/knowledge_engine/collaborative_http.py"]="0"*40
        with self.assertRaises(ValueError):M.check_inputs(ROOT,s)
        s=deepcopy(self.spec);s["http"].pop()
        with self.assertRaises(ValueError):M.check_inputs(ROOT,s)
        s=deepcopy(self.spec);s["http"][0]["method"]="POST"
        with self.assertRaises(ValueError):M.check_inputs(ROOT,s)
    def test_manifest_exact_digests_and_separate_held_artifacts(self):
        out=self.build();manifest=json.loads(out["manifest.json"])
        for file,pin in manifest["artifacts"].items():self.assertEqual(M.digest(out[file]),pin)
        self.assertEqual(len(manifest["entries"]),3)
        self.assertTrue(all(x["qualification"]=="SOURCE_ONLY_RUNTIME_HOLD" for x in manifest["entries"]))
        self.assertTrue(all(x["inventorySha256"]==M.digest(out["inventory.json"]) for x in manifest["entries"]))
    def test_duplicate_json_key_denied(self):
        with self.assertRaises(ValueError):M.parse(b'{"a":1,"a":2}')

if __name__=="__main__":unittest.main(verbosity=2)
