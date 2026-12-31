"""Fixture-only scoped canonical dispatch preparation, NOT an enrolled runtime.

The actual dedicated BFF dispatch/capability and authenticated machine
connector are not enrolled. No route, credential source, provider call,
Workspace registration or durable dispatch is implemented here. A synthetic
transport can characterize the exact future wire and checkpoint observations;
its responses never establish real authority. Never use live tokens here.
"""
from datetime import datetime, timezone
import re
import secrets

from knowledge_engine.canonical_job_packet import (
    EXECUTION_UNQUALIFIED, _binding, _decode, _encode, _expiry,
    _MAX_METADATA, _MAX_BINDING, _response, verify_job_packet,
)
from knowledge_engine.private_canonical_evidence import _digest, _uuid
from knowledge_engine.durable_extraction import DurableHold
from knowledge_engine.evidence_client import EvidenceError

DISPATCH_SCHEMA = "KE_PRIVATE_CANONICAL_DISPATCH_V2"
_FIELDS = {"schema", "binding", "attemptId", "leaseExpiresAt"}
_BEARER = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_PHASES = {"inspect", "commit", "release", "recovery"}
# Synthetic bounded single-session observation budget, not a runtime limit.
_MAX_OBSERVATIONS = 4096


def _need(ok):
    if not ok:
        raise EvidenceError("Canonical dispatch withheld")


def require_enrolled_dispatch():
    """Real machine/job enrollment and protected transport are not configured."""
    raise EvidenceError("Canonical dispatch not qualified")


class CanonicalDispatchFixture:
    """Explicit fake-transport seam. Real dispatch always withheld.

    transport(operation, request_bytes, headers) returns response bytes for
    distinct packet and observe operations. This is an injected synthetic
    callable, never an HTTP client or authentication verifier. Credentials are
    transient strings kept only in the fixture, not checkpoint binding; no
    serialization or logging is supported. Python cannot promise memory erasure.
    """
    __slots__ = ("_binding_json", "_attempt_id", "_lease_expires_at", "_clock",
                 "_transport", "_bearer", "_capability", "_nonces", "_prepared", "_closed")
    execution = EXECUTION_UNQUALIFIED

    def __init__(self, *, dispatch, expected_binding, attempt_id, lease_expires_at,
                 bearer, capability, transport, clock):
        try:
            expected = _binding(expected_binding)
            value = _decode(dispatch, _MAX_METADATA)
            _need(type(value) is dict and set(value) == _FIELDS and value["schema"] == DISPATCH_SCHEMA
                  and _uuid(attempt_id) and value["attemptId"] == attempt_id
                  and value["leaseExpiresAt"] == lease_expires_at
                  and _binding(value["binding"]) == expected
                  and callable(clock) and callable(transport)
                  and type(bearer) is str and 0 < len(bearer) <= 16384 and _BEARER.fullmatch(bearer) is not None
                  and _digest(capability))
            _expiry(lease_expires_at)
        except Exception:
            expected = None
        _need(expected is not None)
        self._binding_json = expected
        self._attempt_id, self._lease_expires_at = attempt_id, lease_expires_at
        self._clock, self._transport = clock, transport
        self._bearer, self._capability = bearer, capability
        self._nonces, self._prepared, self._closed = set(), False, False
        try:
            self._now()
        except EvidenceError:
            self.close()
            raise

    def __repr__(self):
        return "CanonicalDispatchFixture [redacted; not qualified]"

    def __reduce_ex__(self, protocol):
        raise TypeError("Canonical dispatch fixture cannot be serialized")

    def close(self):
        self._bearer = self._capability = self._transport = None
        self._closed = True

    def __enter__(self):
        _need(not self._closed)
        return self

    def __exit__(self, *_):
        self.close()

    def _now(self):
        try:
            now = self._clock()
            _need(not self._closed and type(now) is datetime and now.tzinfo is timezone.utc
                  and now < _expiry(self._lease_expires_at))
            return now
        except Exception:
            pass
        raise EvidenceError("Canonical dispatch withheld") from None

    def _call(self, operation):
        self._now()
        _need(operation in ("packet", "observe") and len(self._nonces) < _MAX_OBSERVATIONS)
        nonce = secrets.token_hex(32)
        _need(_digest(nonce) and nonce not in self._nonces)
        self._nonces.add(nonce)
        binding = _decode(self._binding_json, _MAX_BINDING)
        request = _encode({"jobId": binding["jobId"], "attemptId": self._attempt_id, "nonce": nonce})
        try:
            raw = self._transport(operation, request, {
                "Authorization": "Bearer " + self._bearer,
                "X-KE-Job-Capability": self._capability,
            })
        except Exception:
            # A transport exception might contain raw credential headers.
            # Raise outside the handler to drop its exception context.
            raw = None
        _need(type(raw) is bytes)
        now = self._now()
        _response(raw, operation=operation, nonce=nonce, expected=self._binding_json,
                  attempt_id=self._attempt_id, expiry=self._lease_expires_at)
        return raw, nonce, now

    def prepare(self):
        """One packet + fresh independent observe, native page capture only."""
        _need(not self._closed and not self._prepared)
        try:
            packet, first, _ = self._call("packet")
            observe, second, now = self._call("observe")
            result = verify_job_packet(packet_response=packet, observe_response=observe,
                expected_binding=_decode(self._binding_json, _MAX_BINDING),
                attempt_id=self._attempt_id, lease_expires_at=self._lease_expires_at,
                packet_nonce=first, observe_nonce=second, now=now)
            from knowledge_engine.benchmark_occurrence_capture import BenchmarkOccurrenceCapture
            capture, pages = BenchmarkOccurrenceCapture.prepare_canonical_job_packet(result)
            self._prepared = True
            return capture, pages
        except Exception:
            self.close()
        raise EvidenceError("Canonical dispatch withheld") from None

    def checkpoint_binding(self):
        """Nonsecret synthetic scope for existing DurableExtraction stage tests.

        Actual provider operation additionally needs enrolled configuration/model
        pins, native durable candidate review compatibility and real authority.
        This deliberately cannot construct or enable the provider checkpoint.
        """
        _need(self._prepared and not self._closed)
        return {"schema": "KE_CANONICAL_DISPATCH_FIXTURE_CHECKPOINT_V2",
                "job_binding": _decode(self._binding_json, _MAX_BINDING),
                "attemptId": self._attempt_id, "leaseExpiresAt": self._lease_expires_at}

    def reconcile_checkpoint(self, phase):
        """Existing DurableExtraction reconcile signature, fake transport only."""
        try:
            _need(self._prepared and not self._closed and phase in _PHASES)
            self._call("observe")
            return
        except Exception:
            self.close()
        raise DurableHold("Canonical dispatch checkpoint withheld") from None
