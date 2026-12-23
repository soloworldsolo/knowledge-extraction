"""Inert verifier for RAG's protected PostgreSQL canonical-evidence projection.

Not an EvidenceClient, job grant, eligibility proof, or activation. No network,
workspace, provider, query permission or automatic legacy-ID conversion.
The caller must establish live case/workload authority and admission separately.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import re
from uuid import UUID

from knowledge_engine.evidence_client import EvidenceError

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
