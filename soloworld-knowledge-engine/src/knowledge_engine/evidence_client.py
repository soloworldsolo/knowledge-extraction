"""Fetch one immutable RagPipeline evidence revision without parsing a PDF."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from knowledge_engine.tls_trust import client_tls_context

_SHA = re.compile(r"[0-9a-f]{64}")
_MAX_RESPONSE = 33 * 1024 * 1024
_MAX_PAGES = 10_000
_MAX_RECONCILIATION_RESPONSE = 32 * 1024


class EvidenceError(ValueError):
    """Unavailable or invalid upstream evidence; callers must not fall back."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _require(condition, message):
    if not condition:
        raise EvidenceError(message)


def canonical_sha256(value):
    """Hash the bounded, typed JSON wire subset (no floats in these protocols)."""
    blob = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _id(value):
    _require(type(value) is str and _SHA.fullmatch(value), "Invalid evidence identifier")
    return value


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate evidence response key")
        result[key] = value
    return result


def _reject_constant(_):
    raise EvidenceError("Nonfinite value in evidence response")


def _parse_finite_float(value):
    # JSON's number grammar permits exponents that overflow to infinity in
    # Python. parse_constant alone only rejects lexical NaN/Infinity tokens.
    parsed = float(value)
    _require(math.isfinite(parsed), "Nonfinite value in evidence response")
    return parsed


def _finite(value):
    return type(value) in (float, int) and -1e20 <= value <= 1e20 and math.isfinite(value)


def _valid_geometry(geometry):
    if geometry is None:
        return True
    if (type(geometry) is not dict or geometry.get("source") != "pdf_mediabox"
            or geometry.get("coordinate_system") != "pdf_user_space_bottom_left"
            or type(geometry.get("rotation_degrees")) is not int
            or geometry["rotation_degrees"] not in (0, 90, 180, 270)):
        return False
    box = geometry.get("bounds")
    return (type(box) is list and len(box) == 4 and all(_finite(v) for v in box)
            and box[0] < box[2] and box[1] < box[3]
            and all(_finite(geometry.get(key)) and geometry[key] > 0
                    for key in ("user_unit_points", "width_points", "height_points")))


def _has_exact_authority(endpoint):
    """Reject URL authorities interpreted differently by urllib and HTTP providers.

    Percent escapes (including scoped IPv6 zone syntax) and backslashes do
    not name an exact supported transport authority. Plain DNS, IPv4 and
    bracketed IPv6 continue to use the incumbent scheme/host/port checks.
    """
    return bool(endpoint.hostname) and not any(c in endpoint.netloc for c in "%\\")


def validate_evidence_origin(origin, *, require_https=False):
    """Validate one explicit authority without opening a client or reading secrets.

    Loopback plaintext remains available to explicitly isolated standalone
    consumers. The collaborative listener always requests the HTTPS subset.
    """
    # Validate raw characters before urlsplit can discard them.
    _require(type(origin) is str and not any(
        c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 or c in "?#\\"
        for c in origin
    ), "Invalid evidence origin")
    try:
        endpoint = urlsplit(origin)
        port = endpoint.port
    except (TypeError, ValueError) as exc:
        raise EvidenceError("Invalid evidence origin") from exc
    _require(
        endpoint.scheme in {"http", "https"} and _has_exact_authority(endpoint) and port != 0
        and endpoint.username is None and endpoint.password is None and not endpoint.netloc.endswith(":")
        and endpoint.path in {"", "/"} and not endpoint.query and not endpoint.fragment
        and (endpoint.scheme == "https" or endpoint.hostname in {"127.0.0.1", "::1", "localhost"}),
        "Use an HTTPS or loopback HTTP evidence origin without credentials",
    )
    if require_https:
        _require(endpoint.scheme == "https", "Active KE requires an explicit HTTPS evidence origin")
    return endpoint


