import io
from contextlib import redirect_stderr
from unittest import TestCase
from unittest.mock import Mock, patch

from knowledge_engine import cli, pipeline


class LocalProviderConfigurationTests(TestCase):
    base = ["--document-id", "document-fixture", "--revision-id", "revision-fixture",
            "--output", "unused-fixture"]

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
