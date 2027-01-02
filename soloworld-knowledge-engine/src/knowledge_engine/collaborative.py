"""Private file-backed collaborative candidate records and bounded discovery."""
from __future__ import annotations

import fcntl
import hashlib
import hmac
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
from knowledge_engine.discovery_configuration import COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS
from knowledge_engine.collaborative_auth import ADMINISTRATOR, USER, Principal
from knowledge_engine.evidence_client import EvidenceError, _unique_keys, _reject_constant, canonical_sha256
from knowledge_engine.outputs import write_outputs
from knowledge_engine.numeric_evidence import currency_unresolved, numeric_observation
from knowledge_engine.pipeline import (_owner_private_regular, _private_output, _private_read,
                                       ingest_revision, load_pages, run_pass_a, run_pass_b)

_HASH = re.compile(r"[a-f0-9]{64}")
_CANDIDATE = re.compile(r"cand-[a-f0-9]{16}")
_EDIT = frozenset({"display_title", "review_note"})
_PUBLIC = frozenset({"knowledge_type", "extracted_statement", "subject", "predicate", "object", "attribution"}) | frozenset({"candidate_id", "document_id", "revision_id", "text_sha256", "page_number",
                            "char_start", "char_end", "exact_quote", "anchor_status", "page_extraction_status",
                            "fact_validation_status", "pass", "evidence_class", "numeric_observation",
                            "canonical_anchor_recovery"})
_MAX_STATE = 32 * 1024 * 1024
_MAX_REVISION_CANDIDATES = 10000
_MAX_CANDIDATE_VERSION = 2147483647
_MAX_GUARDED_WORKSPACE_ROSTER = 12
_MAX_GUARDED_POLL_SCAN = 12
_MAX_GUARDED_WITNESS_READ = 80
_MAX_AUDIT_SEQ = 9007199254740991
_RECEIPT_LIFECYCLE_HASHES = frozenset({"receipt_sha256", "original_id", "document_id",
                                      "revision_id", "source_sha256", "snapshot_sha256",
                                      "activation_lineage"})
