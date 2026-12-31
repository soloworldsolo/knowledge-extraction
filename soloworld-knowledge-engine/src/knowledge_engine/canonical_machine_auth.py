"""Dedicated signed machine JWT verifier; not a dispatch grant or enrollment.

No human introspection, token-selected key URL, network fallback, or runtime
registration. A future receiver must independently enroll this exact profile
and native durable job authority before using it. Synthetic tests use real
RS256 signatures; no actual issuer or credential is needed.
"""
from dataclasses import dataclass
from hashlib import sha256
import base64
import json
from importlib.metadata import version
import re
import ssl
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

from knowledge_engine.canonical_case_read import _issuer
from knowledge_engine.evidence_client import EvidenceError, _NoRedirect, _unique_keys, _reject_constant
from knowledge_engine.private_canonical_evidence import _digest
from knowledge_engine.tls_trust import client_tls_context

_MAX_JWKS = 65536
_MAX_JWT = 16384
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_KID = re.compile(r"[A-Za-z0-9_.-]{1,256}")
_B64 = re.compile(r"[A-Za-z0-9_-]+")
_CLAIMS = {"iss", "sub", "azp", "aud", "typ", "iat", "exp"}
_MAX_EPOCH = 253402300799


def _need(ok):
    if not ok:
        raise EvidenceError("Canonical machine authentication withheld")


def _json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                      parse_constant=_reject_constant)


def _segment(raw):
    _need(type(raw) is str and _B64.fullmatch(raw) is not None)
    decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    _need(base64.urlsafe_b64encode(decoded).decode("ascii").rstrip("=") == raw)
    return decoded


@dataclass(frozen=True, slots=True, repr=False)
class MachineJwtProfile:
    issuer: str
    subject: str
    client: str
    audience: str

    def __post_init__(self):
        _issuer(self.issuer)
        endpoint = urlsplit(self.issuer)
        _need(endpoint.hostname in ("localhost", "127.0.0.1", "::1")
              and endpoint.port is not None and 1024 <= endpoint.port <= 65535
              and type(self.subject) is str and 0 < len(self.subject) <= 256
              and all(not c.isspace() and 32 < ord(c) < 127 for c in self.subject)
              and all(type(x) is str and _ID.fullmatch(x) is not None
                      for x in (self.client, self.audience))
              and self.client != self.audience)

    @property
    def jwks_url(self):
        return self.issuer + "/protocol/openid-connect/certs"


@dataclass(frozen=True, slots=True, repr=False)
class MachineIdentity:
    issuer: str
    subject: str
    client: str
    audience: str
    expires_at: int


def _claims(value, profile):
    _need(type(value) is dict and _CLAIMS <= value.keys()
          and value["iss"] == profile.issuer and value["sub"] == profile.subject
          and value["azp"] == profile.client
          and (value["aud"] == profile.audience or value["aud"] == [profile.audience])
          and value["typ"] == "Bearer" and "soloworld_role" not in value
          and value.get("client_id", profile.client) == profile.client
          and value.get("grant_type", "client_credentials") == "client_credentials")
    now = time.time()
    _need(type(value["exp"]) is int and now < value["exp"] <= _MAX_EPOCH
          and type(value["iat"]) is int and 0 < value["iat"] < value["exp"]
          and value["iat"] <= now + 30
          and ("nbf" not in value or type(value["nbf"]) is int and 0 < value["nbf"] <= now))


def _machine_dependencies():
    # Actual verification may not silently use another ambient JOSE version.
    import jwt
    import cryptography
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
    _need(jwt.__version__ == version("PyJWT") == "2.15.1"
          and cryptography.__version__ == version("cryptography") == "51.0.1"
          and version("cffi") == "2.0.0" and version("pycparser") == "3.0")
    return jwt, RSAPublicKey


