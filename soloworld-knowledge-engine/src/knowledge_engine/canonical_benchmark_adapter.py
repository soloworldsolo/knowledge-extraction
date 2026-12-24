"""Offline bridge from pinned raw canonical KE output to the existing #26 scorer.

Not a runtime runner, evidence admission, or model/authority attestation. Never
use the eligible-only consolidated knowledge_candidates.json as its input.
The caller must independently establish the measured run receipt and source
authority. No gold/reference labels are read here.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
import re
from uuid import NAMESPACE_URL, uuid5

from knowledge_engine.evidence_client import EvidenceError, _unique_keys, _reject_constant
from knowledge_engine.private_canonical_evidence import VerifiedCanonicalProjection, bind_candidate_source

# Existing strict scorer artifact and occurrence count ceilings.
_MAX_INPUT = 2 * 1024 * 1024
_MAX_CANDIDATES = 512
_CAND = re.compile(r"cand-[a-f0-9]{16}\Z")
_ARMS = ("semantic-only", "deterministic-only", "combined")


def _need(ok):
    if not ok:
        raise ValueError("Canonical KE benchmark input withheld")


def _hash(raw):
    return sha256(raw).hexdigest()


def _float(value):
    parsed = float(value)
    _need(math.isfinite(parsed))
    return parsed


def _pinned_json(raw, expected_sha256):
    _need(type(raw) is bytes and 0 < len(raw) <= _MAX_INPUT
          and type(expected_sha256) is str and _hash(raw) == expected_sha256)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                          parse_constant=_reject_constant, parse_float=_float)
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise ValueError("Canonical KE benchmark input withheld") from None


@dataclass(frozen=True, slots=True, repr=False)
class BenchmarkInputs:
    """Offline scorer inputs and per-occurrence mapping, never a runtime release."""
    result: dict = field(repr=False)
    revisions: dict = field(repr=False)
    page_text: bytes = field(repr=False)
    mapping: tuple = field(repr=False)


def adapt_raw_result(projection, *, candidates_bytes, candidates_sha256,
                     run_receipt_bytes, run_receipt_sha256):
    """Map every raw occurrence; an invalid source anchor stays an invalid row.

    Both input byte SHA-256 pins must come from a separately verified run.
    This adapter cannot verify the provenance of the receipt, infer gold
    abstentions, establish canonical eligibility, or declare model execution.
    """
    _need(type(projection) is VerifiedCanonicalProjection)
    raw = _pinned_json(candidates_bytes, candidates_sha256)
    receipt = _pinned_json(run_receipt_bytes, run_receipt_sha256)
    _need(type(receipt) is dict and set(receipt) == {
        "schema", "status", "capture_stage", "arm", "source", "candidate_artifact_sha256",
        "raw_candidate_count", "measurements", "abstentions"})
    _need(receipt["schema"] == "KE_RAW_PRECONSOLIDATION_V2" and receipt["status"] == "COMPLETED"
          and receipt["capture_stage"] == "before_any_dedup_or_eligibility_filter"
          and receipt["arm"] in _ARMS and receipt["candidate_artifact_sha256"] == candidates_sha256
          and type(raw) is list and len(raw) <= _MAX_CANDIDATES
          and type(receipt["raw_candidate_count"]) is int and receipt["raw_candidate_count"] == len(raw))
    expected_scope = {k: getattr(projection, k) for k in (
        "case_id", "document_id", "index_job_id", "source_sha256", "native_packet_sha256",
        "snapshot_sha256", "route_generation", "receipt_sha256", "selection_sha256", "point_set_sha256",
        "point_count")}
    # Match every publication field. Strict type prevents Python bool/float equality
    # from silently substituting a non-integer count. V1 receipts omitted this pin.
    _need(type(receipt["source"]) is dict
          and type(receipt["source"].get("point_count")) is int
          and receipt["source"] == expected_scope)
    measures = receipt["measurements"]
    _need(type(measures) is dict and set(measures) == {"wall_seconds", "peak_rss_bytes"})
    seconds, rss = measures["wall_seconds"], measures["peak_rss_bytes"]
    _need(type(seconds) in (int, float) and 0 < seconds <= 365*86400 and math.isfinite(seconds)
          and type(rss) is int and 0 < rss <= 2**63-1)
    abstentions = receipt["abstentions"]
    _need(type(abstentions) is list and all(type(i) is str and i for i in abstentions)
          and len(set(abstentions)) == len(abstentions))
    # Existing scorer's physical-page format uses form-feed only as a delimiter.
    # Never split, truncate or normalize a canonical page's literal bytes.
    page_bytes = [p.text.encode("utf-8") for p in projection.pages]
    _need(all(b"\x0c" not in page for page in page_bytes))
    revisions = {str(p.physical_page): {"id": p.revision_id, "text_sha256": p.text_sha256}
                 for p in projection.pages}
    text = b"\x0c".join(page_bytes) + b"\x0c"
    claims, mapping = [], []
    for ordinal, item in enumerate(raw, 1):
        row = item if type(item) is dict else {}
        # Local scoring identity only. Distinct ordinals preserve duplicate
        # occurrences and never pretend to be canonical PostgreSQL row UUIDs.
        cid = str(uuid5(NAMESPACE_URL,
            f"soloworld-ke-scoring-occurrence-v1:{run_receipt_sha256}:{ordinal}"))
        statement, attribution = row.get("extracted_statement"), row.get("attribution")
        physical, revision = row.get("page_number"), row.get("revision_id")
        claim = {
            "id": cid, "claim": statement if type(statement) is str else "",
            "attribution": attribution if type(attribution) is str else "",
            "page": physical if type(physical) is int else None,
            "revision_id": revision if type(revision) is str else None,
            "evidence": [],
        }
        assoc = None
        status = "WITHHELD_UNBOUND_OR_INELIGIBLE"
        # A diagnostic literal anchor on a partial/empty page cannot become a
        # scored authoritative witness. Even the normal branch below does not
        # attest live canonical eligibility: the scorer reports NOT_ASSESSED.
        if row.get("page_extraction_status") == "extracted_unverified":
            try:
                source = bind_candidate_source(projection, row)
            except EvidenceError:
                pass
            else:
                claim["evidence"] = [{
                    "start_utf8": source.utf8_start, "end_utf8": source.utf8_end,
                    "quote_sha256": source.span_sha256,
                }]
                assoc = source.attribution_sha256
                status = "EXACT_ANCHOR_NOT_ELIGIBILITY_ATTESTED"
        raw_id = row.get("candidate_id")
        mapping.append({
            "ordinal": ordinal, "scorer_local_uuid": cid,
            "raw_candidate_id": raw_id if type(raw_id) is str and _CAND.fullmatch(raw_id) else None,
            "pass": row.get("pass") if row.get("pass") in ("A", "B") else None,
            "source_attribution_sha256": assoc, "source_status": status,
        })
        claims.append(claim)
    result = {
        "document_sha256": projection.source_sha256, "arm": receipt["arm"],
        "measurements": dict(measures), "claims": claims, "abstentions": list(abstentions),
    }
    # Existing scorer uses a 2 MiB pinned result JSON limit. Refuse oversized
    # result expansion rather than truncate or silently drop any occurrence.
    try:
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (UnicodeError, ValueError, TypeError):
        raise ValueError("Canonical KE benchmark input withheld") from None
    _need(len(encoded) <= _MAX_INPUT)
    return BenchmarkInputs(result, revisions, text, tuple(mapping))
