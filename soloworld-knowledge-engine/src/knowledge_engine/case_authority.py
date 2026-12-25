"""Default-off private-case job gate. A grant is not current authority."""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import UUID

from knowledge_engine.discovery_configuration import configured_discovery_timeout
from knowledge_engine.tls_trust import client_tls_context
from knowledge_engine.evidence_client import (
    EvidenceClient, _NoRedirect, _reject_constant, _unique_keys, canonical_sha256, _has_exact_authority,
)

SOURCE = ("document_id", "revision_id", "source_sha256", "snapshot_sha256",
          "guarded_original_id", "guarded_activation_lineage")
HEX = re.compile(r"[a-f0-9]{64}\Z")
TOKEN = re.compile(r"[A-Za-z0-9_.~-]{32,4096}\Z")
KEY = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")
FIELDS = {*SOURCE, "case_id", "issuer", "subject_sha256", "actor_id",
          "identity_epoch", "enrollment_revision", "roster_generation_sha256",
          "recovery_generation", "extraction_config_sha256"}
ROUTE = "/internal/ke/case-authority/v1/observe"
_PHASE = ContextVar("experimental_authority_phase", default="workspace")
_RAG_OPERATION = ContextVar("experimental_rag_operation", default="other")
_PHASES = {"workspace", "checkpoint_inspect", "checkpoint_commit",
           "checkpoint_release", "checkpoint_recovery", "startup"}


@contextmanager
def authority_phase(name):
    if name not in _PHASES:
        raise ValueError("Invalid authority measurement phase")
    token = _PHASE.set(name)
    try:
        yield
    finally:
        _PHASE.reset(token)


class AuthorityMetrics:
    """Bounded aggregate counters only: no tokens, source IDs, bodies or caching."""
    def __init__(self):
        self._lock = threading.Lock()
        self._rows = {}

    @contextmanager
    def measure(self, operation):
        try:
            before = time.monotonic_ns()
        except Exception:
            before = None
        success = False
        try:
            yield
            success = True
        finally:
            try:
                elapsed = time.monotonic_ns() - before if before is not None else None
                with self._lock:
                    key = (_PHASE.get(), operation)
                    row = self._rows.setdefault(key, {"calls": 0, "errors": 0, "elapsed_ns": 0, "max_ns": 0, "invalid_timings": 0})
                    row["calls"] += 1
                    row["errors"] += int(not success)
                    if elapsed is None or elapsed < 0:
                        row["invalid_timings"] += 1
                    else:
                        row["elapsed_ns"] += elapsed
                        row["max_ns"] = max(row["max_ns"], elapsed)
            except Exception:
                # Metrics must not suppress the original authority decision.
                pass

    def snapshot(self):
        with self._lock:
            return [{"phase": phase, "operation": op, **row}
                    for (phase, op), row in sorted(self._rows.items())]


class _MeasuredOpener:
    def __init__(self, delegate, metrics):
        self._delegate, self._metrics = delegate, metrics

    def open(self, *args, **kwargs):
        with self._metrics.measure("rag_" + _RAG_OPERATION.get() + "_wire_open"):
            return self._delegate.open(*args, **kwargs)


class MeasuredEvidenceClient(EvidenceClient):
    def __init__(self, origin, api_key, *, metrics, **kwargs):
        super().__init__(origin, api_key, **kwargs)
        self._metrics = metrics
        self._opener = _MeasuredOpener(self._opener, metrics)

    def _request(self, path, body=None):
        if path in ("/documents", "/reconcile", "/activation-state", "/search"):
            label = path[1:]
        elif path.startswith("/documents/"):
            label = "pages" if "/pages" in path else "manifest"
        else:
            label = "other"
        token = _RAG_OPERATION.set(label)
        try:
            with self._metrics.measure("rag_" + label + "_logical"):
                return super()._request(path, body)
        finally:
            _RAG_OPERATION.reset(token)


def _uuid(value):
    if type(value) is not str:
        return False
    try:
        parsed = UUID(value)
        return parsed.int != 0 and str(parsed) == value
    except ValueError:
        return False


def _scope(binding, issuer, config):
    if type(binding) is not dict or binding.keys() != FIELDS:
        raise ValueError("Invalid case job scope")
    for field in (*SOURCE, "subject_sha256", "roster_generation_sha256", "extraction_config_sha256"):
        if type(binding[field]) is not str or not HEX.fullmatch(binding[field]):
            raise ValueError("Invalid case job digest")
    for field in ("case_id", "actor_id", "identity_epoch", "recovery_generation"):
        if not _uuid(binding[field]):
            raise ValueError("Invalid case job identity")
    if (binding["issuer"] != issuer or binding["extraction_config_sha256"] != config
            or type(binding["enrollment_revision"]) is not int
            or not 0 < binding["enrollment_revision"] <= 2**63 - 1):
        raise ValueError("Case job scope/configuration mismatch")
    return dict(binding)


