"""No-network tests of the pinned provider transport and explicit selection."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from knowledge_engine import ollama_transport as transport


class RequestException(Exception):
    pass


class ReadTimeout(RequestException):
    pass


class Reply:
    def __init__(self, *, status=200, body=None, headers=None, history=()):
        self.status_code = status
        self.history = history
        self.body = body if body is not None else b'{"model":"fixture:tag","done":true,"response":"synthetic"}'
        self.headers = headers if headers is not None else {"Content-Type": "application/json"}
        self.iterated = False
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.closed = True

    def iter_content(self, *, chunk_size):
        self.iterated = True
        yield self.body


class FakeSession:
    def __init__(self, reply, calls):
        self.reply, self.calls = reply, calls
        self.trust_env, self.proxies, self.auth = True, {"https": "ambient"}, "ambient"
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs, self.trust_env, self.proxies, self.auth))
        for hook in kwargs["hooks"]["response"]:
            hook(self.reply)
        return self.reply


def fake_requests(reply):
    calls = []
    session = FakeSession(reply, calls)
    return SimpleNamespace(Session=Mock(return_value=session),
                           exceptions=SimpleNamespace(RequestException=RequestException, ReadTimeout=ReadTimeout)), session, calls


class ScopedProviderTransportTests(TestCase):
    origin = "http://127.0.0.1:11434"
    model = "fixture:tag"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}

    def send(self, scoped, *, url=None, payload=None, headers=None, timeout=10):
        return scoped.post(url or self.origin + "/api/generate",
                           headers=self.headers if headers is None else headers,
                           json={"model": self.model, "stream": False} if payload is None else payload,
                           timeout=timeout)

    def test_valid_scoped_session_ignores_ambient_proxies_and_credentials(self):
        reply = Reply()
        requests, session, calls = fake_requests(reply)
        with patch.dict(sys.modules, {"requests": requests}), patch.dict(os.environ,
                {"HTTPS_PROXY": "http://ambient.invalid", "HTTP_PROXY": "http://ambient.invalid",
                 "ALL_PROXY": "http://ambient.invalid", "GEMINI_API_KEY": "synthetic-only"}, clear=True):
            scoped = transport.ScopedOllamaTransport(self.origin, self.model, 10)
            self.assertEqual(self.send(scoped).json()["response"], "synthetic")
        self.assertTrue(session.closed and reply.closed)
        self.assertEqual(len(calls), 1)
        url, kwargs, trust_env, proxies, auth = calls[0]
        self.assertEqual(url, self.origin + "/api/generate")
        self.assertEqual((trust_env, proxies, auth), (False, {}, None))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(kwargs["stream"])
        self.assertIs(kwargs["verify"], True)
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(kwargs["headers"]["Accept-Encoding"], "identity")
        self.assertNotIn("Authorization", kwargs["headers"])

    def test_redirects_307_308_declined_before_body_or_second_request(self):
        for status in (307, 308):
            reply = Reply(status=status, headers={"Location": "https://unexpected.invalid"})
            requests, session, calls = fake_requests(reply)
            with self.subTest(status=status), patch.dict(sys.modules, {"requests": requests}):
                scoped = transport.ScopedOllamaTransport(self.origin, self.model, 10)
                with self.assertRaises(RequestException):
                    self.send(scoped)
            self.assertEqual(len(calls), 1)
            self.assertFalse(calls[0][1]["allow_redirects"])
            self.assertFalse(reply.iterated)
            self.assertTrue(session.closed and reply.closed)

    def test_wrong_url_model_timeout_or_header_never_opens_session(self):
        requests, session, calls = fake_requests(Reply())
        with patch.dict(sys.modules, {"requests": requests}):
            scoped = transport.ScopedOllamaTransport(self.origin, self.model, 10)
            for change in ({"url":"https://unexpected.invalid/api/generate"},
                           {"url":self.origin + "/api/generate?x=1"},
                           {"payload":{"model":"wrong","stream":False}},
                           {"payload":{"model":self.model,"stream":True}},
                           {"timeout":11}, {"headers":{**self.headers,"Authorization":"ambient"}}):
                with self.subTest(change=change), self.assertRaises(RequestException):
                    self.send(scoped, **change)
        requests.Session.assert_not_called()
        self.assertFalse(calls)

    def test_oversize_or_invalid_transport_responses_withheld(self):
        for reply in (Reply(headers={"Content-Type":"application/json","Content-Length":str(transport._MAX_RESPONSE+1)}),
                      Reply(headers={"Content-Type":"application/json","Content-Encoding":"gzip"}),
                      Reply(headers={"Content-Type":"text/html"}),
                      Reply(body=b'{"model":"wrong","done":true}'),
                      Reply(body=b'{"model":"fixture:tag","done":false}'),
                      Reply(body=b'{"model":"fixture:tag","done":true,"done":true}'),
                      Reply(body=b'{"model":"fixture:tag","done":true}',headers={"Content-Type":"application/json","Content-Length":"1"})):
            requests, session, calls = fake_requests(reply)
            with self.subTest(reply=reply), patch.dict(sys.modules, {"requests": requests}), self.assertRaises(RequestException):
                self.send(transport.ScopedOllamaTransport(self.origin,self.model,10))
            self.assertTrue(session.closed and reply.closed)
            self.assertEqual(len(calls),1)
        requests, session, calls=fake_requests(Reply(body=b"x"*100))
        with patch.dict(sys.modules,{"requests":requests}), patch.object(transport,"_MAX_RESPONSE",99):
            with self.assertRaises(RequestException):
                self.send(transport.ScopedOllamaTransport(self.origin,self.model,10))
        self.assertTrue(session.closed)

    def test_monotonic_deadline_withholds_late_response(self):
        requests, session, calls = fake_requests(Reply())
        with patch.dict(sys.modules, {"requests":requests}), patch.object(transport.time,"monotonic",side_effect=[0,11]):
            with self.assertRaises(ReadTimeout):
                self.send(transport.ScopedOllamaTransport(self.origin,self.model,10))
        self.assertTrue(session.closed)

    def test_https_preserves_explicit_trust_bundle_or_fails_closed(self):
        requests, session, calls = fake_requests(Reply())
        origin="https://fixture.invalid:8443"
        with TemporaryDirectory() as scratch:
            ca=Path(scratch)/"fixture-ca.pem"
            ca.write_bytes(b"synthetic-only")
            with patch.dict(sys.modules,{"requests":requests}), patch.dict(os.environ,{"SSL_CERT_FILE":str(ca)},clear=True):
                scoped=transport.ScopedOllamaTransport(origin,self.model,10)
                self.send(scoped,url=origin+"/api/generate")
                self.assertEqual(calls[0][1]["verify"],str(ca.resolve()))
            other=Path(scratch)/"other-ca.pem"
            other.write_bytes(b"synthetic-other")
            alias=Path(scratch)/"same-ca.pem"
            alias.symlink_to(ca)
            with patch.dict(sys.modules,{"requests":requests}), patch.dict(os.environ,
                    {"REQUESTS_CA_BUNDLE":str(alias),"SSL_CERT_FILE":str(ca)},clear=True):
                self.assertEqual(transport.ScopedOllamaTransport(origin,self.model,10)._verify,str(ca.resolve()))
            with patch.dict(sys.modules,{"requests":requests}), patch.dict(os.environ,
                    {"REQUESTS_CA_BUNDLE":str(other),"SSL_CERT_FILE":str(ca)},clear=True):
                with self.assertRaisesRegex(ValueError,"Conflicting configured Ollama TLS trust files"):
                    transport.ScopedOllamaTransport(origin,self.model,10)
            with patch.dict(sys.modules,{"requests":requests}), patch.dict(os.environ,{"REQUESTS_CA_BUNDLE":"relative/path"},clear=True):
                with self.assertRaises(ValueError):
                    transport.ScopedOllamaTransport(origin,self.model,10)
        # No configured CA still uses the verified requests default, never False.
        with patch.dict(sys.modules,{"requests":requests}), patch.dict(os.environ,{},clear=True):
            self.assertIs(transport.ScopedOllamaTransport(origin,self.model,10)._verify,True)

    def test_explicit_provider_and_no_model_name_routing_or_ambient_api_key(self):
        requests, session, calls=fake_requests(Reply())
        class Ollama:
            pass
        def construct(*, config, examples, use_schema_constraints):
            model=Ollama()
            model._model=config.model_id
            model._model_url=config.provider_kwargs["model_url"]
            model._api_key=config.provider_kwargs["api_key"]
            return model
        factory=SimpleNamespace(ModelConfig=SimpleNamespace,create_model=Mock(side_effect=construct))
        modules={"requests":requests,"langextract":SimpleNamespace(factory=factory),
                 "langextract.providers.ollama":SimpleNamespace(OllamaLanguageModel=Ollama)}
        with patch.dict(sys.modules,modules), patch.object(transport,"version",return_value="1.7.2"), patch.dict(os.environ,
            {"GEMINI_API_KEY":"ambient","OPENAI_API_KEY":"ambient","LANGEXTRACT_API_KEY":"ambient"},clear=True):
            for model_name in ("gemma4:12b","qwen3.5:latest","gemini-cloud-looking","gpt-cloud-looking"):
                scoped=transport.create_scoped_ollama(model_name,self.origin,
                    params={"timeout":10,"max_workers":1},examples=[])
                config=factory.create_model.call_args.kwargs["config"]
                self.assertEqual(config.provider,"OllamaLanguageModel")
                self.assertEqual(config.model_id,model_name)
                self.assertIsNone(config.provider_kwargs["api_key"])
                self.assertEqual(config.provider_kwargs["base_url"],self.origin)
                self.assertIsInstance(scoped._requests,transport.ScopedOllamaTransport)
            factory.create_model.side_effect=lambda **kwargs: object()
            with self.assertRaises(ValueError):
                transport.create_scoped_ollama(self.model,self.origin,params={"timeout":10},examples=[])
        self.assertFalse(calls)
