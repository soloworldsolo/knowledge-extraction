"""Pinned Ollama transport for all KE model calls; no ambient credentials or proxy.

The LangExtract 1.7.2 provider is maintained upstream. The per-instance
transport is the same hook used by durable extraction; never modify global
requests state or the installed dependency.
"""
from importlib.metadata import version
import json as json_codec
import os
from pathlib import Path
import time
from urllib.parse import urljoin

from knowledge_engine.evidence_client import _unique_keys, _reject_constant

# Existing durable checkpoint read/write size ceiling, not a new larger limit.
_MAX_RESPONSE = 32 * 1024 * 1024
_PIN = "1.7.2"


def _verify_tls(origin):
    if not origin.lower().startswith("https://"):
        return True  # Existing explicit loopback HTTP policy only.
    # Session.trust_env=False also removes requests' implicit bundle lookup.
    # Preserve one configured trust file, refusing ambiguous conflicting values
    # rather than silently letting a Requests-specific value override the
    # launcher-configured CA. None of these paths can disable validation.
    configured = set()
    for key in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "SSL_CERT_FILE"):
        value = os.getenv(key)
        if not value:
            continue
        if any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value):
            raise ValueError("Invalid configured Ollama TLS trust file")
        try:
            path = Path(value)
            if not path.is_absolute():
                raise ValueError
            path = path.resolve(strict=True)
            if not path.is_file():
                raise ValueError
        except (OSError, RuntimeError, ValueError):
            raise ValueError("Invalid configured Ollama TLS trust file") from None
        configured.add(str(path))
    if len(configured) > 1:
        raise ValueError("Conflicting configured Ollama TLS trust files")
    return next(iter(configured), True)



class _BoundedResponse:
    def __init__(self, status, body, decoded=None):
        self.status_code, self.content, self._decoded = status, body, decoded
        self.encoding = "utf-8"

    def json(self):
        return self._decoded


class ScopedOllamaTransport:
    """One fresh proxy-free verified Session per provider POST (not per retry)."""
    def __init__(self, origin, model, timeout):
        import requests
        from knowledge_engine.pipeline import validated_model_name, validated_model_url, validated_provider_timeout
        self.origin = validated_model_url(origin)
        self.model = validated_model_name(model)
        self.timeout = validated_provider_timeout(timeout)
        self._urls = {urljoin(self.origin + "/", path) for path in ("api/generate", "api/chat")}
        self._verify = _verify_tls(self.origin)
        self._requests = requests
        self.exceptions = requests.exceptions

    def _deny(self):
        return self.exceptions.RequestException("Ollama transport withheld")

    def _reject_redirect(self, response, *args, **kwargs):
        # Requests may consume a redirect body preparing response.next even
        # with allow_redirects=False. Reject in its response hook before that.
        if 300 <= response.status_code < 400 or response.history:
            response.close()
            raise self._deny()
        return response

    def post(self, url, *, headers, json, timeout):
        if (url not in self._urls or type(json) is not dict
                or json.get("model") != self.model or json.get("stream") is not False
                or type(timeout) is not int or timeout != self.timeout
                or type(headers) is not dict or headers != {
                    "Content-Type": "application/json", "Accept": "application/json"}):
            raise self._deny()
        deadline = time.monotonic() + self.timeout
        with self._requests.Session() as session:
            session.trust_env = False
            # Do not let the ambient interpreter supply proxy, netrc, cookies
            # or provider auth. Explicit TLS verify remains in force.
            session.proxies = {}
            session.auth = None
            with session.post(url, headers={**headers, "Accept-Encoding": "identity"},
                    json=json, timeout=self.timeout, verify=self._verify,
                    allow_redirects=False, stream=True, hooks={"response": [self._reject_redirect]}) as response:
                if response.history or 300 <= response.status_code < 400:
                    raise self._deny()
                if time.monotonic() >= deadline:
                    raise self.exceptions.ReadTimeout("Ollama response deadline expired")
                if response.status_code != 200:
                    # Preserve provider status handling without exposing error body.
                    return _BoundedResponse(response.status_code, b"")
                encoding = response.headers.get("Content-Encoding", "identity")
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if encoding.lower() != "identity" or content_type != "application/json":
                    raise self._deny()
                length = response.headers.get("Content-Length")
                if length is not None:
                    if not (length.isascii() and length.isdecimal() and len(length) <= len(str(_MAX_RESPONSE))
                            and 0 < int(length) <= _MAX_RESPONSE):
                        raise self._deny()
                body = bytearray()
                for chunk in response.iter_content(chunk_size=65536):
                    if time.monotonic() >= deadline:
                        raise self.exceptions.ReadTimeout("Ollama response deadline expired")
                    if type(chunk) is not bytes or len(body) + len(chunk) > _MAX_RESPONSE:
                        raise self._deny()
                    body.extend(chunk)
                if time.monotonic() >= deadline:
                    raise self.exceptions.ReadTimeout("Ollama response deadline expired")
                if not body or (length is not None and len(body) != int(length)):
                    raise self._deny()
                raw = bytes(body)
                try:
                    decoded = json_codec.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                                                parse_constant=_reject_constant)
                    if (type(decoded) is not dict or decoded.get("model") != self.model
                            or decoded.get("done") is not True):
                        raise ValueError("Wrong or incomplete Ollama response")
                except (ValueError, UnicodeError, RecursionError):
                    raise self._deny() from None
                if time.monotonic() >= deadline:
                    raise self.exceptions.ReadTimeout("Ollama response deadline expired")
                return _BoundedResponse(response.status_code, raw, decoded)


def create_scoped_ollama(model_id, model_url, *, params, examples):
    """Explicit pinned provider and exact URL/model, no model-id routing or ambient API key."""
    if version("langextract") != _PIN:
        raise ValueError("Unsupported Ollama provider contract")
    from langextract import factory
    from langextract.providers.ollama import OllamaLanguageModel
    transport = ScopedOllamaTransport(model_url, model_id, params["timeout"])
    # LangExtract adds cloud API keys from the environment based on model ID
    # if api_key is omitted. Explicit None prevents that fallback.
    settings = {**params, "model_url": transport.origin, "base_url": transport.origin,
                "api_key": None}
    model = factory.create_model(
        config=factory.ModelConfig(model_id=transport.model, provider="OllamaLanguageModel",
                                   provider_kwargs=settings),
        examples=examples, use_schema_constraints=True)
    if (type(model) is not OllamaLanguageModel or model._model != transport.model
            or model._model_url != transport.origin or model._api_key is not None):
        raise ValueError("Unsupported or altered Ollama provider binding")
    model._requests = transport
    return model


def extract_scoped(lx, **kwargs):
    """Preserve stock LangExtract parsing/schema and request plan, with scoped provider."""
    params = dict(kwargs.pop("language_model_params"))
    params["temperature"] = kwargs.pop("temperature")
    params["max_workers"] = kwargs["max_workers"]
    model = create_scoped_ollama(kwargs.pop("model_id"), kwargs.pop("model_url"),
                                 params=params, examples=kwargs["examples"])
    kwargs["model"] = model
    kwargs["use_schema_constraints"] = False
    return lx.extract(**kwargs)
