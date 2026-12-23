"""RFC 7662 verifier for the trusted operator-configured identity provider."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import json
from http.client import HTTPException
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlencode
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

from knowledge_engine.tls_trust import client_tls_context
from knowledge_engine.evidence_client import _NoRedirect, _unique_keys, _reject_constant, _has_exact_authority


USER, ADMINISTRATOR = "USER", "ADMINISTRATOR"
_INTROSPECTION_SECONDS = 5
_MAX_INTROSPECTION_BYTES = 32768


@dataclass(frozen=True)
class Principal:
    subject: str
    role: str


class IdentityUnavailable(ValueError):
    pass


def _validated_https_identity_url(value, *, require_path):
    """Reject malformed raw URLs before splitting can discard their characters."""
    if type(value) is not str or not value or any(
            c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 or c in "?#\\" for c in value):
        raise ValueError("Configure an exact HTTPS OIDC URL")
    try:
        target = urlsplit(value)
        port = target.port
    except ValueError:
        raise ValueError("Configure an exact HTTPS OIDC URL") from None
    if (target.scheme != "https" or not _has_exact_authority(target)
            or target.username is not None or target.password is not None
            or target.fragment or target.query or port == 0 or target.netloc.endswith(":")
            or (require_path and not target.path)):
        raise ValueError("Configure an exact HTTPS OIDC URL")


def validate_guarded_introspection_endpoint(url, issuer, audience, client_id, human_client_id):
    """Bind active Keycloak introspection to the exact enrolled resource and realm."""
    _validated_https_identity_url(url, require_path=True)
    _validated_https_identity_url(issuer, require_path=True)
    if (issuer.endswith("/") or any(c in issuer for c in "?#\\")
            or url != issuer + "/protocol/openid-connect/token/introspect"
            or any(type(value) is not str or not 0 < len(value) <= 256 or
                   any(not 33 <= ord(c) <= 126 for c in value)
                   for value in (audience, client_id, human_client_id))
            or client_id != audience or client_id == human_client_id):
        raise ValueError("Invalid guarded Keycloak introspection endpoint or client binding")


class IntrospectionVerifier:
    def __init__(self, url, issuer, audience, client_id, client_secret, *, clock=time.time, human_client_id=None):
        _validated_https_identity_url(url, require_path=True)
        _validated_https_identity_url(issuer, require_path=False)
        if (any(not isinstance(x, str) or not x or x != x.strip()
                for x in (issuer, audience, client_id, client_secret))
                or ":" in client_id):
            raise ValueError("Configure an exact HTTPS introspection URL and trusted OIDC identity")
        for value in (url, issuer, audience, client_id, client_secret):
            if len(value) > 4096 or any(ord(c) < 32 or ord(c) == 127 for c in value):
                raise ValueError("Invalid introspection configuration")
        if human_client_id is not None and (type(human_client_id) is not str
                or not 0 < len(human_client_id) <= 256 or human_client_id != human_client_id.strip()
                or any(ord(c) < 33 or ord(c) > 126 for c in human_client_id)):
            raise ValueError("Configure the exact authorized human OIDC client")
        self._human_client_id = human_client_id
        self._url, self._issuer, self._audience, self._clock = url, issuer, audience, clock
        self._authorization = "Basic " + base64.b64encode(f"{client_id}:{client_secret}".encode()).decode("ascii")
        self._opener = build_opener(ProxyHandler({}), _NoRedirect(),
                                    HTTPSHandler(context=client_tls_context()))

    def __call__(self, token):
        if not token or len(token) > 16384:
            return None
        deadline = time.monotonic() + _INTROSPECTION_SECONDS

        def require_current():
            # Socket inactivity timeout alone is not an absolute cancellation
            # deadline. Never authorize a late result, even after a slow read.
            if time.monotonic() >= deadline:
                raise IdentityUnavailable("Identity provider unavailable")

        request = Request(self._url, data=urlencode({"token": token}).encode("ascii"),
                          headers={"Authorization": self._authorization,
                                   "Content-Type": "application/x-www-form-urlencoded",
                                   "Accept": "application/json", "Accept-Encoding": "identity"})
        try:
            with self._opener.open(request, timeout=_INTROSPECTION_SECONDS) as response:
                require_current()
                types = response.headers.get_all("Content-Type", [])
                encodings = response.headers.get_all("Content-Encoding", [])
                lengths = response.headers.get_all("Content-Length", [])
                if (response.status != 200 or response.geturl() != self._url
                        or len(types) != 1 or response.headers.get_content_type() != "application/json"
                        or (encodings and (len(encodings) != 1 or encodings[0].lower() != "identity"))
                        or len(lengths) > 1):
                    raise IdentityUnavailable("Identity provider unavailable")
                expected = None
                if lengths:
                    length = lengths[0]
                    if (not length.isascii() or not length.isdecimal() or len(length) > 5
                            or not 0 < int(length) <= _MAX_INTROSPECTION_BYTES):
                        raise IdentityUnavailable("Identity provider unavailable")
                    expected = int(length)
                body = bytearray()
                while True:
                    require_current()
                    chunk = response.read1(min(8192, _MAX_INTROSPECTION_BYTES + 1 - len(body)))
                    require_current()
                    if type(chunk) is not bytes or len(body) + len(chunk) > _MAX_INTROSPECTION_BYTES:
                        raise IdentityUnavailable("Identity provider unavailable")
                    if not chunk:
                        break
                    body.extend(chunk)
                if expected is not None and len(body) != expected:
                    raise IdentityUnavailable("Identity provider unavailable")
            require_current()
            # Strict UTF-8 decoding avoids json.loads(bytes) implicit UTF-16,
            # UTF-32 and BOM handling. Duplicate keys and nonfinite values deny.
            info = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_keys,
                              parse_constant=_reject_constant)
            require_current()
        except (OSError, HTTPException, ValueError, RecursionError) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
            raise IdentityUnavailable("Identity provider unavailable") from None
        if type(info) is not dict or info.get("active") is not True:
            return None
        sub, exp, aud = info.get("sub"), info.get("exp"), info.get("aud")
        now = self._clock()
        if ("nbf" in info and (type(info["nbf"]) is not int or info["nbf"] > now)):
            return None
        if ("token_type" in info and (type(info["token_type"]) is not str
                                      or info["token_type"].casefold() != "bearer")):
            return None
        if (info.get("iss") != self._issuer or type(exp) is not int or not now < exp
                or type(sub) is not str or not 0 < len(sub) <= 256 or sub != sub.strip()
                or any(ord(c) < 32 or ord(c) == 127 for c in sub)
                or not (aud == self._audience or type(aud) is list and self._audience in aud
                        and all(type(a) is str for a in aud))):
            return None
        if self._human_client_id is not None:
            # Requires a dedicated login-only BFF client (no service account,
            # direct grant or unreviewed token exchange in Keycloak).
            if (info.get("azp") != self._human_client_id
                    or info.get("client_id", self._human_client_id) != self._human_client_id
                    or info.get("grant_type") in (
                        "client_credentials", "password", "urn:ietf:params:oauth:grant-type:token-exchange")
                    or type(info.get("token_type")) is not str
                    or info["token_type"].casefold() != "bearer"
                    or not 0 < exp <= 253402300799
                    or ("nbf" in info and not 0 < info["nbf"] <= 253402300799)
                    or "soloworld_role" not in info):
                return None
        # Successful authentication alone cannot enroll an application user.
        role = info.get("soloworld_role")
        if type(role) is not str or role not in (USER, ADMINISTRATOR):
            return None
        if not self._clock() < exp:
            return None
        require_current()
        return Principal(sub, role)
