"""Native managed extraction configuration V1, separate from legacy-case V2.

Digest equality is configuration compatibility, not model custody, publication
authority or permission to dispatch. Runtime enrollment must independently verify
the reviewed model manifest, executable and complete installed closure.
"""
from hashlib import sha256
from importlib.metadata import version
import re
from pathlib import Path

from knowledge_engine.evidence_wire import EvidenceError, canonical_sha256

SCHEMA = "KE_PRIVATE_NATIVE_EXTRACTION_CONFIG_V1"
CHECKPOINT_SCHEMA = "KE_PRIVATE_NATIVE_EXTRACTION_CHECKPOINT_V1"
LITERAL_SCHEMA = "KE_PRIVATE_NATIVE_LITERAL_CONFIG_V1"
LITERAL_CHECKPOINT_SCHEMA = "KE_PRIVATE_NATIVE_LITERAL_CHECKPOINT_V1"
_LITERAL_FIXED = {"schema": LITERAL_SCHEMA, "pageLimit": 32, "pageUtf8Limit": 65536,
                  "textUtf8Limit": 2097152, "mode": "DETERMINISTIC_LITERAL_ONLY"}
_LITERAL_DYNAMIC = {"packetOrigin", "rulesSha256", "parserSha256", "runtimeClosureSha256"}
_FIXED = {
    "schema": SCHEMA, "pageLimit": 32, "pageUtf8Limit": 65536,
    "textUtf8Limit": 2097152, "langextract": "1.7.2",
    "passAContext": 2048, "passBContext": 8192,
    "passACharBuffer": 600, "passBCharBuffer": 3000, "passBMaxAnchors": 40,
    "extractionPasses": 1, "batchLength": 1, "maxWorkers": 1,
    "temperatureMilli": 0, "think": False, "completeness": False,
    "numericFidelity": False, "anchorRecovery": False,
}
_DYNAMIC = {
    "model", "modelOrigin", "packetOrigin", "modelManifestSha256",
    "modelRuntimeSha256", "parserSha256", "runtimeClosureSha256",
    "timeoutSeconds", "passAMaxOutputTokens", "passBMaxOutputTokens",
}
_HASHES = {
    "modelManifestSha256", "modelRuntimeSha256", "parserSha256",
    "runtimeClosureSha256",
}


def _need(ok):
    if not ok:
        raise EvidenceError("Native extraction configuration withheld")


def _digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _origin(value, *, https_only=False):
    if type(value) is not str:
        return False
    match = re.fullmatch(r"(https?)://127\.0\.0\.1:([1-9][0-9]{3,4})", value)
    return bool(match and (not https_only or match[1] == "https")
                and 1024 <= int(match[2]) <= 65535)


def derive_native_config(material):
    """Derive the exact typed material from independently reviewed local inputs.

    This does not accept a supplied digest as a substitute for the material.
    BFF and KE each derive from their own configuration; no request overrides.
    """
    _need(type(material) is dict and set(material) == _DYNAMIC)
    model = material["model"]
    _need(type(model) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}", model)
          and "://" not in model and "//" not in model
          and _origin(material["modelOrigin"])
          and _origin(material["packetOrigin"], https_only=True)
          and material["modelOrigin"] != material["packetOrigin"]
          and all(_digest(material[k]) for k in _HASHES))
    for key, limit in (("timeoutSeconds", 120), ("passAMaxOutputTokens", 1024),
                       ("passBMaxOutputTokens", 4096)):
        _need(type(material[key]) is int and 1 <= material[key] <= limit)
    return {**_FIXED, **material}


def require_native_config(config, *, expected_sha256):
    _need(type(config) is dict and set(config) == set(_FIXED) | _DYNAMIC
          and all(type(config[k]) is type(v) and config[k] == v for k, v in _FIXED.items()))
    actual = derive_native_config({k: config[k] for k in _DYNAMIC})
    _need(_digest(expected_sha256) and canonical_sha256(actual) == expected_sha256)
    return actual


def derive_literal_config(material):
    _need(type(material) is dict and set(material) == _LITERAL_DYNAMIC)
    _need(_origin(material["packetOrigin"], https_only=True)
          and all(_digest(material[k]) for k in _LITERAL_DYNAMIC - {"packetOrigin"}))
    return {**_LITERAL_FIXED, **material}


