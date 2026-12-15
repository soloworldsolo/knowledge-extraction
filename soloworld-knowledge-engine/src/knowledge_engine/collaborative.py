"""Private file-backed collaborative candidate records and bounded discovery."""
from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading
import unicodedata
from contextlib import contextmanager
from tempfile import NamedTemporaryFile
from time import perf_counter, time

from knowledge_engine.anchor_recovery import prepare_page
from knowledge_engine.collaborative_auth import ADMINISTRATOR, USER, Principal
from knowledge_engine.evidence_client import EvidenceError, _unique_keys, _reject_constant
from knowledge_engine.outputs import write_outputs
from knowledge_engine.numeric_evidence import currency_unresolved, numeric_observation
from knowledge_engine.pipeline import _private_output, _private_read, ingest_revision, load_pages, run_pass_a, run_pass_b

_HASH = re.compile(r"[a-f0-9]{64}")
_CANDIDATE = re.compile(r"cand-[a-f0-9]{16}")
_EDIT = frozenset({"display_title", "review_note"})
_PUBLIC = frozenset({"knowledge_type", "extracted_statement", "subject", "predicate", "object", "attribution"}) | frozenset({"candidate_id", "document_id", "revision_id", "text_sha256", "page_number",
                            "char_start", "char_end", "exact_quote", "anchor_status", "page_extraction_status",
                            "fact_validation_status", "pass", "evidence_class", "numeric_observation",
                            "canonical_anchor_recovery"})
_MAX_STATE = 32 * 1024 * 1024
_MAX_REVISION_CANDIDATES = 10000
_WORKSPACE_PAGE_BYTES = 48 * 1024
_WORKSPACE_KINDS = {"entity", "relationship", "action", "statement", "event"}
_REVISION_VIEW = ("document_id", "revision_id", "source_sha256", "snapshot_sha256", "status",
                  "discovered_at", "started_at", "completed_at", "engine_durations_ms")
_NON_TEXT_EVIDENCE = ("knowledge_type", "document_id", "revision_id", "text_sha256", "page_number",
                      "anchor_status", "page_extraction_status", "fact_validation_status", "pass")
_SEMANTIC_RECEIPT = ("knowledge_type", "extracted_statement", "subject", "predicate", "object",
                     "attribution", "evidence_class")
# These labels describe a source's discourse, never independent factual truth.
_RECEIPT_EVIDENCE_CLASSES = frozenset({
    "documentary_evidence", "explicit_statement", "reported_statement", "witness_statement",
    "prosecution_allegation", "defence_submission", "judicial_observation", "judicial_finding",
    "court_direction",
})
_UNRESOLVED_ATTRIBUTIONS = frozenset({"unknown", "undetermined", "ambiguous", "uncertain",
                                     "unresolved", "unattributed", "none", "n/a", "-"})
_VIEWABLE_TEXT = ("extracted_statement", "subject", "predicate", "object", "attribution", "evidence_class")


class WorkspaceError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _revision_key(document, revision):
    if not (type(document) is str and type(revision) is str and _HASH.fullmatch(document) and _HASH.fullmatch(revision)):
        raise WorkspaceError(422, "Invalid revision coordinates")
    return f"{document}:{revision}"


