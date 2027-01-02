"""Default-off private guarded extraction receipts; not an evidence authority."""
import base64
import fcntl
import hashlib
import json
import os
import stat
from importlib.metadata import version
from pathlib import Path

def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()

def _digest(value):
    return hashlib.sha256(value).hexdigest()

class DurableHold(RuntimeError):
    pass

class DurableExtraction:
    """Requires private directory custody and authoritative reconcile on each operation."""
    def __init__(self, directory: Path, binding: dict, reconcile, *, provider_current=None):
        from knowledge_engine.native_extraction_configuration import checkpoint_native_config, checkpoint_literal_config
        self._native_config = checkpoint_native_config(binding)
        self._literal_config = checkpoint_literal_config(binding)
        if provider_current is not None and (self._native_config is None or not callable(provider_current)):
            raise DurableHold("Native provider owner proof required")
        self._provider_current = provider_current
        self.directory = Path(directory)
        self._binding_bytes = _encode(binding)
        self.binding = _digest(self._binding_bytes)
        self.reconcile = reconcile
        self.fd = None
        self._groups = []

    @property
    def binding_data(self):
        return json.loads(self._binding_bytes)

    def __enter__(self):
        self.reconcile("inspect")
        self.directory.mkdir(mode=0o700, exist_ok=True)
        self.fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.lock = None
        try:
            info = os.fstat(self.fd)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise DurableHold("checkpoint custody unavailable")
            self.lock = os.open("lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=self.fd)
            self._check_file(os.fstat(self.lock))
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.stage("BINDING", {"binding": self.binding, "schema": 1})
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self.lock is not None:
            os.close(self.lock)
        if self.fd is not None:
            os.close(self.fd)
        self.fd = self.lock = None

    @staticmethod
    def _check_file(info):
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
            raise DurableHold("checkpoint file custody unavailable")

    def _read(self, filename):
        self.reconcile("recovery")
        if self.fd is None:
            raise DurableHold("checkpoint session unavailable")
        try:
            fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            self._check_file(info)
            if info.st_size > 32 * 1024 * 1024:
                raise DurableHold("checkpoint size exceeded")
            result = stream.read(32 * 1024 * 1024 + 1)
            current = os.stat(filename, dir_fd=self.fd, follow_symlinks=False)
            after = os.fstat(stream.fileno())
            if (after.st_ino, after.st_dev, after.st_mtime_ns, after.st_size, after.st_nlink) != (info.st_ino, info.st_dev, info.st_mtime_ns, info.st_size, info.st_nlink) or (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino) or len(result) != info.st_size:
                raise DurableHold("checkpoint length mismatch")
        self.reconcile("release")
        return result

    def _put(self, filename, content):
        if len(content) > 32 * 1024 * 1024:
            raise DurableHold("checkpoint size exceeded")
        old = self._read(filename)
        if old is not None:
            if old != content:
                raise DurableHold("checkpoint content mismatch")
            # Revalidate even for exact immutable retry.
            self.reconcile("release")
            return
        tmp = ".write-" + os.urandom(16).hex()
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self.fd)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            self.reconcile("commit")
            self._assert_custody()
            os.link(tmp, filename, src_dir_fd=self.fd, dst_dir_fd=self.fd, follow_symlinks=False)
            os.unlink(tmp, dir_fd=self.fd)
            os.fsync(self.fd)
        finally:
            try:
                os.unlink(tmp, dir_fd=self.fd)
            except FileNotFoundError:
                pass
        self.reconcile("release")

    def _assert_custody(self):
        def identity(stat_):
            return stat_.st_dev, stat_.st_ino
        directory = self.directory.stat(follow_symlinks=False)
        lock = os.stat("lock", dir_fd=self.fd, follow_symlinks=False)
        if identity(directory) != identity(os.fstat(self.fd)) or identity(lock) != identity(os.fstat(self.lock)):
            raise DurableHold("checkpoint directory or lock changed")
        self._check_file(lock)

    @staticmethod
    def _predecessor(name):
        if name.startswith("B_INPUT_PLAN/"):
            return "B_INPUT_PLAN"
        return {"EVIDENCE_BOUND":"BINDING", "DISPATCH_ADMITTED":"EVIDENCE_BOUND", "LITERAL_FINAL_PREPARED":"DISPATCH_ADMITTED", "INPUT_BOUND":"BINDING", "PARSED_GROUPED":"INPUT_BOUND",
                "ORDERED_A_COMMITTED":"PARSED_GROUPED", "B_INPUT_PLAN":"ORDERED_A_COMMITTED",
                "B_OUTPUTS":"B_INPUT_PLAN", "NATIVE_FINAL_PREPARED":"B_OUTPUTS"}.get(name)

    def require_stage(self, name):
        raw = self._read("stage-" + _digest(name.encode()))
        if raw is None:
            raise DurableHold("checkpoint predecessor missing")
        data = json.loads(raw)
        predecessor = self._predecessor(name)
        previous = self.require_stage(predecessor) if predecessor is not None else None
        if (data["binding"] != self.binding or data["name"] != name or data.get("predecessor") != previous
                or data["sha256"] != _digest(_encode(data["payload"])) or _encode(data) != raw):
            raise DurableHold("checkpoint predecessor mismatch")
        return data["sha256"]

    def stage(self, name, payload):
        literal_stages = {"BINDING","EVIDENCE_BOUND","DISPATCH_ADMITTED","LITERAL_FINAL_PREPARED"}
        if (self._literal_config is not None and name not in literal_stages
                or self._literal_config is None and name == "LITERAL_FINAL_PREPARED"):
            raise DurableHold("Literal checkpoint mode mismatch")
        predecessor = self._predecessor(name)
        previous = self.require_stage(predecessor) if predecessor is not None else None
        filename = "stage-" + _digest(name.encode())
        encoded = _encode(payload)
        self._put(filename, _encode({"binding": self.binding, "name": name, "sha256": _digest(encoded), "predecessor": previous, "payload": payload}))

    def _native_final_records(self):
        """Read exact ordered original stage bytes under the active native lock."""
        if self.fd is None or self._native_config is None or self._provider_current is None:
            raise DurableHold("Native checkpoint scope withheld")
        self._assert_custody()
        records, payloads, hashes = [], {}, {}

        def read(name):
            raw = self._read("stage-" + _digest(name.encode()))
            if raw is None:
                raise DurableHold("Native checkpoint record missing")
            data = json.loads(raw)
            predecessor = self._predecessor(name)
            if (type(data) is not dict or set(data) != {"binding","name","sha256","predecessor","payload"}
                    or data["binding"] != self.binding or data["name"] != name
                    or (predecessor is not None and predecessor not in hashes)
                    or data["predecessor"] != hashes.get(predecessor)
                    or data["sha256"] != _digest(_encode(data["payload"])) or _encode(data) != raw):
                raise DurableHold("Native checkpoint record mismatch")
            hashes[name] = data["sha256"]
            payloads[name] = data["payload"]
            records.append([name,_digest(raw)])

        for name in ("BINDING","EVIDENCE_BOUND","DISPATCH_ADMITTED","INPUT_BOUND",
                     "PARSED_GROUPED","ORDERED_A_COMMITTED","B_INPUT_PLAN"):
            read(name)
        plan = payloads["B_INPUT_PLAN"]
        if (type(plan) is not list or not 1 <= len(plan) <= 32
                or any(type(row) is not dict or type(row.get("page")) is not int
                       or type(row.get("chosen")) is not list for row in plan)
                or [r["page"] for r in plan] != list(range(1,len(plan)+1))):
            raise DurableHold("Native checkpoint plan mismatch")
        for row in plan:
            if row["chosen"]:
                read(f"B_INPUT_PLAN/{row['page']}")
        for name in ("B_OUTPUTS","NATIVE_FINAL_PREPARED"):
            read(name)
        if {name for name in os.listdir(self.fd) if name.startswith("stage-")} != {
                "stage-"+_digest(name.encode()) for name in hashes}:
            raise DurableHold("Unexpected native checkpoint records")
        self._assert_custody()
        return records,payloads

    def literal_final_records(self):
        if self.fd is None or self._literal_config is None or self._groups:
            raise DurableHold("Literal checkpoint scope withheld")
        self._assert_custody()
        records, payloads, hashes = [], {}, {}
        for name in ("BINDING","EVIDENCE_BOUND","DISPATCH_ADMITTED","LITERAL_FINAL_PREPARED"):
            digest = self.require_stage(name)
            raw = self._read("stage-" + _digest(name.encode()))
            value = json.loads(raw)
            if (set(value) != {"binding","name","sha256","predecessor","payload"}
                    or value["binding"] != self.binding or value["name"] != name
                    or value["predecessor"] != hashes.get(self._predecessor(name))
                    or value["sha256"] != digest or digest != _digest(_encode(value["payload"]))
                    or _encode(value) != raw):
                raise DurableHold("Literal checkpoint record mismatch")
            records.append([name,_digest(raw)])
            payloads[name] = value["payload"]
            hashes[name] = digest
        if {name for name in os.listdir(self.fd) if name.startswith("stage-")} != {
                "stage-"+_digest(name.encode()) for name in hashes}:
            raise DurableHold("Unexpected literal checkpoint records")
        self._assert_custody()
        return records,payloads

    def raw_groups(self):
        return [dict(group) for group in self._groups]

    def extract(self, lx, scope, **kwargs):
        if self._literal_config is not None:
            raise DurableHold("Provider forbidden for literal-only checkpoint")
        # Instantiate per invocation: never swap global provider transport.
        if version("langextract") != "1.7.2":
            raise DurableHold("unsupported provider contract")
        from knowledge_engine.ollama_transport import create_scoped_ollama
        if self._native_config is not None:
            from knowledge_engine.native_extraction_configuration import apply_native_stock_options
            apply_native_stock_options(self._native_config, scope, kwargs)
        params = dict(kwargs.pop("language_model_params"))
        params["temperature"] = kwargs.pop("temperature")
        params["max_workers"] = kwargs["max_workers"]
        self.require_stage("INPUT_BOUND" if scope[0]=="A" else f"B_INPUT_PLAN/{scope[1]}")
        model = create_scoped_ollama(kwargs.pop("model_id"), kwargs.pop("model_url"),
                                     params=params, examples=kwargs["examples"])
        model._requests = _Transport(self, scope, model._requests)
        kwargs["model"] = model
        # Factory already performed stock example-driven schema setup.
        kwargs["use_schema_constraints"] = False
        return lx.extract(**kwargs)

