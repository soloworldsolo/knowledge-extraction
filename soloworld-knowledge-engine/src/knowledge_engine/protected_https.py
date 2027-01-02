"""Bounded fixed-origin HTTPS transport; no enrollment or dispatch authority.

Only dedicated fixed issuer JWKS/client-credential and canonical packet/observe
wire paths are supported. An authenticated runtime must separately authorize
every request.
The optional aiohttp client owns one connection per request, no fallback.
"""
import asyncio
from hashlib import sha256
from importlib.metadata import version
import re
import ssl
from urllib.parse import urlencode, urlsplit
import time

from knowledge_engine.evidence_client import EvidenceError
from knowledge_engine.private_canonical_evidence import _digest, _uuid
from knowledge_engine.tls_trust import client_tls_context
from knowledge_engine.canonical_job_packet import _decode, _MAX_METADATA, _MAX_WIRE

_DEADLINE = 4.0
_MAX_JWKS = 65536
_MAX_HEADERS = 32
_MAX_HEADER_BYTES = 32768
_JWKS_SUFFIX = "/protocol/openid-connect/certs"
_TOKEN_SUFFIX = "/protocol/openid-connect/token"
_PATHS = {"packet": "/internal/private-ke/v2/packet", "observe": "/internal/private-ke/v2/observe"}
_BEARER = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_ISSUER_TLS12_CIPHERS = (
    "ECDHE-RSA-AES256-GCM-SHA384:ECDHE-RSA-AES128-GCM-SHA256:"
    "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-ECDSA-AES128-GCM-SHA256:"
    "ECDHE-RSA-CHACHA20-POLY1305:ECDHE-ECDSA-CHACHA20-POLY1305"
)


def _need(ok):
    if not ok:
        raise EvidenceError("Protected HTTPS withheld")


def _origin(value):
    _need(type(value) is str and 0 < len(value) <= 520)
    parsed = urlsplit(value)
    _need(parsed.scheme == "https" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
          and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment
          and parsed.port is not None and 1024 <= parsed.port <= 65535 and parsed.path == ""
          and value == "https://" + parsed.netloc)
    expected_netloc = ("[::1]" if parsed.hostname == "::1" else parsed.hostname) + ":" + str(parsed.port)
    _need(parsed.netloc == expected_netloc)
    # No DNS, even for the explicitly pinned localhost certificate identity.
    numeric = "[::1]" if parsed.hostname == "::1" else "127.0.0.1"
    return parsed.hostname, parsed.netloc, "https://" + numeric + ":" + str(parsed.port)


