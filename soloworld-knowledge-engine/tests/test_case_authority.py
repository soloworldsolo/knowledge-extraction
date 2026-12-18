import hashlib
import json
import ssl
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

import pytest

from knowledge_engine.case_authority import (
    AuthorityMetrics, CaseAuthorityGate, MeasuredEvidenceClient, SOURCE,
    authority_phase, case_configuration, configuration_digest,
)

def scope():
    return {**{k: hashlib.sha256(k.encode()).hexdigest() for k in SOURCE},
            "case_id": "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa",
            "actor_id": "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb",
            "identity_epoch": "cccccccc-cccc-4ccc-cccc-cccccccccccc",
            "recovery_generation": "dddddddd-dddd-4ddd-dddd-dddddddddddd",
            "issuer": "https://issuer.example/realm",
            "subject_sha256": hashlib.sha256(b"subject-A").hexdigest(),
            "enrollment_revision": 1, "roster_generation_sha256": "e"*64,
            "extraction_config_sha256": "f"*64}

class Reply:
    status = 200
    def __init__(self, req, result, *, cache="no-store"):
        self.url = req.full_url
        self.raw = json.dumps(result).encode()
        self.headers = Message()
        self.headers["Content-Type"] = "application/json"
        self.headers["Cache-Control"] = cache
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return None
    def geturl(self):
        return self.url
    def read(self, n):
        return self.raw[:n]

class Transport:
    def __init__(self, mutate=None, **opts):
        self.requests = []
        self.mutate = mutate or (lambda v: v)
        self.opts = opts
    def open(self, req, timeout):
        assert timeout == 4.0 and req.get_method() == "POST"
        assert req.get_header("X-api-key") == "k"*32
        assert req.get_header("X-ke-case-job") == "j"*32
        body = json.loads(req.data)
        assert req.full_url == "https://localhost:8443/internal/ke/case-authority/v1/observe"
        self.requests.append(body)
        return Reply(req, self.mutate({**body,"authorized":True}), **self.opts)

def gate(transport, binding=None, metrics=None):
    binding = binding or scope()
    return CaseAuthorityGate(binding, binding["issuer"], binding["extraction_config_sha256"],
                             "https://localhost:8443", "k"*32, "j"*32,
                             ssl.create_default_context(), metrics=metrics, _opener=transport)

def test_fresh_nonce_and_exact_scope():
    transport = Transport()
    metrics = AuthorityMetrics()
    g = gate(transport, metrics=metrics)
    with authority_phase("checkpoint_commit"):
        g.require_item(scope())
        g.require_principal(SimpleNamespace(subject="subject-A"))
    assert len(transport.requests) == 2
    assert transport.requests[0]["nonce"] != transport.requests[1]["nonce"]
    assert transport.requests[0]["binding"] == scope()
    assert metrics.snapshot()[0]["calls"] == 2
    assert metrics.snapshot()[0]["phase"] == "checkpoint_commit"
    # Caller mutation cannot change the frozen scope.
    returned = g.binding
    returned["case_id"] = "evil"
    assert g.binding == scope()

@pytest.mark.parametrize("mutation", [
    lambda x: {**x, "authorized": False},
    lambda x: {**x, "authorized": 1},
    lambda x: {**x, "nonce": "0"*64},
    lambda x: {**x, "extra": True},
    lambda x: {**x, "binding": {**x["binding"], "enrollment_revision": 2}},
    lambda x: {**x, "binding": {**x["binding"], "roster_generation_sha256": "0"*64}},
    lambda x: {**x, "binding": {**x["binding"], "case_id": "11111111-1111-4111-8111-111111111111"}},
    lambda x: {**x, "binding": {**x["binding"], "guarded_activation_lineage": "0"*64}},
    lambda x: {**x, "binding": {**x["binding"], "extraction_config_sha256": "0"*64}},
])
def test_forged_or_stale_proof_withheld(mutation):
    t = Transport(mutation)
    with pytest.raises(ValueError, match="Current case authority withheld"):
        gate(t).observe()
    assert len(t.requests) == 1

def test_cross_source_and_requester_rejected_before_disclosure():
    t = Transport()
    g = gate(t)
    with pytest.raises(ValueError, match="source withheld"):
        g.require_item({**scope(), "document_id": "0"*64})
    with pytest.raises(ValueError, match="requester withheld"):
        g.require_principal(SimpleNamespace(subject="subject-B"))
    assert not t.requests
    assert not g.filter_row({**scope(), "revision_id": "0"*64})

def test_no_store_and_default_scope():
    with pytest.raises(ValueError, match="Current case authority withheld"):
        gate(Transport(cache="public")).observe()
    assert case_configuration({}, None) is None
    with pytest.raises(ValueError, match="cannot fall back"):
        case_configuration({"KE_EXPERIMENTAL_CASE_JOB_TOKEN": "j"*32}, None)
    with pytest.raises(ValueError, match="durable experimental"):
        case_configuration({"KE_EXPERIMENTAL_EXTRACTION_SCOPE":"private-case"}, None)
    with pytest.raises(ValueError, match="Unknown"):
        case_configuration({"KE_EXPERIMENTAL_EXTRACTION_SCOPE":"anything"}, None)

def test_config_binding_exact_flags():
    env = {"KE_LOCAL_MODEL":"gemma4:e2b","KE_LOCAL_MODEL_URL":"http://127.0.0.1:11444",
           "RAG_EVIDENCE_ORIGIN":"https://localhost:8443","KE_OIDC_ISSUER":"https://issuer.example/realm",
           "KE_OIDC_HUMAN_CLIENT_ID":"human","KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256":"1"*64,
           "KE_EXPERIMENTAL_PARSER_SHA256":"2"*64}
    a = configuration_digest(env)
    assert configuration_digest({**env, "KE_EXPERIMENTAL_CASE_AUTHORITY_KEY":"secret"}) == a
    assert configuration_digest({**env, "KE_CANONICAL_ANCHOR_RECOVERY":"1"}) != a



def test_explicit_denial_distinct_from_transport_failure():
    import io
    from urllib.error import HTTPError, URLError
    from knowledge_engine.case_authority import CaseAuthorityDenied
    class Denied:
        def open(self, req, timeout):
            headers = Message()
            headers["Content-Type"] = "application/json"
            headers["Cache-Control"] = "no-store"
            raise HTTPError(req.full_url, 403, "withheld", headers, io.BytesIO(b'{"state":"withheld"}'))
    with pytest.raises(CaseAuthorityDenied, match="expressly withheld"):
        gate(Denied()).observe()
    class Offline:
        def open(self, req, timeout):
            raise URLError("connection unavailable")
    with pytest.raises(ValueError) as failure:
        gate(Offline()).observe()
    assert not isinstance(failure.value, CaseAuthorityDenied)
