"""No sockets, provider calls, credentials or real certificate changes."""
import os
from pathlib import Path
import ssl
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from knowledge_engine import tls_trust
from knowledge_engine.collaborative_auth import IntrospectionVerifier
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError
from knowledge_engine.ollama_transport import ScopedOllamaTransport


class TrustConfigurationTests(TestCase):
    def test_explicit_file_only_no_ambient_default_trust(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            ca = root / "fixture.pem"
            ca.touch()
            alias = root / "alias.pem"
            alias.symlink_to(ca)
            context = Mock(verify_flags=ssl.VERIFY_X509_TRUSTED_FIRST, cert_store_stats=Mock(return_value={"x509_ca": 1}))
            with patch.dict(os.environ, {"SSL_CERT_FILE": str(ca),
                    "REQUESTS_CA_BUNDLE": str(alias), "SSL_CERT_DIR": str(root)}, clear=True), \
                    patch.object(tls_trust.ssl, "SSLContext", return_value=context) as constructor:
                self.assertIs(tls_trust.client_tls_context(), context)
            constructor.assert_called_once_with(ssl.PROTOCOL_TLS_CLIENT)
            context.load_verify_locations.assert_called_once_with(cafile=str(ca))
            context.load_default_certs.assert_not_called()

    def test_invalid_explicit_ca_refuses_both_https_clients_before_opener(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            invalid = root / "invalid.pem"
            invalid.write_text("not a certificate")
            for value in ("relative.pem", str(root / "missing.pem"), str(root), str(invalid)):
                with self.subTest(value=value), patch.dict(os.environ, {"SSL_CERT_FILE": value}, clear=True), \
                        patch("knowledge_engine.evidence_client.build_opener") as evidence_opener, \
                        patch("knowledge_engine.collaborative_auth.build_opener") as oidc_opener:
                    with self.assertRaises(EvidenceError):
                        EvidenceClient("https://fixture.invalid", "synthetic")
                    with self.assertRaises(ValueError):
                        IntrospectionVerifier("https://id.invalid/introspect", "https://id.invalid", "aud", "client", "synthetic")
                    evidence_opener.assert_not_called()
                    oidc_opener.assert_not_called()
            other = root / "other.pem"
            other.touch()
            with patch.dict(os.environ, {"SSL_CERT_FILE": str(invalid), "CURL_CA_BUNDLE": str(other)}, clear=True):
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    tls_trust.configured_ca_file()

    def test_pinned_private_ca_does_not_load_general_trust(self):
        context = Mock(verify_flags=ssl.VERIFY_X509_TRUSTED_FIRST, cert_store_stats=Mock(return_value={"x509_ca": 1}))
        with patch.dict(os.environ, {"SSL_CERT_FILE": "/not-used/general.pem", "SSLKEYLOGFILE": "/not-used/log"}, clear=True), \
                patch.object(tls_trust.ssl, "SSLContext", return_value=context):
            self.assertIs(tls_trust.client_tls_context(pinned_ca="synthetic-pinned-pem"), context)
        context.load_verify_locations.assert_called_once_with(cadata="synthetic-pinned-pem")
        context.load_default_certs.assert_not_called()

    def test_explicit_stdlib_context_never_opens_keylog_and_http_has_no_ca_dependency(self):
        with TemporaryDirectory() as scratch:
            marker = Path(scratch) / "forbidden-keylog"
            with patch.dict(os.environ, {"SSLKEYLOGFILE": str(marker)}, clear=True):
                context = tls_trust.client_tls_context()
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
                self.assertTrue(context.check_hostname)
                if sys.version_info >= (3, 13):
                    self.assertTrue(context.verify_flags & ssl.VERIFY_X509_STRICT)
                    self.assertTrue(context.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN)
                self.assertIsNone(context.keylog_filename)
                self.assertFalse(marker.exists())
                with patch.dict(os.environ, {"SSL_CERT_FILE": "/nonexistent/unused.pem"}):
                    client = EvidenceClient("http://127.0.0.1:9", "synthetic")
                    self.assertEqual(client._origin, "http://127.0.0.1:9")
            self.assertFalse(marker.exists())

    def test_ollama_lib_import_and_send_denied_when_ambient_keylog_requested(self):
        from types import SimpleNamespace
        mock_requests = SimpleNamespace(Session=Mock(), exceptions=SimpleNamespace(RequestException=RuntimeError))
        with TemporaryDirectory() as scratch:
            marker = Path(scratch) / "forbidden-keylog"
            with patch.dict(sys.modules, {"requests": mock_requests}), patch.dict(os.environ, {}, clear=True):
                url = "http://127.0.0.1:9"
                scoped = ScopedOllamaTransport(url, "fixture:tag", 10)
                with patch.dict(os.environ, {"SSLKEYLOGFILE": str(marker)}):
                    with self.assertRaisesRegex(ValueError, "key logging"):
                        ScopedOllamaTransport(url, "fixture:tag", 10)
                    with self.assertRaises(RuntimeError):
                        scoped.post(url + "/api/generate", headers={"Content-Type":"application/json", "Accept":"application/json"},
                                    json={"model":"fixture:tag", "stream":False}, timeout=10)
                    mock_requests.Session.assert_not_called()
            self.assertFalse(marker.exists())
