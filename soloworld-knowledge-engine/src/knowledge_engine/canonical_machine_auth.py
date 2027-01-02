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
import time
from urllib.parse import urlsplit

from knowledge_engine.canonical_case_read import _issuer
from knowledge_engine.evidence_client import EvidenceError, _unique_keys, _reject_constant
from knowledge_engine.private_canonical_evidence import _digest
from knowledge_engine.protected_https import ProtectedHttps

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


def _verify_signed(token, jwks_bytes, profile, *, result_scope=None):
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
        if result_scope is not None:
            _need(result_scope in ("ke-result-pull","ke-result-response")
                  and verified.get("scope") == result_scope)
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
            endpoint = urlsplit(profile.issuer)
            self._transport = ProtectedHttps("https://" + endpoint.netloc, ca_pem=ca_pem,
                ca_sha256=ca_sha256, jwks_path=endpoint.path + "/protocol/openid-connect/certs")
            self._profile = profile
        except Exception:
            pass
        else:
            return
        raise EvidenceError("Canonical machine authentication withheld") from None

    def _fetch_jwks(self, deadline=None):
        return self._transport.jwks() if deadline is None else self._transport.jwks(deadline=deadline)

    def verify(self, token, *, deadline=None, result_scope=None):
        try:
            _need(type(token) is str and 0 < len(token) <= _MAX_JWT)
            return _verify_signed(token, self._fetch_jwks() if deadline is None else self._fetch_jwks(deadline),
                                  self._profile,result_scope=result_scope)
        except Exception:
            pass
        raise EvidenceError("Canonical machine authentication withheld") from None


class MachineClientGrant:
    """One fixed client-credential acquisition, separately verified by signed JWT."""
    def __init__(self, profile, *, secret, ca_pem, ca_sha256):
        _need(type(profile) is MachineJwtProfile and type(secret) is str and
              0 < len(secret) <= 512 and all(32 < ord(c) < 127 for c in secret))
        self._verifier = MachineJwtVerifier(profile, ca_pem=ca_pem, ca_sha256=ca_sha256)
        endpoint = urlsplit(profile.issuer)
        self._transport = ProtectedHttps("https://" + endpoint.netloc, ca_pem=ca_pem,
            ca_sha256=ca_sha256, token_path=endpoint.path + "/protocol/openid-connect/token")
        self._profile, self._secret = profile, secret

    def __repr__(self):
        return "MachineClientGrant [redacted]"

    def __reduce_ex__(self, protocol):
        raise TypeError("Machine grant cannot be serialized")

    def acquire(self, *, deadline, result_scope=None):
        try:
            raw = self._transport.client_credentials(self._profile.client, self._secret, deadline=deadline,
                **({"result_scope":result_scope} if result_scope is not None else {}))
            value = _json(raw)
            _need(type(value) is dict and {"access_token", "token_type", "expires_in"} <= value.keys()
                  and value.keys() <= {"access_token", "token_type", "expires_in", "refresh_expires_in",
                                       "not-before-policy", "scope", "session_state"}
                  and value["token_type"].lower() == "bearer" and type(value["expires_in"]) is int
                  and value["expires_in"] > 0 and type(value["access_token"]) is str)
            token = value["access_token"]
            identity = self._verifier.verify(token, deadline=deadline,
                **({"result_scope":result_scope} if result_scope is not None else {}))
            return token, identity
        except Exception:
            pass
        raise EvidenceError("Canonical machine grant withheld") from None

    def close(self):
        self._secret = None