_RECEIPT_LIFECYCLE_KEYS = _RECEIPT_LIFECYCLE_HASHES | {"candidate_id", "version"}
_CASE_SOURCE = ("document_id", "revision_id", "source_sha256", "snapshot_sha256",
                "guarded_original_id", "guarded_activation_lineage")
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
    try:
        payload = _private_read(path,max_bytes=_MAX_STATE)
        return json.loads(payload, object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
    except (ValueError, OSError, RecursionError) as exc:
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
                 guarded_admission=False, reviewer_issuer=None, occurrence_compatibility=False, case_gate=None, evidence_resolution=None, regional_admission=None, regional_preparation=False, native_fixture=None):
        if type(activation_reconciliation) is not bool:
            raise ValueError("Activation reconciliation must be explicitly enabled")
        if type(guarded_admission) is not bool or (guarded_admission and not activation_reconciliation):
            raise ValueError("Guarded admission requires activation reconciliation")
        if type(occurrence_compatibility) is not bool or (occurrence_compatibility and not guarded_admission):
            raise ValueError("Occurrence compatibility requires guarded admission")
        self._native_fixture = native_fixture
        self._native_key = None
        if native_fixture is not None:
            from knowledge_engine.occurrence_compatibility import NativeWorkspaceFixture, NativeAdmittedWorkspace
            if (type(native_fixture) not in (NativeWorkspaceFixture,NativeAdmittedWorkspace) or evidence is not None or discover is not None
                    or activation_reconciliation or guarded_admission or occurrence_compatibility
                    or case_gate is not None or evidence_resolution is not None or regional_admission is not None
                    or regional_preparation or reviewer_issuer is not None
                    or Path(directory).resolve() != Path(directory)
                    or native_fixture.checkpoint.directory.parent != Path(directory)):
                raise ValueError("Native fixture cannot use legacy Workspace authority or discovery")
            native_fixture.current("inspect")
            self._native_key = native_fixture.key
            self._native_digest = canonical_sha256(native_fixture.binding)
            reviewer_issuer = native_fixture.binding["job_binding"]["issuer"]
        self._occurrence_compatibility = occurrence_compatibility or native_fixture is not None
        self._activation_reconciliation = activation_reconciliation
        if guarded_admission and (not _safe_string(reviewer_issuer, 512) or reviewer_issuer != reviewer_issuer.strip()
                                  or not reviewer_issuer.startswith("https://")):
            raise ValueError("Guarded admission requires the exact trusted reviewer issuer")
        self._case_gate = case_gate
        self._case_digest = None
        if case_gate is not None:
            binding = case_gate.binding
            if (not occurrence_compatibility or type(binding) is not dict
                    or binding.get("issuer") != reviewer_issuer
                    or any(type(binding.get(key)) is not str or not _HASH.fullmatch(binding[key])
                           for key in _CASE_SOURCE)):
                raise ValueError("Case workspace requires an exact guarded source and issuer")
            self._case_digest = canonical_sha256(binding)
            self._case_source = {key: binding[key] for key in _CASE_SOURCE}
            self._case_key = _revision_key(binding["document_id"], binding["revision_id"])
        if type(regional_preparation) is not bool or (regional_preparation and regional_admission is None):
            raise ValueError("Regional preparation requires explicitly enrolled regional admission")
        self._regional_preparation = regional_preparation
        self._regional_admission = regional_admission
        if regional_admission is not None:
            from knowledge_engine.regional_admission import RegionalAdmissionPin
            from knowledge_engine.case_authority import CaseAuthorityGate, MeasuredEvidenceClient
            from knowledge_engine.evidence_client import EvidenceClient
            if (type(regional_admission) is not RegionalAdmissionPin or type(case_gate) is not CaseAuthorityGate
                    or type(evidence) not in (EvidenceClient, MeasuredEvidenceClient)
                    or not guarded_admission or not activation_reconciliation):
                raise ValueError("Regional admission requires an explicitly enrolled guarded case")
            regional_admission.matches_case(binding)
        self._guarded_admission = guarded_admission
        self._reviewer_issuer = reviewer_issuer
        self.directory = Path(directory)
        self._evidence_resolution = evidence_resolution
        if evidence_resolution is not None:
            from knowledge_engine.experimental_authority import EvidenceResolutionConfiguration
            if (type(evidence_resolution) is not EvidenceResolutionConfiguration
                    or not occurrence_compatibility or evidence_resolution.workspace != self.directory):
                raise ValueError("Evidence resolution requires the exact disposable guarded Workspace")
            evidence_resolution.policy()
        _private_output(self.directory, create=True)
        self._evidence, self._discover, self._clock = evidence, discover, clock
        self._poll_mutex = threading.Lock()
        self._guarded_scan_offset = 0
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
            if not _owner_private_regular(os.fstat(fd)):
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
            if self._case_gate is not None:
                initial["case_scope_sha256"] = self._case_digest
            if self._native_fixture is not None:
                initial["native_scope_sha256"] = self._native_digest
            state = _private_state(self._state, initial)
            if (type(state) is not dict or state.get("schema") != 2
                    or "roles" in state or type(state.get("revisions")) is not dict
                    or type(state.get("audit")) is not list):
                raise WorkspaceError(503, "Workspace state unavailable")
            state.setdefault("identity_links", {})
            state.setdefault("retired_guarded", {})
            if type(state["identity_links"]) is not dict or type(state["retired_guarded"]) is not dict:
                raise WorkspaceError(503, "Workspace state unavailable")
            if self._native_fixture is None:
                if ("native_scope_sha256" in state
                        or any(k.startswith("native-v2:") for k in state["revisions"])
                        or any(type(row) is dict and "native_binding" in row
                               for row in (*state["revisions"].values(),*state["retired_guarded"].values()))):
                    raise WorkspaceError(503, "Native Workspace scope unavailable")
            elif (state.get("native_scope_sha256") != self._native_digest
                  or "case_scope_sha256" in state or state["identity_links"] or state["retired_guarded"]
                  or not state["revisions"].keys() <= {self._native_key}
                  or any(not self._native_item_matches(item) for item in state["revisions"].values())):
                raise WorkspaceError(503, "Native Workspace scope unavailable")
            if self._case_gate is None:
                if "case_scope_sha256" in state:
                    raise WorkspaceError(503, "Workspace scope unavailable")
            elif (state.get("case_scope_sha256") != self._case_digest
                  or not state["revisions"].keys() <= {self._case_key}
                  or not state["identity_links"].keys() <= {self._case_key}
                  or any(not self._case_item_matches(row) for row in
                         (*state["revisions"].values(), *state["retired_guarded"].values()))):
                raise WorkspaceError(503, "Workspace scope unavailable")
            yield state

    def _native_item_matches(self, row):
        if self._native_fixture is None:
            return False
        binding = self._native_fixture.binding
        p = binding["job_binding"]["publication"]
        return (type(row) is dict and row.get("native_binding") == binding
                and canonical_sha256(row.get("native_binding")) == self._native_digest
                and canonical_sha256(binding) == self._native_digest
                and row.get("document_id") == p["documentId"]
                and row.get("source_sha256") == p["sourceSha256"]
                and row.get("snapshot_sha256") == p["snapshotSha256"]
                and not ({"revision_id","guarded_original_id","guarded_activation_lineage"} & row.keys()))

    def _case_item_matches(self, row):
        return type(row) is dict and all(row.get(k) == self._case_source[k] for k in _CASE_SOURCE)

    def _case_call(self, method, value):
        try:
            if canonical_sha256(self._case_gate.binding) != self._case_digest:
                raise ValueError("Scope changed")
            return getattr(self._case_gate, method)(value)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            raise WorkspaceError(403, "Case workspace authority unavailable") from None

    def _require_case_item(self, item):
        if self._native_fixture is not None:
            from knowledge_engine.durable_extraction import DurableHold
            try:
                if not self._native_item_matches(item):
                    raise ValueError("Native fixture changed")
                self._native_fixture.current("inspect")
            except (ValueError, DurableHold, OSError):
                raise WorkspaceError(409, "Native Workspace scope withheld") from None
        if self._case_gate is not None:
            if not self._case_item_matches(item):
                raise WorkspaceError(409, "Current evidence is withheld")
            self._case_call("require_item", item)

    def _case_key_only(self, key):
        if self._case_gate is not None and key != self._case_key:
            raise WorkspaceError(404, "Current revision not discovered")

    def _authorize(self, principal, admin=False):
        if self._native_fixture is not None:
            raise WorkspaceError(403, "Native fixture not a legacy Workspace authority")
        if (type(principal) is not Principal or not _safe_string(principal.subject, 256)
                or principal.role not in ((ADMINISTRATOR,) if admin else (USER, ADMINISTRATOR))):
            raise WorkspaceError(403, "Workspace permission denied")
        if self._case_gate is not None:
            self._case_call("require_principal", principal)
        return principal.role

    def principal(self, principal):
        role = self._authorize(principal)
        return {"subject": principal.subject, "role": role}

    def _scoped_roster(self):
        if self._native_fixture is not None:
            raise WorkspaceError(409, "Native fixture not a legacy roster")
        if self._regional_admission is not None:
            raise WorkspaceError(409, "Regional evidence is not a legacy roster")
        if self._case_gate is not None:
            self._require_case_item(self._case_source)
        rows = self._evidence.documents()["documents"]
        if type(rows) is list and len(rows) <= 1000 and self._case_gate is not None:
            selected = [row for row in rows if type(row) is dict
                        and row.get("document_id") == self._case_source["document_id"]]
            if len(selected) > 1:
                raise WorkspaceError(503, "Ambiguous case source roster")
            rows = [row for row in selected if all(row.get(k) == self._case_source[k] for k in _CASE_SOURCE[:4])
                    and self._case_call("filter_row", row) is True]
        return rows

    def _active(self):
        if self._native_fixture is not None:
            from knowledge_engine.durable_extraction import DurableHold
            try:
                self._native_fixture.current("inspect")
            except (ValueError, DurableHold, OSError):
                raise WorkspaceError(409, "Native Workspace scope withheld") from None
            p = self._native_fixture.binding["job_binding"]["publication"]
            return {self._native_key: (p["sourceSha256"],p["snapshotSha256"])}
        try:
            rows = self._scoped_roster()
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
        if not self._occurrence_compatibility and ("occurrence_final" in item or "occurrence_running" in item):
            return False
        if "guarded_activation_lineage" in item and not self._guarded_admission:
            # Guarded approvals must never fall back to revision-only authority.
            return False
        return active.get(key) == (item["source_sha256"], item["snapshot_sha256"])

    def _observe_activation(self, item, candidates=(), *, admit=False, exact_spans=False, detail=False):
        """Check complete local canonical correspondence and ask the upstream authority.

        First observation is diagnostic only. Even a verified continuity token
        is never permission without an explicit, independently checked outcome.
        """
        try:
            document, revision = item["document_id"], item["revision_id"]
            if self._case_gate is not None:
                self._case_key_only(_revision_key(document, revision))
                if any(item.get(k) != self._case_source[k] for k in _CASE_SOURCE[:4]):
                    raise WorkspaceError(409, "Current evidence is withheld")
                self._require_case_item(self._case_source)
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
                    raise WorkspaceError(409, "Current evidence ineligible or withheld")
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
                        or ev.get("exact_quote") != pages[n - 1]["text"][start:end]
                        or (self._guarded_admission and (
                            not ev["exact_quote"].strip()
                            or pages[n-1]["text"].find(ev["exact_quote"]) != start
                            or pages[n-1]["text"].find(ev["exact_quote"],start+1) >= 0))):
                    raise WorkspaceError(409, "Current evidence is withheld")
                if exact_spans:
                    span = {"physical_page":n, "char_start":start, "char_end":end,
                            "quote_sha256":hashlib.sha256(ev["exact_quote"].encode("utf-8")).hexdigest()}
                    if span not in spans:
                        spans.append(span)
                    if len(spans) > _MAX_GUARDED_WITNESS_READ:
                        raise WorkspaceError(409, "Exact candidate proof exceeds supported batch")
            expected = item.get("guarded_activation_lineage" if admit else "activation_observation")
            if admit and (type(expected) is not str or not _HASH.fullmatch(expected)):
                raise WorkspaceError(409, "Current evidence is withheld")
            params = {"expected_activation_lineage":expected}
            if admit:
                original_id = item.get("guarded_original_id")
                if type(original_id) is not str or not _HASH.fullmatch(original_id):
                    raise WorkspaceError(409, "Guarded evidence not provisioned")
                params.update(source_sha256=item["source_sha256"], original_id=original_id, spans=[])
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
                # Keep the upstream 32-span limit. Every batch is pinned to
                # the same activation; one denial invalidates the entire read.
                for offset in range(0,len(spans),32):
                    batch = spans[offset:offset+32]
                    scope = {s["physical_page"] for s in batch}
                    scoped_claims = [r for r in claims if r["physical_page"] in scope]
                    params["spans"] = batch
                    proof = self._evidence.reconcile(document, revision, item["snapshot_sha256"],
                                                     scoped_claims, **params)
                    verify(proof, scoped_claims)
            return (token, decision.get("original_id")) if detail else token
        except WorkspaceError:
            raise
        except EvidenceError as exc:
            if str(exc) == "Evidence revision exceeds page limit":
                raise WorkspaceError(409, "Guarded revision exceeds the supported page bound") from None
            raise WorkspaceError(503, "Current evidence unavailable") from None
        except (AttributeError, OSError, TypeError, ValueError, KeyError):
            raise WorkspaceError(503, "Current evidence unavailable") from None

    def _require_admission(self, item, candidates=(), *, exact_spans=False):
        if self._native_fixture is not None:
            self._require_case_item(item)
            return
        if self._regional_admission is not None:
            raise WorkspaceError(409, "Regional evidence is withheld from legacy admission")
        if self._guarded_admission:
            self._require_case_item(item)
            result = self._observe_activation(item, candidates, admit=True, exact_spans=exact_spans)
            self._require_case_item(item)
            return result
        if self._activation_reconciliation:
            self._observe_activation(item, candidates)
            raise WorkspaceError(409, "Current evidence is withheld")

    def admit_regional(self, subject):
        """Read-only proof for approved excerpts. Never stage a legacy extraction job."""
        pin = self._regional_admission
        if pin is None:
            raise WorkspaceError(404, "Regional admission is unavailable")
        from knowledge_engine.regional_admission import verify_response
        try:
            def require_current():
                self._authorize(subject)
                self._require_case_item(self._case_source)
                pin.matches_case(self._case_gate.binding)

            require_current()
            before = verify_response(self._evidence.admit_regional(pin), pin)
            require_current()
            after = verify_response(self._evidence.admit_regional(pin), pin)
            require_current()
            if canonical_sha256(before) != canonical_sha256(after):
                raise EvidenceError("Regional evidence scope changed")
            return after
        except (EvidenceError, WorkspaceError, OSError, TypeError, ValueError, AttributeError, KeyError):
            raise WorkspaceError(409, "Current regional admission is withheld") from None

    def prepare_regional(self, subject):
        if not self._regional_preparation:
            raise WorkspaceError(404, "Regional preparation is unavailable")
        from knowledge_engine.durable_extraction import DurableHold
        from knowledge_engine.regional_preparation import persist_preparation
        try:
            return persist_preparation(self, subject, self._regional_admission)
        except (DurableHold, OSError, ValueError, TypeError, KeyError, RecursionError):
            raise WorkspaceError(409, "Current regional preparation is withheld") from None

    def inspect_regional_fixture(self, subject, proposals):
        if not self._regional_preparation:
            raise WorkspaceError(404, "Regional preparation is unavailable")
        from knowledge_engine.regional_preparation import screen_synthetic
        first = self.admit_regional(subject)
        verdicts = screen_synthetic(first, self._regional_admission, proposals)
        if canonical_sha256(self.admit_regional(subject)) != canonical_sha256(first):
            raise WorkspaceError(409, "Regional fixture scope changed")
        return verdicts

    def revisions(self, subject):
        self.principal(subject)
        if self._activation_reconciliation and not self._guarded_admission:
            # A document roster does not carry permission to publish knowledge.
            return []
        active = self._active()
        if self._guarded_admission:
            rows, outcome = self._guarded_roster(active)
            if rows is None or outcome in ("not_provisioned", "partially_withheld"):
                raise WorkspaceError(409, "Current evidence is withheld")
            if self._case_gate is not None:
                self._authorize(subject)
            return rows
        with self._transaction() as state:
            self._authorize(subject)
            return [{k: item.get(k) for k in _REVISION_VIEW}
                    for key,item in state["revisions"].items() if self._is_current(active,key,item)]

    def candidates(self, subject, document, revision, disposition):
        key = _revision_key(document, revision)
        self._case_key_only(key)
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
            if not self._guarded_admission:
                self._require_admission(item, visible)
                return visible
        if len(visible) > _MAX_GUARDED_WITNESS_READ:
            raise WorkspaceError(413, "Use the bounded workspace candidate view")
        # The legacy URL cannot bypass guarded selection, current source
        # authorization or evidence projection in an integrated workspace.
        exact = [value for value in visible if value["eligible"] is True]
        self._require_admission(item, exact, exact_spans=True)
        with self._transaction() as state:
            if state["revisions"].get(key) != item:
                raise WorkspaceError(409, "Workspace candidate authority changed; retry")
        projected = [self._workspace_candidate(value, document, revision) for value in visible]
        if len(json.dumps({"candidates":projected},ensure_ascii=False,allow_nan=False).encode("utf-8")) > _WORKSPACE_PAGE_BYTES:
            raise WorkspaceError(413, "Use the bounded workspace candidate view")
        if self._case_gate is not None:
            self._authorize(subject)
        return projected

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

    def _guarded_roster(self, active):
        with self._transaction() as state:
            selected = [(key,item) for key,item in sorted(state["revisions"].items())
                        if self._is_current(active,key,item)]
            old_scope = any(key not in active for key in state["revisions"])
        if len(active) > _MAX_GUARDED_WORKSPACE_ROSTER:
            raise WorkspaceError(503, "Guarded revision catalogue exceeds supported live authority limit")
        rows, withheld = [], set()
        for key in sorted(active.keys() - {key for key,_ in selected}):
            doc, rev = key.split(":")
            source, snapshot = active[key]
            new = {"document_id":doc,"revision_id":rev,"source_sha256":source,"snapshot_sha256":snapshot}
            try:
                self._observe_activation(new, detail=True)
            except WorkspaceError as exc:
                if exc.code != 409:
                    raise
                withheld.add("ineligible")
            else:
                withheld.add("not_provisioned")
        if old_scope:
            withheld.add("stale")
        for key,item in selected:
            if not item.get("guarded_original_id"):
                withheld.add("not_provisioned")
                continue
            if item["status"] == "withheld":
                withheld.add("withheld")
                continue
            try:
                self._require_admission(item)
            except WorkspaceError as exc:
                if exc.code != 409:
                    raise
                withheld.add("ineligible" if "page bound" in str(exc) or "ineligible" in str(exc) else "stale")
                continue
            rows.append({k:item.get(k) for k in _REVISION_VIEW})
        with self._transaction() as state:
            now = [(key,item) for key,item in sorted(state["revisions"].items())
                   if self._is_current(active,key,item)]
            if now != selected:
                raise WorkspaceError(409, "Workspace catalogue changed; retry")
        if rows:
            return rows, "partially_withheld" if withheld else "available"
        if withheld:
            return None, min(withheld) if len(withheld)==1 else "withheld"
        return [], "not_provisioned" if active else "available_empty"

    def workspace_revisions(self, subject, **page):
        self.principal(subject)
        if self._activation_reconciliation and not self._guarded_admission:
            return self._catalogue_page(subject, "revisions", None, scope=None, **page)
        active = self._active()
        if self._guarded_admission:
            rows, outcome = self._guarded_roster(active)
            if self._active() != active:
                raise WorkspaceError(409, "Workspace catalogue authority changed; retry")
            if self._case_gate is not None:
                self._authorize(subject)
            return self._catalogue_page(subject, "revisions", rows, scope=outcome, state=outcome, **page)
        with self._transaction() as state:
            self._authorize(subject)
            rows = [{k: item.get(k) for k in _REVISION_VIEW}
                    for key, item in sorted(state["revisions"].items())
                    if self._is_current(active, key, item)]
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
        self._case_key_only(key)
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
        selected = self._catalogue_page(subject, "candidates", rows,
                                        scope=[scope, bindings], **bindings, **page)
        if self._guarded_admission:
            exact = [item["candidates"][row["candidate_id"]] for row in selected["candidates"]
                     if row.get("eligible") is True and row["status"] != "rejected"]
            self._require_admission(item, exact, exact_spans=True)
            with self._transaction() as state:
                if state["revisions"].get(key) != item:
                    raise WorkspaceError(409, "Workspace candidate authority changed; retry")
        if self._case_gate is not None:
            self._authorize(subject)
        return selected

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
        if any(type(event) is dict and event.get("revision") == key
               and event.get("action") in {"approve","edit","reject","merge"}
               and (type(event.get("target")) is not dict
                    or type(event["target"].get("candidate")) is not str)
               for event in state["audit"]):
            withheld()
        matches = [(index, event) for index, event in enumerate(state["audit"], start=1)
                   if type(event) is dict and event.get("revision") == key
                   and type(event.get("target")) is dict
                   and (event["target"].get("candidate") == candidate_id
                        or event["target"].get("target") == candidate_id)]
        if not matches:
            withheld()
        index, decision = matches[-1]
        actor, at, sequence = (decision.get(k) for k in ("subject", "at", "sequence"))
        exact = [event for _, event in matches
                 if type(event["target"].get("version")) is int and event["target"]["version"] == version]
        if (len(exact) != 1 or exact[0] is not decision or decision.get("action") != "approve"
                or not _safe_string(actor, 256) or actor != actor.strip()
                or type(at) not in (int, float) or not math.isfinite(at) or not 0 <= at <= 253402300799
                or type(sequence) is not int or sequence != index or not 1 <= sequence <= _MAX_AUDIT_SEQ):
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
        if semantic["knowledge_type"] != "relationship":
            raise WorkspaceError(409, "Candidate type does not support guarded transfer")
        if (not all(_safe_string(value, 2048) for value in semantic.values())
                or semantic["evidence_class"] not in _RECEIPT_EVIDENCE_CLASSES
                or semantic["attribution"].strip().casefold() in _UNRESOLVED_ATTRIBUTIONS
                or semantic["extracted_statement"] not in receipt["evidence"]["exact_quote"]):
            raise WorkspaceError(409, "Reviewed source receipt withheld")
        decision = state["audit"][receipt["approval"]["audit_sequence"] - 1]
        if (decision.get("reviewer_issuer") != self._reviewer_issuer
                or decision.get("reviewer_role") != ADMINISTRATOR
                or decision["target"].get("guarded_activation_lineage") != item.get("guarded_activation_lineage")
                or decision["target"].get("semantic_sha256") != canonical_sha256([semantic, receipt["evidence"]])):
            raise WorkspaceError(409, "Reviewed source receipt withheld")
        receipt["approval"] = {"audit_sequence":receipt["approval"]["audit_sequence"],
                               "reviewed_at_unix_ms":int(decision["at"] * 1000),
                               "reviewer_issuer":self._reviewer_issuer,
                               "reviewer_subject_sha256":hashlib.sha256(
                                   (self._reviewer_issuer + "\x00" + decision["subject"]).encode("utf-8")).hexdigest()}
        bound = dict(receipt, schema=2, receipt_binding_schema=1, purpose="independent_investigation_import",
                     activation_lineage=item["guarded_activation_lineage"], original_id=item["guarded_original_id"],
                     semantic=semantic)
        return dict(bound, receipt_sha256=canonical_sha256(bound))

    def approved_candidate_receipt(self, subject, document, revision, candidate_id, *, version):
        key = _revision_key(document, revision)
        self._case_key_only(key)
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
            candidate = item["candidates"][candidate_id]
        if self._guarded_admission:
            self._require_admission(item, [candidate], exact_spans=True)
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
        if self._case_gate is not None:
            self._authorize(subject)
        return result

    @staticmethod
    def _receipt_lifecycle_pins(receipt):
        return {field:receipt[field] for field in _RECEIPT_LIFECYCLE_KEYS}

    def _lifecycle_local(self, state, key, expected):
        """Check ledger state without claiming that stored bytes are current upstream."""
        candidate_id = expected["candidate_id"]
        # A durable, exact direct withdrawal stays authoritative even after
        # the mutable candidate advances or its incarnation leaves the roster.
        prior_digest = canonical_sha256(expected)
        terminal = []
        for seq,event in enumerate(state["audit"],1):
            if (type(event) is not dict or event.get("revision") != key
                    or event.get("sequence") != seq
                    or event.get("reviewer_issuer") != self._reviewer_issuer
                    or event.get("reviewer_role") != ADMINISTRATOR
                    or event.get("action") not in {"reject","edit"}):
                continue
            target = event.get("target")
            if (type(target) is not dict or target.get("candidate") != candidate_id
                    or target.get("version") != expected["version"]+1):
                continue
            prior = target.get("revoked_guarded_receipt")
            if type(prior) is dict and hmac.compare_digest(canonical_sha256(prior),prior_digest):
                terminal.append(seq)
        if len(terminal) == 1:
            return "revoked", None, None
        if terminal:
            return "unknown", None, None

        current = state["revisions"].get(key)
        candidates = [row for row in [current,*state["retired_guarded"].values()]
                      if row and row["document_id"] == expected["document_id"]
                      and row["revision_id"] == expected["revision_id"]
                      and candidate_id in row["candidates"]]
        if len(candidates) != 1:
            return "unknown", None, None
        item = candidates[0]
        if not self._occurrence_compatibility and ("occurrence_final" in item or "occurrence_running" in item):
            return "unknown", None, None
        record = item["candidates"][candidate_id]
        # Archived approved rows still prove the exact prior human decision,
        # but only RAG can affirm retirement of that precise source.
        scoped = {**state,"revisions":{key:item}}
        try:
            receipt = self._guarded_receipt(scoped,key,expected["document_id"],expected["revision_id"],
                candidate_id,expected["version"],(expected["source_sha256"],expected["snapshot_sha256"]))
        except WorkspaceError as exc:
            if exc.code != 409:
                raise
            return "unknown", None, None
        if not hmac.compare_digest(canonical_sha256(self._receipt_lifecycle_pins(receipt)),
                                   canonical_sha256(expected)):
            return "unknown", None, None
        return ("checked_locally" if item is current else "checked_history"),item,record

    def guarded_receipt_lifecycle(self, expected):
        """An authenticated service observation, not a human-authorized read or mutation."""
        if not self._guarded_admission or self._case_gate is not None:
            raise WorkspaceError(404,"Route not found")
        if (type(expected) is not dict or expected.keys() != _RECEIPT_LIFECYCLE_KEYS
                or any(type(expected[k]) is not str or not _HASH.fullmatch(expected[k])
                       for k in _RECEIPT_LIFECYCLE_HASHES)
                or type(expected["candidate_id"]) is not str or not _CANDIDATE.fullmatch(expected["candidate_id"])
                or type(expected["version"]) is not int or not 1 <= expected["version"] <= _MAX_CANDIDATE_VERSION):
            raise WorkspaceError(422,"Invalid receipt lifecycle coordinates")
        key = _revision_key(expected["document_id"],expected["revision_id"])
        def response(outcome):
            return {"schema":1,"decision":outcome,"binding_sha256":canonical_sha256(expected)}
        with self._transaction() as state:
            decision,item,record = self._lifecycle_local(state,key,expected)
        if decision not in ("checked_locally","checked_history"):
            return response(decision)
        confirmed, unavailable = None, False
        if decision == "checked_locally":
            try:
                self._require_admission(item,[record],exact_spans=True)
                confirmed = "current"
            except WorkspaceError as exc:
                if exc.code not in (409,503):
                    raise
                unavailable = exc.code == 503
        if confirmed is None:
            scope = {field:expected[field] for field in _RECEIPT_LIFECYCLE_HASHES if field != "receipt_sha256"}
            try:
                confirmed = self._evidence.activation_state(**scope)
            except (EvidenceError,OSError):
                raise WorkspaceError(503,"Current evidence unavailable") from None
        with self._transaction() as state:
            checked = self._lifecycle_local(state,key,expected)
        if checked[0] == "revoked":
            return response("revoked")
        if (confirmed == "current" and checked == ("checked_locally",item,record)):
            return response("current")
        if (confirmed == "retired" and checked[0] in ("checked_locally","checked_history")
                and checked[1:] == (item,record)):
            return response("retired")
        if unavailable:
            raise WorkspaceError(503,"Current evidence unavailable")
        return response("unknown")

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
        self._case_key_only(key)
        self.principal(subject)
        active = self._active()
        with self._transaction() as state:
            self._authorize(subject)
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active,key,item):
                raise WorkspaceError(404, "Current revision not discovered")
            # A later rejection/merge/edit invalidates a current link.
            # Audit retains the reviewed historical link and original endpoints.
            registry = state["identity_links"].get(key,{})
            visible, endpoints = [], {}
            for link in registry.values():
                try:
                    for endpoint in (link["left"],link["right"]):
                        exact = self._identity_endpoint(item,endpoint["candidate_id"],endpoint["field"],
                                                        endpoint["candidate_version"])
                        if exact != endpoint:
                            raise WorkspaceError(409, "Identity witness changed")
                except WorkspaceError:
                    continue
                visible.append(link)
                if self._activation_reconciliation:
                    for endpoint in (link["left"],link["right"]):
                        cid = endpoint["candidate_id"]
                        endpoints[cid] = item["candidates"][cid]
            if not self._guarded_admission:
                self._require_admission(item,endpoints.values())
                return visible
        if len(endpoints) > _MAX_GUARDED_WITNESS_READ or len(visible) > _MAX_GUARDED_WITNESS_READ:
            raise WorkspaceError(413, "Identity view exceeds supported bound")
        self._require_admission(item,endpoints.values(),exact_spans=True)
        with self._transaction() as state:
            if state["revisions"].get(key) != item or state["identity_links"].get(key,{}) != registry:
                raise WorkspaceError(409, "Workspace identity authority changed; retry")
        if self._case_gate is not None:
            self._authorize(subject)
        return visible

    def link_identity(self, subject, document, revision, *, left, right, reason, reauthorize=None):
        key = _revision_key(document, revision)
        self._case_key_only(key)
        self._authorize(subject, admin=True)
        if not _safe_string(reason,1000):
            raise WorkspaceError(422, "A review reason is required")
        for other in (left,right):
            if (type(other) is not dict or other.keys() != {"candidate_id","candidate_version","field"}
                    or type(other["candidate_id"]) is not str or not _CANDIDATE.fullmatch(other["candidate_id"])
                    or type(other["candidate_version"]) is not int
                    or not 1 <= other["candidate_version"] <= _MAX_CANDIDATE_VERSION
                    or other["field"] not in ("subject","object")):
                raise WorkspaceError(422, "Invalid identity endpoint")
        active = self._active()
        prior = None
        if self._guarded_admission:
            with self._transaction() as state:
                item = state["revisions"].get(key)
                if item is None or not self._is_current(active,key,item):
                    raise WorkspaceError(404, "Current revision not discovered")
                endpoints = [self._identity_endpoint(item, end["candidate_id"], end["field"], end["candidate_version"])
                             for end in (left,right)]
                candidates = tuple(item["candidates"][e["candidate_id"]] for e in endpoints)
                prior = (item.get("guarded_activation_lineage"), candidates)
            self._require_admission(item,candidates,exact_spans=True)
            if reauthorize is not None:
                reauthorize()
        with self._transaction() as state:
            if self._case_gate is not None:
                self._authorize(subject, admin=True)
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active,key,item):
                raise WorkspaceError(404, "Current revision not discovered")
            a,b = [self._identity_endpoint(item, end["candidate_id"], end["field"], end["candidate_version"])
                   for end in (left,right)]
            if a["candidate_id"] == b["candidate_id"] or a["source_name"] == b["source_name"]:
                raise WorkspaceError(409, "Select two distinct anchored names on different candidates")
            candidates = (item["candidates"][a["candidate_id"]], item["candidates"][b["candidate_id"]])
            if self._guarded_admission:
                if prior != (item.get("guarded_activation_lineage"),candidates):
                    raise WorkspaceError(409, "Identity evidence changed")
            else:
                self._require_admission(item,candidates)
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
        sequence = len(state["audit"]) + 1
        if sequence > _MAX_AUDIT_SEQ:
            raise WorkspaceError(503, "Workspace audit capacity reached")
        event = {"sequence":sequence, "at":self._clock(), "subject":subject, "action":action,
                 "revision":key, "target":target, "reason":reason}
        if self._guarded_admission or self._native_fixture is not None:
            event.update(reviewer_issuer=self._reviewer_issuer, reviewer_role=ADMINISTRATOR)
        state["audit"].append(event)

    def _require_legacy_review_witnesses(self, item, candidates, document, revision):
        """Legacy approval/merge require each exact current source witness.

        Read the existing evidence authority once for the reviewed shortlist,
        not guarded admission, canonical private-case authorization or graph publication.
        """
        try:
            witnesses = []
            for candidate_id, candidate in candidates:
                if (candidate.get("candidate_id") != candidate_id or candidate.get("eligible") is not True
                        or candidate.get("status") != "provisional"):
                    reason = ("Approval requires a complete, uniquely anchored provisional candidate"
                              if len(candidates) == 1 else
                              "Merge requires two current anchored provisional candidates in one revision")
                    raise WorkspaceError(409, reason)
                witness = self._workspace_candidate(candidate, document, revision)["evidence"]
                if witness.get("candidate_id") != candidate_id or "exact_quote" not in witness:
                    raise WorkspaceError(409, "Candidate evidence withheld")
                witnesses.append(witness)
            # The existing discovery boundary permits at most 128 physical
            # pages. EvidenceClient.read independently checks the complete
            # pagination, page digests and stable before/after manifest.
            manifest, pages = self._evidence.read(document, revision, max_pages=128)
            if (type(manifest) is not dict or type(pages) is not list
                    or not 1 <= len(pages) <= 128 or type(manifest.get("page_count")) is not int
                    or manifest["page_count"] != len(pages)
                    or manifest.get("document_id") != document or manifest.get("revision_id") != revision
                    or any(manifest.get(k) != item[k] for k in ("source_sha256", "snapshot_sha256"))):
                raise WorkspaceError(409, "Candidate evidence withheld")
            for witness in witnesses:
                number = witness["page_number"]
                if number > len(pages):
                    raise WorkspaceError(409, "Candidate evidence withheld")
                page = pages[number - 1]
                text = page.get("text") if type(page) is dict else None
                start, end, quote = (witness[k] for k in ("char_start", "char_end", "exact_quote"))
                if (type(text) is not str or type(page.get("physical_page")) is not int
                        or page["physical_page"] != number or page.get("redacted") is not False
                        or page.get("extraction_status") != "extracted_unverified"
                        or page.get("text_sha256") != witness["text_sha256"]
                        or hashlib.sha256(text.encode("utf-8")).hexdigest() != witness["text_sha256"]
                        or end > len(text) or text[start:end] != quote
                        or text.find(quote) != start or text.find(quote, start + 1) >= 0):
                    raise WorkspaceError(409, "Candidate evidence withheld")
        except WorkspaceError:
            raise
        except (EvidenceError, AttributeError, OSError, TypeError, ValueError, KeyError, IndexError):
            raise WorkspaceError(409, "Candidate evidence withheld") from None

    @staticmethod
    def _apply_review_edit_or_reject(c, action, edits):
        if action == "edit":
            if (type(edits) is not dict or not edits or not edits.keys() <= _EDIT
                    or not all(_safe_string(x, 2048) for x in edits.values())):
                raise WorkspaceError(422, "Edit only the display title or editorial note; factual evidence is immutable")
            c["display"].update(edits)
            c["status"] = "provisional" if c["eligible"] else "unresolved"
        elif action == "reject":
            c["status"] = "rejected"
        else:
            raise WorkspaceError(422, "Invalid review action")

    def review(self, subject, document, revision, candidate_id, action, version, reason, *, edits=None,
               target=None, target_version=None, reauthorize=None):
        key = _revision_key(document, revision)
        self._case_key_only(key)
        if not _safe_string(reason, 1000):
            raise WorkspaceError(422, "A review reason is required")
        if type(version) is not int or not 1 <= version <= _MAX_CANDIDATE_VERSION:
            raise WorkspaceError(422, "Invalid candidate version")
        if self.principal(subject)["role"] != ADMINISTRATOR:
            raise WorkspaceError(403, "Workspace permission denied")
        historical_rejection = self._activation_reconciliation and action == "reject"
        active = {} if historical_rejection else self._active()
        prechecked = None
        legacy_prechecked = None
        if not self._activation_reconciliation and action in ("approve", "merge"):
            with self._transaction() as state:
                self._authorize(subject, admin=True)
                item = state["revisions"].get(key)
                c = item["candidates"].get(candidate_id) if item and self._is_current(active,key,item) else None
                if c is None:
                    raise WorkspaceError(404, "Candidate not found")
                if c["version"] != version or version == _MAX_CANDIDATE_VERSION:
                    raise WorkspaceError(409, "Candidate version changed or exhausted")
                shortlist = [(candidate_id, c)]
                if action == "merge":
                    if (type(target) is not str or not _CANDIDATE.fullmatch(target)
                            or type(target_version) is not int or not 1 <= target_version <= _MAX_CANDIDATE_VERSION):
                        raise WorkspaceError(422, "Invalid merge target/version")
                    other = item["candidates"].get(target)
                    if (other is None or target == candidate_id or other["version"] != target_version
                            or target_version == _MAX_CANDIDATE_VERSION):
                        raise WorkspaceError(409, "Merge target version changed or exhausted")
                    shortlist.append((target, other))
                legacy_prechecked = (item["source_sha256"], item["snapshot_sha256"], tuple(shortlist))
            # Release the local lock during the existing bounded authority read;
            # recheck both candidate rows and the current revision before mutation.
            self._require_legacy_review_witnesses(item, shortlist, document, revision)
            active = self._active()
            if reauthorize is not None:
                reauthorize()
        if self._guarded_admission and not historical_rejection:
            with self._transaction() as state:
                item = state["revisions"].get(key)
                c = item["candidates"].get(candidate_id) if item and self._is_current(active,key,item) else None
                if c is None:
                    raise WorkspaceError(404, "Candidate not found")
                if c["version"] != version or version == _MAX_CANDIDATE_VERSION:
                    raise WorkspaceError(409, "Candidate version changed or exhausted")
                shortlist = [c]
                if action == "merge" and target in item["candidates"]:
                    shortlist.append(item["candidates"][target])
                prechecked = (item.get("guarded_activation_lineage"), tuple(shortlist))
            self._require_admission(item, shortlist, exact_spans=True)
            if reauthorize is not None:
                reauthorize()
        with self._transaction() as state:
            self._authorize(subject, admin=True)
            item = state["revisions"].get(key)
            c = (item["candidates"].get(candidate_id)
                 if item and (historical_rejection or self._is_current(active,key,item)) else None)
            if c is None and historical_rejection:
                matches = [old for old in state["retired_guarded"].values()
                           if old["document_id"] == document and old["revision_id"] == revision
                           and candidate_id in old["candidates"]]
                if len(matches) == 1:
                    item = matches[0]
                    c = item["candidates"][candidate_id]
            if c is None:
                raise WorkspaceError(404, "Candidate not found")
            if c["version"] != version or version == _MAX_CANDIDATE_VERSION:
                raise WorkspaceError(409, "Candidate version changed or exhausted")
            if c["status"] in ("merged", "rejected"):
                raise WorkspaceError(409, "Candidate decision is terminal")
            if legacy_prechecked is not None:
                shortlist = [(candidate_id, c)]
                if action == "merge":
                    shortlist.append((target, item["candidates"].get(target)))
                if legacy_prechecked != (item["source_sha256"], item["snapshot_sha256"], tuple(shortlist)):
                    raise WorkspaceError(409, "Candidate or evidence changed")
            if not historical_rejection:
                selected = [c]
                if self._activation_reconciliation and action == "merge":
                    other = item["candidates"].get(target)
                    if other is not None:
                        selected.append(other)
                if self._guarded_admission:
                    if prechecked != (item.get("guarded_activation_lineage"), tuple(selected)):
                        raise WorkspaceError(409, "Candidate or admission changed")
                else:
                    self._require_admission(item, selected)
            if historical_rejection and reauthorize is not None:
                reauthorize()
            revoked = None
            if (self._guarded_admission and action in {"reject","edit"} and c["status"] == "approved"
                    and item.get("guarded_original_id")):
                # Build the prior exact approval from local immutable state.
                # A direct reject need not depend on RAG availability. An edit
                # has already passed the normal fresh-evidence check.
                prior = {**state,"revisions":{key:item}}
                try:
                    revoked = self._receipt_lifecycle_pins(self._guarded_receipt(
                        prior,key,document,revision,candidate_id,version,(item["source_sha256"],item["snapshot_sha256"])))
                except WorkspaceError as exc:
                    if exc.code != 409:
                        raise
            if action == "edit":
                self._apply_review_edit_or_reject(c,action,edits)
            elif action == "approve":
                if not (c["eligible"] and c["status"] == "provisional"):
                    raise WorkspaceError(409, "Approval requires a complete, uniquely anchored provisional candidate")
                c["status"] = "approved"
            elif action == "reject":
                self._apply_review_edit_or_reject(c,action,edits)
            elif action == "merge":
                other = item["candidates"].get(target)
                if (not other or target == candidate_id or other["version"] != target_version
                        or other["version"] >= _MAX_CANDIDATE_VERSION
                        or c["status"] != "provisional" or other["status"] != "provisional"
                        or not (c["eligible"] and other["eligible"])):
                    raise WorkspaceError(409, "Merge requires two current anchored provisional candidates in one revision")
                c["status"], c["merged_into"] = "merged", target
                other["version"] += 1
            else:
                raise WorkspaceError(422, "Invalid review action")
            c["version"] += 1
            decision = {"candidate":candidate_id, "version":c["version"], "target":target, "display":c["display"]}
            if self._guarded_admission and action == "approve":
                ev = c["evidence"]
                visible = Workspace._workspace_candidate(c, document, revision)["evidence"]
                proof_keys = ("page_number", "text_sha256", "char_start", "char_end", "exact_quote",
                              "anchor_status", "page_extraction_status")
                if not set(proof_keys) <= visible.keys():
                    raise WorkspaceError(409, "Candidate evidence withheld")
                decision.update(guarded_activation_lineage=item["guarded_activation_lineage"],
                                semantic_sha256=canonical_sha256([{k:ev.get(k) for k in _SEMANTIC_RECEIPT},
                                                                   {k:visible[k] for k in proof_keys}]))
            if revoked is not None:
                decision["revoked_guarded_receipt"] = revoked
            self._record(state, subject.subject, action, key, decision, reason)
            _save(self._state, state)
            if historical_rejection:
                return {k: c[k] for k in ("candidate_id", "version", "status")}
            return c

    def poll_once(self):
        if self._native_fixture is not None:
            return "withheld"
        if self._regional_admission is not None:
            return "withheld"
        """Advance no more than one unseen ready revision. No automatic failure retry."""
        if not self._poll_mutex.acquire(blocking=False):
            return "busy"
        try:
            with self._locked(self._discover_lock, blocking=False) as acquired:
                if not acquired:
                    return "busy"
                if self._case_gate is not None:
                    try:
                        self._require_case_item(self._case_source)
                    except WorkspaceError:
                        return "withheld"
                if self._occurrence_compatibility:
                    resumed = self._recover_occurrence_final()
                    if resumed is not None:
                        return resumed
                    resumed = self._recover_occurrence_running()
                    if resumed is not None:
                        return resumed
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

    def _next_guarded_activation(self, roster):
        active = [row for row in roster if row.get("available") is True]
        if not active:
            return None, "idle"
        if len({_revision_key(row["document_id"], row["revision_id"]) for row in active}) != len(active):
            return None, "upstream_unavailable"
        with self._transaction() as state:
            observed = {key:(item.get("guarded_activation_lineage"),item.get("guarded_original_id"))
                        for key,item in state["revisions"].items()}
        keys = ("document_id","revision_id","source_sha256","snapshot_sha256")
        base = self._guarded_scan_offset % len(active)
        outcome = "idle"
        for step in range(min(len(active), _MAX_GUARDED_POLL_SCAN)):
            pos = (base + step) % len(active)
            self._guarded_scan_offset = pos + 1
            row = active[pos]
            item = {k:row[k] for k in keys}
            key = _revision_key(item["document_id"], item["revision_id"])
            try:
                token, original = self._observe_activation(item, detail=True)
                if not token or not original:
                    outcome = "withheld"
                    continue
                if (token, original) == observed.get(key):
                    continue
                item.update(guarded_activation_lineage=token, guarded_original_id=original)
                self._require_admission(item)
                return (row, key, item), "ready"
            except WorkspaceError as exc:
                outcome = "withheld" if exc.code in (403, 409) else "upstream_unavailable"
        return None, outcome

    def _recover_occurrence_final(self):
        # Only owner-local immutable final preparation may be committed, never discovery.
        with self._transaction() as state:
            pending = [(key,item) for key,item in state["revisions"].items()
                       if item.get("occurrence_final", {}).get("stage") == "FINAL_PREPARED"
                       or item.get("occurrence_final", {}).get("ack_pending") is True]
        if not pending:
            return None
        if len(pending) != 1:
            return "withheld"
        key,item = pending[0]
        if item["occurrence_final"].get("stage") == "WORKSPACE_COMMITTED":
            return self._ack_occurrence_final(key,item)
        return self._commit_occurrence_final(key,item)

    def _recover_occurrence_running(self):
        # This marker is never written for legacy or historic interrupted runs.
        if getattr(self._discover, "_experimental_checkpoint", None) is not True:
            return None
        with self._transaction() as state:
            pending = [(k,v) for k,v in state["revisions"].items()
                       if v.get("status") == "running" and v.get("occurrence_running") == 1]
        if not pending:
            return None
        if len(pending) != 1:
            return "withheld"
        key,item = pending[0]
        if not self._resolution_pending_matches(item):
            return "withheld"
        try:
            if not self._is_current(self._active(),key,item):
                return "withheld"
            self._require_admission(item)
        except WorkspaceError:
            return "withheld"
        row = {k:item[k] for k in ("document_id","revision_id","source_sha256","snapshot_sha256")}
        row["_occurrence_resume"] = True
        return self._execute_poll(row,key,item)

    def _resolution_pending_matches(self,item):
        if self._evidence_resolution is None:
            return "evidence_resolution_expected" not in item
        marker = item.get("evidence_resolution_expected")
        return (type(marker) is int
                and (marker == 1 or (marker == 2 and self._evidence_resolution.compact)))

    @staticmethod
    def _evidence_locator_policy():
        return {"version":1,"primary":"B","auditor":"C-unconditional",
                "tiers":["exact","whitespace","whitespace+entity",
                         "whitespace+case","whitespace+case+entity"],
                "unicode_version":unicodedata.unidata_version}

    @classmethod
    def _evidence_locator_policy_matches(cls, policy):
        return (type(policy) is dict and type(policy.get("version")) is int
                and policy == cls._evidence_locator_policy())

    def _compact_resolution_wrapper(self, envelope, bundle):
        codec,codec_hash = self._evidence_resolution.compact_module()
        wrapper = {k:v for k,v in envelope.items() if k != "metadata"}
        wrapper.update(schema=2,codec_sha256=codec_hash,outcome="withheld")
        if envelope["outcome"] == "resolved":
            native = codec.native_encode({"schema":1,"bundle":bundle})
            native_hash = codec.sha(native)
            logical_hash = codec.sha(codec.canonical(envelope))
            package = codec.pack(envelope,native,expected_native_sha256=native_hash,
                                 expected_envelope_sha256=logical_hash)
            wrapper.update(outcome="resolved",native_projection_sha256=native_hash,
                           logical_envelope_sha256=logical_hash,package_sha256=codec.sha(package),
                           package=codec.parse(package,codec.CAP))
        if len(codec.spaced(wrapper)) > codec.CAP:
            raise ValueError("Private compact evidence resolution capacity exceeded")
        return wrapper

    def _decode_compact_resolution(self, wrapper, bundle):
        codec,codec_hash = self._evidence_resolution.compact_module()
        if (wrapper.get("codec_sha256") != codec_hash
                or type(wrapper.get("package")) is not dict
                or len(codec.spaced(wrapper)) > codec.CAP):
            raise ValueError("Private compact evidence resolution unavailable")
        native = codec.native_encode({"schema":1,"bundle":bundle})
        return codec.unpack(codec.native_encode(wrapper["package"]),native,
                            expected_native_sha256=wrapper["native_projection_sha256"],
                            expected_envelope_sha256=wrapper["logical_envelope_sha256"],
                            expected_package_sha256=wrapper["package_sha256"])

    def _validated_occurrence(self, bundle, candidate_input, item):
        from knowledge_engine.occurrence_compatibility import project, project_native_fixture
        self._require_case_item(item)
        if self._native_fixture is not None:
            from knowledge_engine.durable_extraction import DurableHold
            try:
                pin = self._native_fixture.checkpoint.require_stage("NATIVE_FINAL_PREPARED")
                if pin != item["occurrence_final"]["sha256"]:
                    raise ValueError("Native checkpoint pin changed")
                result = project_native_fixture(bundle,candidate_input,self._native_fixture.binding,
                                                self._native_fixture.pages)
                if item["occurrence_final"]["stage"] == "WORKSPACE_COMMITTED":
                    private,selected = result
                    run = self._guarded_run_identity(self._native_key,item)
                    projected = dict(self._occurrence_candidate_record(r,run) for r in selected)
                    original = {"private":private,"candidates":projected,"status":item["status"],
                                "durations":item["engine_durations_ms"]}
                    if len(projected)!=len(selected) or canonical_sha256(original)!=pin:
                        raise ValueError("Committed native checkpoint frame changed")
                self._require_case_item(item)
                return result
            except DurableHold:
                raise ValueError("Native checkpoint unavailable") from None
        binding = bundle["binding"]
        if self._case_gate is not None:
            if ("private_case" not in binding
                    or canonical_sha256(binding["private_case"]) != self._case_digest):
                raise ValueError("Occurrence case scope unavailable")
        elif "private_case" in binding:
            raise ValueError("Occurrence case scope unavailable")
        manifest,pages = self._evidence.read(item["document_id"],item["revision_id"],limit=32,max_pages=32)
        if any(manifest[k] != item[k] for k in ("document_id","revision_id","source_sha256","snapshot_sha256")):
            raise ValueError("Occurrence snapshot changed")
        private, selected = project(bundle,candidate_input,item,pages)
        config = self._evidence_resolution
        if config is not None:
            from knowledge_engine.evidence_resolution import resolve
            policy = config.policy()
            # Consume detached primitives: optional research cannot change canonical rows.
            detached = json.loads(json.dumps([bundle,candidate_input,item,pages],ensure_ascii=False,allow_nan=False))
            envelope = {"schema":1,"source_binding_sha256":canonical_sha256(binding),
                        "bundle_sha256":canonical_sha256(bundle),
                        "resolver_sha256":config.resolver_sha256,
                        "locator_policy":self._evidence_locator_policy(),
                        "context_policy_sha256":canonical_sha256(policy)}
            use_compact = (config.compact and type(item.get("evidence_resolution_expected")) is int
                           and item["evidence_resolution_expected"] == 2)
            try:
                resolved = resolve(*detached,context_policy=policy)
                if type(resolved) is not dict or resolved.get("research_only") is not True:
                    raise ValueError("Invalid private evidence resolution")
                envelope["metadata"] = resolved
                envelope["outcome"] = "resolved"
                if use_compact:
                    envelope = self._compact_resolution_wrapper(envelope,bundle)
                elif len(json.dumps(envelope,ensure_ascii=False,allow_nan=False).encode()) > 256 * 1024:
                    raise ValueError("Private evidence resolution capacity exceeded")
            except (ValueError, TypeError, OverflowError, RecursionError) as exc:
                if not use_compact and isinstance(exc,RecursionError):
                    raise
                # Deterministic stable refusal; stock candidates and quarantine remain untouched.
                envelope.pop("metadata",None)
                envelope["outcome"] = "withheld"
                if use_compact:
                    envelope = self._compact_resolution_wrapper(envelope,bundle)
            private["evidence_resolution"] = envelope
        return private, selected

    def _private_evidence_resolution(self, subject, document, revision):
        """Authenticated private read; no public endpoint or semantic admission."""
        if self._evidence_resolution is None:
            return None
        key = _revision_key(document,revision)
        self._case_key_only(key)
        self._authorize(subject)
        active = self._active()
        with self._transaction() as state:
            item = state["revisions"].get(key)
            if item is None or not self._is_current(active,key,item):
                raise WorkspaceError(404,"Current revision not discovered")
            final = item.get("occurrence_final")
            if final is None:
                return None
            if (type(final) is not dict or final.get("stage") != "WORKSPACE_COMMITTED"
                    or final.get("ack_pending") is not False):
                raise WorkspaceError(409,"Private evidence resolution unavailable")
            private_record = final.get("private")
            if type(private_record) is not dict:
                raise WorkspaceError(409,"Private evidence resolution unavailable")
            stored = private_record.get("evidence_resolution")
            if (stored is None and "evidence_resolution_sha256" not in final
                    and "evidence_resolution_expected" not in item):
                return None
        try:
            if (not self._resolution_pending_matches(item)
                    or type(stored) is not dict or stored.get("outcome") != "resolved"
                    or type(stored.get("schema")) is not int
                    or stored["schema"] != item.get("evidence_resolution_expected")
                    or not self._evidence_locator_policy_matches(stored.get("locator_policy"))
                    or final.get("evidence_resolution_sha256") != canonical_sha256(stored)):
                raise ValueError("Private evidence resolution receipt mismatch")
            bundle = final["private"]["bundle"]
            regenerated,_ = self._validated_occurrence(bundle,[r["engine"] for r in bundle["rows"]],item)
            if (regenerated != final["private"]
                    or (stored["schema"] == 2 and canonical_sha256(regenerated) != canonical_sha256(final["private"]))):
                raise ValueError("Private evidence resolution metadata changed")
            exact = [row for row in item["candidates"].values()
                     if row.get("eligible") is True and row["status"] != "rejected"]
            self._require_admission(item,exact,exact_spans=True)
            if stored["schema"] == 2:
                view = self._decode_compact_resolution(stored,bundle)
                self._require_admission(item,exact,exact_spans=True)
            else:
                view = stored
            self._authorize(subject)
            with self._transaction() as state:
                if state["revisions"].get(key) != item:
                    raise ValueError("Private evidence resolution changed")
        except (ValueError, EvidenceError, OSError, KeyError, TypeError) as exc:
            raise WorkspaceError(409,"Private evidence resolution unavailable") from exc
        return view

    def _guarded_run_identity(self, key, item):
        if self._native_fixture is not None:
            return canonical_sha256([key,item["native_binding"]])
        fields = [key, item.get("guarded_activation_lineage")]
        if self._case_gate is not None:
            fields.append(self._case_digest)
        return canonical_sha256(fields)

    @staticmethod
    def _occurrence_candidate_record(raw, run_identity):
        cid = "cand-" + canonical_sha256([run_identity,raw["candidate_id"]])[:16]
        record = {k:raw[k] for k in _PUBLIC if k in raw}
        record.update(candidate_id=cid,fact_validation_status="not_verified")
        return cid,{"candidate_id":cid,"version":1,"status":"provisional","eligible":True,
                    "evidence":record,"display":{}}

    def stage_native_fixture(self, capture):
        """Commit only the explicit synthetic native job fixture."""
        from knowledge_engine.occurrence_compatibility import NativeWorkspaceFixture
        if type(self._native_fixture) is not NativeWorkspaceFixture:
            return "withheld"
        return self._stage_native(capture)

    def stage_admitted_native(self, capture):
        """Commit provisional native output only under exact admitted worker scope."""
        from knowledge_engine.occurrence_compatibility import NativeAdmittedWorkspace
        if type(self._native_fixture) is not NativeAdmittedWorkspace:
            return "withheld"
        return self._stage_native(capture)

    def _stage_native(self, capture):
        from knowledge_engine.benchmark_occurrence_capture import BenchmarkOccurrenceCapture
        from knowledge_engine.durable_extraction import DurableHold
        from knowledge_engine.occurrence_compatibility import build_native_fixture_bundle, project_native_fixture
        native = self._native_fixture
        if native is None or type(capture) is not BenchmarkOccurrenceCapture:
            return "withheld"
        key = self._native_key
        try:
            native.current("inspect")
            with self._transaction() as state:
                if state["revisions"]:
                    return "withheld"
            rows = json.loads(capture.artifact())
            cp = native.checkpoint
            # Both exact ordered stock outputs must already be committed;
            # eligibility/report consolidation cannot replace the raw rows.
            if (cp.require_stage("ORDERED_A_COMMITTED") != canonical_sha256([r for r in rows if r["pass"]=="A"])
                    or cp.require_stage("B_OUTPUTS") != canonical_sha256([r for r in rows if r["pass"]=="B"])):
                return "withheld"
            groups = [dict(g,raw=g["raw"].decode("utf-8")) for g in cp.raw_groups()]
            a_groups = [{"group":g["group"],"page":g["page"],"sha256":g["sha256"]}
                        for g in groups if g["stage"]=="A"]
            if cp.require_stage("PARSED_GROUPED") != canonical_sha256(a_groups):
                return "withheld"
            bundle = build_native_fixture_bundle(native.binding,groups,rows,native.pages)
            private, selected = project_native_fixture(bundle,rows,native.binding,native.pages)
            binding = native.binding
            p = binding["job_binding"]["publication"]
            observed = self._clock()
            item = {"native_binding":binding,"document_id":p["documentId"],
                    "source_sha256":p["sourceSha256"],"snapshot_sha256":p["snapshotSha256"],
                    "status":"running","candidates":{},"discovered_at":observed,
                    "started_at":observed,"completed_at":None,"engine_durations_ms":None}
            run = self._guarded_run_identity(key,item)
            projected = dict(self._occurrence_candidate_record(r,run) for r in selected)
            if len(projected)!=len(selected):
                return "withheld"
            data = {"private":private,"candidates":projected,"status":"incomplete","durations":{}}
            cp.stage("NATIVE_FINAL_PREPARED",data)
            if cp.require_stage("NATIVE_FINAL_PREPARED") != canonical_sha256(data):
                return "withheld"
            item["occurrence_final"] = {"stage":"FINAL_PREPARED","sha256":canonical_sha256(data),"data":data}
            with self._transaction() as state:
                if state["revisions"]:
                    return "withheld"
                native.current("commit")
                state["revisions"][key] = item
                _save(self._state,state)
            return self._commit_occurrence_final(key,item)
        except (WorkspaceError,DurableHold,ValueError,EvidenceError,OSError,TypeError,KeyError):
            return "withheld"

    def _native_final_custody(self, *, pending_material=False):
        """Internal digest of an acknowledged native final, not result authority.

        Only the existing live admitted scope can read it before worker
        finish. No file-only reopening, provider replay or publication.
        """
        from knowledge_engine.durable_extraction import DurableHold
        from knowledge_engine.occurrence_compatibility import NativeAdmittedWorkspace, encode
        from knowledge_engine.extraction_anchors import exact_match
        native = self._native_fixture
        if type(native) is not NativeAdmittedWorkspace:
            raise DurableHold("Native final custody withheld")
        try:
            native.current("inspect")
            cp = native.checkpoint
            binding,pages = native.binding,native.pages
            with self._transaction() as state:
                item = state["revisions"].get(self._native_key)
                if item is None or state["audit"] or item.get("status") != "incomplete":
                    raise DurableHold("Native final custody withheld")
                final = item.get("occurrence_final")
                if (type(final) is not dict or set(final) != {"stage","ack_pending","sha256","private","candidate_sha256"}
                        or final["stage"] != "WORKSPACE_COMMITTED" or final["ack_pending"] is not False):
                    raise DurableHold("Native final custody withheld")
                records, payload = cp._native_final_records()
                bundle = final["private"]["bundle"]
                rows = [r["engine"] for r in bundle["rows"]]
                private,selected = self._validated_occurrence(bundle,rows,item)
                expected = {"private":private,"candidates":item["candidates"],"status":item["status"],
                            "durations":item["engine_durations_ms"]}
                projected = dict(self._occurrence_candidate_record(r,self._guarded_run_identity(self._native_key,item))
                                 for r in selected)
                a = [r for r in rows if r["pass"] == "A"]
                groups = [dict(g,raw=g["raw"].decode("utf-8")) for g in cp.raw_groups()]
                # Both branches of the durable chain must describe this one
                # admitted packet and the exact original stock/final frame.
                pins = {"BINDING":{"binding":cp.binding,"schema":1},
                        "EVIDENCE_BOUND":{"pages":[{k:p[k] for k in ("page_number","revision_id","text_sha256")} for p in pages]},
                        "DISPATCH_ADMITTED":{"jobId":binding["job_binding"]["jobId"],"attemptId":binding["attemptId"],
                                             "leaseExpiresAt":binding["leaseExpiresAt"],"pageCount":len(pages)},
                        "INPUT_BOUND":pages,"PARSED_GROUPED":[{k:g[k] for k in ("group","page","sha256")} for g in groups if g["stage"]=="A"],
                        "ORDERED_A_COMMITTED":a,"B_OUTPUTS":[r for r in rows if r["pass"] == "B"],
                        "NATIVE_FINAL_PREPARED":expected}
                plan=[]
                for page in pages:
                    n=page["page_number"]
                    chosen=[r for r in a if r["page_number"]==n and r.get("validation_status")=="verified"
                            and r.get("anchor_status")=="exact_unique_text" and r["revision_id"]==page["revision_id"]
                            and r["text_sha256"]==page["text_sha256"] and r["document_id"]==page["document_id"]
                            and page["extraction_status"]=="extracted_unverified" and page["text"].strip()
                            and exact_match(page["text"],r["extracted_statement"])==(r["char_start"],r["char_end"])][:40]
                    context="\n".join(f"- {r['extracted_statement']}" for r in chosen)
                    plan.append({"page":n,"page_sha256":page["text_sha256"],"chosen":chosen,"context":context})
                    if chosen:
                        pins[f"B_INPUT_PLAN/{n}"]={"chosen":chosen,"text":context}
                pins["B_INPUT_PLAN"]=plan
                if (encode(pins)!=encode(payload) or encode(groups)!=encode(bundle["raw_provider_groups"])
                        or encode(private)!=encode(final["private"])
                        or len(projected)!=len(selected) or encode(projected)!=encode(item["candidates"])
                        or canonical_sha256(projected)!=final["candidate_sha256"]
                        or canonical_sha256(expected)!=final["sha256"]):
                    raise DurableHold("Native final custody withheld")
                custody = canonical_sha256(["KE_NATIVE_FINAL_CUSTODY_V1",binding,records,item])
                result = custody
                if pending_material:
                    # Still under the same active Workspace and checkpoint
                    # locks. This is bounded local material, not an enrolled
                    # RESULT sender, authorization nonce, or release proof.
                    from knowledge_engine.occurrence_compatibility import pending_native_literal_proposals
                    from knowledge_engine.canonical_case_read import canonical_subject_sha256
                    machine = native._session._machine
                    stage_bytes = dict(records)
                    result = encode({
                        "schema":"KE_NATIVE_PENDING_RESULT_MATERIAL_V1",
                        "binding":binding["job_binding"],"attemptId":binding["attemptId"],
                        "leaseExpiresAt":binding["leaseExpiresAt"],
                        "workload":{"issuer":machine.issuer,
                            "subjectSha256":canonical_subject_sha256(machine.issuer,machine.subject),
                            "client":machine.client,"audience":machine.audience},
                        "custodySha256":custody,
                        "admissionSha256":stage_bytes["DISPATCH_ADMITTED"],
                        "checkpointSha256":stage_bytes["NATIVE_FINAL_PREPARED"],
                        "proposals":pending_native_literal_proposals(binding,pages,private),
                    })
                    # SQL50 already bounds proposals to 1 MiB. Allow only
                    # the existing bounded binding/metadata overhead.
                    if len(result) > 1048576 + 16384:
                        raise DurableHold("Native final custody withheld")
                # Recheck the current live packet/lease after every material
                # read; the resulting digest does not confer a new purpose.
                native.current("release")
                # External runtime proof follows the authenticated observe
                # and may outlast the lease or machine token. Recheck local
                # expiry immediately after that proof, without another I/O.
                native._session._now()
                return result
        except (WorkspaceError,DurableHold,ValueError,EvidenceError,OSError,TypeError,KeyError,AttributeError):
            raise DurableHold("Native final custody withheld") from None

    def resume_native_fixture(self):
        """Resume only an exact sealed Workspace final, never replay a parser."""
        from knowledge_engine.durable_extraction import DurableHold
        from knowledge_engine.occurrence_compatibility import NativeWorkspaceFixture
        if type(self._native_fixture) is not NativeWorkspaceFixture:
            return "withheld"
        key = self._native_key
        try:
            self._native_fixture.current("recovery")
            with self._transaction() as state:
                expected = state["revisions"].get(key)
                if expected is None:
                    return "withheld"
                final = expected.get("occurrence_final",{})
            if final.get("stage") == "FINAL_PREPARED":
                return self._commit_occurrence_final(key,expected)
            if final.get("stage") == "WORKSPACE_COMMITTED" and final.get("ack_pending") is True:
                return self._ack_occurrence_final(key,expected)
            # Already acknowledged is not another commit/ACK.
            return "withheld"
        except (WorkspaceError,DurableHold,ValueError,OSError):
            return "withheld"

    def _native_fixture_reviewer(self, subject):
        """Synthetic OWNER identity only; does not authorize real review."""
        from knowledge_engine.canonical_case_read import canonical_subject_sha256
        from knowledge_engine.occurrence_compatibility import NativeWorkspaceFixture
        native = self._native_fixture
        if (type(native) is not NativeWorkspaceFixture or type(subject) is not Principal or subject.role != ADMINISTRATOR
                or not _safe_string(subject.subject,256)
                or canonical_subject_sha256(self._reviewer_issuer,subject.subject)
                   != native.binding["job_binding"]["subjectSha256"]):
            raise WorkspaceError(403,"Native fixture reviewer withheld")
        native.current("inspect")

    def _native_review_projection(self, state, item):
        """Reconstruct immutable original review rows and exact audit sequence."""
        final = item.get("occurrence_final",{}) if item is not None else {}
        if final.get("stage") != "WORKSPACE_COMMITTED" or final.get("ack_pending") is not False:
            raise WorkspaceError(409,"Native provisional frame is withheld")
        bundle = final["private"]["bundle"]
        private, selected = self._validated_occurrence(bundle,[r["engine"] for r in bundle["rows"]],item)
        run = self._guarded_run_identity(self._native_key,item)
        projected = dict(self._occurrence_candidate_record(r,run) for r in selected)
        if (len(projected)!=len(selected) or private != final["private"]
                or canonical_sha256(projected) != final["candidate_sha256"]):
            raise WorkspaceError(409,"Native provisional frame changed")
        from knowledge_engine.canonical_case_read import canonical_subject_sha256
        expected_subject = self._native_fixture.binding["job_binding"]["subjectSha256"]
        for index,event in enumerate(state["audit"],1):
            if (type(event) is not dict or set(event) != {"sequence","at","subject","action","revision","target",
                    "reason","reviewer_issuer","reviewer_role"}
                    or type(event["sequence"]) is not int or event["sequence"] != index
                    or type(event["at"]) not in (int,float) or not math.isfinite(event["at"])
                    or event["revision"] != self._native_key or event["action"] not in ("edit","reject")
                    or event["reviewer_issuer"] != self._reviewer_issuer or event["reviewer_role"] != ADMINISTRATOR
                    or not _safe_string(event["subject"],256) or not _safe_string(event["reason"],1000)
                    or canonical_subject_sha256(self._reviewer_issuer,event["subject"]) != expected_subject):
                raise WorkspaceError(409,"Native fixture audit changed")
            target = event["target"]
            if type(target) is not dict or set(target) != {"candidate","version","target","display"} or target["target"] is not None:
                raise WorkspaceError(409,"Native fixture audit changed")
            candidate = projected.get(target["candidate"])
            if (candidate is None or candidate["status"] != "provisional"
                    or type(target["version"]) is not int or target["version"] != candidate["version"]+1
                    or target["version"] > _MAX_CANDIDATE_VERSION):
                raise WorkspaceError(409,"Native fixture audit changed")
            self._apply_review_edit_or_reject(candidate,event["action"],target["display"])
            candidate["version"] += 1
            if candidate["display"] != target["display"]:
                raise WorkspaceError(409,"Native fixture audit changed")
        if projected != item["candidates"]:
            raise WorkspaceError(409,"Native fixture review state changed")
        return projected

    def native_fixture_candidates(self, subject):
        """Private fixture-only current provisional/rejected review rows."""
        from knowledge_engine.durable_extraction import DurableHold
        try:
            self._native_fixture_reviewer(subject)
            with self._transaction() as state:
                item = state["revisions"].get(self._native_key)
                projected = self._native_review_projection(state,item)
                self._native_fixture_reviewer(subject)
                return list(projected.values())
        except (DurableHold,EvidenceError,OSError,ValueError,TypeError,KeyError):
            raise WorkspaceError(409,"Native fixture review withheld") from None

    def review_native_fixture(self, subject, candidate_id, action, version, reason, *, edits=None):
        """Existing versioned edit/reject and audit, never real approval/release."""
        from knowledge_engine.durable_extraction import DurableHold
        if action not in ("edit","reject"):
            raise WorkspaceError(409,"Native approval is not qualified")
        if not _safe_string(reason,1000) or type(version) is not int or not 1 <= version < _MAX_CANDIDATE_VERSION:
            raise WorkspaceError(422,"Invalid fixture review")
        try:
            self._native_fixture_reviewer(subject)
            with self._transaction() as state:
                item = state["revisions"].get(self._native_key)
                projected = self._native_review_projection(state,item)
                candidate = projected.get(candidate_id)
                if candidate is None or candidate["version"] != version or candidate["status"] != "provisional":
                    raise WorkspaceError(409,"Native fixture candidate changed")
                self._apply_review_edit_or_reject(candidate,action,edits)
                candidate["version"] += 1
                self._native_fixture.current("commit")
                item["candidates"] = projected
                self._record(state, subject.subject,action,self._native_key,
                    {"candidate":candidate_id,"version":candidate["version"],"target":None,"display":candidate["display"]},reason)
                _save(self._state,state)
                self._native_fixture.current("release")
                return candidate
        except (DurableHold,EvidenceError,OSError,ValueError,TypeError,KeyError):
            raise WorkspaceError(409,"Native fixture review withheld") from None

    def _commit_occurrence_final(self, key, expected):
        if not self._resolution_pending_matches(expected):
            return "withheld"
        block = expected["occurrence_final"]
        data = block["data"]
        if (expected.get("status") != "running" or expected.get("candidates") != {}
                or block.get("sha256") != canonical_sha256(data)):
            return "withheld"
        try:
            if not self._is_current(self._active(), key, expected):
                return "withheld"
            bundle = data["private"]["bundle"]
            private, selected = self._validated_occurrence(bundle,[r["engine"] for r in bundle["rows"]],expected)
            run_identity = self._guarded_run_identity(key, expected)
            projected = dict(self._occurrence_candidate_record(raw,run_identity) for raw in selected)
            if (private != data["private"] or projected != data["candidates"]
                    or (self._native_fixture is not None and len(projected) != len(selected))
                    or (expected.get("evidence_resolution_expected") == 2
                        and canonical_sha256(private) != canonical_sha256(data["private"]))):
                return "withheld"
            self._require_admission(expected, list(projected.values()), exact_spans=True)
        except (WorkspaceError, ValueError, EvidenceError, OSError, KeyError, TypeError):
            return "withheld"
        with self._transaction() as state:
            if state["revisions"].get(key) != expected:
                return "withheld"
            if self._case_gate is not None or self._native_fixture is not None:
                try:
                    self._require_case_item(expected)
                    if self._native_fixture is not None:
                        from knowledge_engine.durable_extraction import DurableHold
                        try:
                            self._native_fixture.current("commit")
                        except DurableHold:
                            raise WorkspaceError(409,"Native Workspace scope withheld") from None
                except WorkspaceError:
                    return "withheld"
            current = state["revisions"][key]
            current.update(status=data["status"], candidates=data["candidates"],
                           completed_at=self._clock(), engine_durations_ms=data["durations"])
            current["occurrence_final"] = {"stage":"WORKSPACE_COMMITTED","ack_pending":True,
                "sha256":block["sha256"], "private":data["private"],"candidate_sha256":canonical_sha256(projected)}
            if "evidence_resolution" in private:
                current["occurrence_final"]["evidence_resolution_sha256"] = canonical_sha256(private["evidence_resolution"])
            _save(self._state,state)
        return self._ack_occurrence_final(key,current)

    def _ack_occurrence_final(self, key, expected):
        if not self._resolution_pending_matches(expected):
            return "withheld"
        block = expected["occurrence_final"]
        try:
            if (not self._is_current(self._active(),key,expected)
                    or block.get("ack_pending") is not True
                    or canonical_sha256(expected["candidates"]) != block["candidate_sha256"]):
                return "withheld"
            bundle = block["private"]["bundle"]
            private,selected = self._validated_occurrence(bundle,[m["engine"] for m in bundle["rows"]],expected)
            run = self._guarded_run_identity(key, expected)
            candidates = dict(self._occurrence_candidate_record(r,run) for r in selected)
            if self._evidence_resolution is not None:
                metadata = private.get("evidence_resolution")
                if (metadata is None
                        or not self._evidence_locator_policy_matches(metadata.get("locator_policy"))
                        or block.get("evidence_resolution_sha256") != canonical_sha256(metadata)):
                    return "withheld"
            if (private != block["private"] or candidates != expected["candidates"]
                    or (self._native_fixture is not None and len(candidates) != len(selected))
                    or (expected.get("evidence_resolution_expected") == 2
                        and canonical_sha256(private) != canonical_sha256(block["private"]))):
                return "withheld"
            self._require_admission(expected,list(candidates.values()),exact_spans=True)
        except (WorkspaceError,ValueError,EvidenceError,OSError,KeyError,TypeError):
            return "withheld"
        with self._transaction() as state:
            if state["revisions"].get(key) != expected:
                return "withheld"
            if self._case_gate is not None or self._native_fixture is not None:
                try:
                    self._require_case_item(expected)
                    if self._native_fixture is not None:
                        from knowledge_engine.durable_extraction import DurableHold
                        try:
                            self._native_fixture.current("commit")
                        except DurableHold:
                            raise WorkspaceError(409,"Native Workspace scope withheld") from None
                except WorkspaceError:
                    return "withheld"
            state["revisions"][key]["occurrence_final"]["ack_pending"] = False
            _save(self._state,state)
        if self._native_fixture is not None:
            from knowledge_engine.durable_extraction import DurableHold
            try:
                self._native_fixture.current("release")
            except (DurableHold,ValueError,OSError):
                return "withheld"
        return expected["status"]

    def _poll(self):
        try:
            roster = self._scoped_roster()
            observed_at = self._clock()
        except WorkspaceError:
            return "withheld"
        except (EvidenceError, OSError):
            return "upstream_unavailable"
        if type(roster) is not list or len(roster) > 1000:
            return "roster_over_limit"
        guarded_pick, guarded_outcome = self._next_guarded_activation(roster) if self._guarded_admission else (None,None)
        with self._transaction() as state:
            # Discovery lock is process-wide; any preexisting running entry
            # therefore belonged to an interrupted process. Do not replay it.
            recovered = False
            for item in state["revisions"].values():
                if item["status"] == "running":
                    if not self._occurrence_compatibility and ("occurrence_final" in item or "occurrence_running" in item):
                        continue
                    item["status"] = "interrupted"
                    recovered = True
            if self._guarded_admission:
                if guarded_pick is None:
                    if recovered:
                        _save(self._state, state)
                    return guarded_outcome
                row, key, item = guarded_pick
                if self._case_gate is not None:
                    try:
                        self._require_case_item(item)
                    except WorkspaceError:
                        return "withheld"
                if key in state["revisions"]:
                    old = state["revisions"][key]
                    old_id = canonical_sha256([key,old.get("guarded_activation_lineage"),old.get("guarded_original_id")])
                    if old_id in state["retired_guarded"]:
                        raise WorkspaceError(409, "Evidence activation history is ambiguous")
                    state["retired_guarded"][old_id] = old
            else:
                row = next((r for r in roster if r.get("available") is True
                            and _revision_key(r["document_id"], r["revision_id"]) not in state["revisions"]), None)
                if row is None:
                    if recovered:
                        _save(self._state,state)
                    return "idle"
                key = _revision_key(row["document_id"], row["revision_id"])
                item = {k:row[k] for k in ("document_id","revision_id","source_sha256","snapshot_sha256")}
            item.update(status="running", candidates={}, discovered_at=observed_at, started_at=self._clock(),
                        completed_at=None, engine_durations_ms=None)
            if self._occurrence_compatibility and getattr(self._discover, "_experimental_checkpoint", None) is True:
                item["occurrence_running"] = 1
            if self._evidence_resolution is not None:
                item["evidence_resolution_expected"] = 2 if self._evidence_resolution.compact else 1
            state["revisions"][key] = item
            _save(self._state, state)
        return self._execute_poll(row,key,item)

    def _execute_poll(self,row,key,item):
        status, results, durations = "failed", {}, {}
        occurrence_private = None
        launched = perf_counter()
        try:
            run_identity = (self._guarded_run_identity(key,item) if self._guarded_admission
                            else hashlib.sha256(key.encode()).hexdigest())
            discovery_row = row
            if self._occurrence_compatibility:
                discovery_row = dict(row,guarded_activation_lineage=item["guarded_activation_lineage"],
                    guarded_original_id=item["guarded_original_id"])
            self._require_case_item(item)
            outcome = self._discover(discovery_row, self.directory / run_identity)
            if outcome["status"] not in ("complete", "incomplete"):
                raise ValueError("Unknown discovery status")
            measured = outcome.get("engine_durations_ms", {})
            if (type(measured) is not dict or not measured.keys() <= {"evidence_input","pass_a","pass_b","report"}
                    or any(type(v) not in (float,int) or v < 0 or not math.isfinite(v) for v in measured.values())):
                raise ValueError("Invalid engine durations")
            durations.update(measured)
            if len(outcome["candidates"]) > _MAX_REVISION_CANDIDATES:
                raise ValueError("Candidate capacity exceeded")
            candidate_input = outcome["candidates"]
            if self._occurrence_compatibility:
                occurrence_private,candidate_input = self._validated_occurrence(outcome["occurrence_bundle"],candidate_input,item)
                if outcome["status"] == "complete" and not any(g.get("stage") == "B" for g in outcome["occurrence_bundle"]["raw_provider_groups"]):
                    raise ValueError("A-only occurrence result must remain incomplete")
            for raw in candidate_input:
                cid = raw.get("candidate_id")
                if (type(cid) is not str or not _CANDIDATE.fullmatch(cid) or raw.get("document_id") != row["document_id"]
                        or raw.get("revision_id") != row["revision_id"]):
                    raise ValueError("Candidate revision mismatch")
                if self._guarded_admission:
                    cid = "cand-" + canonical_sha256([run_identity,cid])[:16]
                    if cid in results:
                        raise ValueError("Duplicate activation candidate identity")
                eligible = (
                    raw.get("anchor_status") == "exact_unique_text"
                    and raw.get("page_extraction_status") == "extracted_unverified"
                    and raw.get("validation_status") == "verified"
                    and not currency_unresolved(raw))
                record = {k: raw[k] for k in _PUBLIC if k in raw}
                record["fact_validation_status"] = "not_verified"
                if self._guarded_admission:
                    record["candidate_id"] = cid
                results[cid] = {"candidate_id": cid, "version": 1, "status": "provisional" if eligible else "unresolved",
                                "eligible": eligible, "evidence": record, "display": {}}
            if self._active().get(key) != (row["source_sha256"],row["snapshot_sha256"]):
                status, results = "superseded", {}
            else:
                status = outcome["status"]
        except (EvidenceError, OSError, ValueError, KeyError, ImportError):
            results = {}
            if self._occurrence_compatibility and item.get("occurrence_running") == 1:
                return "withheld"
        except Exception as exc:
            if self._occurrence_compatibility and item.get("occurrence_running") == 1:
                from knowledge_engine.durable_extraction import DurableHold
                # LangExtract wraps provider exceptions with an explicit cause.
                # Do not infer a hold from arbitrary errors or implicit context.
                cause = exc
                visited = set()
                while cause is not None and id(cause) not in visited and len(visited) < 12:
                    if isinstance(cause, DurableHold):
                        return "withheld"
                    visited.add(id(cause))
                    cause = cause.__cause__
            raise
        if self._occurrence_compatibility and status in ("complete","incomplete") and occurrence_private is not None:
            durations["total"] = round((perf_counter()-launched)*1000,3)
            data = {"private":occurrence_private,"candidates":results,"status":status,"durations":durations}
            with self._transaction() as state:
                if state["revisions"].get(key) != item:
                    return "withheld"
                expected = dict(item, occurrence_final={"stage":"FINAL_PREPARED",
                                "sha256":canonical_sha256(data),"data":data})
                state["revisions"][key] = expected
                _save(self._state,state)
            return self._commit_occurrence_final(key, expected)
        if self._guarded_admission:
            try:
                self._require_admission(item,[c for c in results.values() if c["eligible"] is True])
            except WorkspaceError:
                status,results = "withheld",{}
        with self._transaction() as state:
            durations["total"] = round((perf_counter()-launched)*1000,3)
            state["revisions"][key].update(status=status,candidates=results,
                completed_at=self._clock(),engine_durations_ms=durations)
            _save(self._state, state)
        return status


