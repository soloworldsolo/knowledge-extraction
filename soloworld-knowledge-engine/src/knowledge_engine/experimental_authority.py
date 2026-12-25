"""Opt-in, disposable-only extraction guards; RAG proof is an observation."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat

PERMIT = b"ke-disposable-v1\n"
HASH = re.compile(r"[0-9a-f]{64}\Z")


def configuration(env, guarded):
    value = env.get("KE_EXPERIMENTAL_DURABLE_EXTRACTION", "0")
    if value not in ("0", "1"):
        raise ValueError("Invalid experimental extraction flag")
    if value == "0":
        return None
    if not guarded:
        raise ValueError("Experimental extraction requires guarded admission")
    root = Path(env["KE_EXPERIMENTAL_DURABLE_ROOT"])
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise ValueError("Experimental root must be an existing canonical path")
    ws = Path(env["KE_WORKSPACE"])
    if ws != root / "workspace":
        raise ValueError("Workspace must be explicitly owned by disposable root")
    mode = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    rootfd = os.open(root, mode)
    try:
        _private(os.fstat(rootfd), stat.S_ISDIR)
        for name in ("workspace", "checkpoints"):
            fd = os.open(name, mode, dir_fd=rootfd)
            try:
                _private(os.fstat(fd), stat.S_ISDIR)
            finally:
                os.close(fd)
        fd = os.open(".ke-experimental-disposable", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=rootfd)
        try:
            status = os.fstat(fd)
            _private(status, stat.S_ISREG)
            if status.st_nlink != 1 or status.st_size != len(PERMIT) or os.read(fd, len(PERMIT)+1) != PERMIT:
                raise ValueError("Invalid disposable permit")
        finally:
            os.close(fd)
    finally:
        os.close(rootfd)
    return root / "checkpoints"


def _private(status, kind):
    if not kind(status.st_mode) or status.st_uid != os.getuid() or status.st_mode & 0o077:
        raise ValueError("Invalid private disposable custody")


def observe(workspace, item, candidates=(), *, exact_spans=False):
    """Observe current exact RAG source authority using stock guarded Workspace.

    Incarnation is the opaque activation lineage, not a locally invented
    generation counter. Source service scope comes from EvidenceClient's
    credential, NOT a human or case grant. No lease/consumable permit is issued.
    """
    if workspace._guarded_admission is not True or type(item) is not dict:
        raise ValueError("Missing guarded source authority")
    for key in ("document_id", "revision_id", "source_sha256", "snapshot_sha256",
                "guarded_original_id", "guarded_activation_lineage"):
        value = item.get(key)
        if type(value) is not str or not HASH.fullmatch(value):
            raise ValueError("Incomplete guarded source binding")
    token = workspace._require_admission(item, candidates, exact_spans=exact_spans)
    if token != item["guarded_activation_lineage"]:
        raise ValueError("Current activation not observed")


def checkpoint_factory(directory, env, workspace, *, case_gate=None, discovery_timeout=None):
    """Bind checkpoint scope to explicit externally verified runtime pins."""
    from knowledge_engine.durable_extraction import DurableExtraction, DurableHold
    from knowledge_engine.evidence_client import canonical_sha256
    from knowledge_engine.collaborative import WorkspaceError
    from knowledge_engine.case_authority import authority_phase, configuration_digest

    case_binding = case_gate.binding if case_gate is not None else None
    captured_timeout = discovery_timeout
    if case_binding is not None:
        if type(captured_timeout) is not int:
            raise ValueError("Private case requires a captured discovery timeout")
        if configuration_digest(env, discovery_timeout=captured_timeout) != case_binding["extraction_config_sha256"]:
            raise ValueError("Case checkpoint configuration mismatch")

    names = ("model_manifest_sha256", "parser_sha256")
    pins = {name: env["KE_EXPERIMENTAL_" + name.upper()] for name in names}
    if not all(HASH.fullmatch(v) for v in pins.values()):
        raise ValueError("An externally verified model and parser digest are required")
    parser = Path(__file__).with_name("pipeline.py")
    if hashlib.sha256(parser.read_bytes()).hexdigest() != pins["parser_sha256"]:
        raise ValueError("Experimental pipeline parser digest mismatch")
    runtime = {**pins, "model": env["KE_LOCAL_MODEL"], "model_origin": env["KE_LOCAL_MODEL_URL"],
               "source_origin": env["RAG_EVIDENCE_ORIGIN"], "issuer": env["KE_OIDC_ISSUER"],
               "human_client": env["KE_OIDC_HUMAN_CLIENT_ID"]}
    identity_fields = ("document_id", "revision_id", "source_sha256", "snapshot_sha256",
                       "guarded_original_id", "guarded_activation_lineage")

    def build(row, _path, *, discovery_timeout=None):
        if case_binding is not None and (type(discovery_timeout) is not int
                or discovery_timeout != captured_timeout):
            raise DurableHold("Case checkpoint discovery timeout mismatch")
        item = {k: row.get(k) for k in identity_fields}
        if any(type(v) is not str or not HASH.fullmatch(v) for v in item.values()):
            raise DurableHold("Missing exact guarded checkpoint identity")

        def check(phase):
            if phase not in ("inspect", "commit", "release", "recovery"):
                raise DurableHold("Invalid checkpoint phase")
            try:
                if configuration(env, True) != directory:
                    raise ValueError("Disposable configuration changed")
                ws = workspace()
                if case_binding is not None and (ws._case_gate is not case_gate
                        or case_gate.binding != case_binding
                        or configuration_digest(env, discovery_timeout=captured_timeout)
                           != case_binding["extraction_config_sha256"]):
                    raise ValueError("Case checkpoint binding changed")
                with authority_phase("checkpoint_" + phase):
                    observe(ws, item)
            except (KeyError, OSError, ValueError, WorkspaceError):
                raise DurableHold("Current checkpoint source authority withheld") from None

        binding = {**item, **runtime}
        if case_binding is not None:
            if any(case_binding[k] != item[k] for k in identity_fields):
                raise DurableHold("Case checkpoint source mismatch")
            binding["private_case"] = case_binding
        return DurableExtraction(directory / canonical_sha256(binding), binding, check)
    return build


_COMPACT_FLAG = "KE_EXPERIMENTAL_COMPACT_EVIDENCE_RESOLUTION"
_COMPACT_SHA256 = "f7081bd1471c961ce12bf4b6a725cab6b3a0b86398103ee8ad3abcd845b0a3d1"


class EvidenceResolutionConfiguration:
    """Owner-private, explicitly versioned disposable configuration only."""

    def __init__(self, env, checkpoints, compact=False):
        self._compact = compact
        self._env = env
        self._checkpoints = checkpoints
        self.workspace = Path(env["KE_WORKSPACE"])
        self._resolver = Path(__file__).with_name("evidence_resolution.py")
        self.resolver_sha256 = hashlib.sha256(self._resolver.read_bytes()).hexdigest()
        self._policy_pin = env.get("KE_EXPERIMENTAL_EVIDENCE_RESOLUTION_POLICY_SHA256")
        if self._policy_pin is not None and not HASH.fullmatch(self._policy_pin):
            raise ValueError("Invalid reviewed context policy digest")
        self.policy()

    @property
    def compact(self):
        return self._compact

    def compact_module(self):
        path = Path(__file__).with_name("evidence_resolution_compact.py")
        if not self._compact or hashlib.sha256(path.read_bytes()).hexdigest() != _COMPACT_SHA256:
            raise ValueError("Experimental compact evidence resolution codec unavailable")
        from knowledge_engine import evidence_resolution_compact
        if Path(evidence_resolution_compact.__file__) != path:
            raise ValueError("Experimental compact evidence resolution module changed")
        return evidence_resolution_compact, _COMPACT_SHA256

    def policy(self):
        if (self._env.get("KE_EXPERIMENTAL_EVIDENCE_RESOLUTION") != "1"
                or self._env.get(_COMPACT_FLAG, "0") != ("1" if self._compact else "0")
                or configuration(self._env, True) != self._checkpoints
                or Path(self._env["KE_WORKSPACE"]) != self.workspace
                or self._env.get("KE_EXPERIMENTAL_EVIDENCE_RESOLUTION_POLICY_SHA256") != self._policy_pin
                or hashlib.sha256(self._resolver.read_bytes()).hexdigest() != self.resolver_sha256):
            raise ValueError("Evidence resolution configuration changed")
        if self._compact:
            self.compact_module()
        if self._policy_pin is None:
            return None
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        mode = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        parent = os.open(self.workspace.parent,mode)
        try:
            _private(os.fstat(parent),stat.S_ISDIR)
            workspace = os.open(self.workspace.name,mode,dir_fd=parent)
            try:
                current = os.fstat(workspace)
                _private(current,stat.S_ISDIR)
                with os.fdopen(os.open(".ke-evidence-resolution-policy.json",flags,dir_fd=workspace),"rb") as stream:
                    info = os.fstat(stream.fileno())
                    _private(info,stat.S_ISREG)
                    if info.st_nlink != 1 or not 1 <= info.st_size <= 256 * 1024:
                        raise ValueError("Invalid reviewed context policy custody")
                    data = stream.read(256 * 1024 + 1)
                    after = os.fstat(stream.fileno())
                    path_info = os.stat(".ke-evidence-resolution-policy.json",dir_fd=workspace,follow_symlinks=False)
                    if (not os.path.samestat(info,after) or not os.path.samestat(info,path_info)
                            or after.st_mtime_ns != info.st_mtime_ns or after.st_size != info.st_size
                            or after.st_nlink != 1):
                        raise ValueError("Reviewed context policy changed")
                if (not os.path.samestat(current,os.stat(self.workspace,follow_symlinks=False))
                        or not os.path.samestat(os.fstat(parent),os.stat(self.workspace.parent,follow_symlinks=False))):
                    raise ValueError("Reviewed context policy directory changed")
            finally:
                os.close(workspace)
        finally:
            os.close(parent)
        if len(data) != info.st_size or hashlib.sha256(data).hexdigest() != self._policy_pin:
            raise ValueError("Reviewed context policy digest mismatch")

        def unique(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError("Duplicate context policy member")
            return result

        def reject(_):
            raise ValueError("Invalid reviewed context policy literal")

        policy = json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject)
        if type(policy) is not dict:
            raise ValueError("Invalid reviewed context policy")
        return policy


def resolution_configuration(env, guarded):
    value = env.get("KE_EXPERIMENTAL_EVIDENCE_RESOLUTION", "0")
    if value not in ("0", "1"):
        raise ValueError("Invalid experimental evidence resolution flag")
    compact = env.get(_COMPACT_FLAG, "0")
    if compact not in ("0", "1") or (compact == "1" and value == "0"):
        raise ValueError("Invalid experimental compact evidence resolution flag")
    if value == "0":
        return None
    checkpoints = configuration(env, guarded)
    if checkpoints is None:
        raise ValueError("Experimental evidence resolution requires durable extraction")
    return EvidenceResolutionConfiguration(env, checkpoints, compact=compact == "1")
