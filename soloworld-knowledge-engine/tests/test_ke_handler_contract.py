"""Link exact generated KE source contracts to actual socket-free handler dispatch.

This is not an HTTP listener, framework parser, Keycloak, normative schema,
positive protected-route or effective runtime profile qualification.
"""
from contextlib import ExitStack, contextmanager
from email.message import Message
import hashlib
import io
import json
from pathlib import Path
import re
import socket
import threading
import unittest
from unittest.mock import patch

from knowledge_engine import collaborative_http as http

ROOT = Path(__file__).resolve().parents[1]
ACTIVE_SHA = "26b135989b3661258881a0451a29bcbc375acbf9aaf9624f282dd9f820e810a2"
READ_ONLY_SHA = "fdb5c4f0a1062f6b0255e7734176fbc485271491f3a3dd31e97002558741a3e1"
HANDLER_BLOB = "7d09152f41e43b7ad3028bdd10026c809691d043"
EXACT_PAIRS = {
    ("GET", "/health"), ("GET", "/v1/admin/audit"), ("GET", "/v1/me"),
    ("GET", "/v1/revisions"), ("GET", "/v1/revisions/{document}/{revision}/candidates"),
    ("GET", "/v1/revisions/{document}/{revision}/identity-links"),
    ("GET", "/v1/workspace/revisions"),
    ("GET", "/v1/workspace/revisions/{document}/{revision}/candidates"),
    ("GET", "/v1/workspace/revisions/{document}/{revision}/candidates/{candidate}/approved-receipt"),
    ("POST", "/v1/admin/revisions/{document}/{revision}/candidates/{candidate}/review"),
    ("POST", "/v1/admin/revisions/{document}/{revision}/identity-links"),
    ("POST", "/v1/workspace/guarded-receipt-lifecycle"),
}


class NoAccess:
    def __getattribute__(self, _):
        raise AssertionError("workspace access prohibited")


class NoBody:
    def read(self, *_):
        raise AssertionError("request body access prohibited")


def unexpected(*_args, **_kwargs):
    raise AssertionError("network, provider, or worker construction prohibited")


class CaptureBase:
    """Only the server constructor's Handler class is captured; never bind."""
    def __init__(self, address, handler):
        if address != ("127.0.0.1", 0):
            raise AssertionError("unexpected fixture address")
        self.handler = handler


@contextmanager
def capture_handler(*, read_only):
    with ExitStack() as stack:
        stack.enter_context(patch.object(http, "ThreadingHTTPServer", CaptureBase))
        stack.enter_context(patch.object(socket, "socket", side_effect=unexpected))
        stack.enter_context(patch.object(threading.Thread, "start", side_effect=unexpected))
        stack.enter_context(patch.multiple(
            http, Workspace=unexpected, IntrospectionVerifier=unexpected,
            EvidenceClient=unexpected, engine_discovery=unexpected,
        ))
        server = http.create_server(("127.0.0.1", 0),
                                    None if read_only else NoAccess(),
                                    None if read_only else unexpected,
                                    read_only=read_only)
        assert server._poll is None
        yield server.handler
        assert server._poll is None


def dispatch(handler_type, method, path):
    # Real BaseHTTPRequestHandler send_response/send_header/end_headers and
    # the actual nested Handler._dispatch/_send. Deliberately no setup(),
    # socket, network HTTP parsing, serve_forever or actual request body.
    handler = object.__new__(handler_type)
    handler.path = path
    handler.command = method
    handler.request_version = "HTTP/1.1"
    handler.requestline = method + " " + path + " HTTP/1.1"
    handler.headers = Message()
    handler.rfile = NoBody()
    handler.wfile = io.BytesIO()
    getattr(handler, "do_" + method)()
    headers, body = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    first, *lines = headers.decode("latin-1").split("\r\n")
    code = int(first.split(" ", 2)[1])
    fields = {}
    for line in lines:
        name, value = line.split(":", 1)
        name = name.lower()
        if name in fields:
            raise AssertionError("duplicate HTTP header")
        fields[name] = value.strip()
    return code, fields, body


def literal(template):
    values = {"document": "a" * 64, "revision": "b" * 64,
              "candidate": "cand-" + "c" * 16}
    result = re.sub(r"\{([a-z]+)\}", lambda m: values[m[1]], template)
    if "{" in result or "}" in result:
        raise AssertionError("unknown route template")
    return result


def stable_id(method, path):
    raw = json.dumps(["ke", method, path], ensure_ascii=True,
                     sort_keys=True, separators=(",", ":")).encode("ascii")
    return "ke_" + method.lower() + "_" + hashlib.sha256(raw).hexdigest()[:16]


def roster(spec):
    return {(m.upper(), p): op for p, item in spec["paths"].items()
            for m, op in item.items()}


