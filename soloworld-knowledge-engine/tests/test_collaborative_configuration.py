"""Active startup must reject malformed deployment configuration before side effects."""
from contextlib import contextmanager
from email.message import Message
import io
import json
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from knowledge_engine import collaborative_http as http


ENV = {
    "KE_WORKSPACE": "/synthetic/private/workspace",
    "KE_COLLABORATIVE_PORT": "19487",
    "KE_LOCAL_MODEL": "fixture-only",
    "KE_LOCAL_MODEL_URL": "http://127.0.0.1:9",
    "RAG_EVIDENCE_ORIGIN": "https://127.0.0.1:19486",
    "RAG_EVIDENCE_API_KEY": "synthetic-evidence",
    "KE_OIDC_INTROSPECTION_URL": "https://127.0.0.1:19448/realms/fixture/protocol/openid-connect/token/introspect",
    "KE_OIDC_ISSUER": "https://127.0.0.1:19448/realms/fixture",
    "KE_OIDC_AUDIENCE": "fixture-introspector",
    "KE_OIDC_CLIENT_ID": "fixture-introspector",
    "KE_OIDC_CLIENT_SECRET": "synthetic-secret",
    "KE_OIDC_HUMAN_CLIENT_ID": "fixture-browser",
}
SWITCHES = (
    "KE_GUARDED_EVIDENCE_ADMISSION",
    "KE_RAG_ACTIVATION_RECONCILIATION",
    "KE_NUMERIC_EVIDENCE_FIDELITY",
    "KE_CANONICAL_ANCHOR_RECOVERY",
    "KE_EXTRACTION_COMPLETENESS",
    "KE_GUARDED_RECEIPT_LIFECYCLE",
    "KE_REVIEW_WORKSPACE_CATALOGUE",
    "KE_APPROVED_CANDIDATE_RECEIPTS",
)


def unexpected(*args, **kwargs):
    raise AssertionError("Invalid config must not observe authority, touch workspace, start server or provider")


