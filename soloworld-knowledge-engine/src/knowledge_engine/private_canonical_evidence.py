"""Inert verifier for RAG's protected PostgreSQL canonical-evidence projection.

Not an EvidenceClient, job grant, eligibility proof, or activation. No network,
workspace, provider, query permission or automatic legacy-ID conversion.
The caller must establish live case/workload authority and admission separately.
"""
from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
import re
from uuid import UUID

from knowledge_engine.evidence_client import (EvidenceError, canonical_sha256, _unique_keys, _reject_constant)

_HEX = re.compile(r"[0-9a-f]{64}\Z")
_PUBLICATION = frozenset({
    "caseId", "documentId", "indexJobId", "sourceSha256", "nativePacketSha256",
    "snapshotSha256", "routeGeneration", "pointCount", "pointSetSha256",
    "selectionSha256", "receiptSha256",
})
_PACKET = frozenset({
    "caseId", "documentId", "indexJobId", "sourceSha256", "nativePacketSha256",
    "snapshotSha256", "pages",
})
_PAGE = frozenset({"physicalPage", "revisionId", "text", "textSha256"})
# Existing guarded Workspace._observe_activation page bound and
# engine_discovery total inference text bound. Neither is configurable upward.
_MAX_PAGES = 32
# Exact RAG canonical projection per-page UTF-8 bound.
_MAX_PAGE_UTF8_BYTES = 65536
_MAX_TEXT_BYTES = 2 * 1024 * 1024

# The existing 15f reader already bounds each descriptor to 4096 bytes.
MAX_PUBLICATION_WIRE_BYTES = 4096
# Maximum ordinary JSON schema framing with 32 two-digit physical page ordinals, excluding raw text. Every
# UTF-8 input byte can expand to at most six ASCII bytes under JSON escaping.
# No additional arbitrary allowance for whitespace/metadata.
_MAX_PACKET_FRAME = len(json.dumps({
    "caseId": "0"*36, "documentId": "0"*36, "indexJobId": "0"*64,
    "sourceSha256": "0"*64, "nativePacketSha256": "0"*64, "snapshotSha256": "0"*64,
    "pages": [
        {"physicalPage": _MAX_PAGES, "revisionId": "0"*36, "text": "", "textSha256": "0"*64}
        for _ in range(_MAX_PAGES)
    ],
}, separators=(", ", ": "), ensure_ascii=True).encode("ascii"))
MAX_PACKET_WIRE_BYTES = 6 * _MAX_TEXT_BYTES + _MAX_PACKET_FRAME


def _need(ok):
    if not ok:
        raise EvidenceError("Canonical private evidence withheld")


def _digest(value):
    return type(value) is str and _HEX.fullmatch(value) is not None