class EvidenceClient:
    def __init__(self, origin, api_key, *, timeout=20.0, attempts=3):
        endpoint = validate_evidence_origin(origin)
        _require(type(api_key) is str and 0 < len(api_key) <= 1024
                 and all(32 < ord(c) < 127 for c in api_key), "Missing or invalid evidence access key")
        _require(type(timeout) in (int, float) and 0 < timeout <= 60
                 and type(attempts) is int and 1 <= attempts <= 3, "Invalid evidence retry limits")
        self._origin = origin.rstrip("/")
        self._key = api_key
        self._timeout = timeout
        self._attempts = attempts
        try:
            context = client_tls_context(https=endpoint.scheme == "https")
        except ValueError:
            raise EvidenceError("Invalid configured KE TLS trust") from None
        self._opener = build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=context))

    def _request(self, path, body=None):
        headers = {"Accept": "application/json", "X-API-Key": self._key}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = Request(self._origin + "/v1/evidence" + path, data=data, headers=headers)
        attempts = self._attempts if body is None else 1
        for index in range(attempts):
            try:
                with self._opener.open(request, timeout=self._timeout) as response:
                    response_limit = _MAX_RECONCILIATION_RESPONSE if path in {"/reconcile","/activation-state"} else _MAX_RESPONSE
                    if path in {"/reconcile","/activation-state"}:
                        _require(response.status == 200, "Invalid authority HTTP status")
                    raw = response.read(response_limit + 1)
                    if response.headers.get_content_type() != "application/json":
                        raise EvidenceError("Evidence response is not JSON")
                _require(len(raw) <= response_limit, "Evidence response exceeds limit")
                result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                                    parse_constant=_reject_constant, parse_float=_parse_finite_float)
                _require(type(result) is dict, "Evidence response is not an object")
                return result
            except HTTPError as exc:
                exc.close()
                if exc.code not in {502, 503, 504} or index + 1 == attempts:
                    raise EvidenceError(f"Evidence API returned HTTP {exc.code}") from None
            except (URLError, TimeoutError, ConnectionError):
                if index + 1 == attempts:
                    raise EvidenceError("Evidence API unavailable") from None
            except EvidenceError:
                raise
            except (UnicodeError, ValueError, RecursionError, OverflowError):
                raise EvidenceError("Malformed evidence JSON") from None
            time.sleep(0.1 * (2 ** index))
        raise AssertionError("Unreachable request state")

    def admit_regional(self, pin):
        """Read the explicit new protocol once; never try legacy /v1 on refusal."""
        from knowledge_engine.regional_admission import MAX_WIRE_BYTES, RegionalAdmissionPin, verify_response
        _require(type(pin) is RegionalAdmissionPin and urlsplit(self._origin).scheme == "https",
                 "Regional evidence needs exact authenticated HTTPS")
        url = (self._origin + f"/v2/poppler-evidence/{pin.case_id}/{pin.document_id}/{pin.revision_id}"
               + f"/ke-admission?scope_sha256={pin.scope_sha256}")
        request = Request(url, headers={"Accept": "application/json", "Accept-Encoding": "identity",
                                        "X-API-Key": self._key}, method="GET")
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                _require(response.status == 200 and response.geturl() == url
                         and response.headers.get_content_type() == "application/json"
                         and response.headers.get_all("Cache-Control") == ["no-store"]
                         and response.headers.get_all("Content-Encoding") in (None, ["identity"]),
                         "Regional evidence HTTP response is withheld")
                length = response.headers.get_all("Content-Length")
                _require(type(length) is list and len(length) == 1
                         and re.fullmatch(r"[1-9][0-9]{0,6}", length[0])
                         and int(length[0]) <= MAX_WIRE_BYTES, "Regional evidence length is withheld")
                raw = response.read(MAX_WIRE_BYTES + 1)
                _require(len(raw) == int(length[0]), "Regional evidence body is withheld")
            result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                                parse_constant=_reject_constant)
            return verify_response(result, pin)
        except HTTPError as exc:
            exc.close()
            raise EvidenceError("Regional evidence is withheld") from None
        except (URLError, TimeoutError, ConnectionError, OSError, UnicodeError, RecursionError,
                ValueError, TypeError, AttributeError, KeyError):
            raise EvidenceError("Regional evidence is withheld") from None

    @staticmethod
    def _path(document_id, revision_id):
        return f"/documents/{_id(document_id)}/revisions/{_id(revision_id)}"

    @staticmethod
    def _matches(obj, document_id, revision_id):
        _require(obj.get("document_id") == document_id and obj.get("revision_id") == revision_id,
                 "Evidence document or revision binding mismatch")

    def documents(self):
        result = self._request("/documents")
        _require(type(result.get("documents")) is list, "Invalid evidence document list")
        for item in result["documents"]:
            _require(type(item) is dict and type(item.get("available")) is bool,
                     "Invalid evidence document descriptor")
            _id(item.get("document_id"))
            if item["available"]:
                _id(item.get("revision_id"))
                _id(item.get("source_sha256"))
                _id(item.get("snapshot_sha256"))
            else:
                for key in ("revision_id", "source_sha256"):
                    if item.get(key) is not None:
                        _id(item[key])
        return result

    def revision(self, document_id, revision_id):
        result = self._request(self._path(document_id, revision_id))
        self._matches(result, document_id, revision_id)
        _require(type(result.get("source_sha256")) is str and _SHA.fullmatch(result["source_sha256"])
                 and type(result.get("snapshot_sha256")) is str and _SHA.fullmatch(result["snapshot_sha256"])
                 and type(result.get("page_count")) is int and 0 < result["page_count"] <= _MAX_PAGES,
                 "Invalid evidence revision manifest")
        return result

    def read(self, document_id, revision_id, *, limit=25, max_pages=_MAX_PAGES):
        path = self._path(document_id, revision_id)
        _require(type(limit) is int and 1 <= limit <= 100, "Invalid page batch limit")
        manifest = self.revision(document_id, revision_id)
        _require(type(max_pages) is int and 1 <= max_pages <= _MAX_PAGES
                 and manifest["page_count"] <= max_pages, "Evidence revision exceeds page limit")
        count, offset, pages = manifest["page_count"], 0, []
        cumulative_bytes = 0
        while offset < count:
            result = self._request(path + "/pages?" + urlencode({"offset": offset, "limit": limit}))
            self._matches(result, document_id, revision_id)
            _require(result.get("snapshot_sha256") == manifest["snapshot_sha256"],
                     "Evidence page snapshot binding mismatch")
            batch = result.get("pages")
            _require(type(batch) is list and 0 < len(batch) <= min(limit, count - offset),
                     "Invalid evidence page batch")
            for position, page in enumerate(batch, start=offset + 1):
                _require(type(page) is dict and type(page.get("physical_page")) is int
                         and page["physical_page"] == position and type(page.get("text")) is str
                         and page.get("extraction_status") in ("extracted_unverified", "partial", "empty")
                         and "geometry" in page and _valid_geometry(page["geometry"]),
                         "Invalid physical page or extraction metadata")
                try:
                    digest = hashlib.sha256(page["text"].encode("utf-8")).hexdigest()
                except UnicodeError:
                    raise EvidenceError("Invalid UTF-8 evidence text") from None
                _require(page.get("text_sha256") == digest, "Evidence page text hash mismatch")
            cumulative_bytes += len(json.dumps(batch, ensure_ascii=False, allow_nan=False,
                                               separators=(",", ":")).encode("utf-8"))
            _require(cumulative_bytes <= _MAX_RESPONSE, "Complete evidence pages exceed cumulative limit")
            pages.extend(batch)
            offset += len(batch)
            next_offset = result.get("next_offset")
            _require("next_offset" in result and (
                (offset == count and next_offset is None)
                or (offset < count and type(next_offset) is int and next_offset == offset)
            ), "Evidence pagination did not account for every physical page")
        final_manifest = self.revision(document_id, revision_id)
        _require(final_manifest == manifest, "Evidence revision changed before publication")
        return manifest, pages

    def reconcile(self, document_id, revision_id, snapshot_sha256, pages, *,
                  expected_activation_lineage=None, source_sha256=None, spans=None, original_id=None):
        """Read freshness diagnostics or opt in to exact, bounded source admission."""
        body = {"document_id": _id(document_id), "revision_id": _id(revision_id),
                "snapshot_sha256": _id(snapshot_sha256), "pages": []}
        if expected_activation_lineage is not None:
            body["expected_activation_lineage"] = _id(expected_activation_lineage)
        _require(type(pages) is list and 1 <= len(pages) <= 32, "Invalid reconciliation page count")
        seen = set()
        for row in pages:
            _require(type(row) is dict and row.keys() == {"physical_page", "page_sha256"},
                     "Invalid reconciliation page reference")
            page = row["physical_page"]
            _require(type(page) is int and 1 <= page <= _MAX_PAGES and page not in seen,
                     "Invalid or repeated reconciliation physical page")
            seen.add(page)
            body["pages"].append({"physical_page": page, "page_sha256": _id(row["page_sha256"])})

        if source_sha256 is not None or spans is not None:
            body["source_sha256"] = _id(source_sha256)
            _require(type(spans) is list and len(spans) <= 32, "Invalid reconciliation spans")
            for span in spans:
                _require(type(span) is dict and span.keys() == {
                    "physical_page", "char_start", "char_end", "quote_sha256"}
                    and type(span["physical_page"]) is int and span["physical_page"] in seen
                    and type(span["char_start"]) is int and type(span["char_end"]) is int
                    and 0 <= span["char_start"] < span["char_end"] <= 262144,
                    "Invalid reconciliation span")
                _id(span["quote_sha256"])
            body["spans"] = spans
            _require(expected_activation_lineage is not None, "Admission requires pinned continuity")
            body.update(admission_schema=1, original_id=_id(original_id),
                        purpose="exact_spans" if spans else "full_revision")
        else:
            _require(original_id is None, "Original scope requires guarded admission")
        result = self._request("/reconcile", body)
        required = {"revision_current", "activation_continuity", "withhold", "pages"}
        _require(required <= result.keys() <= required | {"activation_lineage", "original_id",
                                                                            "binding", "binding_sha256"}
                 and result["revision_current"] is True and type(result["withhold"]) is bool,
                 "Invalid reconciliation outcome")
        lineage = _id(result["activation_lineage"]) if "activation_lineage" in result else None
        continuity = result["activation_continuity"]
        wanted = ("unverified" if lineage is None or expected_activation_lineage is None else
                  "verified" if lineage == expected_activation_lineage else "changed")
        _require(continuity == wanted, "Inconsistent reconciliation continuity outcome")
        allowed = result["withhold"] is False
        _require("original_id" not in result or (not allowed and lineage is not None
                                                 and bool(_id(result["original_id"]))),
                 "Invalid diagnostic original identity")
        _require(("binding" in result) is allowed and ("binding_sha256" in result) is allowed,
                 "Unexpected reconciliation binding")
        _require(not allowed or (source_sha256 is not None and wanted == "verified"
                                 and all(item in body for item in ("expected_activation_lineage", "spans"))),
                 "Unexpected reconciliation admission")
        if allowed:
            binding = result["binding"]
            _require(type(binding) is dict and canonical_sha256(binding) == canonical_sha256(body)
                     and result["binding_sha256"] == canonical_sha256(body),
                     "Mismatched reconciliation admission binding")
        code = {"verified": "ADMISSION_NOT_AUTHORIZED", "changed": "ACTIVATION_CHANGED",
                "unverified": "ACTIVATION_UNVERIFIED"}[wanted]
        rows = result["pages"]
        _require(type(rows) is list and len(rows) == len(body["pages"]),
                 "Invalid reconciliation response page count")
        for supplied, row in zip(body["pages"], rows):
            _require(type(row) is dict and row.keys() == {"physical_page", "digest_matches",
                     "extraction_eligible", "withhold", "reasons"}
                     and type(row["physical_page"]) is int
                     and row["physical_page"] == supplied["physical_page"]
                     and type(row["digest_matches"]) is bool
                     and type(row["extraction_eligible"]) is bool and row["withhold"] is result["withhold"]
                     and type(row["reasons"]) is list, "Invalid reconciliation page response")
            why = row["reasons"]
            if allowed:
                _require(row["digest_matches"] and row["extraction_eligible"] and not why,
                         "Inconsistent reconciliation admission")
                continue
            if source_sha256 is not None:
                # A failed admission is authoritative withholding. No diagnostic
                # reason may turn it into permission or trigger a fallback.
                _require(0 < len(why) <= 8 and all(type(c) is str and re.fullmatch(r"[A-Z_]{1,48}", c)
                                                    for c in why), "Invalid withholding reasons")
                continue
            if "PAGE_NOT_FOUND" in why:
                expected_reasons = ["PAGE_NOT_FOUND"] + ([] if wanted == "unverified" else [code])
                _require(not row["digest_matches"] and not row["extraction_eligible"],
                         "Nonexistent reconciliation page cannot match or be eligible")
            else:
                expected_reasons = ([] if row["digest_matches"] else ["PAGE_DIGEST_MISMATCH"])
                if not row["extraction_eligible"]:
                    expected_reasons.append("PAGE_INELIGIBLE")
                if "PAGE_REDACTED" in why:
                    expected_reasons.append("PAGE_REDACTED")
                expected_reasons.append(code)
            _require(why == expected_reasons, "Inconsistent reconciliation page reasons")
        return result

    def activation_state(self, *, document_id, original_id, source_sha256, revision_id,
                         snapshot_sha256, activation_lineage):
        """Verify exact previously settled managed activation retirement, never readiness."""
        expected = {"document_id":_id(document_id), "original_id":_id(original_id),
                    "source_sha256":_id(source_sha256), "revision_id":_id(revision_id),
                    "snapshot_sha256":_id(snapshot_sha256), "activation_lineage":_id(activation_lineage)}
        outcome = self._request("/activation-state",expected)
        _require(type(outcome) is dict and outcome.keys() == {"state","binding","binding_sha256"}
                 and type(outcome["state"]) is str and outcome["state"] in ("retired","unknown")
                 and type(outcome["binding"]) is dict and outcome["binding"] == expected
                 and outcome["binding_sha256"] == canonical_sha256(expected),
                 "Invalid activation retirement binding")
        return outcome["state"]

    def search(self, document_id, revision_id, query, top_k=5):
        self._path(document_id, revision_id)
        _require(type(query) is str and query.strip() and len(query) <= 10000
                 and type(top_k) is int and 1 <= top_k <= 20, "Invalid evidence search request")
        manifest = self.revision(document_id, revision_id)
        result = self._request("/search", {"document_id": document_id, "revision_id": revision_id,
                                           "query": query, "top_k": top_k})
        self._matches(result, document_id, revision_id)
        _require(result.get("snapshot_sha256") == manifest["snapshot_sha256"],
                 "Evidence search snapshot binding mismatch")
        _require(type(result.get("points")) is list and len(result["points"]) <= top_k,
                 "Invalid evidence search response")
        for point in result["points"]:
            _require(type(point) is dict and type(point.get("physical_page")) is int
                     and 1 <= point["physical_page"] <= manifest["page_count"]
                     and type(point.get("text")) is str, "Invalid evidence search point")
            try:
                digest = hashlib.sha256(point["text"].encode("utf-8")).hexdigest()
            except UnicodeError:
                raise EvidenceError("Invalid UTF-8 search text") from None
            _require(point.get("text_sha256") == digest, "Evidence search text hash mismatch")
            a, b = point.get("start"), point.get("end")
            _require((a is None and b is None) or (
                type(a) is int and type(b) is int and 0 <= a < b and b - a == len(point["text"])
            ), "Invalid evidence search offsets")
        # Match the same immutable legacy revision observation after the only
        # search POST, including when there are no hits. A changed or unavailable
        # manifest withholds the result; never resubmit the query as a retry.
        final_manifest = self.revision(document_id, revision_id)
        _require(final_manifest == manifest, "Evidence search revision changed before publication")
        return result

