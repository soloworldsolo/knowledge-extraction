"""Private file-backed collaborative candidate records and bounded discovery."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import unicodedata
from contextlib import contextmanager
from tempfile import NamedTemporaryFile
from time import time

from knowledge_engine.evidence_client import EvidenceError, _unique_keys, _reject_constant
from knowledge_engine.outputs import write_outputs
from knowledge_engine.pipeline import _private_output, _private_read, ingest_revision, load_pages, run_pass_a, run_pass_b

USER, ADMINISTRATOR = "USER", "ADMINISTRATOR"
_HASH = re.compile(r"[a-f0-9]{64}")
_CANDIDATE = re.compile(r"cand-[a-f0-9]{16}")
_EDIT = frozenset({"display_title", "review_note"})
_PUBLIC = frozenset({"knowledge_type", "extracted_statement", "subject", "predicate", "object", "attribution"}) | frozenset({"candidate_id", "document_id", "revision_id", "text_sha256", "page_number",
                            "char_start", "char_end", "exact_quote", "anchor_status", "page_extraction_status",
                            "fact_validation_status", "pass", "evidence_class"})
_MAX_STATE = 32 * 1024 * 1024
_MAX_REVISION_CANDIDATES = 10000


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


def roles_from_file(path):
    """Bootstrap private data managed by the operator, never by token claims."""
    roles = _private_state(Path(path), None)
    if (type(roles) is not dict or not all(_safe_string(s, 256) and r in (USER, ADMINISTRATOR)
                                         for s, r in roles.items())
            or ADMINISTRATOR not in roles.values()):
        raise ValueError("Configure a private subject-role map with an administrator")
    return roles


class Workspace:
    def __init__(self, directory, evidence, discover, roles, *, clock=time):
        if (type(roles) is not dict or not all(_safe_string(s, 256) and r in (USER, ADMINISTRATOR)
                                             for s, r in roles.items())
                or ADMINISTRATOR not in roles.values()):
            raise ValueError("Configure a valid trusted subject-role map")
        self.directory = Path(directory)
        _private_output(self.directory, create=True)
        self._evidence, self._discover, self._clock = evidence, discover, clock
        self._bootstrap_roles = dict(roles)
        self._poll_mutex = threading.Lock()
        self._state = self.directory / "workspace.json"
        self._lock = self.directory / ".workspace.lock"
        self._discover_lock = self.directory / ".discovery.lock"
        # Check preexisting lock state immediately; no inference taken here.
        with self._transaction() as state:
            if not state["roles"]:
                state["roles"] = self._bootstrap_roles
                _save(self._state, state)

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
            initial = {"schema": 1, "roles": {}, "revisions": {}, "audit": []}
            state = _private_state(self._state, initial)
            if (type(state) is not dict or state.get("schema") != 1
                    or type(state.get("roles")) is not dict or type(state.get("revisions")) is not dict
                    or type(state.get("audit")) is not list):
                raise WorkspaceError(503, "Workspace state unavailable")
            yield state

    @staticmethod
    def _authorize(state, subject, admin=False):
        role = state["roles"].get(subject)
        if role not in ((ADMINISTRATOR,) if admin else (USER, ADMINISTRATOR)):
            raise WorkspaceError(403, "Workspace permission denied")
        return role

    def principal(self, subject):
        with self._transaction() as state:
            return {"subject": subject, "role": self._authorize(state, subject)}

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

    @staticmethod
    def _is_current(active, key, item):
        return active.get(key) == (item["source_sha256"], item["snapshot_sha256"])

    def revisions(self, subject):
        self.principal(subject)
        active = self._active()
        with self._transaction() as state:
            self._authorize(state, subject)
            return [{k: item[k] for k in ("document_id", "revision_id", "source_sha256",
                                          "snapshot_sha256", "status")}
                    for key,item in state["revisions"].items() if self._is_current(active,key,item)]

    def candidates(self, subject, document, revision, disposition):
        key = _revision_key(document, revision)
        if disposition not in ("provisional", "unresolved", "approved"):
            raise WorkspaceError(422, "Invalid candidate view")
        self.principal(subject)
        active = self._active()
        with self._transaction() as state:
            self._authorize(state, subject)
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active,key,item):
                raise WorkspaceError(404, "Current revision not discovered")
            return [value for value in item["candidates"].values() if value["status"] == disposition]

    def audit(self, subject):
        with self._transaction() as state:
            self._authorize(state, subject, admin=True)
            return state["audit"][-500:]

    def _record(self, state, subject, action, key, target, reason):
        state["audit"].append({"sequence": len(state["audit"]) + 1, "at": self._clock(),
                               "subject": subject, "action": action, "revision": key,
                               "target": target, "reason": reason})

    def review(self, subject, document, revision, candidate_id, action, version, reason, *, edits=None,
               target=None, target_version=None):
        key = _revision_key(document, revision)
        if not _safe_string(reason, 1000):
            raise WorkspaceError(422, "A review reason is required")
        if self.principal(subject)["role"] != ADMINISTRATOR:
            raise WorkspaceError(403, "Workspace permission denied")
        active = self._active()
        with self._transaction() as state:
            self._authorize(state, subject, admin=True)
            item = state["revisions"].get(key)
            c = item["candidates"].get(candidate_id) if item and self._is_current(active,key,item) else None
            if c is None:
                raise WorkspaceError(404, "Candidate not found")
            if c["version"] != version:
                raise WorkspaceError(409, "Candidate version changed")
            if c["status"] in ("merged", "rejected"):
                raise WorkspaceError(409, "Candidate decision is terminal")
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
            self._record(state, subject, action, key, {"candidate": candidate_id, "version": c["version"],
                                                      "target": target, "display": c["display"]}, reason)
            _save(self._state, state)
            return c

    def set_user(self, subject, target, role, reason):
        if not _safe_string(target, 256) or role not in (USER, ADMINISTRATOR, None) or not _safe_string(reason, 1000):
            raise WorkspaceError(422, "Invalid user-role decision")
        with self._transaction() as state:
            self._authorize(state, subject, admin=True)
            old = state["roles"].get(target)
            if old == ADMINISTRATOR and role != ADMINISTRATOR and list(state["roles"].values()).count(ADMINISTRATOR) == 1:
                raise WorkspaceError(409, "Keep at least one administrator")
            if role is None:
                state["roles"].pop(target, None)
            else:
                state["roles"][target] = role
            self._record(state, subject, "set_user", None, {"subject": target, "role": role}, reason)
            _save(self._state, state)

    def poll_once(self):
        """Advance no more than one unseen ready revision. No automatic failure retry."""
        if not self._poll_mutex.acquire(blocking=False):
            return "busy"
        try:
            with self._locked(self._discover_lock, blocking=False) as acquired:
                if not acquired:
                    return "busy"
                return self._poll()
        finally:
            self._poll_mutex.release()

    def _poll(self):
        try:
            roster = self._evidence.documents()["documents"]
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
            state["revisions"][key] = {**{k: row[k] for k in ("document_id", "revision_id", "source_sha256",
                                                              "snapshot_sha256")},
                                        "status": "running", "candidates": {}}
            _save(self._state, state)
        status, results = "failed", {}
        try:
            outcome = self._discover(row, self.directory / hashlib.sha256(key.encode()).hexdigest())
            if outcome["status"] not in ("complete", "incomplete"):
                raise ValueError("Unknown discovery status")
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
                    and raw.get("validation_status") == "verified")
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
            state["revisions"][key].update(status=status, candidates=results)
            _save(self._state, state)
        return status


def engine_discovery(evidence, model, model_url, *, page_limit=64, text_limit=2*1024*1024, timeout=120):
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
        manifest = ingest_revision(PinnedInput(), document, revision, path)
        pages = load_pages(path, manifest)
        stats = []
        a = run_pass_a(pages, path, model, model_url=model_url, timeout=timeout, stats=stats)
        b = run_pass_b(pages, a, path, model, model_url=model_url, timeout=timeout, stats=stats)
        report = write_outputs(path, manifest, pages, a, b, stats=stats)
        return {"status": report["status"], "candidates": a+b}
    return discover
