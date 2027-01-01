"""Opt-in, revision-pinned atomic discovery; never a candidate/approval import."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from typing import Iterable

from . import atomic_identifier, atomic_literal, atomic_name_boundary
from .atomic_name_boundary import _is_word_character
from .evidence_client import EvidenceError, _reject_constant, _unique_keys
from .numeric_evidence import _complete_token
from .pipeline import _private_read, _write_atomic

VERSION = "swi.atomic.v1"
HEX = re.compile(r"[a-f0-9]{64}")
RECEIPT_VERSION = "swi.atomic.span-receipts.v1"
BINDING = ("document_id", "revision_id", "source_sha256", "snapshot_sha256")
RULE_PRIORITY = frozenset({
    "fir_crime", "cnr", "date", "time", "money", "act_section", "quantity", "exhibit_document",
})
# Finite, non-relational categories only; no current/prior case role assertions.
SPECIALIST_TYPES = {
    "opennyai": frozenset({"person"}),
    "gliner": frozenset({"person", "organization", "designation"}),
    "grammar": frozenset({"actor_argument", "object_argument", "date_argument", "speaker_argument", "event_trigger"}),
    "historical": frozenset({"person", "organization", "designation", "case_identifier", "fir_crime",
                             "cnr", "money", "date", "time", "act_section", "quantity", "government_order",
                             "exhibit_document", "survey_number", "property_identifier", "tender_contract"}),
}
RECEIPT_FIELDS = {"method", "category", "physical_page", "text_sha256",
                  "char_start", "char_end", "literal"}
RECEIPTS_MAX = 100_000
OBSERVATIONS_MAX = 100_000


def _is_hex(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def _binding(manifest):
    return {key: manifest.get(key) for key in BINDING}


def read_receipt_bundle(path, expected_sha256):
    """Read and validate the exact owner-private receipt bytes before evidence I/O.

    The bundle carries pins only, not source authority. Its complete binding
    must still match the independently fetched revision before publishing pages.
    """
    if not _is_hex(expected_sha256):
        raise EvidenceError("Invalid or oversized specialist receipt file")
    try:
        raw = _private_read(path, max_bytes=16 * 1024 * 1024)
    except OSError:
        raise EvidenceError("Specialist receipt file unavailable") from None
    if sha256(raw).hexdigest() != expected_sha256:
        raise EvidenceError("Specialist receipt digest mismatch")
    try:
        payload = json.loads(raw, object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise EvidenceError("Invalid specialist receipt JSON") from None
    if (type(payload) is not dict or set(payload) != {"version", "binding", "receipts"}
            or payload["version"] != RECEIPT_VERSION or type(payload["binding"]) is not dict
            or set(payload["binding"]) != set(BINDING)
            or not all(map(_is_hex, payload["binding"].values()))
            or type(payload["receipts"]) is not list or len(payload["receipts"]) > RECEIPTS_MAX):
        raise EvidenceError("Invalid specialist receipts or source binding")
    return payload


def read_receipts(path, expected_sha256, manifest):
    """Retain the existing exact receipt/manifest check for direct callers."""
    payload = read_receipt_bundle(path, expected_sha256)
    if payload["binding"] != _binding(manifest):
        raise EvidenceError("Invalid specialist receipts or source binding")
    return payload["receipts"]



def _inside_token(text, pos):
    if pos == 0 or pos == len(text):
        return False
    left, right = text[pos - 1], text[pos]
    glue = ".-'’‐‑"
    return (_is_word_character(left) and _is_word_character(right)
            or _is_word_character(left) and right in glue and pos + 1 < len(text) and _is_word_character(text[pos + 1])
            or _is_word_character(right) and left in glue and pos >= 2 and _is_word_character(text[pos - 2]))


def _specialist_reason(row, text):
    if type(row) is not dict or not (RECEIPT_FIELDS <= row.keys() <= RECEIPT_FIELDS | {"confidence"}):
        return "invalid_receipt"
    method, kind = row["method"], row["category"]
    if type(method) is not str or type(kind) is not str or kind not in SPECIALIST_TYPES.get(method, ()):
        return "unsupported_type"
    start, end, literal = row["char_start"], row["char_end"], row["literal"]
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text)
            or type(literal) is not str or not literal.strip() or literal != text[start:end]):
        return "source_span_unverified"
    if literal != literal.strip() or _inside_token(text, start) or _inside_token(text, end):
        return "incomplete_boundary"
    if method == "gliner":
        score = row.get("confidence")
        if type(score) not in (float, int) or not 0.50 <= score <= 1.0:
            return "unavailable_gliner_confidence"
        if kind == "person" and atomic_name_boundary.reviewed_boundary(text, start, end) is not None:
            return "unsupported_person_boundary"
    elif "confidence" in row:
        return "unexpected_confidence"
    return None


def _literal_proposals(page):
    rows = atomic_literal.derive(page, expected_binding=tuple(
        page[key] for key in ("document_id", "revision_id", "physical_page", "text_sha256")
    ))
    for row in rows:
        # Literal classification does not establish case role, record scope or ownership.
        kind = row["category"]
        if kind in {"current_case", "prior_case"}:
            kind = "case_identifier"
        yield (kind, row["char_start"], row["char_end"], row["rule_id"],
               row.get("normalized"))
    for row in atomic_identifier.proposals(page["text"]):
        kind = {"case": "case_identifier"}.get(row["type"], row["type"])
        yield (kind, row["start"], row["end"], "sk038.identifier", row["normalized"])


def _method_priority(obs, text):
    supports = obs["methods"]
    if obs["category"] == "person":
        # GLiNER confidence floor and SK-027 boundary are checked at receipt admission.
        # This is the frozen SK-043 exact-agreement policy, not the .80 sensitivity arm.
        return "opennyai" in supports and "gliner" in supports
    if obs["category"] == "money" and not _complete_token(text, obs["char_start"], obs["char_end"]):
        return False
    if "deterministic" not in supports:
        return False
    if obs["category"] == "property_identifier":
        return "ke003-v2.vehicle_id" in supports["deterministic"]["rules"]
    return obs["category"] in RULE_PRIORITY


def discover(manifest, pages, receipts: Iterable[dict] = (), *, legal_caption_relationships=False):
    """Consume validated canonical pages; withhold all processing of ineligible pages.

    Entry point caller obtains pages with EvidenceClient.read + committed ingest/load.
    The receipt reader checks revision and snapshot before supplying individual spans.
    """
    binding = _binding(manifest)
    if not all(map(_is_hex, binding.values())) or len(pages) != manifest.get("page_count"):
        raise EvidenceError("Invalid atomic discovery manifest")
    eligible, withheld = {}, Counter()
    for number, page in enumerate(pages, 1):
        text = page.get("text")
        status = page.get("extraction_status")
        if (any(page.get(k) != binding[k] for k in ("document_id", "revision_id"))
                or type(page.get("physical_page")) is not int or page["physical_page"] != number
                or type(text) is not str or sha256(text.encode("utf-8")).hexdigest() != page.get("text_sha256")
                or status not in {"extracted_unverified", "partial", "empty"} or status == "empty" and text.strip()):
            raise EvidenceError("Atomic discovery page does not match its canonical source")
        if status != "extracted_unverified":
            withheld[status] += 1
        elif len(text) > 256_000:
            withheld["oversized"] += 1
        else:
            eligible[number] = page

    result = {**_consolidate(binding, eligible, receipts),
              "pages_admitted": len(eligible), "pages_withheld": dict(withheld)}
    if legal_caption_relationships is True:
        from .legal_caption import observations
        result["legal_caption_relationships"] = observations(binding, eligible)
    return result


def _consolidate(binding, eligible, receipts):
    """Pure span/review operator. Caller owns source validation and eligibility."""
    observations = {}
    rejected = Counter()

    def add(page, start, end, kind, method, detail, normalized=None):
        key = (page["physical_page"], start, end, kind)
        if key not in observations:
            if len(observations) >= OBSERVATIONS_MAX:
                raise EvidenceError("Atomic discovery exceeds bounded observation count")
            digest = page["text_sha256"]
            identity = sha256(json.dumps([VERSION, *binding.values(), *key, digest],
                                        separators=(",", ":")).encode("utf-8")).hexdigest()
            observations[key] = {**binding, "id": identity, "category": kind,
                "physical_page": key[0], "text_sha256": digest,
                "char_start": start, "char_end": end, "offset_basis": "unicode_codepoint_v1",
                "literal": page["text"][start:end], "normalized": None,
                "methods": {}, "status": "provisional", "fact_validation_status": "not_verified",
                "identity_scope": None, "context_binding": None,
                "unresolved": ["identity_scope", "context_binding"], "approved": False,
                "eligible_for_consolidation": False}
        obs = observations[key]
        if method == "deterministic":
            rules = obs["methods"].setdefault(method, {"rules": []})["rules"]
            if detail not in rules:
                rules.append(detail)
            # Money normalization in older probes may imply INR from a symbol.
            # The numeric/currency safeguard is unchanged; this sidecar does not
            # independently assert currency, ownership, or payment.
            if kind != "money" and obs["normalized"] is None:
                obs["normalized"] = normalized
        elif method == "gliner":
            obs["methods"][method] = {"confidence": max(detail, obs["methods"].get(method, {}).get("confidence", 0))}
        else:
            obs["methods"][method] = {}

    for page in eligible.values():
        for kind, start, end, rule, normalized in _literal_proposals(page):
            add(page, start, end, kind, "deterministic", rule, normalized)
    for count, row in enumerate(receipts, 1):
        if count > RECEIPTS_MAX:
            raise EvidenceError("Too many specialist receipts")
        number = row.get("physical_page") if type(row) is dict else None
        if type(number) is not int or number not in eligible:
            rejected["page_unavailable"] += 1
            continue
        page = eligible[number]
        if row.get("text_sha256") != page["text_sha256"]:
            rejected["page_digest_mismatch"] += 1
            continue
        reason = _specialist_reason(row, page["text"])
        if reason:
            rejected[reason] += 1
            continue
        add(page, row["char_start"], row["char_end"], row["category"], row["method"], row.get("confidence"))

    categories = defaultdict(set)
    for page, start, end, kind in observations:
        categories[page, start, end].add(kind)
    discovery = [observations[key] for key in sorted(observations)]
    priority = [obs["id"] for obs in discovery
                if len(categories[obs["physical_page"], obs["char_start"], obs["char_end"]]) == 1
                and _method_priority(obs, eligible[obs["physical_page"]]["text"])]
    return {"version": VERSION, "binding": binding, "discovery": discovery,
            "priority_review_ids": priority, "receipt_rejections": dict(rejected)}


def write_discovery(output, result):
    """Private output with one publication marker; priority never replaces discovery."""
    _write_atomic(output / "atomic_discovery.json", json.dumps(result, ensure_ascii=False,
                                                            allow_nan=False, indent=2) + "\n")