def _private_state(path, default):
    if not path.exists() and not path.is_symlink():
        return default
    if path.stat().st_size > _MAX_STATE:
        raise WorkspaceError(503, "Workspace state unavailable")
    try:
        return json.loads(_private_read(path), object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
    except (ValueError, OSError) as exc:
        raise WorkspaceError(503, "Workspace state unavailable") from exc


def _save(path, value):
    data = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(data) > _MAX_STATE:
        raise WorkspaceError(503, "Workspace state capacity reached")
    tmp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _safe_string(value, limit, *, blank=False):
    return (type(value) is str and len(value) <= limit and (blank or bool(value.strip()))
            and not any(unicodedata.category(c) in {"Cc","Cf","Cs","Zl","Zp"} for c in value))


class Workspace:
    def __init__(self, directory, evidence, discover, *, clock=time, activation_reconciliation=False,
                 guarded_admission=False):
        if type(activation_reconciliation) is not bool:
            raise ValueError("Activation reconciliation must be explicitly enabled")
        if type(guarded_admission) is not bool or (guarded_admission and not activation_reconciliation):
            raise ValueError("Guarded admission requires activation reconciliation")
        self._activation_reconciliation = activation_reconciliation
        self._guarded_admission = guarded_admission
        self.directory = Path(directory)
        _private_output(self.directory, create=True)
        self._evidence, self._discover, self._clock = evidence, discover, clock
        self._poll_mutex = threading.Lock()
        self._state = self.directory / "workspace.json"
        self._lock = self.directory / ".workspace.lock"
        self._discover_lock = self.directory / ".discovery.lock"
        # Validate any preexisting state at construction, but never read or
        # persist an application-local role map.
        with self._transaction():
            pass

    @contextmanager
    def _locked(self, file, *, blocking=True):
        fd = os.open(file, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            import stat
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.geteuid():
                raise WorkspaceError(503, "Unsafe workspace lock")
            mode = fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB
            try:
                fcntl.flock(fd, mode)
            except BlockingIOError:
                yield False
                return
            try:
                yield True
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    @contextmanager
    def _transaction(self):
        _private_output(self.directory, create=False)
        with self._locked(self._lock):
            initial = {"schema": 2, "revisions": {}, "audit": []}
            state = _private_state(self._state, initial)
            if (type(state) is not dict or state.get("schema") != 2
                    or "roles" in state or type(state.get("revisions")) is not dict
                    or type(state.get("audit")) is not list):
                raise WorkspaceError(503, "Workspace state unavailable")
            state.setdefault("identity_links", {})
            if type(state["identity_links"]) is not dict:
                raise WorkspaceError(503, "Workspace state unavailable")
            yield state

    @staticmethod
    def _authorize(principal, admin=False):
        if (type(principal) is not Principal or not _safe_string(principal.subject, 256)
                or principal.role not in ((ADMINISTRATOR,) if admin else (USER, ADMINISTRATOR))):
            raise WorkspaceError(403, "Workspace permission denied")
        return principal.role

    def principal(self, principal):
        role = self._authorize(principal)
        return {"subject": principal.subject, "role": role}

    def _active(self):
        try:
            rows = self._evidence.documents()["documents"]
        except (EvidenceError, KeyError, OSError):
            raise WorkspaceError(503, "Current RagPipeline revisions unavailable") from None
        if type(rows) is not list or len(rows) > 1000:
            raise WorkspaceError(503, "Current RagPipeline revisions unavailable")
        active = {}
        for row in rows:
            if not row.get("available"):
                continue
            key = _revision_key(row["document_id"], row["revision_id"])
            if key in active:
                raise WorkspaceError(503, "Ambiguous RagPipeline revision")
            active[key] = (row["source_sha256"], row["snapshot_sha256"])
        return active

    def _is_current(self, active, key, item):
        if "guarded_activation_lineage" in item and not self._guarded_admission:
            # Guarded approvals must never fall back to revision-only authority.
            return False
        return active.get(key) == (item["source_sha256"], item["snapshot_sha256"])

    def _observe_activation(self, item, candidates=(), *, admit=False, exact_spans=False):
        """Check complete local canonical correspondence and ask the upstream authority.

        First observation is diagnostic only. Even a verified continuity token
        is never permission without an explicit, independently checked outcome.
        """
        try:
            document, revision = item["document_id"], item["revision_id"]
            manifest, pages = self._evidence.read(document, revision, limit=32, max_pages=32)
            if not (type(manifest) is dict and type(pages) is list and 1 <= len(pages) <= 32
                    and type(manifest.get("page_count")) is int and manifest["page_count"] == len(pages)
                    and all(manifest.get(k) == item[k] for k in (
                        "document_id", "revision_id", "source_sha256", "snapshot_sha256"))):
                raise WorkspaceError(409, "Current evidence is withheld")
            claims = []
            for n, page in enumerate(pages, 1):
                if (type(page) is not dict or type(page.get("physical_page")) is not int
                        or page["physical_page"] != n or page.get("redacted") is not False
                        or page.get("extraction_status") != "extracted_unverified"
                        or type(page.get("text")) is not str or not page["text"].strip()
                        or hashlib.sha256(page["text"].encode("utf-8")).hexdigest() != page.get("text_sha256")):
                    raise WorkspaceError(409, "Current evidence is withheld")
                claims.append({"physical_page": n, "page_sha256": page["text_sha256"]})
            spans = []
            for c in candidates:
                ev = c["evidence"]
                n, start, end = ev.get("page_number"), ev.get("char_start"), ev.get("char_end")
                if (ev.get("document_id") != document or ev.get("revision_id") != revision
                        or ev.get("page_extraction_status") != "extracted_unverified"
                        or ev.get("anchor_status") != "exact_unique_text"
                        or type(n) is not int or not 1 <= n <= len(pages)
                        or type(start) is not int or type(end) is not int
                        or not 0 <= start < end <= len(pages[n - 1]["text"])
                        or ev.get("text_sha256") != pages[n - 1]["text_sha256"]
                        or ev.get("exact_quote") != pages[n - 1]["text"][start:end]):
                    raise WorkspaceError(409, "Current evidence is withheld")
                if exact_spans:
                    spans.append({"physical_page":n, "char_start":start, "char_end":end,
                                  "quote_sha256":hashlib.sha256(ev["exact_quote"].encode("utf-8")).hexdigest()})
            expected = item.get("guarded_activation_lineage" if admit else "activation_observation")
            if admit and (type(expected) is not str or not _HASH.fullmatch(expected)):
                raise WorkspaceError(409, "Current evidence is withheld")
            params = {"expected_activation_lineage":expected}
            if admit:
                params.update(source_sha256=item["source_sha256"], spans=[])
            decision = self._evidence.reconcile(document, revision, item["snapshot_sha256"], claims, **params)

            def verify(value, requested):
                if (type(value) is not dict or value.get("revision_current") is not True
                        or type(value.get("pages")) is not list or len(value["pages"]) != len(requested)
                        or type(value.get("withhold")) is not bool):
                    raise EvidenceError("Invalid current evidence decision")
                if value["withhold"] is admit:
                    raise WorkspaceError(409, "Current evidence is withheld")
                token = value.get("activation_lineage")
                if token is not None and (type(token) is not str or not _HASH.fullmatch(token)):
                    raise EvidenceError("Invalid current evidence decision")
                if admit and (token != expected or value.get("activation_continuity") != "verified"):
                    raise WorkspaceError(409, "Current evidence is withheld")
                for result, claim in zip(value["pages"], requested, strict=True):
                    if (type(result) is not dict or type(result.get("physical_page")) is not int
                            or result["physical_page"] != claim["physical_page"]
                            or result.get("withhold") is not value["withhold"]
                            or type(result.get("reasons")) is not list):
                        raise EvidenceError("Invalid current evidence decision")
                    if (result.get("digest_matches") is not True or result.get("extraction_eligible") is not True
                            or "PAGE_REDACTED" in result["reasons"] or (admit and result["reasons"])):
                        raise WorkspaceError(409, "Current evidence is withheld")
                return token

            token = verify(decision, claims)
            if admit and spans:
                scope = {s["physical_page"] for s in spans}
                claims = [r for r in claims if r["physical_page"] in scope]
                params["spans"] = spans
                verify(self._evidence.reconcile(document, revision, item["snapshot_sha256"], claims, **params), claims)
            return token
        except WorkspaceError:
            raise
        except (AttributeError, EvidenceError, OSError, TypeError, ValueError, KeyError):
            raise WorkspaceError(503, "Current evidence unavailable") from None

    def _require_admission(self, item, candidates=(), *, exact_spans=False):
        if self._guarded_admission:
            return self._observe_activation(item, candidates, admit=True, exact_spans=exact_spans)
        if self._activation_reconciliation:
            self._observe_activation(item, candidates)
            raise WorkspaceError(409, "Current evidence is withheld")

    def revisions(self, subject):
        self.principal(subject)
        if self._activation_reconciliation and not self._guarded_admission:
            # A document roster does not carry permission to publish knowledge.
            return []
        active = self._active()
        with self._transaction() as state:
            self._authorize(subject)
            return [{k: item.get(k) for k in _REVISION_VIEW}
                    for key,item in state["revisions"].items()
                    if self._is_current(active,key,item) and self._visible_revision(item)]

    def candidates(self, subject, document, revision, disposition):
        key = _revision_key(document, revision)
        if disposition not in ("provisional", "unresolved", "approved"):
            raise WorkspaceError(422, "Invalid candidate view")
        self.principal(subject)
        active = self._active()
        with self._transaction() as state:
            self._authorize(subject)
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active,key,item):
                raise WorkspaceError(404, "Current revision not discovered")
            visible = [value for value in item["candidates"].values() if value["status"] == disposition]
            if self._guarded_admission and disposition == "unresolved":
                self._require_admission(item)
                return [self._workspace_candidate(value, document, revision) for value in visible]
            self._require_admission(item, visible)
            return visible

    @staticmethod
    def _catalogue_page(subject, collection, rows, *, offset, limit, generation, scope, **extra):
        if (type(offset) is not int or not 0 <= offset <= 1_000_000
                or type(limit) is not int or not 1 <= limit <= 40
                or (generation is not None and (type(generation) is not str or not _HASH.fullmatch(generation)))
                or (offset > 0 and generation is None)):
            raise WorkspaceError(422, "Invalid workspace page")
        def encode(value):
            return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        base = {collection: [], "total": 0, "next_offset": None, "withheld": rows is None,
                "generation": None, **extra}
        if rows is None:
            return base
        digest = hashlib.sha256(encode([subject.subject, subject.role, collection, scope]))
        for row in rows:
            digest.update(encode(row))
        current = digest.hexdigest()
        if generation is not None and generation != current:
            raise WorkspaceError(409, "Workspace catalogue changed; restart from the first page")
        if offset > len(rows):
            raise WorkspaceError(422, "Invalid workspace page")
        result = dict(base, generation=current, total=len(rows))
        for row in rows[offset:offset + limit]:
            result[collection].append(row)
            stop = offset + len(result[collection])
            result["next_offset"] = stop if stop < len(rows) else None
            if len(encode(result)) > _WORKSPACE_PAGE_BYTES:
                result[collection].pop()
                if not result[collection]:
                    raise WorkspaceError(413, "A workspace row exceeds its transport bound")
                result["next_offset"] = stop - 1
                break
        return result

    def _visible_revision(self, item):
        if not self._guarded_admission:
            return True
        try:
            self._require_admission(item)
            return True
        except WorkspaceError as exc:
            if exc.code == 409:
                return False
            raise

    def workspace_revisions(self, subject, **page):
        self.principal(subject)
        if self._activation_reconciliation and not self._guarded_admission:
            return self._catalogue_page(subject, "revisions", None, scope=None, **page)
        active = self._active()
        with self._transaction() as state:
            self._authorize(subject)
            rows = [{k: item.get(k) for k in _REVISION_VIEW}
                    for key, item in sorted(state["revisions"].items())
                    if self._is_current(active, key, item) and self._visible_revision(item)]
        if self._active() != active:
            raise WorkspaceError(409, "Workspace catalogue authority changed; retry")
        return self._catalogue_page(subject, "revisions", rows, scope=None, **page)

    @staticmethod
    def _workspace_candidate(candidate, document, revision):
        row = {k: candidate[k] for k in ("candidate_id", "version", "status")}
        if row["status"] == "rejected":
            return row
        raw = candidate["evidence"]
        eligible = candidate["eligible"] is True
        evidence = {k: raw[k] for k in _NON_TEXT_EVIDENCE if k in raw}
        display = {k: v for k, v in candidate["display"].items()
                   if k in _EDIT and _safe_string(v, 2048)}
        quote, start, end, number, digest = (raw.get(k) for k in ("exact_quote", "char_start", "char_end",
                                                                  "page_number", "text_sha256"))
        exact_anchor = (eligible and raw.get("anchor_status") == "exact_unique_text"
                        and raw.get("page_extraction_status") == "extracted_unverified"
                        and raw.get("candidate_id") == row["candidate_id"]
                        and raw.get("document_id") == document and raw.get("revision_id") == revision
                        and type(quote) is str and 0 < len(quote) <= 8192 and bool(quote.strip())
                        and not any(unicodedata.category(c) == "Cs" for c in quote)
                        and type(start) is int and type(end) is int and 0 <= start < end <= 262144
                        and end - start == len(quote) and type(number) is int and 1 <= number <= 10000
                        and type(digest) is str and _HASH.fullmatch(digest))
        if exact_anchor:
            evidence.update(candidate_id=row["candidate_id"], exact_quote=quote, char_start=start, char_end=end)
            evidence.update({k: raw[k] for k in _VIEWABLE_TEXT if k in raw
                             and (raw[k] is None or _safe_string(raw[k], 8192, blank=True))})
        return dict(row, eligible=eligible, evidence=evidence, display=display)

    def workspace_candidates(self, subject, document, revision, *, disposition, kind, query, **page):
        key = _revision_key(document, revision)
        if (disposition not in ("provisional","unresolved","approved","rejected")
                or (kind is not None and kind not in _WORKSPACE_KINDS)
                or (query is not None and not _safe_string(query, 120))):
            raise WorkspaceError(422, "Invalid workspace candidate filter")
        self.principal(subject)
        scope = [key, disposition, kind, query]
        if self._activation_reconciliation and not self._guarded_admission:
            return self._catalogue_page(subject, "candidates", None, scope=scope,
                                        source_sha256=None, snapshot_sha256=None, **page)
        active = self._active()
        with self._transaction() as state:
            self._authorize(subject)
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active, key, item):
                raise WorkspaceError(404, "Current revision not discovered")
            bindings = {k: item[k] for k in ("source_sha256", "snapshot_sha256")}
            candidates = [value for _, value in sorted(item["candidates"].items()) if value["status"] == disposition]
            self._require_admission(item, [value for value in candidates if value["eligible"] is True
                                           and value["status"] != "rejected"])
            rows = [self._workspace_candidate(value, document, revision) for value in candidates]
        if self._active().get(key) != active.get(key):
            raise WorkspaceError(409, "Workspace candidate authority changed; retry")
        if kind is not None:
            rows = [r for r in rows if r.get("evidence", {}).get("knowledge_type") == kind]
        if query is not None:
            folded = query.casefold()
            def contains_visible_text(row):
                visible = (row["candidate_id"], row["status"], *row.get("display", {}).values(),
                           *row.get("evidence", {}).values())
                return any(isinstance(value, str) and folded in value.casefold() for value in visible)
            rows = [row for row in rows if contains_visible_text(row)]
        return self._catalogue_page(subject, "candidates", rows,
                                    scope=[scope, bindings], **bindings, **page)

    @staticmethod
    def _approved_candidate_snapshot(state, key, document, revision, candidate_id, version, authority):
        def withheld():
            raise WorkspaceError(409, "Reviewed source receipt withheld")
        item = state["revisions"].get(key)
        candidate = item["candidates"].get(candidate_id) if item else None
        if (not item or authority != (item["source_sha256"], item["snapshot_sha256"])
                or not candidate or candidate["candidate_id"] != candidate_id
                or type(candidate["version"]) is not int or candidate["version"] != version
                or candidate["status"] != "approved" or candidate["eligible"] is not True):
            withheld()
        source, snapshot = authority
        if not all(type(value) is str and _HASH.fullmatch(value) for value in (source, snapshot)):
            withheld()
        witness = Workspace._workspace_candidate(candidate, document, revision)["evidence"]
        if witness.get("candidate_id") != candidate_id or "exact_quote" not in witness:
            withheld()
        # This audit is produced atomically with the existing administrator
        # decision. Do not infer intent from current status, a list order,
        # current requester identity, or candidate text.
        matches = [(index, event) for index, event in enumerate(state["audit"], start=1)
                   if type(event) is dict and event.get("revision") == key
                   and type(event.get("target")) is dict
                   and event["target"].get("candidate") == candidate_id]
        if not matches:
            withheld()
        index, decision = matches[-1]
        actor, at, sequence = (decision.get(k) for k in ("subject", "at", "sequence"))
        exact = [event for _, event in matches
                 if type(event["target"].get("version")) is int and event["target"]["version"] == version]
        if (len(exact) != 1 or exact[0] is not decision or decision.get("action") != "approve"
                or not _safe_string(actor, 256) or actor != actor.strip()
                or type(at) not in (int, float) or not math.isfinite(at) or not 0 <= at <= 253402300799
                or type(sequence) is not int or sequence != index):
            withheld()
        return {
            "schema":1, "document_id":document, "revision_id":revision, "source_sha256":source,
            "snapshot_sha256":snapshot, "candidate_id":candidate_id, "version":version, "status":"approved",
            "approval":{"audit_sequence":sequence, "reviewed_at":at,
                        "reviewer_subject_sha256":hashlib.sha256(actor.encode("utf-8")).hexdigest()},
            "evidence":{k:witness[k] for k in ("page_number","text_sha256","char_start","char_end","exact_quote",
                                              "anchor_status","page_extraction_status")},
        }

    def _guarded_receipt(self, state, key, document, revision, candidate_id, version, active):
        receipt = self._approved_candidate_snapshot(state, key, document, revision, candidate_id, version, active)
        item = state["revisions"][key]
        candidate = item["candidates"][candidate_id]
        ev = candidate["evidence"]
        semantic = {key:ev.get(key) for key in _SEMANTIC_RECEIPT}
        if (semantic["knowledge_type"] not in ("relationship", "action", "statement", "event")
                or not all(_safe_string(value, 2048) for value in semantic.values())
                or semantic["evidence_class"] not in _RECEIPT_EVIDENCE_CLASSES
                or semantic["attribution"].strip().casefold() in _UNRESOLVED_ATTRIBUTIONS
                or semantic["extracted_statement"] not in receipt["evidence"]["exact_quote"]):
            raise WorkspaceError(409, "Reviewed source receipt withheld")
        token = self._require_admission(item, [candidate], exact_spans=True)
        return dict(receipt, schema=2, activation_lineage=token, semantic=semantic)

    def approved_candidate_receipt(self, subject, document, revision, candidate_id, *, version):
        key = _revision_key(document, revision)
        if (type(candidate_id) is not str or not _CANDIDATE.fullmatch(candidate_id)
                or type(version) is not int or not 1 <= version <= 2147483647):
            raise WorkspaceError(422, "Invalid reviewed source coordinates")
        self.principal(subject)
        # Existing guarded diagnostic remains withheld; schema 2 uses the
        # separate affirmative authority, never the incumbent metadata path.
        if self._activation_reconciliation and not self._guarded_admission:
            raise WorkspaceError(409, "Reviewed source receipt withheld")
        active = self._active().get(key)
        snapshot = self._guarded_receipt if self._guarded_admission else self._approved_candidate_snapshot
        with self._transaction() as state:
            self._authorize(subject)
            item = state["revisions"].get(key)
            if item is None or not self._is_current({key:active}, key, item):
                raise WorkspaceError(409, "Reviewed source receipt withheld")
            receipt = snapshot(state, key, document, revision, candidate_id, version, active)
        if self._active().get(key) != active:
            raise WorkspaceError(409, "Reviewed source receipt withheld")
        with self._transaction() as state:
            self._authorize(subject)
            # Catch local decision/version changes during the upstream check.
            item = state["revisions"].get(key)
            if item is None or not self._is_current({key:active}, key, item):
                raise WorkspaceError(409, "Reviewed source receipt withheld")
            if snapshot(state, key, document, revision, candidate_id, version, active) != receipt:
                raise WorkspaceError(409, "Reviewed source receipt withheld")
        result = {"receipt":receipt}
        if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")) > _WORKSPACE_PAGE_BYTES:
            raise WorkspaceError(413, "Reviewed source receipt exceeds its transport bound")
        return result

    @staticmethod
    def _identity_endpoint(item, candidate_id, field, version):
        c = item["candidates"].get(candidate_id)
        if (not c or c["version"] != version or c["status"] not in ("provisional","approved")
                or not c["eligible"] or field not in ("subject","object")):
            raise WorkspaceError(409, "Identity links require a current anchored candidate and named endpoint")
        evidence = c["evidence"]
        name, quote = evidence.get(field), evidence.get("exact_quote")
        from knowledge_engine.pipeline import exact_match
        match = exact_match(quote,name) if _safe_string(name,256) and type(quote) is str else None
        if match is None:
            raise WorkspaceError(409, "Identity name must occur uniquely in the anchored quotation")
        start,end = match
        if ((start and unicodedata.category(quote[start-1])[0] in "LMN")
                or (end < len(quote) and unicodedata.category(quote[end])[0] in "LMN")):
            raise WorkspaceError(409, "Identity name is not a complete literal in the anchored quotation")
        if (type(evidence.get("page_number")) is not int or evidence["page_number"] < 1
                or not _HASH.fullmatch(evidence.get("text_sha256") or "")):
            raise WorkspaceError(409, "Identity links require exact page provenance")
        return {"candidate_id": candidate_id, "candidate_version":version, "field":field,
                "source_name":name, "physical_page":evidence["page_number"], "text_sha256":evidence["text_sha256"]}

    def identity_links(self, subject, document, revision):
        key = _revision_key(document, revision)
        self.principal(subject)
        active = self._active()
        with self._transaction() as state:
            self._authorize(subject)
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active,key,item):
                raise WorkspaceError(404, "Current revision not discovered")
            # A later rejection/merge/edit of either reviewed endpoint stops
            # presenting this as a current identity link. Audit preserves it.
            visible = []
            endpoints = {}
            for link in state["identity_links"].get(key, {}).values():
                try:
                    for endpoint in (link["left"],link["right"]):
                        self._identity_endpoint(item, endpoint["candidate_id"], endpoint["field"],
                                                endpoint["candidate_version"])
                except WorkspaceError:
                    continue
                visible.append(link)
                if self._activation_reconciliation:
                    for endpoint in (link["left"], link["right"]):
                        cid = endpoint["candidate_id"]
                        endpoints[cid] = item["candidates"][cid]
            self._require_admission(item, endpoints.values())
            return visible

    def link_identity(self, subject, document, revision, *, left, right, reason, reauthorize=None):
        key = _revision_key(document, revision)
        self._authorize(subject, admin=True)
        if not _safe_string(reason,1000):
            raise WorkspaceError(422, "A review reason is required")
        for other in (left,right):
            if (type(other) is not dict or other.keys() != {"candidate_id","candidate_version","field"}
                    or type(other["candidate_id"]) is not str or not _CANDIDATE.fullmatch(other["candidate_id"])
                    or type(other["candidate_version"]) is not int or other["candidate_version"] < 1
                    or other["field"] not in ("subject","object")):
                raise WorkspaceError(422, "Invalid identity endpoint")
        active = self._active()
        with self._transaction() as state:
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active,key,item):
                raise WorkspaceError(404, "Current revision not discovered")
            a,b = [self._identity_endpoint(item, end["candidate_id"], end["field"], end["candidate_version"])
                   for end in (left,right)]
            if a["candidate_id"] == b["candidate_id"] or a["source_name"] == b["source_name"]:
                raise WorkspaceError(409, "Select two distinct anchored names on different candidates")
            self._require_admission(item, (item["candidates"][a["candidate_id"]],
                                           item["candidates"][b["candidate_id"]]))
            if reauthorize is not None:
                reauthorize()
            endpoints = sorted((e["candidate_id"],e["candidate_version"],e["field"]) for e in (a,b))
            link_id = hashlib.sha256(json.dumps([key,endpoints],separators=(",",":")).encode()).hexdigest()
            registry = state["identity_links"].setdefault(key,{})
            if link_id in registry:
                raise WorkspaceError(409, "Identity link already reviewed")
            link = {"link_id":link_id,"left":a,"right":b,"status":"human_confirmed_same_revision",
                    "confirmed_at":self._clock()}
            registry[link_id] = link
            self._record(state, subject.subject, "link_identity", key, link, reason)
            _save(self._state, state)
            return link

    def audit(self, subject):
        with self._transaction() as state:
            self._authorize(subject, admin=True)
            return state["audit"][-500:]

    def _record(self, state, subject, action, key, target, reason):
        state["audit"].append({"sequence": len(state["audit"]) + 1, "at": self._clock(),
                               "subject": subject, "action": action, "revision": key,
                               "target": target, "reason": reason})

    def review(self, subject, document, revision, candidate_id, action, version, reason, *, edits=None,
               target=None, target_version=None, reauthorize=None):
        key = _revision_key(document, revision)
        if not _safe_string(reason, 1000):
            raise WorkspaceError(422, "A review reason is required")
        if self.principal(subject)["role"] != ADMINISTRATOR:
            raise WorkspaceError(403, "Workspace permission denied")
        historical_rejection = self._activation_reconciliation and action == "reject"
        active = {} if historical_rejection else self._active()
        with self._transaction() as state:
            self._authorize(subject, admin=True)
            item = state["revisions"].get(key)
            c = (item["candidates"].get(candidate_id)
                 if item and (historical_rejection or self._is_current(active,key,item)) else None)
            if c is None:
                raise WorkspaceError(404, "Candidate not found")
            if c["version"] != version:
                raise WorkspaceError(409, "Candidate version changed")
            if c["status"] in ("merged", "rejected"):
                raise WorkspaceError(409, "Candidate decision is terminal")
            if not historical_rejection:
                selected = [c]
                if self._activation_reconciliation and action == "merge":
                    other = item["candidates"].get(target)
                    if other is not None:
                        selected.append(other)
                self._require_admission(item, selected)
            if reauthorize is not None:
                reauthorize()
            if action == "edit":
                if (type(edits) is not dict or not edits or not edits.keys() <= _EDIT
                        or not all(_safe_string(x, 2048) for x in edits.values())):
                    raise WorkspaceError(422, "Edit only the display title or editorial note; factual evidence is immutable")
                c["display"].update(edits)
                c["status"] = "provisional" if c["eligible"] else "unresolved"
            elif action == "approve":
                if not (c["eligible"] and c["status"] == "provisional"):
                    raise WorkspaceError(409, "Approval requires a complete, uniquely anchored provisional candidate")
                c["status"] = "approved"
            elif action == "reject":
                c["status"] = "rejected"
            elif action == "merge":
                other = item["candidates"].get(target)
                if (not other or target == candidate_id or other["version"] != target_version
                        or c["status"] != "provisional" or other["status"] != "provisional"
                        or not (c["eligible"] and other["eligible"])):
                    raise WorkspaceError(409, "Merge requires two current anchored provisional candidates in one revision")
                c["status"], c["merged_into"] = "merged", target
                other["version"] += 1
            else:
                raise WorkspaceError(422, "Invalid review action")
            c["version"] += 1
            self._record(state, subject.subject, action, key, {"candidate": candidate_id, "version": c["version"],
                                                      "target": target, "display": c["display"]}, reason)
            _save(self._state, state)
            if historical_rejection:
                return {k: c[k] for k in ("candidate_id", "version", "status")}
            return c

    def poll_once(self):
        """Advance no more than one unseen ready revision. No automatic failure retry."""
        if not self._poll_mutex.acquire(blocking=False):
            return "busy"
        try:
            with self._locked(self._discover_lock, blocking=False) as acquired:
                if not acquired:
                    return "busy"
                return (self._poll_guarded() if self._activation_reconciliation and not self._guarded_admission
                        else self._poll())
        finally:
            self._poll_mutex.release()

    def _poll_guarded(self):
        # The merged upstream protocol has no positive admission outcome.
        # Capture at most one private diagnostic and never invoke discovery.
        try:
            active = self._active()
        except WorkspaceError:
            return "upstream_unavailable"
        with self._transaction() as state:
            key = next((k for k in active if k not in state["revisions"]), None)
        if key is None:
            return "idle"
        document, revision = key.split(":")
        source, snapshot = active[key]
        item = {"document_id": document, "revision_id": revision, "source_sha256": source,
                "snapshot_sha256": snapshot, "status": "withheld", "discovered_at": self._clock(),
                "started_at": None, "completed_at": None, "engine_durations_ms": None, "candidates": {}}
        try:
            token = self._observe_activation(item)
            if token is not None:
                item["activation_observation"] = token
        except WorkspaceError as exc:
            if exc.code != 409:
                return "upstream_unavailable"
        with self._transaction() as state:
            # Catalogue may have changed while the diagnostic was in flight.
            try:
                if not self._is_current(self._active(), key, item):
                    return "superseded"
            except WorkspaceError:
                return "upstream_unavailable"
            if key not in state["revisions"]:
                item["completed_at"] = self._clock()
                state["revisions"][key] = item
                _save(self._state, state)
        return "withheld"

    def _poll(self):
        try:
            roster = self._evidence.documents()["documents"]
            observed_at = self._clock()
        except (EvidenceError, OSError):
            return "upstream_unavailable"
        if len(roster) > 1000:
            return "roster_over_limit"
        with self._transaction() as state:
            # Discovery lock is process-wide; any preexisting running entry
            # therefore belonged to an interrupted process. Do not replay it.
            recovered = False
            for item in state["revisions"].values():
                if item["status"] == "running":
                    item["status"] = "interrupted"
                    recovered = True
            row = next((r for r in roster if r.get("available") is True
                        and _revision_key(r["document_id"], r["revision_id"]) not in state["revisions"]), None)
            if row is None:
                if recovered:
                    _save(self._state, state)
                return "idle"
            key = _revision_key(row["document_id"], row["revision_id"])
            item = {**{k: row[k] for k in ("document_id", "revision_id", "source_sha256", "snapshot_sha256")},
                    "status": "running", "candidates": {}, "discovered_at": observed_at,
                    "started_at": self._clock(), "completed_at": None, "engine_durations_ms": None}
            if self._guarded_admission:
                try:
                    item["guarded_activation_lineage"] = self._observe_activation(item)
                    self._require_admission(item)
                except WorkspaceError as exc:
                    if recovered:
                        _save(self._state, state)
                    return "withheld" if exc.code == 409 else "upstream_unavailable"
            state["revisions"][key] = item
            _save(self._state, state)
        status, results, durations = "failed", {}, {}
        launched = perf_counter()
        try:
            outcome = self._discover(row, self.directory / hashlib.sha256(key.encode()).hexdigest())
            if outcome["status"] not in ("complete", "incomplete"):
                raise ValueError("Unknown discovery status")
            measured = outcome.get("engine_durations_ms", {})
            if (type(measured) is not dict or not measured.keys() <= {"evidence_input","pass_a","pass_b","report"}
                    or any(type(v) not in (float,int) or v < 0 or not math.isfinite(v) for v in measured.values())):
                raise ValueError("Invalid engine durations")
            durations.update(measured)
            if len(outcome["candidates"]) > _MAX_REVISION_CANDIDATES:
                raise ValueError("Candidate capacity exceeded")
            for raw in outcome["candidates"]:
                cid = raw.get("candidate_id")
                if (type(cid) is not str or not _CANDIDATE.fullmatch(cid) or raw.get("document_id") != row["document_id"]
                        or raw.get("revision_id") != row["revision_id"]):
                    raise ValueError("Candidate revision mismatch")
                eligible = (
                    raw.get("anchor_status") == "exact_unique_text"
                    and raw.get("page_extraction_status") == "extracted_unverified"
                    and raw.get("validation_status") == "verified"
                    and not currency_unresolved(raw))
                record = {k: raw[k] for k in _PUBLIC if k in raw}
                record["fact_validation_status"] = "not_verified"
                results[cid] = {"candidate_id": cid, "version": 1, "status": "provisional" if eligible else "unresolved",
                                "eligible": eligible, "evidence": record, "display": {}}
            if self._active().get(key) != (row["source_sha256"],row["snapshot_sha256"]):
                status, results = "superseded", {}
            else:
                status = outcome["status"]
        except (EvidenceError, OSError, ValueError, KeyError, ImportError):
            results = {}
        with self._transaction() as state:
            if self._guarded_admission:
                try:
                    self._require_admission(state["revisions"][key],
                                            [c for c in results.values() if c["eligible"] is True])
                except WorkspaceError:
                    status, results = "withheld", {}
            durations["total"] = round((perf_counter()-launched)*1000,3)
            state["revisions"][key].update(status=status,candidates=results,
                completed_at=self._clock(),engine_durations_ms=durations)
            _save(self._state, state)
        return status


