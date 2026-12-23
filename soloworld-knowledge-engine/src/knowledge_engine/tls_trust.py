"""One explicit TLS trust policy for KE clients, with no automatic key logging."""
import os
from pathlib import Path
import ssl
import sys


_CA_KEYS = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE")


def reject_key_logging():
    # urllib3's maintained TLS factory can honor this variable even with
    # requests.Session.trust_env=False. Never open a provider transport then.
    if os.environ.get("SSLKEYLOGFILE"):
        raise ValueError("TLS key logging is not permitted for KE clients")


def configured_ca_file():
    configured = set()
    for key in _CA_KEYS:
        value = os.environ.get(key)
        if not value:
            continue
        if any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value):
            raise ValueError("Invalid configured KE TLS trust file")
        try:
            path = Path(value)
            if not path.is_absolute():
                raise ValueError
            path = path.resolve(strict=True)
            if not path.is_file():
                raise ValueError
        except (OSError, RuntimeError, ValueError):
            raise ValueError("Invalid configured KE TLS trust file") from None
        configured.add(str(path))
    if len(configured) > 1:
        raise ValueError("Conflicting configured KE TLS trust files")
    return next(iter(configured), None)


def client_tls_context(*, https=True, pinned_ca=None):
    # Construct explicitly: ssl.create_default_context can silently open
    # SSLKEYLOGFILE and load ambient/default trust. No key material is logged.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # Match Python 3.13+ create_default_context certificate-chain policy;
    # a bare SSLContext otherwise omits strict X.509 validation.
    if sys.version_info >= (3, 13):
        context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN | ssl.VERIFY_X509_STRICT
    if not https:
        # Loopback HTTP has no TLS dependency; explicit empty verified context
        # only prevents urllib from constructing its implicit HTTPS handler.
        return context
    try:
        if pinned_ca is not None:
            context.load_verify_locations(cadata=pinned_ca)
        elif (cafile := configured_ca_file()) is not None:
            context.load_verify_locations(cafile=cafile)
        else:
            context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    except (OSError, ValueError):
        raise ValueError("Invalid configured KE TLS trust") from None
    if (pinned_ca is not None or cafile is not None) and context.cert_store_stats()["x509_ca"] == 0:
        raise ValueError("No trusted KE TLS certificate authorities")
    return context