def configuration_digest(env, *, discovery_timeout=None):
    """Versioned canonical exact job configuration. No secret enters the binding.

    V1 used a literal 120 even for shorter configured calls, so no V1
    binding can prove its effective timeout. V2 admits no legacy fallback.
    """
    effective_timeout = configured_discovery_timeout(env)
    if discovery_timeout is not None and (
            type(discovery_timeout) is not int or discovery_timeout != effective_timeout):
        raise ValueError("Case discovery timeout does not match captured configuration")
    return canonical_sha256({
        "configuration_protocol": "KE_PRIVATE_CASE_EXTRACTION_CONFIG_V2",
        "model": env["KE_LOCAL_MODEL"],
        "model_origin": env["KE_LOCAL_MODEL_URL"],
        "source_origin": env["RAG_EVIDENCE_ORIGIN"],
        "issuer": env["KE_OIDC_ISSUER"],
        "human_client": env["KE_OIDC_HUMAN_CLIENT_ID"],
        "model_manifest_sha256": env["KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256"],
        "parser_sha256": env["KE_EXPERIMENTAL_PARSER_SHA256"],
        "numeric_fidelity": env.get("KE_NUMERIC_EVIDENCE_FIDELITY") == "1",
        "canonical_anchor_recovery": env.get("KE_CANONICAL_ANCHOR_RECOVERY") == "1",
        "extraction_completeness": env.get("KE_EXTRACTION_COMPLETENESS") == "1",
        "page_limit": 64, "text_limit": 2 * 1024 * 1024, "timeout": effective_timeout,
        "langextract": "1.7.2", "scope": "private-case",
    })


def _read_private_file(path, maximum):
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Invalid private case configuration path")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or before.st_mode & 0o077 or before.st_nlink != 1
                or not 0 < before.st_size <= maximum):
            raise ValueError("Invalid private case configuration custody")
        raw = os.read(fd, maximum + 1)
        after = os.fstat(fd)
        if (len(raw) != before.st_size or
                (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)):
            raise ValueError("Case configuration changed on read")
        return raw
    finally:
        os.close(fd)


class CaseAuthorityDenied(ValueError):
    """An exact authenticated service denial, distinct from transport/configuration failure."""


class CaseAuthorityGate:
    """Validate exact job identity; obtain a fresh authenticated proof each time."""
    def __init__(self, binding, issuer, config, origin, machine_key, job_token, ssl_context,
                 *, metrics=None, _opener=None):
        self._binding = _scope(binding, issuer, config)
        # Check raw characters before urlsplit can remove whitespace, controls
        # or empty query/fragment delimiters from a credential-bearing origin.
        if type(origin) is not str or not origin or any(
                c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 or c in "?#\\"
                for c in origin):
            raise ValueError("Invalid case authority origin")
        try:
            endpoint = urlsplit(origin)
            port = endpoint.port
        except (TypeError, ValueError):
            raise ValueError("Invalid case authority origin") from None
        if (endpoint.scheme != "https" or not _has_exact_authority(endpoint)
                or endpoint.hostname not in ("localhost", "127.0.0.1", "::1")
                or port is None or not 1024 <= port <= 65535
                or endpoint.username is not None or endpoint.password is not None
                or endpoint.path not in ("", "/") or endpoint.query or endpoint.fragment):
            raise ValueError("Exact isolated HTTPS case authority required")
        if (type(machine_key) is not str or not KEY.fullmatch(machine_key)
                or type(job_token) is not str or not TOKEN.fullmatch(job_token)
                or machine_key == job_token):
            raise ValueError("Missing distinct case authority credentials")
        self._url = origin.rstrip("/") + ROUTE
        self._key, self._job_token = machine_key, job_token
        self._metrics = metrics or AuthorityMetrics()
        self._opener = _opener or build_opener(ProxyHandler({}), _NoRedirect(),
                                              HTTPSHandler(context=ssl_context))

    @property
    def binding(self):
        return dict(self._binding)

    def filter_row(self, row):
        return type(row) is dict and all(row.get(k) == self._binding[k] for k in SOURCE[:4])

    def require_item(self, item):
        if type(item) is not dict or any(item.get(k) != self._binding[k] for k in SOURCE):
            raise ValueError("Case job source withheld")
        self.observe()

    def require_principal(self, principal):
        subject = getattr(principal, "subject", None)
        if type(subject) is not str or hashlib.sha256(subject.encode("utf-8")).hexdigest() != self._binding["subject_sha256"]:
            raise ValueError("Case job requester withheld")
        self.observe()

    def observe(self):
        nonce = secrets.token_hex(32)
        body = {"binding": self.binding, "nonce": nonce}
        req = Request(self._url,
            data=json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            headers={"Accept": "application/json", "Content-Type": "application/json",
                     "X-API-Key": self._key, "X-KE-Case-Job": self._job_token}, method="POST")
        try:
            with self._metrics.measure("case_observe"):
                with self._opener.open(req, timeout=4.0) as r:
                    if (r.status != 200 or r.geturl() != self._url
                            or r.headers.get_content_type() != "application/json"
                            or r.headers.get("Content-Encoding", "identity").lower() != "identity"
                            or "no-store" not in [v.strip().lower() for v in r.headers.get("Cache-Control", "").split(",")]):
                        raise ValueError("Case proof HTTP contract withheld")
                    raw = r.read(16385)
                if len(raw) > 16384:
                    raise ValueError("Case proof oversized")
                value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                                   parse_constant=_reject_constant)
                if (type(value) is not dict or value.keys() != {"binding", "nonce", "authorized"}
                        or value["authorized"] is not True or value["nonce"] != nonce
                        or _scope(value["binding"], self._binding["issuer"],
                                  self._binding["extraction_config_sha256"]) != self._binding):
                    raise ValueError("Current case proof withheld")
        except HTTPError as exc:
            denied = False
            try:
                if (exc.code == 403 and exc.geturl() == self._url
                        and exc.headers.get_content_type() == "application/json"
                        and "no-store" in [v.strip().lower() for v in exc.headers.get("Cache-Control", "").split(",")]):
                    raw = exc.read(1025)
                    denied = len(raw) <= 1024 and json.loads(raw.decode("utf-8"),
                        object_pairs_hook=_unique_keys,parse_constant=_reject_constant) == {"state":"withheld"}
            except (OSError, ValueError, UnicodeError):
                pass
            finally:
                exc.close()
            if denied:
                raise CaseAuthorityDenied("Current case authority expressly withheld") from None
            raise ValueError("Current case authority withheld") from None
        except (OSError, URLError, TimeoutError, UnicodeError, ValueError, RecursionError):
            raise ValueError("Current case authority withheld") from None


