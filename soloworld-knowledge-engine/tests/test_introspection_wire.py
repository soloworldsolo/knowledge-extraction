"""Model-free, socket-free introspection wire and deadline tests."""
from email.message import Message
import io
import json
from unittest import TestCase
from unittest.mock import patch

from knowledge_engine import collaborative_auth as auth

URL = "https://id.invalid/realms/fixture/protocol/openid-connect/token/introspect"
ISSUER = URL.removesuffix("/protocol/openid-connect/token/introspect")
CLAIMS = {"active": True, "iss": ISSUER, "aud": "resource", "azp": "human", "sub": "fixture",
          "exp": 200, "token_type": "Bearer", "soloworld_role": "ADMINISTRATOR"}


class Reply(io.BytesIO):
    def __init__(self, body=None, *, status=200, origin=URL, fields=None, on_read=None):
        super().__init__(json.dumps(CLAIMS).encode() if body is None else body)
        self.status, self.origin, self.on_read = status, origin, on_read
        self.headers = Message()
        for key, value in fields if fields is not None else [("Content-Type", "application/json")]:
            self.headers.add_header(key, value)
        self.reads = 0

    def geturl(self):
        return self.origin

    def read1(self, n):
        self.reads += 1
        if self.on_read:
            self.on_read(self.reads)
        return super().read1(n)


class IntrospectionWireTests(TestCase):
    def verifier(self, clock=lambda: 100):
        return auth.IntrospectionVerifier(URL, ISSUER, "resource", "resource", "synthetic", clock=clock,
                                          human_client_id="human")

    def withheld(self, reply, **kwargs):
        verifier = self.verifier(**kwargs)
        with patch.object(verifier._opener, "open", return_value=reply) as opened:
            with self.assertRaisesRegex(auth.IdentityUnavailable, "^Identity provider unavailable$"):
                verifier("synthetic-token")
            opened.assert_called_once()
        self.assertTrue(reply.closed)

    def test_exact_json_authority_and_token_denial(self):
        verifier = self.verifier()
        reply = Reply()
        with patch.object(verifier._opener, "open", return_value=reply) as opened:
            self.assertEqual(verifier("synthetic-token"), auth.Principal("fixture", "ADMINISTRATOR"))
            self.assertEqual(opened.call_args.kwargs["timeout"], 5)
            self.assertEqual(opened.call_args.args[0].get_header("Accept-encoding"), "identity")
        self.assertTrue(reply.closed)
        for mutation in ({"exp": 100}, {"iss": ISSUER + "-wrong"}, {"aud": "other"}, {"active": False}):
            with patch.object(verifier._opener, "open", return_value=Reply(json.dumps({**CLAIMS, **mutation}).encode())):
                self.assertIsNone(verifier("synthetic-token"))

    def test_non_200_wrong_url_and_ambiguous_headers_refused_before_body(self):
        for reply in (Reply(status=201), Reply(status=204), Reply(origin=URL + "-wrong"),
                      Reply(fields=[]), Reply(fields=[("Content-Type", "text/html")]),
                      Reply(fields=[("Content-Type", "application/json"), ("Content-Type", "application/json")]),
                      Reply(fields=[("Content-Type", "application/json"), ("Content-Encoding", "gzip")]),
                      Reply(fields=[("Content-Type", "application/json"), ("Content-Encoding", "identity"), ("Content-Encoding", "identity")]),
                      Reply(fields=[("Content-Type", "application/json"), ("Content-Length", "32769")]),
                      Reply(fields=[("Content-Type", "application/json"), ("Content-Length", "1"), ("Content-Length", "1")])):
            with self.subTest(status=reply.status, fields=list(reply.headers.items())):
                self.withheld(reply)
                self.assertEqual(reply.reads, 0)

    def test_non_utf8_bom_duplicate_and_oversize_are_withheld(self):
        raw = json.dumps(CLAIMS).encode()
        for body in (b"\xef\xbb\xbf" + raw, raw.decode().encode("utf-16"), raw.decode().encode("utf-32"),
                     b"\xff", b'{"active":true,"active":true}', b"x" * 32769):
            self.withheld(Reply(body))
        self.withheld(Reply(fields=[("Content-Type", "application/json"), ("Content-Length", str(len(raw) + 1))]))

    def test_slow_headers_and_body_cannot_yield_authorization(self):
        now = [0.0]
        verifier = self.verifier()
        reply = Reply()
        def slow_headers(*_, **__):
            now[0] = 5.0
            return reply
        with patch.object(auth.time, "monotonic", side_effect=lambda: now[0]), patch.object(verifier._opener, "open", side_effect=slow_headers):
            with self.assertRaises(auth.IdentityUnavailable):
                verifier("synthetic-token")
        self.assertTrue(reply.closed)
        self.assertEqual(reply.reads, 0)
        now[0] = 0
        reply = Reply(on_read=lambda _: now.__setitem__(0, 5.0))
        with patch.object(auth.time, "monotonic", side_effect=lambda: now[0]):
            self.withheld(reply)
        self.assertEqual(reply.reads, 1)

    def test_expiry_and_deadline_at_release(self):
        verifier = self.verifier(clock=lambda: next(times))
        times = iter((100, 200))
        with patch.object(verifier._opener, "open", return_value=Reply()):
            self.assertIsNone(verifier("synthetic-token"))
        now = [0.0]
        clock_calls = [0]
        def delayed_clock():
            clock_calls[0] += 1
            if clock_calls[0] == 2:
                now[0] = 5
            return 100
        with patch.object(auth.time, "monotonic", side_effect=lambda: now[0]):
            self.withheld(Reply(), clock=delayed_clock)
