"""Cross-language golden plus stock native checkpoint request controls."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from knowledge_engine import pipeline
from knowledge_engine.evidence_wire import EvidenceError, canonical_sha256
from knowledge_engine.native_extraction_configuration import (
    derive_native_config, require_native_config, CHECKPOINT_SCHEMA,
)
from knowledge_engine.durable_extraction import DurableExtraction


def material():
    return {"model": "gemma-example:fixture", "modelOrigin": "http://127.0.0.1:11434",
            "packetOrigin": "https://127.0.0.1:18445", "modelManifestSha256": "a"*64,
            "modelRuntimeSha256": "b"*64, "parserSha256": "c"*64,
            "runtimeClosureSha256": "d"*64, "timeoutSeconds": 90,
            "passAMaxOutputTokens": 768, "passBMaxOutputTokens": 1536}


class NativeConfigTests(unittest.TestCase):
    def test_cross_language_golden(self):
        config = derive_native_config(material())
        digest = "c498ed1a4fd4e4e5eaf1e741d894ba109a0f5bb1b895a1e46ddf9ff1d81ed662"
        self.assertEqual(len(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()), 931)
        self.assertEqual(canonical_sha256(config), digest)
        self.assertEqual(require_native_config(config, expected_sha256=digest), config)
        for field in material():
            changed = dict(config)
            v = config[field]
            changed[field] = v + 1 if type(v) is int else v[:-1] + ("e" if v[-1] != "e" else "f")
            with self.subTest(field=field), self.assertRaises(EvidenceError):
                require_native_config(changed, expected_sha256=digest)
        for changed in (dict(config, pageLimit=64), dict(config, pageLimit=True),
                        dict(config, temperatureMilli=False), dict(config, think=0),
                        dict(config, extra=True)):
            with self.assertRaises(EvidenceError):
                require_native_config(changed, expected_sha256=canonical_sha256(changed))

    def test_bad_material(self):
        for key,value in [
            ("model", "https://remote.example"), ("model", "gemma model"),
            ("modelOrigin", "http://localhost:11434"), ("packetOrigin", "http://127.0.0.1:18445"),
            ("modelOrigin", "http://127.0.0.1:00000"), ("packetOrigin", "https://127.0.0.1:18445/"),
            ("modelOrigin", "https://127.0.0.1:18445"), ("timeoutSeconds", True),
            ("passAMaxOutputTokens", 1025), ("passBMaxOutputTokens", 4097),
            ("modelManifestSha256", "A"*64),
        ]:
            with self.subTest(field=key), self.assertRaises(EvidenceError):
                derive_native_config(dict(material(), **{key:value}))

    def test_stock_native_caps_and_length_withhold(self):
        from importlib.util import find_spec
        if find_spec("langextract") is None or find_spec("requests") is None:
            self.skipTest("existing optional LangExtract and requests required")
        import requests
        m = dict(material(), parserSha256=sha256(Path(pipeline.__file__).read_bytes()).hexdigest())
        config = derive_native_config(m)
        binding = {"schema": CHECKPOINT_SCHEMA, "model": config["model"],
                   "nativeExtractionConfig": config,
                   "job_binding": {"extractionConfigSha256": canonical_sha256(config)}}
        text = "The committee approved the lease."
        page = dict(document_id="test-doc", revision_id="test-revision", page_number=1,
                    physical_page=1, text=text, extraction_status="extracted_unverified",
                    text_sha256=sha256(text.encode()).hexdigest())
        calls = []
        reason = ["stop"]
        def post(*args, **kwargs):
            calls.append(kwargs["json"])
            body = json.dumps({"response": json.dumps({"extractions": [{"decision": text, "decision_attributes": {"attribution": "committee", "evidence_class": "explicit_statement"}}]}),
                               "done": True, "done_reason": reason[0], "model": config["model"]}).encode()
            r = requests.Response()
            r.status_code, r._content, r._content_consumed = 200, body, True
            r.headers["Content-Type"] = "application/json"
            return r
        with tempfile.TemporaryDirectory() as root, patch.object(requests.Session,"post",post):
            tmp = Path(root).resolve()
            out = tmp/"out"; out.mkdir()
            with DurableExtraction(tmp/"cp", binding, lambda phase: None) as cp:
                a = pipeline.run_pass_a([page], out, config["model"], timeout=90,
                                        model_url=config["modelOrigin"], checkpoint=cp)
                b = pipeline.run_pass_b([page], a, out, config["model"], timeout=90,
                                        model_url=config["modelOrigin"], checkpoint=cp)
            self.assertTrue(a and b and len(calls) == 2)
            self.assertEqual([row["attribution"] for row in a+b], ["committee", "committee"])
            for call in calls:
                serialized = json.dumps(call, ensure_ascii=False)
                self.assertIn("exact case-sensitive contiguous substring", serialized)
                self.assertIn("Fictional registry note", serialized)
                self.assertIn("Witness Pavel", serialized)
                self.assertNotIn("The purchaser refused delivery", serialized)
            self.assertIn("hints, not a separate source", json.dumps(calls[1]))
            self.assertEqual([(c["options"]["num_ctx"],c["options"]["num_predict"]) for c in calls],
                             [(2048,768),(8192,1536)])
            reason[0] = "length"
            with DurableExtraction(tmp/"bad", binding, lambda phase: None) as cp:
                with self.assertRaisesRegex(Exception, "terminal"):
                    pipeline.run_pass_a([page], out, config["model"], timeout=90,
                                        model_url=config["modelOrigin"], checkpoint=cp)
            self.assertEqual(len(calls), 3)
            self.assertFalse(list((tmp/"bad").glob("*-raw")))
            with self.assertRaises(EvidenceError):
                DurableExtraction(tmp/"wrong", dict(binding, job_binding={"extractionConfigSha256": "0"*64}), lambda phase: None)
            reason[0] = "stop"
            # Legacy exact source uses unchanged original prompt/examples and does not get native cap.
            with DurableExtraction(tmp/"legacy", {"model":config["model"]}, lambda phase: None) as cp:
                legacy = pipeline.run_pass_a([page], out, config["model"], timeout=90,
                                            model_url=config["modelOrigin"], checkpoint=cp)
            self.assertTrue(legacy and len(calls)==4)
            self.assertIn("The purchaser refused delivery", json.dumps(calls[-1]))
            self.assertNotIn("Fictional registry note", json.dumps(calls[-1]))
            self.assertNotIn("num_predict", calls[-1]["options"])
            # The previous exact parser pin is not accepted for the new native prompt.
            old_config = derive_native_config(dict(m, parserSha256="706d9795d9fa92f176a6cc0dc8c6286889ce5f453b5263b05522bbfef47920a7"))
            old_binding = dict(binding,nativeExtractionConfig=old_config,
                               job_binding={"extractionConfigSha256":canonical_sha256(old_config)})
            with DurableExtraction(tmp/"old", old_binding, lambda phase: None) as cp:
                with self.assertRaisesRegex(EvidenceError, "Native extraction configuration withheld"):
                    pipeline.run_pass_a([page], out, config["model"], timeout=90,
                                        model_url=config["modelOrigin"], checkpoint=cp)
            self.assertEqual(len(calls),4)


if __name__ == "__main__":
    unittest.main()
