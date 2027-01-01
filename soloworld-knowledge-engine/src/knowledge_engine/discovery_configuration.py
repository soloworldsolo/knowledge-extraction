"""Validation of explicit extraction configuration and collaborative timeout."""
import re
from urllib.parse import urlsplit

from knowledge_engine.evidence_client import _has_exact_authority

# Active startup may only shorten the incumbent per-provider-call budget.
COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS = 120


def configured_discovery_timeout(env):
    value = env.get("KE_DISCOVERY_TIMEOUT_SECONDS", str(COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS))
    if (type(value) is not str or not re.fullmatch(r"[1-9][0-9]{0,2}", value)
            or not 1 <= int(value) <= COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS):
        raise ValueError("Invalid collaborative discovery timeout")
    return int(value)


def validated_model_name(value: str) -> str:
    """Require an explicit model identifier before initiating extraction."""
    if type(value) is not str or not 1 <= len(value) <= 256 or any(
            not 33 <= ord(char) <= 126 or char in '@%?#\\' for char in value) or '://' in value:
        raise ValueError("Set a valid explicit local model identifier")
    return value


def validated_provider_timeout(value: int) -> int:
    """Bound each standalone extraction call; collaborative discovery is separately capped at 300."""
    if type(value) is not int or not 1 <= value <= 600:
        raise ValueError("Extraction timeout must be 1–600 seconds")
    return value


def validated_model_url(value: str) -> str:
    """Allow an explicitly configured HTTPS or loopback inference origin."""
    if type(value) is not str or not value or any(
            c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 or c in "?#\\" for c in value):
        raise ValueError("Invalid model origin")
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError as exc:
        raise ValueError("Invalid model origin") from exc
    if (url.scheme not in {"http", "https"} or not _has_exact_authority(url) or port == 0
            or url.username is not None or url.password is not None or url.netloc.endswith(":")
            or url.path not in {"", "/"} or url.query or url.fragment
            or (url.scheme == "http" and url.hostname not in {"127.0.0.1", "::1", "localhost"})):
        raise ValueError("Use an HTTPS or loopback HTTP model origin without credentials")
    return value.rstrip("/")