class ProtectedHttps:
    """Actual network transport, disabled by the application admission gate.

    Configure exactly one of the reviewed issuer JWKS URL or BFF origin.
    No job/actor enrollment is implied by TLS, JWT or successful response.
    """

    def __init__(self, origin, *, ca_pem, ca_sha256, jwks_path=None, token_path=None):
        try:
            self._server_name, self._host, self._numeric_origin = _origin(origin)
            _need(type(ca_pem) is bytes and 0 < len(ca_pem) <= 65536
                  and _digest(ca_sha256) and sha256(ca_pem).hexdigest() == ca_sha256)
            _need(jwks_path is None or token_path is None)
            for path, suffix in ((jwks_path, _JWKS_SUFFIX), (token_path, _TOKEN_SUFFIX)):
                _need(path is None or (type(path) is str and len(path) <= 520
                      and path.endswith(suffix) and re.fullmatch(r"/[A-Za-z0-9._~/-]+", path) is not None
                      and all(part not in ("", ".", "..") for part in path.split("/")[1:])))
            _need(version("aiohttp") == "3.14.1")
            import aiohttp
            self._aiohttp = aiohttp
            self._jwks_path, self._token_path = jwks_path, token_path
            self._context = client_tls_context(pinned_ca=ca_pem.decode("ascii"))
            # Only the fixed, pinned issuer JWKS/token paths support existing
            # local TLS1.2 relays, using forward-secret AEAD suites. Packet and
            # observe retain TLS1.3. Negotiation is one handshake, never retry.
            issuer = jwks_path is not None or token_path is not None
            self._context.minimum_version = ssl.TLSVersion.TLSv1_2 if issuer else ssl.TLSVersion.TLSv1_3
            if issuer:
                self._context.set_ciphers(_ISSUER_TLS12_CIPHERS)
        except Exception:
            pass
        else:
            return
        raise EvidenceError("Protected HTTPS withheld") from None

    def __repr__(self):
        return "ProtectedHttps [fixed origin; redacted]"

    def jwks(self, *, deadline=None):
        _need(self._jwks_path is not None)
        if deadline is None:
            return self._run("GET", self._jwks_path, None, {}, _MAX_JWKS)
        return self._run("GET", self._jwks_path, None, {}, _MAX_JWKS, deadline=deadline)

    def client_credentials(self, client, secret, *, deadline, scope):
        _need(self._token_path is not None and type(client) is str
              and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", client) is not None
              and type(secret) is str and 0 < len(secret) <= 512
              and all(32 < ord(c) < 127 for c in secret))
        _need(scope in ("ke-dispatch","ke-packet","ke-result-pull","ke-result-response"))
        form = {"grant_type": "client_credentials", "client_id": client, "client_secret": secret, "scope": scope}
        body = urlencode(form).encode("ascii")
        return self._run("POST", self._token_path, body,
            {"Content-Type": "application/x-www-form-urlencoded"}, _MAX_METADATA, deadline=deadline)

    def job(self, operation, request, *, bearer, capability, deadline=None):
        try:
            _need(self._jwks_path is None and self._token_path is None and operation in _PATHS and type(request) is bytes
                  and 0 < len(request) <= 4096 and type(bearer) is str and 0 < len(bearer) <= 16384
                  and _BEARER.fullmatch(bearer) is not None and _digest(capability))
            value = _decode(request, 4096)
            _need(type(value) is dict and set(value) == {"jobId", "attemptId", "nonce"}
                  and _uuid(value["jobId"]) and _uuid(value["attemptId"]) and _digest(value["nonce"]))
            arguments = ("POST", _PATHS[operation], request,
                {"Authorization": "Bearer " + bearer, "X-KE-Job-Capability": capability,
                 "Content-Type": "application/json"}, _MAX_WIRE if operation == "packet" else _MAX_METADATA)
            response = self._run(*arguments) if deadline is None else self._run(*arguments, deadline=deadline)
        except Exception:
            pass
        else:
            return response
        raise EvidenceError("Protected HTTPS withheld") from None

    def _run(self, method, path, body, headers, maximum, *, deadline=None):
        try:
            # This is the existing synchronous server/provider boundary.
            # Never nest a loop or spawn a worker/thread for request cleanup.
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                raise EvidenceError("Protected HTTPS withheld")
            _need(deadline is None or type(deadline) is float and time.monotonic() < deadline)
            return asyncio.run(self._request(method, path, body, headers, maximum, deadline=deadline))
        except Exception:
            pass
        raise EvidenceError("Protected HTTPS withheld") from None

    async def _request(self, method, path, body, headers, maximum, *, deadline=None):
        aiohttp = self._aiohttp
        loop = asyncio.get_running_loop()
        remaining = _DEADLINE if deadline is None else min(_DEADLINE, deadline - time.monotonic())
        _need(remaining > 0)
        deadline = loop.time() + remaining
        trace = aiohttp.TraceConfig()
        opened = False

        async def one_connection(*_):
            # aiohttp may otherwise retry a disconnected GET. One fresh
            # connector without pooling; refuse a second connection creation
            # before socket I/O even if the library attempts a retry.
            nonlocal opened
            _need(not opened)
            opened = True

        trace.on_connection_create_start.append(one_connection)
        connector = aiohttp.TCPConnector(ssl=self._context, force_close=True, limit=1,
                                         use_dns_cache=False, happy_eyeballs_delay=None)
        try:
            async with asyncio.timeout_at(deadline):
                # Connector ownership remains here for explicit abort in finally.
                async with aiohttp.ClientSession(connector=connector, connector_owner=False,
                        timeout=aiohttp.ClientTimeout(total=remaining), trust_env=False,
                        cookie_jar=aiohttp.DummyCookieJar(), auto_decompress=False,
                        max_line_size=2048, max_field_size=8192, max_headers=_MAX_HEADERS,
                        read_bufsize=8192, trace_configs=[trace]) as client:
                    async with client.request(method, self._numeric_origin + path, data=body,
                            headers={"Host": self._host, "Accept": "application/json",
                                     "Accept-Encoding": "identity", **headers},
                            allow_redirects=False, server_hostname=self._server_name,
                            proxy=None) as response:
                        raw_headers = response.raw_headers
                        _need(response.status == 200 and not response.history
                              and len(raw_headers) <= _MAX_HEADERS
                              and sum(len(k) + len(v) + 4 for k, v in raw_headers) <= _MAX_HEADER_BYTES)
                        types = response.headers.getall("Content-Type", [])
                        encodings = response.headers.getall("Content-Encoding", [])
                        lengths = response.headers.getall("Content-Length", [])
                        transfers = response.headers.getall("Transfer-Encoding", [])
                        _need(len(types) == 1 and response.content_type == "application/json"
                              and (not encodings or len(encodings) == 1 and encodings[0].lower() == "identity")
                              and ((len(lengths) == 1 and not transfers) or
                                   (not lengths and len(transfers) == 1 and transfers[0].lower() == "chunked")))
                        length = None
                        if lengths:
                            _need(re.fullmatch(r"[0-9]{1,8}", lengths[0]) is not None)
                            length = int(lengths[0])
                            _need(0 < length <= maximum)
                        result = bytearray()
                        async for chunk in response.content.iter_chunked(8192):
                            _need(loop.time() < deadline and len(result) + len(chunk) <= maximum)
                            result.extend(chunk)
                        _need(bool(result) and (length is None or len(result) == length)
                              and loop.time() < deadline)
        finally:
            # Immediate owned connection abort, not a graceful TLS close that
            # can await an untrusted peer. No unbounded join or repeated send.
            await connector.close(abort_ssl=True)
        _need(loop.time() < deadline)
        return bytes(result)
