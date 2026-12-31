"""Inert #240 V2 canonical read compatibility; never an extraction grant.

The independently reviewed producer has no durable delegated KE job authority.
This adapter checks its explicit denied-execution read descriptor and canonical
source identity. It is not registered in Workspace, configuration, or HTTP.
Neither descriptor equality nor a valid packet authorizes private material
release, a model invocation, candidate review, or publication. A future
protected caller must obtain current authenticated observations and page bytes
from separately authorized existing authorities, not from client assertions.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import json

from knowledge_engine.collaborative_auth import _validated_https_identity_url
from knowledge_engine.evidence_client import EvidenceError
from knowledge_engine.private_canonical_evidence import (
    MAX_PUBLICATION_WIRE_BYTES, VerifiedCanonicalProjection, _decode_wire,
    _digest, _publication, _uuid, verify_canonical_wire,
)

SCHEMA = "KE_PRIVATE_CANONICAL_READ_V2"
EXECUTION_DENIED = "DENIED_NO_DELEGATED_JOB"
_PURPOSE = "canonical-read"
_FIELDS = {"schema", "publication", "actorId", "issuer", "subjectSha256",
           "nonce", "purpose", "execution"}
_MAX_ISSUER = 520  # Existing BFF private authority issuer bound.
# A supplied publication descriptor is at most 4096 bytes, and each issuer
# UTF-8 byte can take six escaped ASCII bytes. The remaining fixed fields can
# fit in 512 bytes: no unbounded metadata or source material in observations.
_MAX_OBSERVATION_WIRE_BYTES = MAX_PUBLICATION_WIRE_BYTES + 6 * _MAX_ISSUER + 512


def _need(ok):
    if not ok:
        raise EvidenceError("Canonical case read compatibility withheld")


def _issuer(value):
    _need(type(value) is str and 0 < len(value) <= _MAX_ISSUER
          and not value.endswith("/"))
    try:
        _validated_https_identity_url(value, require_path=True)
        _need(len(value.encode("utf-8")) <= _MAX_ISSUER)
    except (ValueError, UnicodeError, TypeError):
        raise EvidenceError("Canonical case read compatibility withheld") from None


def canonical_subject_sha256(issuer, subject):
    """Mirror LocalPopulatedReadPolicy's issuer+NUL+UTF-8 subject digest."""
    _issuer(issuer)
    _need(type(subject) is str and bool(subject))
    try:
        return sha256((issuer + "\x00" + subject).encode("utf-8")).hexdigest()
    except UnicodeError:
        raise EvidenceError("Canonical case read compatibility withheld") from None


def _observation(raw, *, case_id, document_id, actor_id, issuer,
                 subject_sha256, nonce):
    value = _decode_wire(raw, _MAX_OBSERVATION_WIRE_BYTES)
    _need(type(value) is dict and set(value) == _FIELDS and
          value["schema"] == SCHEMA and value["purpose"] == _PURPOSE and
          value["execution"] == EXECUTION_DENIED and
          _uuid(value["actorId"]) and value["actorId"] == actor_id and
          value["issuer"] == issuer and _digest(value["subjectSha256"]) and
          value["subjectSha256"] == subject_sha256 and _digest(value["nonce"]) and
          value["nonce"] == nonce)
    _issuer(value["issuer"])
    publication = value["publication"]
    _publication(publication)
    # Managed local execution has the separately reviewed 487-slot ceiling.
    # The incumbent integrity-only verifier retains its broader legacy bound.
    _need(publication["caseId"] == case_id and publication["documentId"] == document_id
          and publication["pointCount"] <= 487)
    # No alternate serialization/oversized descriptor escapes the incumbent
    # canonical wire verifier's bound on the 11-field publication alone.
    encoded = json.dumps(publication, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    _need(len(encoded) <= MAX_PUBLICATION_WIRE_BYTES)
    return encoded


@dataclass(frozen=True, slots=True, repr=False)
class CanonicalReadCompatibility:
    """Integrity-compatible fixture only, explicitly denied execution."""
    actor_id: str
    issuer: str
    subject_sha256: str
    projection: VerifiedCanonicalProjection = field(repr=False)
    execution: str = field(default=EXECUTION_DENIED, init=False)


def verify_canonical_case_read(*, observation_before, packet, observation_after,
                               case_id, document_id, actor_id, issuer,
                               subject_sha256, nonce_before, nonce_after):
    """Match two independent expected read identities and complete source packet.

    Expected identity and distinct nonces are supplied by a future protected
    server-side caller; they are never inferred from a packet/observation.
    This is offline schema/integrity compatibility only. The result does not
    attest observation provenance or freshness, and denies KE execution even
    if all bytes agree. No legacy hexadecimal document/revision conversion.
    """
    _issuer(issuer)
    _need(all(_uuid(v) for v in (case_id, document_id, actor_id)) and
          all(_digest(v) for v in (subject_sha256, nonce_before, nonce_after)) and
          nonce_before != nonce_after)
    common = dict(case_id=case_id, document_id=document_id, actor_id=actor_id,
                  issuer=issuer, subject_sha256=subject_sha256)
    before = _observation(observation_before, **common, nonce=nonce_before)
    after = _observation(observation_after, **common, nonce=nonce_after)
    # The stock verifier accepts distinct JSON key orders and rejects changed
    # publication, page roster, UUID, snapshot or literal text digest before
    # returning typed source bytes. It does not attest job authorization.
    projection = verify_canonical_wire(publication_before=before, packet=packet,
                                       publication_after=after)
    return CanonicalReadCompatibility(actor_id, issuer, subject_sha256, projection)