class _RecoveredResponse:
    status_code = 200
    encoding = "utf-8"
    def __init__(self, content):
        self.content = content
    def json(self):
        return json.loads(self.content.decode("utf-8"))

class _Transport:
    def __init__(self, checkpoint, scope, upstream):
        self.owner, self.scope, self.upstream = checkpoint, scope, upstream
        self.ordinal = 0

    def __getattr__(self, name):
        return getattr(self.upstream, name)

    def _validate_terminal(self, body, expected_model):
        def unique_pairs(pairs):
            obj = {}
            for key, value in pairs:
                if key in obj:
                    raise ValueError("duplicate member")
                obj[key] = value
            return obj

        def invalid_constant(value):
            raise ValueError("invalid JSON constant")

        try:
            decoded = json.loads(body.decode("utf-8"), object_pairs_hook=unique_pairs,
                                 parse_constant=invalid_constant)
            if not isinstance(decoded, dict) or decoded.get("done") is not True:
                raise ValueError("not terminal")
            if self.owner._native_config is not None and decoded.get("done_reason") != "stop":
                raise ValueError("native terminal reason withheld")
            if expected_model is not None and decoded.get("model") != expected_model:
                raise ValueError("model mismatch")
            message = decoded.get("message")
            text = (message.get("content") if isinstance(message, dict)
                    else decoded.get("response"))
            if not isinstance(text, str):
                raise ValueError("missing response text")
        except (ValueError, RecursionError) as exc:
            raise DurableHold("provider terminal response invalid") from exc

    def post(self, url, *, headers, json, timeout):
        import json as decoder
        self.ordinal += 1
        owner = self.owner
        expected_model = owner.binding_data.get("model")
        if owner._native_config is not None:
            from knowledge_engine.native_extraction_configuration import require_native_provider_request
            require_native_provider_request(owner._native_config, self.scope, url, json, timeout)
        if expected_model is not None and (not isinstance(expected_model, str) or not expected_model or json.get("model") != expected_model):
            raise DurableHold("provider request model mismatch")
        # The pinned provider uses max_workers=1. Do not persist headers/tokens.
        call = _encode({"binding": owner.binding, "scope": self.scope, "ordinal": self.ordinal,
                        "request_sha256": _digest(_encode({"url": url, "payload": json, "timeout": timeout}))})
        prefix = "call-" + _digest(_encode([self.scope, self.ordinal]))
        intent, raw = prefix + "-intent", prefix + "-raw"
        prior = owner._read(intent)
        result = owner._read(raw)
        if prior is not None:
            if prior != call or result is None:
                raise DurableHold("uncertain or incompatible provider operation")
            stored = decoder.loads(result)
            body = base64.b64decode(stored["response"], validate=True)
            if stored["call"] != _digest(call) or stored["sha256"] != _digest(body) or _encode(stored) != result:
                raise DurableHold("provider receipt mismatch")
            self._validate_terminal(body, expected_model)
            owner.reconcile("release")
            self._group(body)
            return _RecoveredResponse(body)
        if result is not None:
            raise DurableHold("provider response without intent")
        owner._put(intent, call)
        owner.reconcile("commit")
        # The admitted worker supplies a separately enrolled current model
        # owner witness immediately before any new provider transmission.
        if owner._provider_current is not None:
            owner._provider_current(timeout)
        response = self.upstream.post(url, headers=headers, json=json, timeout=timeout)
        if response.status_code != 200 or not isinstance(response.content, bytes):
            raise DurableHold("provider result incomplete")
        body = response.content
        try:
            self._validate_terminal(body, expected_model)
        except DurableHold:
            owner._put(prefix + "-diagnostic", _encode({"call": _digest(call), "bytes": len(body),
                       "sha256": _digest(body), "state": "INVALID_TERMINAL_RESPONSE"}))
            raise
        # Preserve exact provider body before the pinned LangExtract parser reads JSON.
        owner._put(raw, _encode({"call": _digest(call), "sha256": _digest(body),
                                "response": base64.b64encode(body).decode("ascii")}))
        self._group(body)
        return _RecoveredResponse(body)

    def _group(self, body):
        groups = self.owner._groups
        groups.append({"group":len(groups)+1, "stage":self.scope[0], "page":self.scope[1],
                       "sha256":_digest(body), "raw":body})
