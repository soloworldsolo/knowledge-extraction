import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from knowledge_engine import cli, pipeline


class LocalProviderConfigurationTests(TestCase):
    base = ["--document-id", "document-fixture", "--revision-id", "revision-fixture",
            "--output", "unused-fixture"]


    def test_explicit_provider_validation_frozen_matrix(self):
        # Characterize current standalone provider configuration without I/O.
        for value in ("gemma3:4b", "namespace/model:tag", "A"*256):
            with self.subTest(model=value):
                self.assertEqual(pipeline.validated_model_name(value), value)
        for value in (None, True, "", "x"*257, "spaces here", "é", "x@y",
                      "x%20", "x#tag", "x?tag", "x\\tag", "https://model"):
            with self.subTest(invalid_model=repr(value)):
                with self.assertRaisesRegex(ValueError, "^Set a valid explicit local model identifier$"):
                    pipeline.validated_model_name(value)
        for origin in ("http://127.0.0.1:11434/", "http://localhost", "http://[::1]:11434",
                       "HTTPS://Example.Invalid:443/", "https://[2001:db8::1]:443"):
            with self.subTest(origin=origin):
                self.assertEqual(pipeline.validated_model_url(origin), origin.rstrip("/"))
        for origin in (None, True, "", " https://host.invalid", "https://host.invalid\n",
                       "https://host.invalid?x", "https://host.invalid#x", "https://host.invalid\\x",
                       "https://host.invalid:nope", "https://host.invalid:65536", "https://[broken"):
            with self.subTest(malformed=repr(origin)):
                with self.assertRaisesRegex(ValueError, "^Invalid model origin$"):
                    pipeline.validated_model_url(origin)
        for origin in ("ftp://host.invalid", "http://remote.invalid", "https://user:pass@host.invalid",
                       "https://host.invalid:", "https://host.invalid:0", "https://host.invalid/path",
                       "http://127.0.0.1:11434//", "https://%65xample.invalid",
                       "https://[fe80::1%25en0]:443"):
            with self.subTest(unsupported=origin):
                with self.assertRaisesRegex(ValueError, "^Use an HTTPS or loopback HTTP model origin without credentials$"):
                    pipeline.validated_model_url(origin)
        for timeout in (1, 120, 300, 600):
            self.assertEqual(pipeline.validated_provider_timeout(timeout), timeout)
        for timeout in (True, None, 0, -1, 601, 1.0, "120"):
            with self.subTest(invalid_timeout=repr(timeout)):
                with self.assertRaisesRegex(ValueError, "^Extraction timeout must be 1–600 seconds$"):
                    pipeline.validated_provider_timeout(timeout)


    def test_legacy_provider_validation_aliases_are_same_callables(self):
        from knowledge_engine import discovery_configuration
        for name in ("validated_model_name", "validated_model_url", "validated_provider_timeout"):
            self.assertIs(getattr(pipeline, name), getattr(discovery_configuration, name))

    def test_scoped_transport_configuration_does_not_import_extraction_pipeline(self):
        import os
        import subprocess
        import sys
        source = Path(pipeline.__file__).resolve().parents[1]
        code = """import sys
from types import ModuleType, SimpleNamespace
sys.modules["langextract"] = None
# The mandatory hosted model-free job installs no third-party requests.
# Construction needs only the exception namespace; missing Session ensures no I/O.
requests = ModuleType("requests")
requests.exceptions = SimpleNamespace()
sys.modules["requests"] = requests
from knowledge_engine.ollama_transport import ScopedOllamaTransport
assert "knowledge_engine.pipeline" not in sys.modules
transport = ScopedOllamaTransport("http://127.0.0.1:11434/", "gemma3:4b", 120)
assert (transport.origin, transport.model, transport.timeout) == ("http://127.0.0.1:11434", "gemma3:4b", 120)
assert transport._requests is requests and transport.exceptions is requests.exceptions
assert not hasattr(requests, "Session") and not hasattr(requests, "post")
assert "knowledge_engine.pipeline" not in sys.modules
"""
        env = {key: os.environ[key] for key in ("HOME", "PATH") if key in os.environ}
        env.update(PYTHONPATH=str(source), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, "-B", "-c", code], env=env,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_or_invalid_model_configuration_never_fetches_evidence(self):
        for values in ({}, {"KE_LOCAL_MODEL": "gemma3:4b"},
                       {"KE_LOCAL_MODEL": "name with spaces", "KE_LOCAL_MODEL_URL": "http://localhost:11434"},
                       {"KE_LOCAL_MODEL": "gemma3:4b", "KE_LOCAL_MODEL_URL": "http://not-local.invalid"}):
            with self.subTest(values=values), patch.dict("os.environ", values, clear=True):
                with patch.object(cli, "EvidenceClient") as evidence, redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.main(["smoke"] + self.base), 1)
                evidence.assert_not_called()

    def test_explicit_flags_override_env_without_model_calls(self):
        with patch.dict("os.environ", {"KE_LOCAL_MODEL": "configured:small",
                                      "KE_LOCAL_MODEL_URL": "http://localhost:11434"}, clear=True):
            with patch.object(cli, "configured_model", wraps=cli.configured_model) as config:
                with patch.object(cli, "EvidenceClient", side_effect=OSError("stop before I/O")):
                    with redirect_stderr(io.StringIO()):
                        self.assertEqual(cli.main(["run"] + self.base), 1)
                        self.assertEqual(cli.main(["run"] + self.base +
                            ["--model", "explicit:small", "--model-url", "http://127.0.0.1:11435"]), 1)
                self.assertEqual(config.call_args_list[0].args, ("configured:small", "http://localhost:11434"))
                self.assertEqual(config.call_args_list[1].args, ("explicit:small", "http://127.0.0.1:11435"))

    def test_pipeline_requires_explicit_model_before_checkpoint_or_provider(self):
        origin = "http://localhost:11434"
        checkpoint = Mock()
        output = None
        for function, args in ((pipeline.run_pass_a, ([], output)),
                               (pipeline.run_pass_b, ([], [], output))):
            with self.subTest(function=function.__name__):
                with patch.dict("sys.modules", {"langextract": None}):
                    with self.assertRaises(TypeError):
                        function(*args, model_url=origin, checkpoint=checkpoint)
                    for model in (None, "", "name with spaces", "x\n", "https://untrusted"):
                        with self.subTest(model=model), self.assertRaises(ValueError):
                            function(*args, model=model, model_url=origin, checkpoint=checkpoint)
        checkpoint.stage.assert_not_called()

    def test_invalid_cli_and_direct_pipeline_timeout_before_io_or_provider(self):
        settings = {"KE_LOCAL_MODEL": "fixture-only", "KE_LOCAL_MODEL_URL": "http://127.0.0.1:9"}
        with patch.dict("os.environ", settings, clear=True), patch.object(cli, "EvidenceClient") as evidence, \
                redirect_stderr(io.StringIO()):
            for invalid in ("-1", "0", "601"):
                with self.subTest(timeout=invalid):
                    self.assertEqual(cli.main(["run"] + self.base + ["--timeout", invalid]), 1)
            evidence.assert_not_called()
        checkpoint = Mock()
        with patch.dict("sys.modules", {"langextract": None}):
            for function, args in ((pipeline.run_pass_a, ([],None)), (pipeline.run_pass_b,([],[],None))):
                for invalid in (True, 0, -1, 601, 1.5, None):
                    with self.subTest(function=function.__name__, timeout=invalid), self.assertRaises(ValueError):
                        function(*args, model="fixture-only", model_url=settings["KE_LOCAL_MODEL_URL"],
                                 timeout=invalid, checkpoint=checkpoint)
        checkpoint.stage.assert_not_called()
        self.assertEqual(pipeline.validated_provider_timeout(1), 1)
        self.assertEqual(pipeline.validated_provider_timeout(600), 600)

    def test_model_free_commands_do_not_require_model(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(cli, "configured_model") as config:
                with patch.object(cli, "EvidenceClient", side_effect=OSError("stop before I/O")):
                    with redirect_stderr(io.StringIO()):
                        self.assertEqual(cli.main(["documents"]), 1)
                config.assert_not_called()

    def test_model_keylogging_denied_before_evidence_or_output(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            output = root / "uncreated-output"
            keylog = root / "forbidden-keylog"
            for origin in ("http://127.0.0.1:9", "https://fixture.invalid"):
                env = {"KE_LOCAL_MODEL": "fixture-only", "KE_LOCAL_MODEL_URL": origin,
                       "SSLKEYLOGFILE": str(keylog)}
                for mode in ("smoke", "run"):
                    with self.subTest(origin=origin, mode=mode), patch.dict("os.environ", env, clear=True), \
                            patch.object(cli, "EvidenceClient") as evidence, \
                            patch.object(cli, "configured_output") as configured_output, \
                            patch.object(cli, "ingest_revision") as ingest, \
                            patch.object(cli, "run_pass_a") as model, redirect_stderr(io.StringIO()) as error:
                        self.assertEqual(cli.main([mode, "--document-id", "a"*64,
                            "--revision-id", "b"*64, "--output", str(output)]), 1)
                        self.assertEqual(error.getvalue(),
                            "Knowledge Engine: TLS key logging is not permitted for KE clients\n")
                        evidence.assert_not_called()
                        configured_output.assert_not_called()
                        ingest.assert_not_called()
                        model.assert_not_called()
            self.assertFalse(output.exists())
            self.assertFalse(keylog.exists())

    def test_explicit_model_https_ca_invalid_before_evidence_or_output(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            output = root / "uncreated-output"
            invalid = root / "private-invalid-ca.pem"
            invalid.write_text("not a certificate")
            other = root / "private-other-ca.pem"
            other.touch()
            settings = ({"SSL_CERT_FILE": "private-relative-ca.pem"},
                        {"SSL_CERT_FILE": str(root / "private-missing-ca.pem")},
                        {"SSL_CERT_FILE": str(invalid)},
                        {"SSL_CERT_FILE": str(invalid), "CURL_CA_BUNDLE": str(other)})
            for mode, origin in (("smoke", "https://fixture.invalid"), ("run", "HTTPS://fixture.invalid")):
                for ca in settings:
                    env = {"KE_LOCAL_MODEL": "fixture-only", "KE_LOCAL_MODEL_URL": origin, **ca}
                    with self.subTest(mode=mode, ca=ca), patch.dict("os.environ", env, clear=True), \
                            patch.object(cli, "EvidenceClient") as evidence, \
                            patch.object(cli, "configured_output") as configured_output, \
                            patch.object(cli, "ingest_revision") as ingest, \
                            patch.object(cli, "run_pass_a") as model, redirect_stderr(io.StringIO()) as error:
                        self.assertEqual(cli.main([mode, "--document-id", "a"*64,
                            "--revision-id", "b"*64, "--output", str(output)]), 1)
                        self.assertIn("configured KE TLS trust", error.getvalue())
                        self.assertNotIn("private-", error.getvalue())
                        evidence.assert_not_called()
                        configured_output.assert_not_called()
                        ingest.assert_not_called()
                        model.assert_not_called()
            self.assertFalse(output.exists())

    def test_model_transport_preflight_keeps_loopback_and_model_free_scope(self):
        with patch.dict("os.environ", {"KE_LOCAL_MODEL": "fixture-only",
                "KE_LOCAL_MODEL_URL": "https://fixture.invalid",
                "SSL_CERT_FILE": "/not-used-private-fixture.pem"}, clear=True), \
                patch.object(cli, "client_tls_context") as context:
            self.assertEqual(cli.configured_model("fixture-only", "http://127.0.0.1:9/"),
                             ("fixture-only", "http://127.0.0.1:9"))
            context.assert_not_called()
        # Model-free commands do not validate an unrelated model transport.
        with patch.dict("os.environ", {"SSLKEYLOGFILE": "not-used"}, clear=True), \
                patch.object(cli, "reject_key_logging") as model_guard, \
                patch.object(cli, "EvidenceClient") as evidence, redirect_stdout(io.StringIO()):
            evidence.return_value.documents.return_value = {"documents": []}
            self.assertEqual(cli.main(["documents"]), 0)
            model_guard.assert_not_called()

    def test_explicit_verified_model_https_ca_checks_existing_trust_policy(self):
        with TemporaryDirectory() as scratch:
            ca = Path(scratch).resolve() / "fixture.pem"
            ca.touch()
            with patch.dict("os.environ", {"SSL_CERT_FILE": str(ca)}, clear=True), \
                    patch.object(cli, "client_tls_context") as context:
                self.assertEqual(cli.configured_model("fixture-only", "https://fixture.invalid/"),
                                 ("fixture-only", "https://fixture.invalid"))
                context.assert_called_once_with(https=True)
        with patch.dict("os.environ", {}, clear=True), patch.object(cli, "client_tls_context") as context:
            self.assertEqual(cli.configured_model("fixture-only", "https://fixture.invalid"),
                             ("fixture-only", "https://fixture.invalid"))
            context.assert_not_called()