def exact_artifact(name, expected):
    raw = (ROOT / "docs/contracts/generated" / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise AssertionError("generated artifact drift")
    return json.loads(raw)


class KeHandlerContractControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(http.__file__).read_bytes()
        header = b"blob " + str(len(source)).encode("ascii") + b"\0"
        if hashlib.sha1(header + source).hexdigest() != HANDLER_BLOB:
            raise AssertionError("handler source drift")
        cls.active = exact_artifact("openapi-active-source.json", ACTIVE_SHA)
        cls.readonly = exact_artifact("openapi-read-only.json", READ_ONLY_SHA)
        cls.rows = roster(cls.active)

    def assert_wire_shape(self, spec, operation, result, expected_status, expected_body):
        code, headers, body = result
        self.assertEqual(code, expected_status)
        self.assertEqual(headers["content-type"], "application/json; charset=utf-8")
        self.assertEqual(headers["content-length"], str(len(body)))
        self.assertEqual(headers["cache-control"], "no-store")
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(headers.get("www-authenticate"), "Bearer" if code == 401 else None)
        value = json.loads(body.decode("utf-8"))
        self.assertEqual(value, expected_body)
        response = operation["responses"].get(str(code), operation["responses"]["default"])
        ref = response["content"]["application/json"]["schema"]["$ref"]
        prefix = "#/components/schemas/"
        self.assertTrue(ref.startswith(prefix))
        shape = spec["components"]["schemas"][ref.removeprefix(prefix)]
        # Deliberately narrow literal shape comparison, not a JSON Schema
        # validator or a substitute for normative contract qualification.
        self.assertEqual(shape["type"], "object")
        self.assertIs(shape["additionalProperties"], False)
        self.assertEqual(set(value), set(shape["required"]))
        self.assertEqual(set(value), set(shape["properties"]))
        for key, field in shape["properties"].items():
            self.assertIs(type(value[key]), str)
            if "const" in field:
                self.assertEqual(value[key], field["const"])
            else:
                self.assertEqual(field, {"type": "string"})

    def test_exact_source_roster_and_shared_read_only_health_identity(self):
        self.assertEqual(set(self.rows), EXACT_PAIRS)
        self.assertEqual(len(self.rows), 12)
        self.assertEqual(set(roster(self.readonly)), {("GET", "/health")})
        for pair, op in self.rows.items():
            self.assertEqual(op["operationId"], stable_id(*pair))
        self.assertEqual(self.readonly["paths"]["/health"]["get"]["operationId"],
                         self.rows["GET", "/health"]["operationId"])
        for spec in (self.active, self.readonly):
            self.assertEqual(spec["x-swi-runtime"], "NOT_RUN")
            self.assertIs(spec["x-swi-executeAllowed"], False)

    def test_read_only_health_wire_matches_exact_literal_schema(self):
        with capture_handler(read_only=True) as handler:
            op = self.readonly["paths"]["/health"]["get"]
            self.assertEqual(op["security"], [])
            self.assert_wire_shape(self.readonly, op, dispatch(handler, "GET", "/health"),
                                   200, {"status": "ok", "mode": "read-only"})

    def test_read_only_denies_every_other_declared_pair_without_body_or_workspace(self):
        with capture_handler(read_only=True) as handler:
            op = self.readonly["paths"]["/health"]["get"]
            for method, template in sorted(EXACT_PAIRS - {("GET", "/health")}):
                with self.subTest(method=method, template=template):
                    self.assert_wire_shape(self.readonly, op, dispatch(handler, method, literal(template)),
                                           404, {"error": "Route not found"})

    def test_active_health_is_process_only_without_authority_or_provider_calls(self):
        with capture_handler(read_only=False) as handler:
            op = self.rows["GET", "/health"]
            self.assertEqual(op["security"], [])
            self.assert_wire_shape(self.active, op, dispatch(handler, "GET", "/health"),
                                   200, {"status": "ok", "mode": "active", "scope": "process-only"})

    def test_active_declared_human_routes_deny_missing_auth_and_machine_route_held(self):
        with capture_handler(read_only=False) as handler:
            for pair in sorted(EXACT_PAIRS - {("GET", "/health")}):
                method, template = pair
                op = self.rows[pair]
                with self.subTest(method=method, template=template):
                    if template == "/v1/workspace/guarded-receipt-lifecycle":
                        self.assertEqual(op["security"], [{"lifecycleKey": []}])
                        expected = 404, {"error": "Route not found"}
                    else:
                        self.assertEqual(op["security"], [{"humanBearer": []}])
                        expected = 401, {"error": "Authentication required"}
                    self.assert_wire_shape(self.active, op, dispatch(handler, method, literal(template)),
                                           *expected)

    def test_read_only_health_aliases_and_non_get_denied(self):
        with capture_handler(read_only=True) as handler:
            op = self.readonly["paths"]["/health"]["get"]
            for method, path in (
                    ("GET", "/health?probe=1"), ("POST", "/health"), ("GET", "/health/"),
                    ("GET", "/%68ealth"), ("GET", "http://fixture.invalid/health")):
                with self.subTest(method=method, path=path):
                    self.assert_wire_shape(self.readonly, op, dispatch(handler, method, path),
                                           404, {"error": "Route not found"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
