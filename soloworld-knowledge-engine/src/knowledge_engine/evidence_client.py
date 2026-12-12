"""Fetch one immutable RagPipeline evidence revision without parsing a PDF."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

_SHA = re.compile(r"[0-9a-f]{64}")
_MAX_RESPONSE = 33 * 1024 * 1024
_MAX_PAGES = 10_000


class EvidenceError(ValueError):
    """Unavailable or invalid upstream evidence; callers must not fall back."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _require(condition, message):
    if not condition:
        raise EvidenceError(message)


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


class EvidenceClient:
    def __init__(self, origin, api_key, *, timeout=20.0, attempts=3):
        try:
            endpoint = urlsplit(origin)
            _ = endpoint.port
        except (TypeError, ValueError) as exc:
            raise EvidenceError("Invalid evidence origin") from exc
        _require(
            endpoint.scheme in {"http", "https"} and endpoint.hostname
            and endpoint.username is None and endpoint.password is None
            and endpoint.path in {"", "/"} and not endpoint.query and not endpoint.fragment
            and (endpoint.scheme == "https" or endpoint.hostname in {"127.0.0.1", "::1", "localhost"}),
            "Use an HTTPS or loopback HTTP evidence origin without credentials",
        )
        _require(type(api_key) is str and 0 < len(api_key) <= 1024
                 and all(32 < ord(c) < 127 for c in api_key), "Missing or invalid evidence access key")
        _require(type(timeout) in (int, float) and 0 < timeout <= 60
                 and type(attempts) is int and 1 <= attempts <= 3, "Invalid evidence retry limits")
        self._origin = origin.rstrip("/")
        self._key = api_key
        self._timeout = timeout
        self._attempts = attempts
        self._opener = build_opener(ProxyHandler({}), _NoRedirect())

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
                    raw = response.read(_MAX_RESPONSE + 1)
                    if response.headers.get_content_type() != "application/json":
                        raise EvidenceError("Evidence response is not JSON")
                _require(len(raw) <= _MAX_RESPONSE, "Evidence response exceeds limit")
                result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                                    parse_constant=_reject_constant)
                _require(type(result) is dict, "Evidence response is not an object")
                return result
            except HTTPError as exc:
                exc.close()
                if exc.code not in {502, 503, 504} or index + 1 == attempts:
                    raise EvidenceError(f"Evidence API returned HTTP {exc.code}") from None
            except (URLError, TimeoutError, ConnectionError):
                if index + 1 == attempts:
                    raise EvidenceError("Evidence API unavailable") from None
            except (UnicodeError, json.JSONDecodeError, RecursionError):
                raise EvidenceError("Malformed evidence JSON") from None
            time.sleep(0.1 * (2 ** index))
        raise AssertionError("Unreachable request state")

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

    def read(self, document_id, revision_id, *, limit=25):
        path = self._path(document_id, revision_id)
        _require(type(limit) is int and 1 <= limit <= 100, "Invalid page batch limit")
        manifest = self.revision(document_id, revision_id)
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
                     and 1 <= point["physical_page"] <= _MAX_PAGES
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
        return result