class ActiveConfigurationTests(TestCase):
    def refused(self, settings, *, before_clients=False):
        guards = dict(Workspace=unexpected, case_configuration=unexpected, create_server=unexpected,
                      engine_discovery=unexpected)
        if before_clients:
            guards.update(EvidenceClient=unexpected, MeasuredEvidenceClient=unexpected,
                          IntrospectionVerifier=unexpected, configuration=unexpected)
        with patch.dict(os.environ, settings, clear=True), patch.multiple(http, **guards):
            with self.assertRaisesRegex(SystemExit, "Incomplete or invalid private Knowledge Extraction configuration"):
                http.main()

    def test_every_active_switch_rejects_malformed_values_before_clients(self):
        for name in (*SWITCHES,"KE_CANONICAL_MACHINE_DISPATCH"):
            for bad in ("", "true", "false", "2", " 1", "0 ", "yes"):
                with self.subTest(name=name, value=bad):
                    self.refused({**ENV, name: bad}, before_clients=True)

    def test_machine_dispatch_enable_rejected_before_any_actual_clients(self):
        self.refused({**ENV,"KE_CANONICAL_MACHINE_DISPATCH":"1"},before_clients=True)

    def test_malformed_port_poll_and_workspace_before_clients(self):
        for name, bad_values in {
            "KE_COLLABORATIVE_PORT": ("", "0", "1023", "019487", "70000", " 19487", "+19487"),
            "KE_POLL_SECONDS": ("", "29", "3601", "060", " 60", "+60", "60.0"),
            "KE_WORKSPACE": ("", " ", "relative/workspace", "/synthetic/../workspace",
                             "/synthetic//workspace", "/synthetic/workspace/",
                             "/synthetic/work\nspace", "/synthetic/work\x7fspace"),
        }.items():
            for bad in bad_values:
                with self.subTest(name=name, value=bad):
                    self.refused({**ENV, name: bad}, before_clients=True)

    def test_invalid_discovery_timeout_refused_before_options_or_credentials(self):
        # Only already-validated evidence origin and the timeout may be read.
        for bad in ("", "0", "121", "300", "999", "0001", "+1", "-1", " 60", "60 ",
                    "1.0", "1e2", "１２", "60\n"):
            for guarded in ("0", "1"):
                with self.subTest(bad=bad, guarded=guarded), patch.object(http, "_active_options", unexpected):
                    self.refused({**ENV, "KE_DISCOVERY_TIMEOUT_SECONDS": bad,
                                  "KE_GUARDED_EVIDENCE_ADMISSION": guarded,
                                  "KE_RAG_ACTIVATION_RECONCILIATION": guarded}, before_clients=True)
        class TimeoutOnly(dict):
            def __getitem__(self, key):
                if key not in {"RAG_EVIDENCE_ORIGIN", "KE_DISCOVERY_TIMEOUT_SECONDS"}:
                    unexpected()
                return super().__getitem__(key)
            def get(self, key, default=None):
                if key != "KE_DISCOVERY_TIMEOUT_SECONDS":
                    unexpected()
                return super().get(key, default)
        settings = TimeoutOnly(RAG_EVIDENCE_ORIGIN=ENV["RAG_EVIDENCE_ORIGIN"],
                               KE_DISCOVERY_TIMEOUT_SECONDS="121")
        with patch.object(http.os, "environ", settings), patch.object(http, "_active_options", unexpected):
            with self.assertRaisesRegex(SystemExit, "Incomplete or invalid private Knowledge Extraction configuration"):
                http.main()

    def test_read_only_does_not_read_or_validate_active_timeout(self):
        @contextmanager
        def capture(address, workspace, verify, **kwargs):
            self.assertEqual(address, ("127.0.0.1", 19487))
            self.assertEqual((workspace, verify, kwargs), (None, None, {"read_only": True}))
            class Server:
                def serve_forever(self):
                    pass
            yield Server()
        class PortOnly(dict):
            def __getitem__(self, key):
                if key != "KE_COLLABORATIVE_PORT":
                    unexpected()
                return super().__getitem__(key)
            def get(self, *args):
                unexpected()
        with patch.object(http.os, "environ", PortOnly(KE_COLLABORATIVE_PORT="19487")), patch.multiple(
                http, create_server=capture, _configured_discovery_timeout=unexpected, _active_options=unexpected,
                EvidenceClient=unexpected, IntrospectionVerifier=unexpected, Workspace=unexpected):
            self.assertEqual(http.main_read_only(), 0)

    def test_shorter_discovery_timeout_reaches_both_extraction_passes(self):
        from knowledge_engine import collaborative
        class StopBeforeOutput(Exception):
            pass
        discover = collaborative.engine_discovery(object(), "fixture-only", "http://127.0.0.1:9", timeout=37)
        row = {"document_id": "a" * 64, "revision_id": "b" * 64}
        with patch.multiple(collaborative, ingest_revision=lambda *args: {},
                            load_pages=lambda *args: []), patch.object(
                collaborative, "run_pass_a", return_value=[]) as pass_a, patch.object(
                collaborative, "run_pass_b", side_effect=StopBeforeOutput) as pass_b:
            with self.assertRaises(StopBeforeOutput):
                discover(row, Path("/synthetic/not-created"))
        self.assertEqual(pass_a.call_args.kwargs["timeout"], 37)
        self.assertEqual(pass_b.call_args.kwargs["timeout"], 37)

    def test_noncanonical_workspace_symlink_refused_before_clients(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "real"
            source.mkdir()
            link = root / "linked"
            link.symlink_to(source, target_is_directory=True)
            for workspace in (link, link / "workspace"):
                with self.subTest(workspace=workspace):
                    self.refused({**ENV, "KE_WORKSPACE": str(workspace)}, before_clients=True)

    def test_guard_and_lifecycle_constraints_reject_before_authority(self):
        self.refused({**ENV, "KE_GUARDED_EVIDENCE_ADMISSION": "1"}, before_clients=True)
        self.refused({**ENV, "KE_GUARDED_RECEIPT_LIFECYCLE": "1"}, before_clients=True)
        base = {**ENV, "KE_GUARDED_EVIDENCE_ADMISSION": "1",
                "KE_RAG_ACTIVATION_RECONCILIATION": "1", "KE_GUARDED_RECEIPT_LIFECYCLE": "1"}
        for key in ("bad", "a" * 32, "b" * 32):
            settings = {**base, "KE_GUARDED_LIFECYCLE_API_KEY": key,
                        "RAG_EVIDENCE_API_KEY": "a" * 32, "KE_OIDC_CLIENT_SECRET": "b" * 32}
            self.refused(settings, before_clients=True)

    def test_missing_required_settings_never_open_workspace(self):
        for name in ENV:
            with self.subTest(name=name):
                self.refused({key: value for key, value in ENV.items() if key != name})
        self.refused({**{key: value for key, value in ENV.items() if key != "KE_OIDC_HUMAN_CLIENT_ID"},
                      "KE_GUARDED_EVIDENCE_ADMISSION": "1", "KE_RAG_ACTIVATION_RECONCILIATION": "1"})

    def test_active_evidence_origin_requires_https_before_options_or_clients(self):
        # Plaintext loopback is permitted only in standalone/disposable direct
        # consumers; neither active stock nor guarded/experimental listener
        # may reach workspace resolution or any credential-bearing client.
        for guarded in ("0", "1"):
            settings = {**ENV, "KE_GUARDED_EVIDENCE_ADMISSION": guarded,
                        "KE_RAG_ACTIVATION_RECONCILIATION": guarded}
            for origin in ("http://127.0.0.1:19486", "http://localhost", "http://[::1]:19486",
                           "http://remote.invalid:9", "", "https://127.0.0.1:0",
                           "https://127.0.0.1:19486/path", "https://user@127.0.0.1:19486",
                           "https://%65xample.invalid", "https://example.invalid\\suffix",
                           "https://127.0.0.1:19486?x=1"):
                for experimental in ("0", "1"):
                    with self.subTest(guarded=guarded, experimental=experimental, origin=origin), \
                            patch.object(http, "_active_options", unexpected):
                        self.refused({**settings, "RAG_EVIDENCE_ORIGIN": origin,
                                      "KE_EXPERIMENTAL_DURABLE_EXTRACTION": experimental},
                                     before_clients=True)

    def test_insecure_active_origin_reads_no_other_configuration(self):
        class OriginOnly(dict):
            def __getitem__(self, key):
                if key != "RAG_EVIDENCE_ORIGIN":
                    unexpected()
                return super().__getitem__(key)
        with patch.object(http.os, "environ", OriginOnly(RAG_EVIDENCE_ORIGIN="http://127.0.0.1:19486")), \
                patch.object(http, "_active_options", unexpected):
            with self.assertRaisesRegex(SystemExit, "Incomplete or invalid private Knowledge Extraction configuration"):
                http.main()

    def test_active_origin_validation_preserves_valid_https_and_standalone_loopback(self):
        from knowledge_engine.evidence_client import EvidenceClient, EvidenceError, validate_evidence_origin
        for origin in ("https://127.0.0.1:19486", "https://example.invalid", "https://[::1]:19486/"):
            with self.subTest(origin=origin):
                self.assertEqual(validate_evidence_origin(origin, require_https=True).scheme, "https")
        for origin in ("http://127.0.0.1:19486", "http://localhost", "http://[::1]:19486"):
            with self.subTest(origin=origin), patch(
                    "knowledge_engine.evidence_client.build_opener", return_value=object()):
                with self.assertRaisesRegex(EvidenceError, "requires an explicit HTTPS"):
                    validate_evidence_origin(origin, require_https=True)
                self.assertEqual(EvidenceClient(origin, "synthetic-key")._origin, origin)

    def test_invalid_model_names_rejected_before_workspace_or_clients(self):
        for bad in ("bad model", "remote@provider", "http://remote.invalid/model",
                    "literal%20model", "model#fragment", "model?flag", "model\\path", "மாதிரி"):
            with self.subTest(model=bad):
                self.refused({**ENV, "KE_LOCAL_MODEL": bad}, before_clients=True)

    def test_invalid_model_evidence_and_oidc_endpoints_never_observe_authority(self):
        for name, bad_values in {
            "KE_LOCAL_MODEL": ("", " ", "\n"),
            "KE_LOCAL_MODEL_URL": ("", "http://remote.invalid:9", "http://127.0.0.1:0", "http://127.0.0.1:",
                                   "http://127.0.0.1:9?", "http://127.0.0.1:9#", " https://127.0.0.1:9"),
            "RAG_EVIDENCE_ORIGIN": ("http://remote.invalid:9", "https://127.0.0.1:0", "https://127.0.0.1:",
                                    "https://127.0.0.1:19486?"),
            "RAG_EVIDENCE_API_KEY": ("", "contains space"),
            "KE_OIDC_INTROSPECTION_URL": ("http://127.0.0.1:19448/introspect",
                                          ENV["KE_OIDC_INTROSPECTION_URL"] + "?",
                                          " " + ENV["KE_OIDC_INTROSPECTION_URL"],
                                          "https://127.0.0.1:0/introspect", "https://127.0.0.1:/introspect"),
            "KE_OIDC_ISSUER": ("http://127.0.0.1:19448/realms/fixture",
                               ENV["KE_OIDC_ISSUER"] + "#", " " + ENV["KE_OIDC_ISSUER"],
                               "https://127.0.0.1:/realms/fixture"),
            "KE_OIDC_AUDIENCE": ("", " "),
            "KE_OIDC_CLIENT_SECRET": ("", " "),
        }.items():
            for bad in bad_values:
                with self.subTest(name=name, value=bad):
                    self.refused({**ENV, name: bad})

    def test_collaborative_page_limit_reaches_evidence_reader_before_model_or_local_output(self):
        from tempfile import TemporaryDirectory
        from knowledge_engine.collaborative import engine_discovery
        from knowledge_engine.evidence_client import EvidenceError
        calls = []

        class Evidence:
            def read(self, document, revision, *, max_pages):
                calls.append((document, revision, max_pages))
                raise EvidenceError("Evidence revision exceeds page limit")

        row = {"document_id": "a" * 64, "revision_id": "b" * 64}
        discover = engine_discovery(Evidence(), "fixture-only", "http://127.0.0.1:9", page_limit=64)
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "not-created"
            with patch("knowledge_engine.collaborative.run_pass_a", unexpected), \
                    self.assertRaisesRegex(EvidenceError, "exceeds page limit"):
                discover(row, path)
            self.assertFalse(path.exists())
        self.assertEqual(calls, [(row["document_id"], row["revision_id"], 64)])

    def run_synthetic(self, settings, expected_enabled, expected_timeout=120):
        calls = []
        @contextmanager
        def capture(address, workspace, verify, **kwargs):
            self.assertEqual(address, ("127.0.0.1", 19487))
            self.assertEqual(verify._human_client_id, "fixture-browser")
            self.assertEqual(kwargs, {
                "poll_interval": 30 if expected_enabled else 60,
                "review_catalogue": expected_enabled,
                "approved_receipts": expected_enabled,
                "lifecycle_key": "life" * 8 if expected_enabled else None,
            })
            class Server:
                def serve_forever(self):
                    calls.append("serve")
            yield Server()
        def workspace(path, evidence, discover, **kwargs):
            self.assertEqual(path, Path(ENV["KE_WORKSPACE"]))
            self.assertEqual(evidence._origin, settings["RAG_EVIDENCE_ORIGIN"])
            self.assertEqual(kwargs["guarded_admission"], expected_enabled)
            self.assertEqual(kwargs["activation_reconciliation"], expected_enabled)
            self.assertTrue(callable(discover))
            calls.append("workspace")
            return object()
        with patch.dict(os.environ, settings, clear=True), patch.multiple(http,
                Workspace=workspace, create_server=capture), patch.object(
                http, "engine_discovery", wraps=http.engine_discovery) as discovery:
            self.assertEqual(http.main(), 0)
            discovery.assert_called_once()
            self.assertEqual(discovery.call_args.kwargs["timeout"], expected_timeout)
        self.assertEqual(calls, ["workspace", "serve"])

    def test_absent_switches_and_explicit_zero_preserve_stock_defaults(self):
        self.run_synthetic(ENV, False)
        self.run_synthetic({**ENV, **dict.fromkeys(SWITCHES, "0")}, False)

    def test_active_discovery_timeout_explicit_bounds_and_guarded_mode(self):
        for value in (1, 37, 120):
            with self.subTest(value=value):
                self.run_synthetic({**ENV, "KE_DISCOVERY_TIMEOUT_SECONDS": str(value)}, False, value)
        self.run_synthetic({**ENV, **dict.fromkeys(SWITCHES, "1"),
                            "KE_GUARDED_LIFECYCLE_API_KEY": "life" * 8,
                            "KE_POLL_SECONDS": "30", "KE_DISCOVERY_TIMEOUT_SECONDS": "60"}, True, 60)

    def test_every_active_mode_rejects_unbound_endpoint_and_clients_before_clients(self):
        for guarded in ("0", "1"):
            base = {**ENV, "KE_GUARDED_EVIDENCE_ADMISSION": guarded,
                    "KE_RAG_ACTIVATION_RECONCILIATION": guarded}
            for change in (
                    {"KE_OIDC_INTROSPECTION_URL": "https://different.invalid/introspect"},
                    {"KE_OIDC_INTROSPECTION_URL": ENV["KE_OIDC_ISSUER"] + "/wrong"},
                    {"KE_OIDC_INTROSPECTION_URL": ENV["KE_OIDC_INTROSPECTION_URL"].replace("/fixture/", "/other/")},
                    {"KE_OIDC_CLIENT_ID": "wrong-resource"},
                    {"KE_OIDC_HUMAN_CLIENT_ID": ENV["KE_OIDC_AUDIENCE"]},
                    {"KE_OIDC_HUMAN_CLIENT_ID": ""},
                    {"KE_OIDC_HUMAN_CLIENT_ID": " invalid"}):
                with self.subTest(guarded=guarded, change=change):
                    self.refused({**base, **change}, before_clients=True)

    def test_valid_explicit_ones_preserve_guarded_settings(self):
        self.run_synthetic({**ENV, **dict.fromkeys(SWITCHES, "1"),
                            "KE_OIDC_CLIENT_ID": ENV["KE_OIDC_AUDIENCE"],
                            "KE_GUARDED_LIFECYCLE_API_KEY": "life" * 8,
                            "KE_POLL_SECONDS": "30"}, True)


class ActiveIdentityClaimTests(TestCase):
    def test_explicit_role_and_bound_human_required_at_authorization(self):
        # Keep the security regression in the existing stdlib-only CI suite.
        from knowledge_engine.collaborative_auth import IntrospectionVerifier, Principal

        baseline = {"active": True, "iss": ENV["KE_OIDC_ISSUER"],
                    "aud": ENV["KE_OIDC_AUDIENCE"], "sub": "fixture-user",
                    "exp": 200, "azp": ENV["KE_OIDC_HUMAN_CLIENT_ID"],
                    "token_type": "Bearer", "soloworld_role": "USER"}

        def response(claims):
            result = io.BytesIO(json.dumps(claims).encode("utf-8"))
            result.status = 200
            result.geturl = lambda: ENV["KE_OIDC_INTROSPECTION_URL"]
            result.headers = Message()
            result.headers["Content-Type"] = "application/json"
            return result

        verifier = IntrospectionVerifier(
            ENV["KE_OIDC_INTROSPECTION_URL"], ENV["KE_OIDC_ISSUER"],
            ENV["KE_OIDC_AUDIENCE"], ENV["KE_OIDC_CLIENT_ID"],
            ENV["KE_OIDC_CLIENT_SECRET"], clock=lambda: 100,
            human_client_id=ENV["KE_OIDC_HUMAN_CLIENT_ID"])
        for role in ("USER", "ADMINISTRATOR"):
            with patch.object(verifier._opener, "open", return_value=response(
                    {**baseline, "soloworld_role": role})):
                self.assertEqual(verifier("synthetic-token"), Principal("fixture-user", role))
        denied = [
            {k: v for k, v in baseline.items() if k != "soloworld_role"},
            {k: v for k, v in baseline.items() if k != "azp"},
            {**baseline, "soloworld_role": None},
            {**baseline, "soloworld_role": "OWNER"},
            {**baseline, "iss": ENV["KE_OIDC_ISSUER"] + "-wrong"},
            {**baseline, "aud": "different-resource"},
            {**baseline, "exp": 100},
            {**baseline, "active": False},
            {**baseline, "azp": ENV["KE_OIDC_CLIENT_ID"]},
            {**baseline, "grant_type": "client_credentials"},
        ]
        for claims in denied:
            with self.subTest(claims=claims), patch.object(
                    verifier._opener, "open", return_value=response(claims)):
                self.assertIsNone(verifier("synthetic-token"))

    def test_legacy_direct_verifier_never_infers_user_from_missing_role(self):
        from knowledge_engine.collaborative_auth import IntrospectionVerifier
        verifier = IntrospectionVerifier(
            ENV["KE_OIDC_INTROSPECTION_URL"], ENV["KE_OIDC_ISSUER"],
            ENV["KE_OIDC_AUDIENCE"], ENV["KE_OIDC_CLIENT_ID"],
            ENV["KE_OIDC_CLIENT_SECRET"], clock=lambda: 100)
        claims = {"active": True, "iss": ENV["KE_OIDC_ISSUER"],
                  "aud": ENV["KE_OIDC_AUDIENCE"], "sub": "default-only",
                  "exp": 200}
        result = io.BytesIO(json.dumps(claims).encode("utf-8"))
        result.status = 200
        result.geturl = lambda: ENV["KE_OIDC_INTROSPECTION_URL"]
        result.headers = Message()
        result.headers["Content-Type"] = "application/json"
        with patch.object(verifier._opener, "open", return_value=result):
            self.assertIsNone(verifier("synthetic-token"))

class ExactTransportAuthorityTests(TestCase):
    def test_ambiguous_authority_rejected_before_transport_or_model(self):
        from knowledge_engine.collaborative_auth import IntrospectionVerifier, validate_guarded_introspection_endpoint
        from knowledge_engine.evidence_client import EvidenceClient, EvidenceError
        from knowledge_engine.pipeline import validated_model_url
        for origin in ("https://example.invalid\\suffix", "https://%65xample.invalid",
                       "https://example%2einvalid", "https://[fe80::1%25en0]:8443",
                       "https://example.invalid/\\"):
            with self.subTest(origin=origin), patch(
                    "knowledge_engine.evidence_client.build_opener", unexpected), patch(
                    "knowledge_engine.collaborative_auth.build_opener", unexpected):
                with self.assertRaises(EvidenceError):
                    EvidenceClient(origin, "synthetic-key")
                with self.assertRaises(ValueError):
                    validated_model_url(origin)
                issuer = origin.rstrip("/") + "/realms/example"
                introspection = issuer + "/protocol/openid-connect/token/introspect"
                with self.assertRaises(ValueError):
                    validate_guarded_introspection_endpoint(introspection, issuer, "resource", "resource", "human")
                with self.assertRaises(ValueError):
                    IntrospectionVerifier(introspection, issuer, "resource", "resource", "synthetic-secret")

    def test_valid_https_and_exact_loopback_origins_still_supported(self):
        from knowledge_engine.collaborative_auth import IntrospectionVerifier, validate_guarded_introspection_endpoint
        from knowledge_engine.evidence_client import EvidenceClient
        from knowledge_engine.pipeline import validated_model_url
        for origin in ("https://example.invalid", "https://127.0.0.1:8443/",
                       "https://[::1]:8443", "http://localhost", "http://127.0.0.1:8443",
                       "http://[::1]:8443"):
            with self.subTest(origin=origin), patch(
                    "knowledge_engine.evidence_client.build_opener", return_value=object()), patch(
                    "knowledge_engine.collaborative_auth.build_opener", return_value=object()):
                self.assertEqual(EvidenceClient(origin, "synthetic-key")._origin, origin.rstrip("/"))
                self.assertEqual(validated_model_url(origin), origin.rstrip("/"))
                if origin.startswith("https://"):
                    issuer = origin.rstrip("/") + "/realms/example"
                    introspection = issuer + "/protocol/openid-connect/token/introspect"
                    validate_guarded_introspection_endpoint(introspection, issuer, "resource", "resource", "human")
                    verifier = IntrospectionVerifier(introspection, issuer, "resource", "resource", "synthetic-secret")
                    self.assertEqual(verifier._url, introspection)


class PrivateCaseOriginConfigurationTests(TestCase):
    def test_raw_private_case_authority_origin_denied_before_transport(self):
        from knowledge_engine.case_authority import CaseAuthorityGate, SOURCE
        import hashlib
        binding = {**{key: hashlib.sha256(key.encode()).hexdigest() for key in SOURCE},
                   "case_id": "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa",
                   "actor_id": "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb",
                   "identity_epoch": "cccccccc-cccc-4ccc-cccc-cccccccccccc",
                   "recovery_generation": "dddddddd-dddd-4ddd-dddd-dddddddddddd",
                   "issuer": ENV["KE_OIDC_ISSUER"],
                   "subject_sha256": "a" * 64,
                   "enrollment_revision": 1,
                   "roster_generation_sha256": "e" * 64,
                   "extraction_config_sha256": "f" * 64}
        invalid = (
            " https://127.0.0.1:8443", "https://127.0.0.1:8443\n",
            "https://127.0.0.1:8443?", "https://127.0.0.1:8443/#",
            "https://127.0.0.1:8443/\\", "https://127.0.0.1:8443/\x85",
            "https://127.0.0.1:", "https://remote.invalid:8443",
            "http://127.0.0.1:8443", "https://127.0.0.1:0",
            "https://127.0.0.1\\suffix:8443", "https://%31%32%37.0.0.1:8443",
            "https://[::1%25en0]:8443",
        )
        for origin in invalid:
            with self.subTest(origin=origin), patch(
                    "knowledge_engine.case_authority.build_opener", unexpected):
                with self.assertRaises(ValueError):
                    CaseAuthorityGate(binding, binding["issuer"], "f" * 64, origin,
                                      "k" * 32, "j" * 32, object())

        for origin in ("https://localhost:8443", "https://127.0.0.1:8443/", "https://[::1]:8443"):
            with self.subTest(origin=origin):
                gate = CaseAuthorityGate(binding, binding["issuer"], "f" * 64, origin,
                    "k" * 32, "j" * 32, object(), _opener=object())
                self.assertEqual(gate._url, origin.rstrip("/") + "/internal/ke/case-authority/v1/observe")
