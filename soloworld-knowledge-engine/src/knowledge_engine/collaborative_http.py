"""Loopback-only authenticated collaborative Knowledge Extraction service."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import io
import json
import os
from pathlib import Path
import re
import ssl
import time
from socketserver import TCPServer
import threading
from urllib.parse import parse_qs, urlsplit

from knowledge_engine.collaborative import (
    Workspace, WorkspaceError, engine_discovery, validate_discovery_endpoint,
)
from knowledge_engine.discovery_configuration import (
    COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS, configured_discovery_timeout as _configured_discovery_timeout,
)
from knowledge_engine.collaborative_auth import (
    IdentityUnavailable, IntrospectionVerifier, Principal, validate_guarded_introspection_endpoint,
)
from knowledge_engine.evidence_client import EvidenceClient, _reject_constant, _unique_keys, validate_evidence_origin
from knowledge_engine.experimental_authority import configuration, checkpoint_factory, resolution_configuration
from knowledge_engine.case_authority import AuthorityMetrics, MeasuredEvidenceClient, case_configuration, write_metrics

_CANDIDATES = re.compile(r"/v1/revisions/([a-f0-9]{64})/([a-f0-9]{64})/candidates")
_REVIEW = re.compile(r"/v1/admin/revisions/([a-f0-9]{64})/([a-f0-9]{64})/candidates/(cand-[a-f0-9]{16})/review")
_IDENTITY = re.compile(r"/v1/revisions/([a-f0-9]{64})/([a-f0-9]{64})/identity-links")
_ADMIN_IDENTITY = re.compile(r"/v1/admin/revisions/([a-f0-9]{64})/([a-f0-9]{64})/identity-links")
_WORKSPACE_CANDIDATES = re.compile(r"/v1/workspace/revisions/([a-f0-9]{64})/([a-f0-9]{64})/candidates")
_APPROVED_RECEIPT = re.compile(
    r"/v1/workspace/revisions/([a-f0-9]{64})/([a-f0-9]{64})/candidates/(cand-[a-f0-9]{16})/approved-receipt"
)
_LIFECYCLE = "/v1/workspace/guarded-receipt-lifecycle"
_LIFECYCLE_KEY = re.compile(r"[A-Za-z0-9_-]{32,128}")
_TOKEN = re.compile(r"Bearer ([A-Za-z0-9+/_.~=-]{1,16384})", re.I)


def _workspace_options(query, *, candidates=False):
    try:
        params = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=6,
                          encoding="utf-8", errors="strict")
    except (ValueError, UnicodeError):
        raise WorkspaceError(422, "Invalid workspace catalogue parameters") from None
    known = {"offset", "limit", "generation"} | ({"view", "kind", "q"} if candidates else set())
    if params.keys() - known or any(len(value) != 1 for value in params.values()):
        raise WorkspaceError(422, "Invalid workspace catalogue parameters")
    def one(name, default=None):
        return params.get(name, [default])[0]
    offset, limit = one("offset", "0"), one("limit", "20")
    if not re.fullmatch(r"0|[1-9][0-9]{0,6}", offset) or not re.fullmatch(r"[1-9][0-9]?", limit):
        raise WorkspaceError(422, "Invalid workspace catalogue parameters")
    values = {"offset":int(offset), "limit":int(limit), "generation":one("generation")}
    if candidates:
        values.update(disposition=one("view"), kind=one("kind"), query=one("q"))
    return values


def _receipt_version(query):
    if not re.fullmatch(r"version=[1-9][0-9]{0,9}", query):
        raise WorkspaceError(422, "Specify one reviewed candidate version")
    return int(query.removeprefix("version="))


def create_server(address, workspace, verify_token, *, poll_interval=None, review_catalogue=False,
                  approved_receipts=False, lifecycle_key=None, read_only=False,
                  protected_dispatch=None, dispatch_tls=None, canonical_worker=None):
    """Bind loopback; poll_interval=None leaves scheduling to explicit poll_once."""
    if isinstance(workspace, Workspace) and workspace._native_fixture is not None:
        raise ValueError("Native fixture cannot be exposed by HTTP")
    if protected_dispatch is not None:
        from knowledge_engine.canonical_dispatch import CanonicalDispatchAdmission
        if (type(protected_dispatch) is not CanonicalDispatchAdmission
                or type(dispatch_tls) is not ssl.SSLContext
                or dispatch_tls.protocol != ssl.PROTOCOL_TLS_SERVER
                or dispatch_tls.minimum_version != ssl.TLSVersion.TLSv1_3
                or dispatch_tls.keylog_filename is not None
                or workspace is not None or verify_token is not None or poll_interval is not None
                or read_only or review_catalogue or approved_receipts or lifecycle_key is not None):
            raise ValueError("Protected KE dispatch mode requires exact isolated TLS admission")
        if canonical_worker is not None:
            from knowledge_engine.canonical_worker import CanonicalNativeWorker
            if type(canonical_worker) is not CanonicalNativeWorker or canonical_worker._admission is not protected_dispatch:
                raise ValueError("Protected worker admission mismatch")
    elif dispatch_tls is not None or canonical_worker is not None:
        raise ValueError("Protected KE dispatch TLS is not independently enabled")
    if address[0] != "127.0.0.1":
        raise ValueError("Bind collaborative API only to 127.0.0.1")
    if type(read_only) is not bool or (read_only and (workspace is not None or verify_token is not None or poll_interval is not None
            or review_catalogue or approved_receipts or lifecycle_key is not None)):
        raise ValueError("Read-only startup cannot enable workspace or polling")
    if lifecycle_key is not None and (
            not workspace._guarded_admission or type(lifecycle_key) is not str
            or not _LIFECYCLE_KEY.fullmatch(lifecycle_key)):
        raise ValueError("Receipt lifecycle requires separate guarded service configuration")
    if poll_interval is not None and (type(poll_interval) is not int or not 30 <= poll_interval <= 3600):
        raise ValueError("Polling interval must be 30–3600 seconds")

    class ProtectedReader(io.RawIOBase):
        """One accepted protected socket; every read shares one ACK deadline."""
        def __init__(self, connection, deadline):
            super().__init__()
            self.connection, self.deadline = connection, deadline

        def readable(self):
            return True

        def readinto(self, target):
            remaining = self.deadline-time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Protected KE connection deadline")
            self.connection.settimeout(remaining)
            count = self.connection.recv_into(target)
            if time.monotonic() >= self.deadline:
                raise TimeoutError("Protected KE connection deadline")
            return count

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            if protected_dispatch is None:
                self.request.settimeout(10)
                super().setup()
                return
            deadline = self.request._ke_dispatch_deadline
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Protected KE connection deadline")
            self.request.settimeout(remaining)
            self.request.do_handshake()
            if time.monotonic() >= deadline:
                raise TimeoutError("Protected KE connection deadline")
            super().setup()
            # Replace the ordinary inactivity-only buffered socket reader
            # before BaseHTTPRequestHandler parses the request line/headers.
            self.rfile.close()
            self.rfile = io.BufferedReader(ProtectedReader(self.connection,deadline))

        def log_message(self, *_):
            # The path may contain a workspace document ID; don't log it.
            pass

        def _send(self, code, result):
            body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if code == 401:
                self.send_header("WWW-Authenticate", "Bearer")
            self.end_headers()
            self.wfile.write(body)

        def _subject(self):
            values = self.headers.get_all("Authorization", [])
            match = _TOKEN.fullmatch(values[0]) if len(values) == 1 else None
            if match is None:
                raise WorkspaceError(401, "Authentication required")
            principal = verify_token(match.group(1))
            if type(principal) is not Principal:
                raise WorkspaceError(401, "Authentication required")
            return principal

        def _body(self):
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get_all("Transfer-Encoding") or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0]):
                raise WorkspaceError(400, "Expected a bounded JSON body")
            length = int(lengths[0])
            if not 0 < length <= 16384:
                raise WorkspaceError(413, "JSON body exceeds limit")
            if self.headers.get_content_type() != "application/json":
                raise WorkspaceError(415, "Expected application/json")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise WorkspaceError(400, "Incomplete JSON body")
            try:
                value = json.loads(raw, object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
            except (ValueError, RecursionError):
                raise WorkspaceError(400, "Invalid JSON body") from None
            if type(value) is not dict:
                raise WorkspaceError(422, "Expected a JSON object")
            return value

        def _require_same_principal(self, subject):
            if self._subject() != subject:
                raise WorkspaceError(403, "Workspace permission changed; sign in again")

        def _workspace_read(self, subject, operation, *args, **params):
            try:
                result = operation(subject, *args, **params)
            except (KeyError, TypeError, OverflowError):
                raise WorkspaceError(503, "Workspace catalogue unavailable") from None
            self._require_same_principal(subject)
            return result

        def _read(self, subject, operation, *args):
            # Guarded read authorization is rechecked immediately before
            # release, including direct incumbent-shaped URLs and history.
            if workspace._guarded_admission:
                return self._workspace_read(subject,operation,*args)
            return operation(subject,*args)

        def _native_dispatch(self):
            from knowledge_engine.evidence_client import EvidenceError
            deadline = self.connection._ke_dispatch_deadline
            self.close_connection = True
            def single(name):
                values = self.headers.get_all(name, [])
                return values[0] if len(values) == 1 else None
            bearer = single("Authorization")
            capability = single("X-KE-Job-Capability")
            length = single("Content-Length")
            media = single("Content-Type")
            if (not isinstance(self.connection, ssl.SSLSocket)
                    or self.connection.version() != "TLSv1.3"
                    or bearer is None or re.fullmatch(r"Bearer [A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", bearer) is None
                    or len(bearer) > 16391 or capability is None
                    or re.fullmatch(r"[a-f0-9]{64}", capability) is None
                    or any(self.headers.get_all(k) for k in ("Cookie","Origin","X-API-Key","Transfer-Encoding","Content-Encoding"))
                    or media is None or re.fullmatch(r"(?i)application/json(?:;\s*charset=utf-8)?",media) is None
                    or length is None or re.fullmatch(r"[1-9][0-9]{0,4}",length) is None or int(length)>16384):
                self._send(403, {"error":"Canonical dispatch withheld"})
                return
            response_started, result = False, None
            try:
                size = int(length)
                raw = bytearray()
                while len(raw) < size:
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    self.connection.settimeout(remaining)
                    part = self.rfile.read1(min(size-len(raw),8192))
                    if not part:
                        raise ValueError
                    raw.extend(part)
                result = protected_dispatch.receive(bytes(raw),sender_bearer=bearer[7:],
                    capability=capability,deadline=deadline)
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                self.connection.settimeout(remaining)
                protected_dispatch.authorize_ack(result,deadline=deadline)
                response_started = True
                self._send(202,result)
            except (EvidenceError, ValueError, OSError):
                # Once an ACK began, never issue a second response. A lost
                # response leaves the exact durable admission without replay.
                if response_started:
                    return
                if result is not None:
                    # The exact durable pending intent remains sealed, but
                    # no worker may take an admission whose ACK never began.
                    protected_dispatch.withdraw_pending_ack(result)
                # No private error, credential, job ID or packet in held response.
                try:
                    self.connection.settimeout(0.1)
                    self._send(503, {"error":"Canonical dispatch withheld"})
                except OSError:
                    pass

        def _native_result(self):
            from knowledge_engine.evidence_client import EvidenceError
            self.close_connection = True
            deadline = self.connection._ke_dispatch_deadline
            def single(name):
                values = self.headers.get_all(name, [])
                return values[0] if len(values) == 1 else None
            bearer,length,media = (single(k) for k in ("Authorization","Content-Length","Content-Type"))
            if (not isinstance(self.connection,ssl.SSLSocket)
                    or self.connection.version() != "TLSv1.3"
                    or bearer is None or re.fullmatch(r"Bearer [A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",bearer) is None
                    or len(bearer)>16391
                    or any(self.headers.get_all(k) for k in ("Cookie","Origin","X-API-Key","X-KE-Job-Capability",
                                                            "Transfer-Encoding","Content-Encoding"))
                    or media is None or re.fullmatch(r"(?i)application/json(?:;\s*charset=utf-8)?",media) is None
                    or length is None or re.fullmatch(r"[1-9][0-9]{0,2}",length) is None or int(length)>512):
                self._send(403,{"error":"Canonical result withheld"})
                return
            response_started = False
            try:
                raw = self.rfile.read(int(length))
                if len(raw)!=int(length):
                    raise ValueError
                body,token,expires = protected_dispatch.pull_result(raw,sender_bearer=bearer[7:],deadline=deadline)
                remaining = min(deadline-time.monotonic(),expires-time.time())
                if remaining<=0:
                    raise TimeoutError
                self.connection.settimeout(remaining)
                response_started = True
                self.send_response(200)
                self.send_header("Content-Type","application/json; charset=utf-8")
                self.send_header("Content-Length",str(len(body)))
                self.send_header("Cache-Control","no-store")
                self.send_header("X-Content-Type-Options","nosniff")
                self.send_header("Authorization","Bearer "+token)
                self.end_headers()
                remaining = min(deadline-time.monotonic(),expires-time.time())
                if remaining<=0:
                    raise TimeoutError
                self.connection.settimeout(remaining)
                self.wfile.write(body)
            except (EvidenceError,ValueError,OSError):
                if not response_started:
                    try:
                        self.connection.settimeout(0.1)
                        self._send(503,{"error":"Canonical result withheld"})
                    except OSError:
                        pass

        def _dispatch(self, method):
            if protected_dispatch is not None:
                self.close_connection = True
                if method == "POST" and self.path == "/internal/private-ke/v2/dispatch":
                    self._native_dispatch()
                elif method == "POST" and self.path == "/internal/private-ke/v2/result" and protected_dispatch.result_enabled:
                    self._native_result()
                elif method == "GET" and self.path == "/health" and not self.headers.get_all("X-KE-Job-Capability"):
                    self._send(200, {"status":"ok","mode":"dispatch-admission"})
                else:
                    self._send(404, {"error":"Route not found"})
                return
            # Reserved machine-only namespace and capability header are never
            # sent to the legacy human introspection or Workspace path.
            # Even an explicit enable request is rejected at active startup
            # until actual scoped receiver and native durable binding exist.
            if (self.path.startswith("/internal/private-ke/") or self.path.split("?", 1)[0] == "/internal/private-ke"
                    or self.headers.get_all("X-KE-Job-Capability")):
                self._send(404, {"error":"Route not found"})
                return
            if read_only:
                if method == "GET" and self.path == "/health":
                    self._send(200, {"status":"ok","mode":"read-only"})
                else:
                    self._send(404, {"error":"Route not found"})
                return
            # Active process liveness, not a case/evidence/model readiness claim.
            # Do not contact identity authority, workspace or providers here.
            if method == "GET" and self.path == "/health":
                self._send(200, {"status":"ok","mode":"active","scope":"process-only"})
                return
            try:
                bound = 2048 if review_catalogue is True and self.path.startswith("/v1/workspace/") else 1024
                if len(self.path) > bound:
                    raise WorkspaceError(414, "Request path exceeds limit")
                path = urlsplit(self.path)
                if path.scheme or path.netloc or path.fragment:
                    raise WorkspaceError(400, "Invalid request path")
                if path.path == _LIFECYCLE:
                    if lifecycle_key is None or method != "POST" or path.query:
                        raise WorkspaceError(404,"Route not found")
                    values = self.headers.get_all("X-KE-Lifecycle-Key",[])
                    if (len(values) != 1 or not _LIFECYCLE_KEY.fullmatch(values[0])
                            or self.headers.get_all("Authorization") or self.headers.get_all("Cookie")
                            or self.headers.get_all("Origin")
                            or not hmac.compare_digest(values[0],lifecycle_key)):
                        raise WorkspaceError(403,"Receipt lifecycle permission denied")
                    result = workspace.guarded_receipt_lifecycle(self._body())
                    self._send(200,result)
                    return
                subject = self._subject()
                review_auth = ({"reauthorize":lambda: self._require_same_principal(subject)}
                               if workspace._guarded_admission else {})
                if method == "GET" and path.path == "/v1/me" and not path.query:
                    result = workspace.principal(subject)
                elif method == "GET" and review_catalogue is True and path.path == "/v1/workspace/revisions":
                    result = self._workspace_read(subject, workspace.workspace_revisions,
                                                  **_workspace_options(path.query))
                elif method == "GET" and review_catalogue is True and (hit := _WORKSPACE_CANDIDATES.fullmatch(path.path)):
                    result = self._workspace_read(subject, workspace.workspace_candidates, *hit.groups(),
                                                  **_workspace_options(path.query, candidates=True))
                elif method == "GET" and approved_receipts is True and (hit := _APPROVED_RECEIPT.fullmatch(path.path)):
                    result = self._workspace_read(subject, workspace.approved_candidate_receipt, *hit.groups(),
                                                  version=_receipt_version(path.query))
                elif method == "GET" and path.path == "/v1/revisions" and not path.query:
                    result = {"revisions": self._read(subject,workspace.revisions)}
                elif method == "GET" and (hit := _CANDIDATES.fullmatch(path.path)):
                    try:
                        q = parse_qs(path.query, strict_parsing=True, max_num_fields=1)
                    except ValueError:
                        raise WorkspaceError(422, "Specify one supported candidate view") from None
                    if q.keys() != {"view"} or len(q["view"]) != 1:
                        raise WorkspaceError(422, "Specify one supported candidate view")
                    result = {"candidates": self._read(subject,workspace.candidates,*hit.groups(),q["view"][0])}
                elif method == "GET" and path.path == "/v1/admin/audit" and not path.query:
                    result = {"audit": self._read(subject,workspace.audit)}
                elif method == "GET" and not path.query and (hit := _IDENTITY.fullmatch(path.path)):
                    result = {"identity_links":self._read(subject,workspace.identity_links,*hit.groups())}
                elif method == "POST" and not path.query and (hit := _ADMIN_IDENTITY.fullmatch(path.path)):
                    if workspace.principal(subject)["role"] != "ADMINISTRATOR":
                        raise WorkspaceError(403, "Workspace permission denied")
                    data = self._body()
                    if data.keys() != {"left","right","reason"}:
                        raise WorkspaceError(422, "Invalid identity link fields")
                    result = {"identity_link":workspace.link_identity(subject,*hit.groups(),**data,**review_auth)}
                elif method == "POST" and not path.query and (hit := _REVIEW.fullmatch(path.path)):
                    if workspace.principal(subject)["role"] != "ADMINISTRATOR":
                        raise WorkspaceError(403, "Workspace permission denied")
                    data = self._body()
                    expected = {"action","version","reason"}
                    if (not expected <= data.keys() or not data.keys() <= expected | {"edits","target","target_version"}
                            or type(data["version"]) is not int or not 0 < data["version"] <= 2147483647
                            or type(data["action"]) is not str):
                        raise WorkspaceError(422, "Invalid review fields")
                    if data["action"] == "edit":
                        allowed = expected | {"edits"}
                    elif data["action"] == "merge":
                        allowed = expected | {"target","target_version"}
                        if (type(data.get("target")) is not str or not re.fullmatch(r"cand-[a-f0-9]{16}",data["target"])
                                or type(data.get("target_version")) is not int
                                or not 1 <= data["target_version"] <= 2147483647):
                            raise WorkspaceError(422, "Invalid merge target/version")
                    else:
                        allowed = expected
                    if data.keys() != allowed:
                        raise WorkspaceError(422, "Invalid review fields")
                    if data["action"] in ("approve", "merge"):
                        # A fresh legacy witness read can outlast the initial
                        # token observation; reverify the same human afterwards.
                        review_auth = {"reauthorize":lambda: self._require_same_principal(subject)}
                    result = {"candidate":workspace.review(subject,*hit.groups(),**data,**review_auth)}
                else:
                    workspace.principal(subject)
                    raise WorkspaceError(404, "Route not found")
            except IdentityUnavailable:
                self._send(503, {"error":"Identity provider unavailable"})
                return
            except WorkspaceError as exc:
                self._send(exc.code, {"error":str(exc)})
                return
            except (OSError, TimeoutError, ValueError, KeyError, TypeError, OverflowError):
                self._send(503, {"error":"Workspace unavailable"})
                return
            self._send(200, result)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        request_queue_size = 16

        def __init__(self):
            self._slots = threading.BoundedSemaphore(8)
            self._stop_poll = threading.Event()
            self._poll = None
            self._worker = None
            super().__init__(address, Handler)
            if protected_dispatch is not None:
                try:
                    self.socket = dispatch_tls.wrap_socket(self.socket, server_side=True,
                        do_handshake_on_connect=False)
                except BaseException:
                    self.server_close()
                    raise

        def server_bind(self):
            # HTTPServer would resolve the fixed loopback address through DNS.
            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address

        def get_request(self):
            request,client = super().get_request()
            if protected_dispatch is not None:
                request._ke_dispatch_deadline = time.monotonic() + protected_dispatch.ACK_BUDGET_SECONDS
                request.settimeout(protected_dispatch.ACK_BUDGET_SECONDS)
            return request,client

        def handle_error(self, request, client_address):
            if protected_dispatch is None:
                return super().handle_error(request,client_address)
            # A malformed handshake or protected request must not log raw
            # headers, credentials, peer text or an internal traceback.

        def process_request(self, request, client_address):
            if not self._slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, client_address)
            except BaseException:
                self._slots.release()
                raise

        def process_request_thread(self, request, client_address):
            try:
                super().process_request_thread(request, client_address)
            finally:
                self._slots.release()

        def _poll_loop(self):
            while not self._stop_poll.is_set():
                try:
                    workspace.poll_once()
                except (ValueError,OSError):
                    pass
                self._stop_poll.wait(poll_interval)

        def _canonical_loop(self):
            from knowledge_engine.evidence_client import EvidenceError
            while protected_dispatch.wait_ready(self._stop_poll):
                try:
                    canonical_worker.run_once()
                except EvidenceError:
                    # A stale or withheld take is terminal, never replayed.
                    pass

        def serve_forever(self, poll_interval=0.5):
            if canonical_worker is not None:
                self._worker = threading.Thread(target=self._canonical_loop)
                self._worker.start()
            if discovery_interval is not None:
                self._poll = threading.Thread(target=self._poll_loop, daemon=True)
                self._poll.start()
            return super().serve_forever(poll_interval)

        def server_close(self):
            self._stop_poll.set()
            # An authorized in-flight discovery owns its terminal state;
            # do not pretend server_close has cancelled model calls.
            if self._poll is not None:
                self._poll.join()
            if protected_dispatch is not None:
                protected_dispatch.stop_worker()
                if self._worker is not None:
                    self._worker.join()
                protected_dispatch.close()
            return super().server_close()

    discovery_interval = poll_interval
    return Server()


_ACTIVE_SWITCHES = (
    "KE_GUARDED_EVIDENCE_ADMISSION",
    "KE_RAG_ACTIVATION_RECONCILIATION",
    "KE_NUMERIC_EVIDENCE_FIDELITY",
    "KE_CANONICAL_ANCHOR_RECOVERY",
    "KE_EXTRACTION_COMPLETENESS",
    "KE_GUARDED_RECEIPT_LIFECYCLE",
    "KE_REVIEW_WORKSPACE_CATALOGUE",
    "KE_APPROVED_CANDIDATE_RECEIPTS",
    "KE_CANONICAL_MACHINE_DISPATCH",
)


def _configured_port(env):
    raw_port = env["KE_COLLABORATIVE_PORT"]
    if not re.fullmatch(r"[1-9][0-9]{3,4}", raw_port):
        raise ValueError("Set an explicit nonprivileged collaborative port")
    port = int(raw_port)
    if not 1024 <= port <= 65535:
        raise ValueError("Set an explicit nonprivileged collaborative port")
    return port


def _active_options(env):
    """Validate operator switches and server configuration before opening a workspace."""
    flags = {}
    for name in _ACTIVE_SWITCHES:
        value = env.get(name, "0")
        if value not in ("0", "1"):
            raise ValueError("Invalid collaborative feature configuration")
        flags[name] = value == "1"
    if flags["KE_CANONICAL_MACHINE_DISPATCH"]:
        # The explicit protected admission server seam is source-qualified
        # separately. Actual owner enrollment and native worker composition
        # remain unavailable; never fall back to V1.
        raise ValueError("Canonical machine dispatch is not qualified")
    guarded = flags["KE_GUARDED_EVIDENCE_ADMISSION"]
    reconcile = flags["KE_RAG_ACTIVATION_RECONCILIATION"]
    if guarded and not reconcile:
        raise ValueError("Guarded admission requires activation reconciliation")
    port = _configured_port(env)
    raw_interval = env.get("KE_POLL_SECONDS", "60")
    if not re.fullmatch(r"[1-9][0-9]{1,3}", raw_interval):
        raise ValueError("Polling interval must be 30–3600 seconds")
    interval = int(raw_interval)
    if not 30 <= interval <= 3600:
        raise ValueError("Polling interval must be 30–3600 seconds")
    workspace = env["KE_WORKSPACE"]
    if (type(workspace) is not str or not workspace or workspace != workspace.strip()
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in workspace)):
        raise ValueError("Set an explicit canonical private workspace")
    workspace_path = Path(workspace)
    try:
        if (not workspace_path.is_absolute() or str(workspace_path) != workspace
                or workspace_path.resolve(strict=False) != workspace_path):
            raise ValueError("Set an explicit canonical private workspace")
    except (OSError, RuntimeError):
        raise ValueError("Set an explicit canonical private workspace") from None
    lifecycle_key = env["KE_GUARDED_LIFECYCLE_API_KEY"] if flags["KE_GUARDED_RECEIPT_LIFECYCLE"] else None
    if lifecycle_key is not None and (
            not guarded or not _LIFECYCLE_KEY.fullmatch(lifecycle_key)
            or lifecycle_key in {env["RAG_EVIDENCE_API_KEY"], env["KE_OIDC_CLIENT_SECRET"]}):
        raise ValueError("Set a distinct receipt lifecycle key")
    return flags, port, interval, workspace_path, lifecycle_key


def main():
    """Explicit startup configuration; no public listener or implicit endpoints."""
    env = os.environ
    if "KE_CANONICAL_MACHINE_DISPATCH" in env and env.get("KE_CANONICAL_MACHINE_DISPATCH") == "1":
        from knowledge_engine.literal_launcher import run_literal_launcher
        return run_literal_launcher(env, create_server)
    try:
        # Active service credentials must never leave this process over the
        # standalone client's intentionally supported disposable loopback HTTP.
        # Validate the exact configured origin before workspace/checkpoint
        # preparation, reading credential values or constructing transports.
        evidence_origin = env["RAG_EVIDENCE_ORIGIN"]
        validate_evidence_origin(evidence_origin, require_https=True)
        discovery_timeout = _configured_discovery_timeout(env)
        flags, port, interval, workspace_path, lifecycle_key = _active_options(env)
        guarded_admission = flags["KE_GUARDED_EVIDENCE_ADMISSION"]
        model, model_url = env["KE_LOCAL_MODEL"], env["KE_LOCAL_MODEL_URL"]
        validate_discovery_endpoint(model, model_url)
        # Human/OIDC trust is required for every active collaborative listener,
        # independent of optional evidence-processing capabilities.
        human_client = env["KE_OIDC_HUMAN_CLIENT_ID"]
        validate_guarded_introspection_endpoint(env["KE_OIDC_INTROSPECTION_URL"], env["KE_OIDC_ISSUER"],
            env["KE_OIDC_AUDIENCE"], env["KE_OIDC_CLIENT_ID"], human_client)
        checkpoints = configuration(env, guarded_admission)
        resolution = resolution_configuration(env, guarded_admission)
        if checkpoints is not None and not flags["KE_RAG_ACTIVATION_RECONCILIATION"]:
            raise ValueError("Experimental extraction requires guarded reconciliation")
        metrics = AuthorityMetrics() if checkpoints is not None else None
        evidence = (MeasuredEvidenceClient(evidence_origin, env["RAG_EVIDENCE_API_KEY"], metrics=metrics)
                    if metrics is not None else EvidenceClient(evidence_origin, env["RAG_EVIDENCE_API_KEY"]))
        verify = IntrospectionVerifier(env["KE_OIDC_INTROSPECTION_URL"], env["KE_OIDC_ISSUER"],
            env["KE_OIDC_AUDIENCE"], env["KE_OIDC_CLIENT_ID"], env["KE_OIDC_CLIENT_SECRET"],
            human_client_id=human_client)
        case_gate = case_configuration(env, checkpoints, metrics, discovery_timeout=discovery_timeout)
        extended = ({"checkpoint_factory": checkpoint_factory(
            checkpoints, env, lambda: workspace, case_gate=case_gate, discovery_timeout=discovery_timeout)}
                    if checkpoints is not None else {})
        workspace = Workspace(workspace_path, evidence,
            engine_discovery(evidence, model, model_url, timeout=discovery_timeout,
                             numeric_fidelity=flags["KE_NUMERIC_EVIDENCE_FIDELITY"],
                             canonical_anchor_recovery=flags["KE_CANONICAL_ANCHOR_RECOVERY"],
                             extraction_completeness=flags["KE_EXTRACTION_COMPLETENESS"], **extended),
            activation_reconciliation=flags["KE_RAG_ACTIVATION_RECONCILIATION"],
            guarded_admission=guarded_admission, reviewer_issuer=env["KE_OIDC_ISSUER"],
            **({"occurrence_compatibility": True} if checkpoints is not None else {}),
            **({"case_gate": case_gate} if case_gate is not None else {}),
            **({"evidence_resolution": resolution} if resolution is not None else {}))
    except (KeyError, ValueError, OSError):
        raise SystemExit("Incomplete or invalid private Knowledge Extraction configuration") from None
    try:
        with create_server(("127.0.0.1",port),workspace,verify,poll_interval=interval,
                           review_catalogue=flags["KE_REVIEW_WORKSPACE_CATALOGUE"],
                           approved_receipts=flags["KE_APPROVED_CANDIDATE_RECEIPTS"],
                           lifecycle_key=lifecycle_key) as server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        if metrics is not None:
            write_metrics(checkpoints, metrics)
    return 0

def main_read_only():
    """Explicit local readiness behind the existing HTTPS relay; no workspace access."""
    env = os.environ
    try:
        port = _configured_port(env)
    except (KeyError, ValueError, OSError):
        raise SystemExit("Incomplete or invalid private Knowledge Extraction configuration") from None
    with create_server(("127.0.0.1",port),None,None,read_only=True) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
