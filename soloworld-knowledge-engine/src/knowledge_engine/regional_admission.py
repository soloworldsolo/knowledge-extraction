"""Explicit exact admission of approved regional excerpts; never whole-page KE."""
from dataclasses import dataclass, fields
from decimal import Decimal
from hashlib import sha256
import re
from uuid import UUID
from knowledge_engine.evidence_client import EvidenceError, canonical_sha256

WIRE = "poppler_ke_region_admission_v1"
SCOPE = "poppler_ke_region_scope_v1"
PROVENANCE = "poppler_default_bbox_utf8_v1"
PUBLICATION = "poppler_evidence_only_region_v2"
COVERAGE = "complete_revision_review_region_excerpts_only"
BINDING = frozenset({"case_id", "document_id", "source_sha256", "snapshot_sha256", "policy_sha256",
                    "materiality_policy_sha256", "region_map_sha256"})
IDS = BINDING | {"revision_id", "activation_id", "original_id", "review_sha256", "scope_sha256"}
WIRE_FIELDS = IDS | {"schema", "provenance", "publication_schema", "coverage", "page_count", "pages",
                     "evidence_ready", "vector_ready", "ke_admission_ready", "generation_authorized"}
MAX_WIRE_BYTES = 1024 * 1024
_DIGEST = re.compile(r"[a-f0-9]{64}\Z")
_COORD = re.compile(r"(?:0|[1-9][0-9]{0,4})(?:\.[0-9]{1,8})?\Z")


def need(condition):
    if not condition:
        raise EvidenceError("Regional evidence is withheld")


def digest(value):
    return type(value) is str and _DIGEST.fullmatch(value) is not None


def regional_case_id(value):
    try:
        case = UUID(value)
        need(type(value) is str and case.int > 0 and str(case) == value)
    except (ValueError, AttributeError, TypeError, OverflowError):
        raise EvidenceError("Regional case scope is withheld") from None
    return canonical_sha256({"schema": "ke_poppler_case_v1", "case_id": value})


@dataclass(frozen=True, slots=True)
class RegionalAdmissionPin:
    """Independently sanctioned job coordinates, never obtained from the wire."""
    case_id: str
    document_id: str
    source_sha256: str
    snapshot_sha256: str
    policy_sha256: str
    materiality_policy_sha256: str
    region_map_sha256: str
    revision_id: str
    activation_id: str
    original_id: str
    review_sha256: str
    scope_sha256: str

    def __post_init__(self):
        need(all(digest(getattr(self, x.name)) for x in fields(self)))

    def matches_case(self, case):
        need(type(case) is dict and self.case_id == regional_case_id(case.get("case_id"))
             and all(case.get(k) == getattr(self, k) for k in
                     ("document_id", "revision_id", "source_sha256", "snapshot_sha256"))
             and case.get("guarded_original_id") == self.original_id
             and case.get("guarded_activation_lineage") == self.activation_id)


def verify_response(result, pin):
    need(type(pin) is RegionalAdmissionPin and type(result) is dict and result.keys() == WIRE_FIELDS
         and all(result[k] == getattr(pin, k) for k in IDS)
         and result["schema"] == WIRE and result["provenance"] == PROVENANCE
         and result["publication_schema"] == PUBLICATION and result["coverage"] == COVERAGE
         and result["evidence_ready"] is True and result["vector_ready"] is False
         and result["ke_admission_ready"] is True and result["generation_authorized"] is False)
    pages = result["pages"]
    need(type(pages) is list and type(result["page_count"]) is int
         and 1 <= len(pages) == result["page_count"] <= 32)
    scope = {"schema": SCOPE, "binding": {k: result[k] for k in BINDING},
             **{k: result[k] for k in ("revision_id", "activation_id", "original_id", "review_sha256")},
             "pages": []}
    count = 0
    for i, page in enumerate(pages, 1):
        need(type(page) is dict and page.keys() == {"physical_page", "raw_text_sha256", "spans"}
             and type(page["physical_page"]) is int and page["physical_page"] == i
             and digest(page["raw_text_sha256"]) and type(page["spans"]) is list)
        scoped_page = {"physical_page": i, "raw_text_sha256": page["raw_text_sha256"], "spans": []}
        end = uend = 0
        for span in page["spans"]:
            need(type(span) is dict and span.keys() == {
                "start", "end", "utf8_start", "utf8_end", "literal_sha256", "text", "region"})
            a, b, u, v = (span[k] for k in ("start", "end", "utf8_start", "utf8_end"))
            need(all(type(x) is int for x in (a, b, u, v)) and end <= a < b <= 4*1024*1024
                 and uend <= u < v <= 4*1024*1024 and u-uend >= a-end
                 and type(span["text"]) is str and len(span["text"]) == b-a)
            try:
                raw = span["text"].encode("utf-8")
            except UnicodeError:
                raise EvidenceError("Regional evidence is withheld") from None
            need(len(raw) == v-u and 0 < len(raw) <= 16*1024 and span["text"].strip()
                 and sha256(raw).hexdigest() == span["literal_sha256"])
            r = span["region"]
            need(type(r) is dict and r.keys() == {"id", "classification", "coordinates", "review_receipt_sha256"}
                 and r["classification"] == "visible_authoritative" and digest(r["id"])
                 and digest(r["review_receipt_sha256"])
                 and type(r["coordinates"]) is list and len(r["coordinates"]) == 4
                 and all(type(x) is str and _COORD.fullmatch(x) for x in r["coordinates"]))
            x0, y0, x1, y1 = map(Decimal, r["coordinates"])
            need(x0 < x1 and y0 < y1)
            count += 1
            need(count <= 1024)
            scoped_page["spans"].append({"region_id": r["id"], "start": a, "end": b})
            end, uend = b, v
        scope["pages"].append(scoped_page)
    need(count > 0 and canonical_sha256(scope) == pin.scope_sha256)
    return result