def _uuid(value):
    try:
        return type(value) is str and UUID(value).int != 0 and str(UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False


def _publication(value):
    _need(type(value) is dict and set(value) == _PUBLICATION)
    _need(all(_uuid(value[k]) for k in ("caseId", "documentId", "routeGeneration")))
    _need(type(value["pointCount"]) is int and 1 <= value["pointCount"] <= 512)
    _need(all(_digest(value[k]) for k in _PUBLICATION - {
        "caseId", "documentId", "routeGeneration", "pointCount"}))


@dataclass(frozen=True, slots=True)
class CanonicalPrivatePage:
    physical_page: int
    revision_id: str
    text: str = field(repr=False)
    text_sha256: str

    def exact_span(self, *, revision_id, cp_start, cp_end, utf8_start, utf8_end, span_sha256):
        """Independently verify both offset systems and exact revision; not eligibility."""
        _need(revision_id == self.revision_id and _digest(span_sha256))
        _need(all(type(x) is int for x in (cp_start, cp_end, utf8_start, utf8_end)))
        _need(0 <= cp_start < cp_end <= len(self.text) and 0 <= utf8_start < utf8_end)
        whole = self.text.encode("utf-8")
        literal = self.text[cp_start:cp_end]
        raw = literal.encode("utf-8")
        _need(utf8_start == len(self.text[:cp_start].encode("utf-8"))
              and utf8_end == utf8_start + len(raw)
              and whole[utf8_start:utf8_end] == raw
              and sha256(raw).hexdigest() == span_sha256)
        return literal


@dataclass(frozen=True, slots=True)
class VerifiedCanonicalProjection:
    """Integrity-only immutable data. Never treat this as extraction admission."""
    case_id: str
    document_id: str
    index_job_id: str
    source_sha256: str
    native_packet_sha256: str
    snapshot_sha256: str
    route_generation: str
    receipt_sha256: str
    point_set_sha256: str
    selection_sha256: str
    point_count: int
    pages: tuple[CanonicalPrivatePage, ...] = field(repr=False)

    def exact_span(self, *, physical_page, revision_id, cp_start, cp_end, utf8_start,
                   utf8_end, span_sha256):
        _need(type(physical_page) is int and 1 <= physical_page <= len(self.pages)
              and _uuid(revision_id))
        page = self.pages[physical_page - 1]
        _need(page.physical_page == physical_page and page.revision_id == revision_id)
        return page.exact_span(revision_id=revision_id, cp_start=cp_start, cp_end=cp_end,
                               utf8_start=utf8_start, utf8_end=utf8_end, span_sha256=span_sha256)


def verify_projection(packet, *, publication_before, publication_after):
    """Compare an exact packet with two independently obtained 15f observations.

    Both observations must originate in an enrolled server-side PostgreSQL
    reader, not from the packet or from a KE caller. Equality alone cannot
    establish this provenance, case/job authority, or extraction eligibility.
    """
    _publication(publication_before)
    _publication(publication_after)
    _need(publication_before == publication_after)
    _need(type(packet) is dict and set(packet) == _PACKET)
    _need(all(type(packet[k]) is str and packet[k] == publication_before[k]
              for k in _PACKET - {"pages"}))
    pages = packet["pages"]
    _need(type(pages) is list and 1 <= len(pages) <= _MAX_PAGES)
    # Protected page-anchored chunking emits at least one point per nonempty
    # physical page. Multiple chunks per page are expected; never assume equality.
    # This is a necessary integrity relation, not proof of material or admission.
    _need(publication_before["pointCount"] >= len(pages))
    verified = []
    seen = set()
    total = 0
    framed = ["SW-PG-PAGES-v1\n"]
    for i, page in enumerate(pages, 1):
        _need(type(page) is dict and set(page) == _PAGE
              and type(page["physicalPage"]) is int and page["physicalPage"] == i
              and _uuid(page["revisionId"]) and page["revisionId"] not in seen
              and _digest(page["textSha256"]) and type(page["text"]) is str
              and 0 < len(page["text"]) <= _MAX_PAGE_UTF8_BYTES
              and page["text"].strip() and "\x00" not in page["text"])
        try:
            raw = page["text"].encode("utf-8")
        except UnicodeError:
            raise EvidenceError("Canonical private evidence withheld") from None
        total += len(raw)
        _need(0 < len(raw) <= _MAX_PAGE_UTF8_BYTES and total <= _MAX_TEXT_BYTES
              and sha256(raw).hexdigest() == page["textSha256"])
        seen.add(page["revisionId"])
        framed.append(f"{i}\t{page['revisionId']}\t{page['textSha256']}\n")
        verified.append(CanonicalPrivatePage(i, page["revisionId"], page["text"], page["textSha256"]))
    _need(sha256("".join(framed).encode("ascii")).hexdigest() == packet["snapshotSha256"])
    p = publication_before
    return VerifiedCanonicalProjection(
        p["caseId"], p["documentId"], p["indexJobId"], p["sourceSha256"],
        p["nativePacketSha256"], p["snapshotSha256"], p["routeGeneration"],
        p["receiptSha256"], p["pointSetSha256"], p["selectionSha256"], p["pointCount"],
        tuple(verified),
    )


@dataclass(frozen=True, slots=True)
class CanonicalCandidateSource:
    """Exact source attribution for a raw candidate, not fact or job acceptance."""
    candidate_id: str
    candidate_pass: str
    case_id: str
    document_id: str
    index_job_id: str
    route_generation: str
    source_sha256: str
    native_packet_sha256: str
    snapshot_sha256: str
    receipt_sha256: str
    selection_sha256: str
    point_set_sha256: str
    point_count: int
    physical_page: int
    revision_id: str
    page_sha256: str
    cp_start: int
    cp_end: int
    utf8_start: int
    utf8_end: int
    span_sha256: str

    @property
    def attribution_sha256(self):
        """Versioned, exact publication association, not a grant.

        V2 includes every observed publication field, including point count.
        Historical digests without this field are not V2 equivalents.
        """
        return canonical_sha256({"schema": "KE_CANONICAL_CANDIDATE_SOURCE_V2",
                                 "source": asdict(self)})


_CANDIDATE_ID = re.compile(r"cand-[a-f0-9]{16}\Z")


def bind_candidate_source(projection, candidate):
    """Bind existing raw Pass A/B candidate evidence to canonical page UUID.

    Uses the existing unique-literal rule rather than trusting model offsets
    or its anchor status. Do not pass the result into legacy workspace import,
    mark it accepted, or persist/release it without independent job authority.
    """
    from knowledge_engine.extraction_anchors import exact_match, raw_candidate_id

    _need(type(projection) is VerifiedCanonicalProjection and type(candidate) is dict)
    candidate_id = candidate.get("candidate_id")
    physical = candidate.get("page_number")
    _need(type(candidate_id) is str and _CANDIDATE_ID.fullmatch(candidate_id)
          and type(candidate.get("pass")) is str and candidate["pass"] in ("A", "B")
          and candidate.get("document_id") == projection.document_id
          and type(physical) is int and 1 <= physical <= len(projection.pages)
          and candidate.get("validation_status") == "verified"
          and candidate.get("anchor_status") == "exact_unique_text")
    # The existing producer derives each raw candidate ID from the original
    # full row before any consolidation. A copied valid-looking ID from a
    # different speaker/statement/relationship must not reuse its source
    # association. This consistency check is not a signature or a job grant.
    try:
        _need(candidate_id == raw_candidate_id(candidate))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise EvidenceError("Canonical private evidence withheld") from None
    page = projection.pages[physical - 1]
    _need(page.physical_page == physical and candidate.get("revision_id") == page.revision_id
          and candidate.get("text_sha256") == page.text_sha256)
    quote = candidate.get("exact_quote")
    start, end = candidate.get("char_start"), candidate.get("char_end")
    _need(type(quote) is str and candidate.get("extracted_statement") == quote
          and type(start) is int and type(end) is int
          and exact_match(page.text, quote) == (start, end))
    # The projection validator has already checked UTF-8 integrity of the page.
    prefix = page.text[:start].encode("utf-8")
    raw = quote.encode("utf-8")
    utf8_start, utf8_end = len(prefix), len(prefix) + len(raw)
    span_sha256 = sha256(raw).hexdigest()
    _need(projection.exact_span(physical_page=physical, revision_id=page.revision_id,
          cp_start=start, cp_end=end, utf8_start=utf8_start, utf8_end=utf8_end,
          span_sha256=span_sha256) == quote)
    return CanonicalCandidateSource(
        candidate_id, candidate["pass"], projection.case_id, projection.document_id, projection.index_job_id,
        projection.route_generation, projection.source_sha256, projection.native_packet_sha256,
        projection.snapshot_sha256, projection.receipt_sha256, projection.selection_sha256,
        projection.point_set_sha256, projection.point_count, physical, page.revision_id, page.text_sha256,
        start, end, utf8_start, utf8_end, span_sha256)

def _wire_positive_integer(value):
    _need(re.fullmatch(r"[1-9][0-9]{0,2}", value) is not None)
    return int(value)


def _decode_wire(raw, maximum):
    _need(type(raw) is bytes and 0 < len(raw) <= maximum)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                          parse_constant=_reject_constant, parse_float=_reject_constant,
                          parse_int=_wire_positive_integer)
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise EvidenceError("Canonical private evidence withheld") from None


def verify_canonical_wire(*, publication_before, packet, publication_after):
    """Strict bounded wire decoding only; does not open a route or authorize release."""
    before = _decode_wire(publication_before, MAX_PUBLICATION_WIRE_BYTES)
    after = _decode_wire(publication_after, MAX_PUBLICATION_WIRE_BYTES)
    _publication(before)
    _publication(after)
    _need(before == after)
    pages = _decode_wire(packet, MAX_PACKET_WIRE_BYTES)
    return verify_projection(pages, publication_before=before, publication_after=after)