def _verify_signed(token, jwks_bytes, profile):
    """Validate real RS256 using fixed library algorithm and one pinned key set.

    This private helper does not authenticate the origin of JWKS bytes. The
    actual class below obtains them from its fixed pinned TLS issuer only.
    Never treat a caller-provided key set or typed identity as live enrollment.
    """
    try:
        jwt, RSAPublicKey = _machine_dependencies()
        _need(type(profile) is MachineJwtProfile and type(token) is str
              and 0 < len(token) <= _MAX_JWT and type(jwks_bytes) is bytes
              and 0 < len(jwks_bytes) <= _MAX_JWKS)
        parts = token.split(".")
        _need(len(parts) == 3)
        header, claims = _json(_segment(parts[0])), _json(_segment(parts[1]))
        _segment(parts[2])
        _need(type(header) is dict and {"alg", "kid"} <= header.keys()
              and header.keys() <= {"alg", "kid", "typ"} and header["alg"] == "RS256"
              and header.get("typ", "JWT") == "JWT" and type(header["kid"]) is str
              and _KID.fullmatch(header["kid"]) is not None)
        _claims(claims, profile)
        document = _json(jwks_bytes)
        _need(type(document) is dict and set(document) == {"keys"}
              and type(document["keys"]) is list and 1 <= len(document["keys"]) <= 64
              and all(type(k) is dict for k in document["keys"]))
        matches = [key for key in document["keys"] if key.get("kid") == header["kid"]]
        _need(len(matches) == 1)
        candidate = matches[0]
        _need(candidate.get("kty") == "RSA" and candidate.get("alg") == "RS256"
              and candidate.get("use") == "sig" and candidate.get("key_ops", ["verify"]) == ["verify"]
              and not ({"d", "p", "q", "dp", "dq", "qi", "oth"} & candidate.keys())
              and type(candidate.get("n")) is str and 0 < len(candidate["n"]) <= 1366
              and type(candidate.get("e")) is str and 0 < len(candidate["e"]) <= 16)
        # No token-selected URL or algorithm; only public RSA fields from
        # the fixed issuer's selected key are given to the vetted library.
        _segment(candidate["n"]); _segment(candidate["e"])
        key = jwt.PyJWK.from_dict({k: candidate[k] for k in ("kty", "n", "e", "alg", "kid", "use")},
                                  algorithm="RS256").key
        _need(isinstance(key, RSAPublicKey) and 2048 <= key.key_size <= 8192)
        verified = jwt.decode(token, key, algorithms=["RS256"], issuer=profile.issuer,
                              audience=profile.audience, subject=profile.subject,
                              options={"require": sorted(_CLAIMS), "verify_iat": False})
        _need(verified == claims)
        _claims(verified, profile)  # Exact integer/time/identity after signature.
        return MachineIdentity(profile.issuer, profile.subject, profile.client,
                               profile.audience, verified["exp"])
    except Exception:
        pass
    # Avoid the original exception, which may retain token-bearing strings.
    raise EvidenceError("Canonical machine authentication withheld") from None


class MachineJwtVerifier:
    """Fixed issuer-pinned HTTPS JWKS verifier, inactive until actual enrollment."""
    def __init__(self, profile, *, ca_pem, ca_sha256):
        _need(type(profile) is MachineJwtProfile and type(ca_pem) is bytes
              and 0 < len(ca_pem) <= 65536 and _digest(ca_sha256)
              and sha256(ca_pem).hexdigest() == ca_sha256)
        try:
            _machine_dependencies()  # Missing/changed dependency denies before any client.
            # No ambient CA/default trust, token-provided JWKS URL, redirects
            # or proxies. No credentials are sent to the key endpoint.
            context = client_tls_context(pinned_ca=ca_pem.decode("ascii"))
            context.minimum_version = ssl.TLSVersion.TLSv1_3
            self._opener = build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=context))
            self._profile = profile
        except Exception:
            pass
        else:
            return
        raise EvidenceError("Canonical machine authentication withheld") from None

    def _fetch_jwks(self):
        url = self._profile.jwks_url
        # urllib's timeout is socket inactivity, not an absolute cancellation
        # deadline. These monotonic checks withhold late returns; they cannot
        # bound slow-drip headers or an in-flight read to exactly four seconds.
        # Actual receiver activation remains held until total deadline proof.
        deadline = time.monotonic() + 4.0
        request = Request(url, headers={"Accept": "application/json", "Accept-Encoding": "identity"}, method="GET")
        with self._opener.open(request, timeout=4.0) as response:
            types = response.headers.get_all("Content-Type", [])
            encodings = response.headers.get_all("Content-Encoding", [])
            lengths = response.headers.get_all("Content-Length", [])
            _need(response.status == 200 and response.geturl() == url and len(types) == 1
                  and response.headers.get_content_type() == "application/json"
                  and (not encodings or len(encodings) == 1 and encodings[0].lower() == "identity")
                  and len(lengths) <= 1)
            length = None
            if lengths:
                _need(re.fullmatch(r"[0-9]{1,5}", lengths[0]) is not None)
                length = int(lengths[0])
                _need(0 < length <= _MAX_JWKS)
            body = bytearray()
            while True:
                _need(time.monotonic() < deadline)
                chunk = response.read1(min(8192, _MAX_JWKS + 1 - len(body)))
                _need(time.monotonic() < deadline and type(chunk) is bytes
                      and len(chunk) + len(body) <= _MAX_JWKS)
                if not chunk:
                    break
                body.extend(chunk)
            _need(bool(body) and (length is None or len(body) == length)
                  and time.monotonic() < deadline)
            return bytes(body)

    def verify(self, token):
        try:
            _need(type(token) is str and 0 < len(token) <= _MAX_JWT)
            return _verify_signed(token, self._fetch_jwks(), self._profile)
        except HTTPError as exc:
            exc.close()
        except Exception:
            pass
        raise EvidenceError("Canonical machine authentication withheld") from None
