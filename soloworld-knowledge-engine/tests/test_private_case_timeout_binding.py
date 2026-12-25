"""Model-free configuration/authority/checkpoint controls for timeout digest V2."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import ssl
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from knowledge_engine import case_authority as authority
from knowledge_engine import collaborative, collaborative_http as http, experimental_authority
from knowledge_engine.discovery_configuration import configured_discovery_timeout
from knowledge_engine.durable_extraction import DurableHold
from knowledge_engine.evidence_client import canonical_sha256


BASE = {
    "KE_LOCAL_MODEL": "fixture-only",
    "KE_LOCAL_MODEL_URL": "http://127.0.0.1:9",
    "RAG_EVIDENCE_ORIGIN": "https://127.0.0.1:19486",
    "KE_OIDC_ISSUER": "https://127.0.0.1:19448/realms/fixture",
    "KE_OIDC_HUMAN_CLIENT_ID": "fixture-browser",
    "KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256": "1" * 64,
    "KE_EXPERIMENTAL_PARSER_SHA256": hashlib.sha256(
        Path(experimental_authority.__file__).with_name("pipeline.py").read_bytes()).hexdigest(),
}
CA = b"synthetic CA bytes, never sent to a network"
SETTINGS = {
    **BASE,
    "KE_DISCOVERY_TIMEOUT_SECONDS": "37",
    "KE_EXPERIMENTAL_EXTRACTION_SCOPE": "private-case",
    "KE_EXPERIMENTAL_CASE_CA": "/synthetic/case-ca.pem",
    "KE_EXPERIMENTAL_CASE_CA_SHA256": hashlib.sha256(CA).hexdigest(),
    "KE_EXPERIMENTAL_CASE_AUTHORITY_ORIGIN": "https://127.0.0.1:19489",
    "KE_EXPERIMENTAL_CASE_AUTHORITY_KEY": "machine" * 8,
    "KE_EXPERIMENTAL_CASE_JOB_TOKEN": "job-token" * 8,
    "RAG_EVIDENCE_API_KEY": "synthetic-evidence",
    "KE_OIDC_CLIENT_SECRET": "synthetic-secret",
    "KE_OIDC_INTROSPECTION_URL": BASE["KE_OIDC_ISSUER"] + "/protocol/openid-connect/token/introspect",
    "KE_OIDC_AUDIENCE": "fixture-introspector",
    "KE_OIDC_CLIENT_ID": "fixture-introspector",
    "KE_WORKSPACE": "/synthetic/private/workspace",
    "KE_COLLABORATIVE_PORT": "19487",
    "KE_GUARDED_EVIDENCE_ADMISSION": "1",
    "KE_RAG_ACTIVATION_RECONCILIATION": "1",
}
CHECKPOINTS = Path("/synthetic/private/checkpoints")


def payload(env, timeout):
    return {
        "model": env["KE_LOCAL_MODEL"], "model_origin": env["KE_LOCAL_MODEL_URL"],
        "source_origin": env["RAG_EVIDENCE_ORIGIN"], "issuer": env["KE_OIDC_ISSUER"],
        "human_client": env["KE_OIDC_HUMAN_CLIENT_ID"],
        "model_manifest_sha256": env["KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256"],
        "parser_sha256": env["KE_EXPERIMENTAL_PARSER_SHA256"],
        "numeric_fidelity": env.get("KE_NUMERIC_EVIDENCE_FIDELITY") == "1",
        "canonical_anchor_recovery": env.get("KE_CANONICAL_ANCHOR_RECOVERY") == "1",
        "extraction_completeness": env.get("KE_EXTRACTION_COMPLETENESS") == "1",
        "page_limit": 64, "text_limit": 2 * 1024 * 1024, "timeout": timeout,
        "langextract": "1.7.2", "scope": "private-case",
    }


def binding(config):
    return {
        **dict.fromkeys(authority.SOURCE, "a" * 64),
        "issuer": BASE["KE_OIDC_ISSUER"],
        "case_id": "11111111-1111-4111-8111-111111111111",
        "actor_id": "22222222-2222-4222-8222-222222222222",
        "identity_epoch": "33333333-3333-4333-8333-333333333333",
        "recovery_generation": "44444444-4444-4444-8444-444444444444",
        "subject_sha256": "f" * 64,
        "roster_generation_sha256": "e" * 64,
        "enrollment_revision": 1, "extraction_config_sha256": config,
    }


def no_io(*args, **kwargs):
    raise AssertionError("No private I/O, authority observation, workspace or provider permitted")


class PrivateCaseTimeoutBindingTests(TestCase):
    def test_v2_exact_payload_and_normalized_effective_bound(self):
        hashes = set()
        for value in (1, 37, 119, 120):
            env = {**BASE, "KE_DISCOVERY_TIMEOUT_SECONDS": str(value)}
            with self.subTest(value=value):
                self.assertEqual(configured_discovery_timeout(env), value)
                expected = canonical_sha256({
                    **payload(env, value),
                    "configuration_protocol": "KE_PRIVATE_CASE_EXTRACTION_CONFIG_V2",
                })
                self.assertEqual(authority.configuration_digest(env), expected)
                self.assertEqual(authority.configuration_digest(env, discovery_timeout=value), expected)
                self.assertEqual(authority.configuration_digest({
                    **env, "KE_EXPERIMENTAL_CASE_AUTHORITY_KEY": "not-hashed"
                }), expected)
                hashes.add(expected)
        self.assertEqual(len(hashes), 4)
        self.assertEqual(authority.configuration_digest(BASE),
                         authority.configuration_digest({**BASE, "KE_DISCOVERY_TIMEOUT_SECONDS": "120"}))
        self.assertNotEqual(authority.configuration_digest(BASE), canonical_sha256(payload(BASE, 120)))

    def test_invalid_timeout_and_capture_drift_denied(self):
        for bad in ("", "0", "121", "0060", "+60", "60 ", "6e1", "60\n", "１２", 60, True, None):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                authority.configuration_digest({**BASE, "KE_DISCOVERY_TIMEOUT_SECONDS": bad})
        for capture in (36, 120, True, "37"):
            with self.subTest(capture=capture), self.assertRaises(ValueError):
                authority.configuration_digest(SETTINGS, discovery_timeout=capture)
        self.assertEqual(http._configured_discovery_timeout(SETTINGS), 37)

    def fixture_gate(self, env, config, captured):
        def read(path, _maximum):
            if path == CHECKPOINTS.parent / "case-job-binding.json":
                return json.dumps(binding(config)).encode("utf-8")
            if path == Path(env["KE_EXPERIMENTAL_CASE_CA"]):
                return CA
            no_io()
        with patch.object(authority, "_read_private_file", side_effect=read), patch.object(
                authority, "client_tls_context", return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)), patch.object(
                authority.CaseAuthorityGate, "observe", return_value=None) as observe:
            try:
                result = authority.case_configuration(env, CHECKPOINTS, discovery_timeout=captured)
            except ValueError:
                observe.assert_not_called()
                raise
            observe.assert_called_once()
            return result

    def test_fresh_fixture_v2_binding_and_old_digest_denial(self):
        for value in (37, 120):
            env = {**SETTINGS, "KE_DISCOVERY_TIMEOUT_SECONDS": str(value)}
            config = authority.configuration_digest(env)
            self.assertEqual(self.fixture_gate(env, config, value).binding["extraction_config_sha256"], config)
            old = canonical_sha256(payload(env, 120))
            wrong = authority.configuration_digest({**env, "KE_DISCOVERY_TIMEOUT_SECONDS": "1"})
            for invalid in (old, wrong):
                with self.subTest(value=value, invalid=invalid), self.assertRaisesRegex(ValueError, "scope/configuration mismatch"):
                    self.fixture_gate(env, invalid, value)

    def test_private_missing_or_drifted_capture_before_binding_read(self):
        with patch.object(authority, "_read_private_file", side_effect=no_io):
            for capture in (None, True, 38, 120):
                with self.subTest(capture=capture), self.assertRaises(ValueError):
                    authority.case_configuration(SETTINGS, CHECKPOINTS, discovery_timeout=capture)
            self.assertIsNone(authority.case_configuration({}, None))

    def test_actual_startup_capture_cannot_be_changed_before_gate(self):
        original_options = http._active_options
        def drift(env):
            options = original_options(env)
            env["KE_DISCOVERY_TIMEOUT_SECONDS"] = "38"
            return options
        with patch.dict(os.environ, SETTINGS, clear=True), patch.multiple(http,
                configuration=lambda *_: CHECKPOINTS, resolution_configuration=lambda *_: None,
                _active_options=drift, Workspace=no_io, engine_discovery=no_io, create_server=no_io), patch.object(
                authority, "_read_private_file", side_effect=no_io):
            with self.assertRaisesRegex(SystemExit, "Incomplete or invalid private Knowledge Extraction configuration"):
                http.main()

    def test_startup_passes_one_timeout_to_gate_checkpoint_and_engine(self):
        gate = SimpleNamespace(binding=binding(authority.configuration_digest(SETTINGS)))
        observed = []
        def case_gate(*args, discovery_timeout):
            observed.append(("gate", discovery_timeout))
            return gate
        def checkpoint(*args, case_gate, discovery_timeout):
            self.assertIs(case_gate, gate)
            observed.append(("checkpoint", discovery_timeout))
            return object()
        def discovery(*args, timeout, checkpoint_factory, **kwargs):
            self.assertIsNotNone(checkpoint_factory)
            observed.append(("engine", timeout))
            return no_io
        @contextmanager
        def server(*args, **kwargs):
            yield SimpleNamespace(serve_forever=lambda: None)
        with patch.dict(os.environ, SETTINGS, clear=True), patch.multiple(
                http, configuration=lambda *_: CHECKPOINTS, resolution_configuration=lambda *_: None,
                case_configuration=case_gate, checkpoint_factory=checkpoint, engine_discovery=discovery,
                Workspace=lambda *args, **kwargs: object(), create_server=server, write_metrics=lambda *_: None):
            self.assertEqual(http.main(), 0)
        self.assertEqual(observed, [("gate", 37), ("checkpoint", 37), ("engine", 37)])

    def checkpoint(self, env, *, config=None, capture=37):
        gate = SimpleNamespace(binding=binding(config or authority.configuration_digest(env)))
        workspace = SimpleNamespace(_case_gate=gate)
        factory = experimental_authority.checkpoint_factory(
            CHECKPOINTS, env, lambda: workspace, case_gate=gate, discovery_timeout=capture)
        row = {k: gate.binding[k] for k in authority.SOURCE}
        return factory, row

    def test_checkpoint_legacy_or_wrong_capture_denied(self):
        old = canonical_sha256(payload(SETTINGS, 120))
        with self.assertRaisesRegex(ValueError, "checkpoint configuration mismatch"):
            self.checkpoint(dict(SETTINGS), config=old)
        with self.assertRaises(ValueError):
            self.checkpoint(dict(SETTINGS), capture=None)
        with self.assertRaises(ValueError):
            self.checkpoint(dict(SETTINGS), capture=38)
        factory, row = self.checkpoint(dict(SETTINGS))
        for capture in (None, 38, True, "37"):
            with self.subTest(capture=capture), self.assertRaises(DurableHold):
                factory(row, Path("/synthetic/no-output"), discovery_timeout=capture)

    def test_each_checkpoint_phase_rechecks_environment_before_observation(self):
        env = dict(SETTINGS)
        factory, row = self.checkpoint(env)
        cp = factory(row, Path("/synthetic/no-output"), discovery_timeout=37)
        self.assertEqual(cp.binding_data["private_case"]["extraction_config_sha256"],
                         authority.configuration_digest(env))
        with patch.object(experimental_authority, "configuration", return_value=CHECKPOINTS), patch.object(
                experimental_authority, "observe", return_value=None) as observe:
            for phase in ("inspect", "commit", "recovery", "release"):
                cp.reconcile(phase)
            self.assertEqual(observe.call_count, 4)
            for bad in ("38", "120", "garbage"):
                env["KE_DISCOVERY_TIMEOUT_SECONDS"] = bad
                for phase in ("inspect", "commit", "recovery", "release"):
                    with self.subTest(bad=bad, phase=phase), self.assertRaises(DurableHold):
                        cp.reconcile(phase)
            del env["KE_DISCOVERY_TIMEOUT_SECONDS"]
            with self.assertRaises(DurableHold):
                cp.reconcile("inspect")
            self.assertEqual(observe.call_count, 4)

    def test_engine_timeout_must_match_checkpoint_factory_before_provider(self):
        factory, row = self.checkpoint(dict(SETTINGS))
        discover = collaborative.engine_discovery(
            object(), BASE["KE_LOCAL_MODEL"], BASE["KE_LOCAL_MODEL_URL"], timeout=38,
            checkpoint_factory=factory)
        with patch.multiple(collaborative, ingest_revision=no_io, run_pass_a=no_io, run_pass_b=no_io):
            with self.assertRaisesRegex(DurableHold, "discovery timeout mismatch"):
                discover(row, Path("/synthetic/no-output"))