def engine_discovery(evidence, model, model_url, *, page_limit=64, text_limit=2*1024*1024, timeout=120,
                     numeric_fidelity=False, canonical_anchor_recovery=False, extraction_completeness=False):
    """Existing guarded revision/anchor handling, with reviewed startup runtime only."""
    from knowledge_engine.pipeline import validated_model_url
    model_url = validated_model_url(model_url)
    if not model_url.startswith(("http://127.0.0.1:", "http://[::1]:", "http://localhost:")):
        raise ValueError("Collaborative discovery requires an explicit local Ollama endpoint")
    if (type(page_limit) is not int or not 1 <= page_limit <= 128
            or type(text_limit) is not int or not 0 < text_limit <= 2*1024*1024
            or type(timeout) is not int or not 1 <= timeout <= 300):
        raise ValueError("Invalid collaborative discovery bounds")
    if not _safe_string(model, 256):
        raise ValueError("Set an approved local model")
    def discover(row, path):
        document, revision = row["document_id"], row["revision_id"]
        class PinnedInput:
            def read(self, did, rid):
                manifest, pages = evidence.read(did, rid)
                if any(manifest[k] != row[k] for k in ("source_sha256", "snapshot_sha256")):
                    raise EvidenceError("Scheduled revision no longer matches the published identity")
                if (len(pages) > page_limit
                        or sum(len(page["text"].encode("utf-8")) for page in pages) > text_limit):
                    raise EvidenceError("Scheduled revision exceeds collaborative inference limits")
                return manifest, pages
        durations = {}
        stage = perf_counter()
        manifest = ingest_revision(PinnedInput(), document, revision, path)
        pages = load_pages(path, manifest)
        durations["evidence_input"] = round((perf_counter()-stage)*1000,3)
        stats = []
        stage = perf_counter()
        a = run_pass_a(pages, path, model, model_url=model_url, timeout=timeout, stats=stats,
                       **({"completeness": True} if extraction_completeness else {}))
        durations["pass_a"] = round((perf_counter()-stage)*1000,3)
        stage = perf_counter()
        b = run_pass_b(pages, a, path, model, model_url=model_url, timeout=timeout, stats=stats)
        durations["pass_b"] = round((perf_counter()-stage)*1000,3)
        stage = perf_counter()
        if numeric_fidelity or canonical_anchor_recovery:
            physical_pages = {page["page_number"]: page for page in pages}
        if canonical_anchor_recovery:
            indexes = {}
            for candidate in a:
                if candidate.get("anchor_status") != "unresolved_text":
                    continue
                number = candidate["page_number"]
                if number not in indexes:
                    indexes[number] = prepare_page(physical_pages.get(number))
                index = indexes[number]
                witness = index.recover(candidate) if index is not None else None
                scope = candidate.get("_pass_a_chunk")
                if (witness is not None and (scope is None or scope[0] <= witness["canonical_quote_start"]
                                             < witness["canonical_quote_end"] <= scope[1])):
                    candidate["canonical_anchor_recovery"] = witness
        if numeric_fidelity:
            for candidate in a + b:
                observation = numeric_observation(candidate, physical_pages.get(candidate["page_number"]))
                if observation is not None:
                    candidate["numeric_observation"] = observation
        report = write_outputs(path, manifest, pages, a, b, stats=stats)
        durations["report"] = round((perf_counter()-stage)*1000,3)
        return {"status": report["status"], "candidates": a+b, "engine_durations_ms": durations}
    return discover