def require_dispatch_config(config, *, expected_sha256):
    if type(config) is dict and config.get("schema") == LITERAL_SCHEMA:
        _need(set(config) == set(_LITERAL_FIXED) | _LITERAL_DYNAMIC
              and all(type(config[k]) is type(v) and config[k] == v for k,v in _LITERAL_FIXED.items()))
        actual = derive_literal_config({k:config[k] for k in _LITERAL_DYNAMIC})
        _need(_digest(expected_sha256) and canonical_sha256(actual) == expected_sha256)
        return actual
    return require_native_config(config, expected_sha256=expected_sha256)


def checkpoint_literal_config(binding):
    if binding.get("schema") != LITERAL_CHECKPOINT_SCHEMA:
        _need("literalExtractionConfig" not in binding)
        return None
    _need(set(binding) == {"schema","job_binding","attemptId","leaseExpiresAt","literalExtractionConfig"}
          and type(binding.get("job_binding")) is dict)
    config = require_dispatch_config(binding["literalExtractionConfig"],
        expected_sha256=binding["job_binding"].get("extractionConfigSha256"))
    _need(config["schema"] == LITERAL_SCHEMA)
    return config


def checkpoint_native_config(binding):
    """Native checkpoint config is exact nested job material, no legacy alias."""
    native = binding.get("schema") == CHECKPOINT_SCHEMA
    if not native:
        _need("nativeExtractionConfig" not in binding)
        return None
    job = binding.get("job_binding")
    _need(type(job) is dict)
    config = require_native_config(binding.get("nativeExtractionConfig"),
                                   expected_sha256=job.get("extractionConfigSha256"))
    _need(binding.get("model") == config["model"])
    return config


def apply_native_stock_options(config, scope, kwargs):
    """Validate actual stock request plan, then set explicit native token cap.

    Caller retains existing authority/custody checks. There is deliberately no
    native route construction here. Actual model/closure custody is an external
    enrolled prerequisite, not proven by the digest or importlib version.
    """
    from knowledge_engine import pipeline
    _need(type(scope) in (list, tuple) and len(scope) == 2 and scope[0] in ("A", "B")
          and type(scope[1]) is int and 1 <= scope[1] <= config["pageLimit"])
    pass_name = "pass" + scope[0]
    _need(version("langextract") == config["langextract"]
          and sha256(Path(pipeline.__file__).read_bytes()).hexdigest() == config["parserSha256"])
    _need(kwargs.get("model_id") == config["model"] and kwargs.get("model_url") == config["modelOrigin"]
          and kwargs.get("prompt_description") == (pipeline.DISCOVERY_PROMPT if scope[0] == "A" else pipeline.RELATION_PROMPT)
          and kwargs.get("examples") == pipeline.synthetic_examples()
          and type(kwargs.get("temperature")) is float and kwargs["temperature"] == 0.0
          and kwargs.get("show_progress") is False)
    for option, key in (("max_char_buffer", pass_name + "CharBuffer"),
                        ("extraction_passes", "extractionPasses"), ("batch_length", "batchLength"),
                        ("max_workers", "maxWorkers")):
        _need(type(kwargs.get(option)) is int and kwargs[option] == config[key])
    params = kwargs.get("language_model_params")
    _need(type(params) is dict and set(params) == {"timeout", "num_ctx", "think"}
          and type(params["timeout"]) is int and params["timeout"] == config["timeoutSeconds"]
          and type(params["num_ctx"]) is int and params["num_ctx"] == config[pass_name + "Context"]
          and params["think"] is config["think"])
    kwargs["language_model_params"] = {**params, "max_output_tokens": config[pass_name + "MaxOutputTokens"]}
    # The parser SHA above covers these exact prompt/example definitions.
    kwargs["prompt_description"] = (pipeline.NATIVE_DISCOVERY_PROMPT if scope[0] == "A"
                                     else pipeline.NATIVE_RELATION_PROMPT)
    kwargs["examples"] = pipeline.native_examples()


def require_native_provider_request(config, scope, url, payload, timeout):
    """Check the actual generated Ollama wire options before recording/sending."""
    key = "pass" + scope[0]
    _need(url in (config["modelOrigin"] + "/api/generate", config["modelOrigin"] + "/api/chat")
          and type(payload) is dict and payload.get("model") == config["model"]
          and payload.get("stream") is False and payload.get("think") is config["think"]
          and type(timeout) is int and timeout == config["timeoutSeconds"])
    options = payload.get("options")
    _need(type(options) is dict and type(options.get("num_ctx")) is int
          and options["num_ctx"] == config[key + "Context"]
          and type(options.get("num_predict")) is int
          and options["num_predict"] == config[key + "MaxOutputTokens"]
          and type(options.get("temperature")) in (float, int) and options["temperature"] == 0)
