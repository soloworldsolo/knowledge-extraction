"""Closed V2 job packet wire integrity; no runtime authentication or dispatch.

Expected binding/attempt/expiry and distinct nonces come from a future separately
enrolled protected caller. Packet and observation bytes must come from its
independent authenticated operations, not from client assertions. This module
never establishes that provenance, opens a route, calls a model, or issues
credentials; valid bytes alone remain explicitly unqualified for dispatch.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import re

from knowledge_engine.canonical_case_read import _issuer
from knowledge_engine.evidence_client import EvidenceError, _reject_constant, _unique_keys
from knowledge_engine.private_canonical_evidence import (
    MAX_PACKET_WIRE_BYTES, VerifiedCanonicalProjection, _digest, _publication,
    _uuid, verify_projection,
)

SCHEMA = "KE_PRIVATE_CANONICAL_JOB_PACKET_V2"
BINDING_SCHEMA = "KE_PRIVATE_CASE_CANONICAL_JOB_V2"
EXECUTION_UNQUALIFIED = "NOT_QUALIFIED_FOR_DISPATCH"
_BINDING_FIELDS = {"schema", "publication", "actorId", "identityEpoch", "issuer",
                   "subjectSha256", "enrollmentRevision", "rosterGenerationSha256",
                   "recoveryGeneration", "extractionConfigSha256", "jobId"}
_METADATA_FIELDS = {"schema", "operation", "nonce", "binding", "attemptId", "leaseExpiresAt"}
_MAX_BINDING = 8192
_MAX_METADATA = 16384
_MAX_WIRE = min(13 * 1024 * 1024, MAX_PACKET_WIRE_BYTES + _MAX_METADATA)
_EXPIRY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z")


def _need(ok):
    if not ok:
        raise EvidenceError("Canonical job packet withheld")


def _integer(raw):
    # Binding has positive signed BIGINT enrollment revision; remaining
    # positive integers are bounded by their respective stock field checks.
    _need(re.fullmatch(r"[1-9][0-9]{0,18}", raw) is not None)
    return int(raw)


def _encode(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False).encode("ascii")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise EvidenceError("Canonical job packet withheld") from None


def _decode(raw, maximum):
    _need(type(raw) is bytes and 0 < len(raw) <= maximum)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                          parse_constant=_reject_constant, parse_int=_integer,
                          parse_float=_reject_constant)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise EvidenceError("Canonical job packet withheld") from None


def _binding(value):
    _need(type(value) is dict and set(value) == _BINDING_FIELDS
          and value["schema"] == BINDING_SCHEMA
          and all(_uuid(value[k]) for k in ("actorId", "identityEpoch", "recoveryGeneration", "jobId"))
          and all(_digest(value[k]) for k in ("subjectSha256", "rosterGenerationSha256", "extractionConfigSha256"))
          and type(value["enrollmentRevision"]) is int and 1 <= value["enrollmentRevision"] <= 2**63 - 1)
    _issuer(value["issuer"])
    _publication(value["publication"])
    _need(value["publication"]["pointCount"] <= 487)
    encoded = _encode(value)
    _need(len(encoded) <= _MAX_BINDING)
    return encoded


def _expiry(value):
    _need(type(value) is str and _EXPIRY.fullmatch(value) is not None)
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise EvidenceError("Canonical job packet withheld") from None


@dataclass(frozen=True, slots=True, repr=False)
class CanonicalJobPacket:
    """Integrity-compatible packet only, never authenticated job admission."""
    binding_json: bytes = field(repr=False)
    attempt_id: str
    lease_expires_at: str
    projection: VerifiedCanonicalProjection = field(repr=False)
    execution: str = field(default=EXECUTION_UNQUALIFIED, init=False)

    @property
    def binding(self):
        value = _decode(self.binding_json, _MAX_BINDING)
        _need(_binding(value) == self.binding_json and _uuid(self.attempt_id))
        _expiry(self.lease_expires_at)
        return value


def _response(raw, *, operation, nonce, expected, attempt_id, expiry):
    value = _decode(raw, _MAX_WIRE if operation == "packet" else _MAX_METADATA)
    fields = _METADATA_FIELDS | ({"packet"} if operation == "packet" else set())
    _need(type(value) is dict and set(value) == fields and value["schema"] == SCHEMA
          and value["operation"] == operation and value["nonce"] == nonce
          and value["attemptId"] == attempt_id and value["leaseExpiresAt"] == expiry
          and _binding(value["binding"]) == expected)
    if operation == "packet":
        _need(len(_encode(value["packet"])) <= MAX_PACKET_WIRE_BYTES)
    return value


def verify_job_packet(*, packet_response, observe_response, expected_binding,
                      attempt_id, lease_expires_at, packet_nonce, observe_nonce, now):
    """Validate packet plus independent metadata-only re-observation.

    The protected caller supplies the expected committed attempt expiry and
    trusted UTC clock observation after both responses. Exact expiry equality,
    distinct expected nonces and current lease are necessary integrity checks,
    not proof of wall-clock revocation ordering or authenticated provenance.
    No legacy read descriptor or V1 digest binding is accepted.
    """
    expected = _binding(expected_binding)
    _need(_uuid(attempt_id) and _digest(packet_nonce) and _digest(observe_nonce)
          and packet_nonce != observe_nonce
          and type(now) is datetime and now.tzinfo is timezone.utc
          and now < _expiry(lease_expires_at))
    common = dict(expected=expected, attempt_id=attempt_id, expiry=lease_expires_at)
    before = _response(packet_response, operation="packet", nonce=packet_nonce, **common)
    after = _response(observe_response, operation="observe", nonce=observe_nonce, **common)
    projection = verify_projection(before["packet"], publication_before=before["binding"]["publication"],
                                   publication_after=after["binding"]["publication"])
    return CanonicalJobPacket(expected, attempt_id, lease_expires_at, projection)