def case_configuration(env, checkpoint_directory, metrics=None, *, discovery_timeout=None):
    scope = env.get("KE_EXPERIMENTAL_EXTRACTION_SCOPE", "shared")
    if scope not in ("shared", "private-case"):
        raise ValueError("Unknown extraction scope")
    if scope == "shared":
        if any(k.startswith("KE_EXPERIMENTAL_CASE_") for k in env):
            raise ValueError("Private case configuration cannot fall back to shared")
        return None
    if checkpoint_directory is None:
        raise ValueError("Private extraction requires the durable experimental flag")
    if type(discovery_timeout) is not int:
        raise ValueError("Private case requires a captured discovery timeout")
    config = configuration_digest(env, discovery_timeout=discovery_timeout)
    raw = _read_private_file(checkpoint_directory.parent / "case-job-binding.json", 16384)
    binding = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
    ca = _read_private_file(Path(env["KE_EXPERIMENTAL_CASE_CA"]), 65536)
    if hashlib.sha256(ca).hexdigest() != env["KE_EXPERIMENTAL_CASE_CA_SHA256"]:
        raise ValueError("Case authority CA identity mismatch")
    context = client_tls_context(pinned_ca=ca.decode("ascii"))
    key = env["KE_EXPERIMENTAL_CASE_AUTHORITY_KEY"]
    if key in (env["RAG_EVIDENCE_API_KEY"], env["KE_OIDC_CLIENT_SECRET"],
               env.get("KE_GUARDED_LIFECYCLE_API_KEY")):
        raise ValueError("Distinct case proof machine credential required")
    gate = CaseAuthorityGate(binding, env["KE_OIDC_ISSUER"], config,
                             env["KE_EXPERIMENTAL_CASE_AUTHORITY_ORIGIN"], key,
                             env["KE_EXPERIMENTAL_CASE_JOB_TOKEN"], context, metrics=metrics)
    with authority_phase("startup"):
        gate.observe()
    return gate


def write_metrics(directory, metrics):
    """Private bounded shutdown receipt; observer failure cannot mask app failure."""
    try:
        name = "authority-metrics-" + str(os.getpid()) + "-" + secrets.token_hex(8) + ".json"
        raw = json.dumps({"aggregates": metrics.snapshot(), "nested_timings": True,
                          "scope": "logical calls include nested RAG wire-open times; wire open counts actual attempts, no credentials"}, sort_keys=True).encode("utf-8")
        root = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(root)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                return
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=root)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.fsync(root)
        finally:
            os.close(root)
    except (OSError, ValueError, TypeError):
        # Observational only. Never convert a failed authority decision into success.
        return