def validate_discovery_endpoint(model, model_url):
    """Validate the configured local model endpoint without creating or calling a provider."""
    from knowledge_engine.pipeline import validated_model_name, validated_model_url
    validated_model_name(model)
    model_url = validated_model_url(model_url)
    if not model_url.startswith(("http://127.0.0.1:", "http://[::1]:", "http://localhost:")):
        raise ValueError("Collaborative discovery requires an explicit local Ollama endpoint")
    return model_url


def engine_discovery(evidence, model, model_url, *, page_limit=64, text_limit=2*1024*1024,
                     timeout=COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS,
                     numeric_fidelity=False, canonical_anchor_recovery=False, extraction_completeness=False,
                     checkpoint_factory=None):
    """Existing guarded revision/anchor handling, with reviewed startup runtime only."""
    model_url = validate_discovery_endpoint(model, model_url)
    if (type(page_limit) is not int or not 1 <= page_limit <= 128
            or type(text_limit) is not int or not 0 < text_limit <= 2*1024*1024
            or type(timeout) is not int or not 1 <= timeout <= 300):
        raise ValueError("Invalid collaborative discovery bounds")
    def discover(row, path):
        if checkpoint_factory is None:
            return discover_body(row,path,None)
        with checkpoint_factory(row, path, discovery_timeout=timeout) as checkpoint:
            return discover_body(row,path,checkpoint)

    def discover_body(row, path, checkpoint):
        document, revision = row["document_id"], row["revision_id"]
        class PinnedInput:
            def read(self, did, rid):
                manifest, pages = evidence.read(did, rid, max_pages=page_limit)
                if any(manifest[k] != row[k] for k in ("source_sha256", "snapshot_sha256")):
                    raise EvidenceError("Scheduled revision no longer matches the published identity")
                if (len(pages) > page_limit
                        or sum(len(page["text"].encode("utf-8")) for page in pages) > text_limit):
                    raise EvidenceError("Scheduled revision exceeds collaborative inference limits")
                return manifest, pages
        durations = {}
        stage = perf_counter()
        if checkpoint is not None and (path/"document_manifest.json").exists():
            manifest = json.loads(_private_read(path/"document_manifest.json"))
            _,current_pages = PinnedInput().read(document,revision)
            pages = load_pages(path,manifest)
            if pages != [dict(p,document_id=document,revision_id=revision,
                              page_number=p["physical_page"],char_length=len(p["text"])) for p in current_pages]:
                raise EvidenceError("Checkpoint evidence changed")
        else:
            if checkpoint is not None and row.get("_occurrence_resume") is True:
                raise EvidenceError("Interrupted intake requires an exact committed evidence manifest")
            manifest = ingest_revision(PinnedInput(), document, revision, path)
            pages = load_pages(path, manifest)
        if checkpoint is not None:
            checkpoint.stage("EVIDENCE_BOUND",{"manifest":manifest,"page_sha256s":[p["text_sha256"] for p in pages]})
        durations["evidence_input"] = round((perf_counter()-stage)*1000,3)
        stats = []
        stage = perf_counter()
        a = run_pass_a(pages, path, model, model_url=model_url, timeout=timeout, stats=stats,
                       **({"completeness": True} if extraction_completeness else {}),
                       **({"checkpoint": checkpoint} if checkpoint is not None else {}))
        durations["pass_a"] = round((perf_counter()-stage)*1000,3)
        stage = perf_counter()
        b = run_pass_b(pages, a, path, model, model_url=model_url, timeout=timeout, stats=stats,
                       **({"checkpoint": checkpoint} if checkpoint is not None else {}))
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
        result = {"status": report["status"], "candidates": a+b, "engine_durations_ms": durations}
        if checkpoint is not None:
            from knowledge_engine.occurrence_compatibility import build_bundle
            groups = [dict(g,raw=g["raw"].decode("utf-8")) for g in checkpoint.raw_groups()]
            result["occurrence_bundle"] = build_bundle(checkpoint.binding_data,groups,a+b,pages)
        return result
    if checkpoint_factory is not None:
        discover._experimental_checkpoint = True
    return discover
