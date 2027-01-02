"""Canonical dispatch wire, fixture and closed protected admission source.

Standalone fixture responses never establish real authority. The separate
typed protected admission uses signed sender and machine identities, exact
packet/observe, and the existing durable checkpoint before acknowledging.
No actual issuer/role, worker, provider or native Workspace is enrolled.
The default collaborative launcher remains withheld.
"""
from datetime import datetime, timezone
import re
import secrets

from knowledge_engine.canonical_job_packet import (
    EXECUTION_UNQUALIFIED, _binding, _decode, _encode, _expiry,
    _MAX_METADATA, _MAX_BINDING, _response, verify_job_packet,
)
from knowledge_engine.private_canonical_evidence import _digest, _uuid
from knowledge_engine.durable_extraction import DurableHold
from knowledge_engine.evidence_client import EvidenceError

DISPATCH_SCHEMA = "KE_PRIVATE_CANONICAL_DISPATCH_V2"
RESULT_PULL_SCHEMA = "KE_PRIVATE_CANONICAL_RESULT_PULL_V1"
RESULT_READY_SCHEMA = "KE_PRIVATE_CANONICAL_RESULT_READY_V1"
RESULT_READY_RESPONSE_SCHEMA = "KE_PRIVATE_CANONICAL_RESULT_READY_RESPONSE_V1"
RESULT_RESPONSE_SCHEMA = "KE_PRIVATE_CANONICAL_RESULT_RESPONSE_V1"
_RESULT_MAX = 2 * 1024 * 1024
_FIELDS = {"schema", "binding", "attemptId", "leaseExpiresAt"}
_BEARER = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_PHASES = {"inspect", "commit", "release", "recovery"}
# Synthetic bounded single-session observation budget, not a runtime limit.
_MAX_OBSERVATIONS = 4096


def _need(ok):
    if not ok:
        raise EvidenceError("Canonical dispatch withheld")


def _result_material(raw):
    # Unlike the metadata decoder, pending literal offsets may be zero
    # and source literals are canonical UTF-8 rather than escaped ASCII.
    from knowledge_engine.canonical_machine_auth import _json
    from knowledge_engine.occurrence_compatibility import encode
    _need(type(raw) is bytes and 0 < len(raw) <= _RESULT_MAX)
    value = _json(raw)
    _need(type(value) is dict and encode(value) == raw)
    return value


def require_enrolled_dispatch():
    """Real machine/job enrollment and protected transport are not configured."""
    raise EvidenceError("Canonical dispatch not qualified")


class _CanonicalDispatchSession:
    """Explicit fake-transport seam. Real dispatch always withheld.

    transport(operation, request_bytes, headers) returns response bytes for
    distinct packet and observe operations. This is an injected synthetic
    callable, never an HTTP client or authentication verifier. Credentials are
    transient strings kept only in the fixture, not checkpoint binding; no
    serialization or logging is supported. Python cannot promise memory erasure.
    """
    __slots__ = ("_binding_json", "_attempt_id", "_lease_expires_at", "_clock",
                 "_transport", "_bearer", "_capability", "_nonces", "_prepared", "_closed")
    execution = EXECUTION_UNQUALIFIED

    def __init__(self, *, dispatch, expected_binding, attempt_id, lease_expires_at,
                 bearer, capability, transport, clock):
        try:
            expected = _binding(expected_binding)
            value = _decode(dispatch, _MAX_METADATA)
            _need(type(value) is dict and set(value) == _FIELDS and value["schema"] == DISPATCH_SCHEMA
                  and _uuid(attempt_id) and value["attemptId"] == attempt_id
                  and value["leaseExpiresAt"] == lease_expires_at
                  and _binding(value["binding"]) == expected
                  and callable(clock) and callable(transport)
                  and type(bearer) is str and 0 < len(bearer) <= 16384 and _BEARER.fullmatch(bearer) is not None
                  and _digest(capability))
            _expiry(lease_expires_at)
        except Exception:
            expected = None
        _need(expected is not None)
        self._binding_json = expected
        self._attempt_id, self._lease_expires_at = attempt_id, lease_expires_at
        self._clock, self._transport = clock, transport
        self._bearer, self._capability = bearer, capability
        self._nonces, self._prepared, self._closed = set(), False, False
        try:
            self._now()
        except EvidenceError:
            self.close()
            raise

    def __repr__(self):
        return "CanonicalDispatchFixture [redacted; not qualified]"

    def __reduce_ex__(self, protocol):
        raise TypeError("Canonical dispatch fixture cannot be serialized")

    def close(self):
        self._bearer = self._capability = self._transport = None
        self._closed = True

    def __enter__(self):
        _need(not self._closed)
        return self

    def __exit__(self, *_):
        self.close()

    def _now(self):
        try:
            now = self._clock()
            _need(not self._closed and type(now) is datetime and now.tzinfo is timezone.utc
                  and now < _expiry(self._lease_expires_at))
            return now
        except Exception:
            pass
        raise EvidenceError("Canonical dispatch withheld") from None

    def _call(self, operation):
        self._now()
        _need(operation in ("packet", "observe") and len(self._nonces) < _MAX_OBSERVATIONS)
        nonce = secrets.token_hex(32)
        _need(_digest(nonce) and nonce not in self._nonces)
        self._nonces.add(nonce)
        binding = _decode(self._binding_json, _MAX_BINDING)
        request = _encode({"jobId": binding["jobId"], "attemptId": self._attempt_id, "nonce": nonce})
        try:
            raw = self._transport(operation, request, {
                "Authorization": "Bearer " + self._bearer,
                "X-KE-Job-Capability": self._capability,
            })
        except Exception:
            # A transport exception might contain raw credential headers.
            # Raise outside the handler to drop its exception context.
            raw = None
        _need(type(raw) is bytes)
        now = self._now()
        _response(raw, operation=operation, nonce=nonce, expected=self._binding_json,
                  attempt_id=self._attempt_id, expiry=self._lease_expires_at)
        return raw, nonce, now

    def prepare(self):
        """One packet + fresh independent observe, native page capture only."""
        _need(not self._closed and not self._prepared)
        try:
            packet, first, _ = self._call("packet")
            observe, second, now = self._call("observe")
            result = verify_job_packet(packet_response=packet, observe_response=observe,
                expected_binding=_decode(self._binding_json, _MAX_BINDING),
                attempt_id=self._attempt_id, lease_expires_at=self._lease_expires_at,
                packet_nonce=first, observe_nonce=second, now=now)
            from knowledge_engine.benchmark_occurrence_capture import BenchmarkOccurrenceCapture
            capture, pages = BenchmarkOccurrenceCapture.prepare_canonical_job_packet(result)
            self._prepared = True
            return capture, pages
        except Exception:
            self.close()
        raise EvidenceError("Canonical dispatch withheld") from None

    def checkpoint_binding(self):
        """Nonsecret synthetic scope for existing DurableExtraction stage tests.

        Actual provider operation additionally needs enrolled configuration/model
        pins, native durable candidate review compatibility and real authority.
        This deliberately cannot construct or enable the provider checkpoint.
        """
        _need(self._prepared and not self._closed)
        return {"schema": "KE_CANONICAL_DISPATCH_FIXTURE_CHECKPOINT_V2",
                "job_binding": _decode(self._binding_json, _MAX_BINDING),
                "attemptId": self._attempt_id, "leaseExpiresAt": self._lease_expires_at}

    def reconcile_checkpoint(self, phase):
        """Existing DurableExtraction reconcile signature, fake transport only."""
        try:
            _need(self._prepared and not self._closed and phase in _PHASES)
            self._call("observe")
            return
        except Exception:
            self.close()
        raise DurableHold("Canonical dispatch checkpoint withheld") from None


class CanonicalDispatchFixture(_CanonicalDispatchSession):
    """Retain the exact fixture-only type used by the existing Workspace tests."""
    __slots__ = ()


class _ProtectedDispatchSession(_CanonicalDispatchSession):
    """Actual protected transport with independently verified machine grant."""
    __slots__ = ("_deadline", "_machine", "_sender", "_config")

    def __init__(self, *, dispatch, value, capability, bearer, identity, sender,
                 transport, config, deadline):
        self._deadline, self._machine, self._sender = deadline, identity, sender
        self._config = config
        super().__init__(dispatch=dispatch, expected_binding=value["binding"],
            attempt_id=value["attemptId"], lease_expires_at=value["leaseExpiresAt"],
            bearer=bearer, capability=capability, clock=lambda: datetime.now(timezone.utc),
            transport=lambda op, raw, headers: transport.job(op, raw,
                bearer=headers["Authorization"].removeprefix("Bearer "),
                capability=headers["X-KE-Job-Capability"], deadline=self._deadline))

    def _now(self):
        import time
        now = super()._now()
        _need(now.timestamp() < self._machine.expires_at
              and (self._deadline is None or (time.monotonic() < self._deadline
                   and now.timestamp() < self._sender.expires_at)))
        return now

    def checkpoint_binding(self):
        from knowledge_engine.native_extraction_configuration import (CHECKPOINT_SCHEMA, LITERAL_SCHEMA,
            LITERAL_CHECKPOINT_SCHEMA, require_dispatch_config)
        from knowledge_engine.evidence_wire import canonical_sha256
        data = super().checkpoint_binding()
        config = require_dispatch_config(self._config, expected_sha256=canonical_sha256(self._config))
        if config["schema"] == LITERAL_SCHEMA:
            return {**data, "schema": LITERAL_CHECKPOINT_SCHEMA, "literalExtractionConfig": config}
        return {**data, "schema": CHECKPOINT_SCHEMA, "model": config["model"],
                "nativeExtractionConfig": config}

    def admitted(self):
        self._now()
        # After a durable ACK admission, the job's own current machine scope
        # and lease govern worker reads. The BFF sender's ACK deadline does
        # not extend job authority or allow a replay.
        self._deadline = None
        self._sender = None


class AdmittedCanonicalJob:
    """One transient handoff; the durable binding is nonsecret and no replay."""
    __slots__ = ("session", "capture", "pages", "checkpoint")

    def __init__(self, session, capture, pages, checkpoint):
        self.session, self.capture, self.pages, self.checkpoint = session, capture, pages, checkpoint

    def __repr__(self):
        return "AdmittedCanonicalJob [redacted]"

    def __reduce_ex__(self, protocol):
        raise TypeError("Admitted canonical job cannot be serialized")


class CanonicalDispatchAdmission:
    """One actual typed protected admission lane; never mounted by default.

    The existing native worker may take its one handoff exactly once. A crash,
    ambiguity or duplicate job directory is withheld, never replayed. This
    source seam does not itself activate a provider, enroll roles, or enable
    the existing legacy Workspace.
    """
    ACK_BUDGET_SECONDS = 3.5

    def __init__(self, *, sender, grant, packet_transport, checkpoint_root, native_config,
                 result_sender=None, result_grant=None):
        from pathlib import Path
        import os
        import stat
        from threading import Event, Lock
        from knowledge_engine.canonical_machine_auth import MachineJwtVerifier, MachineClientGrant
        from knowledge_engine.protected_https import ProtectedHttps
        from knowledge_engine.native_extraction_configuration import require_dispatch_config
        from knowledge_engine.evidence_wire import canonical_sha256
        _need(type(sender) is MachineJwtVerifier and type(grant) is MachineClientGrant
              and type(packet_transport) is ProtectedHttps)
        a,b = sender._profile,grant._profile
        _need(a.scope == "ke-dispatch" and b.scope == "ke-packet"
              and a.issuer == b.issuer and a.client != b.client and a.subject != b.subject
              and a.audience != b.audience and a.client != b.audience and b.client != a.audience)
        _need((result_sender is None) == (result_grant is None))
        if result_sender is not None:
            _need(type(result_sender) is MachineJwtVerifier and type(result_grant) is MachineClientGrant)
            c,d = result_sender._profile,result_grant._profile
            _need(c.scope == "ke-result-pull" and d.scope == "ke-result-response"
                  and (c.issuer,c.subject,c.client) == (a.issuer,a.subject,a.client)
                  and (d.issuer,d.subject,d.client) == (b.issuer,b.subject,b.client)
                  and len({a.audience,b.audience,c.audience,d.audience,a.client,b.client}) == 6
                  and result_sender is not sender and result_grant is not grant)
        self._result_sender,self._result_grant = result_sender,result_grant
        self._pending_result = None
        config = require_dispatch_config(native_config, expected_sha256=canonical_sha256(native_config))
        from urllib.parse import urlsplit
        _need(config["packetOrigin"] == "https://" + packet_transport._host
              and config["packetOrigin"] != "https://" + urlsplit(a.issuer).netloc
              and packet_transport._jwks_path is None and packet_transport._token_path is None)
        root = Path(checkpoint_root)
        _need(root.is_absolute() and root.resolve(strict=True) == root)
        info = root.stat()
        _need(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
              and info.st_uid == os.getuid())
        self._root, self._identity = root, (info.st_dev, info.st_ino)
        self._sender, self._grant, self._packet = sender, grant, packet_transport
        self._config = config
        self._lock, self._job, self._taken, self._ready, self._closed = Lock(), None, False, False, False
        self._available = Event()
        self._stopping = False

    def _reserve(self, job):
        import os
        import stat
        fd = os.open(self._root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            _need((info.st_dev,info.st_ino) == self._identity and
                  info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
            # Durable intent precedes packet consumption. Existing directory
            # (including an interrupted prior attempt) is never replayed.
            os.mkdir(job, mode=0o700, dir_fd=fd)
            os.fsync(fd)
            current = self._root.stat()
            _need((current.st_dev,current.st_ino) == self._identity)
        finally:
            os.close(fd)
        # A job owns its Workspace directory and one nested durable
        # extraction checkpoint; no shared case-wide writable state.
        return self._root / job / "checkpoint"

    def receive(self, raw, *, sender_bearer, capability, deadline):
        import time
        from knowledge_engine.durable_extraction import DurableExtraction
        from knowledge_engine.native_extraction_configuration import require_dispatch_config
        if not self._lock.acquire(blocking=False):
            raise EvidenceError("Canonical dispatch withheld")
        session = None
        try:
            if self._pending_result is not None:
                retained = _result_material(self._pending_result)
                if datetime.now(timezone.utc) >= _expiry(retained["leaseExpiresAt"]):
                    self._pending_result = None
            _need(not self._closed and not self._stopping and self._job is None and self._pending_result is None and _digest(capability)
                  and type(deadline) is float and 0 < deadline-time.monotonic() <= self.ACK_BUDGET_SECONDS)
            sender = self._sender.verify(sender_bearer, deadline=deadline)
            value = _decode(raw, _MAX_METADATA)
            _need(type(value) is dict and set(value) == _FIELDS and value["schema"] == DISPATCH_SCHEMA
                  and _uuid(value["attemptId"]))
            binding = value["binding"]
            _binding(binding)
            _need(binding["issuer"] == self._sender._profile.issuer
                  and datetime.now(timezone.utc) < _expiry(value["leaseExpiresAt"]))
            require_dispatch_config(self._config, expected_sha256=binding["extractionConfigSha256"])
            path = self._reserve(binding["jobId"])
            bearer, machine = self._grant.acquire(deadline=deadline)
            session = _ProtectedDispatchSession(dispatch=raw,value=value,capability=capability,
                bearer=bearer,identity=machine,sender=sender,transport=self._packet,
                config=self._config,deadline=deadline)
            capture,pages = session.prepare()
            cp = DurableExtraction(path, session.checkpoint_binding(), session.reconcile_checkpoint)
            with cp:
                cp.stage("EVIDENCE_BOUND", {"pages":[{k:p[k] for k in
                    ("page_number","revision_id","text_sha256")} for p in pages]})
                cp.stage("DISPATCH_ADMITTED", {"jobId":binding["jobId"],"attemptId":value["attemptId"],
                    "leaseExpiresAt":value["leaseExpiresAt"],"pageCount":len(pages)})
                cp.require_stage("DISPATCH_ADMITTED")
            # Keep the durable admission pending with its sender and ACK
            # deadline intact. A worker cannot take it until the HTTP handler
            # has successfully checked the remaining pre-ACK budget.
            self._job = AdmittedCanonicalJob(session,capture,pages,cp)
            self._taken, self._ready = False, False
            return {"schema":"KE_PRIVATE_CANONICAL_DISPATCH_ACK_V2","jobId":binding["jobId"],
                    "attemptId":value["attemptId"],"outcome":"ACKNOWLEDGED"}
        except Exception:
            if session is not None:
                session.close()
        finally:
            self._lock.release()
        raise EvidenceError("Canonical dispatch withheld") from None

    def _match_ack(self, ack):
        _need(self._job is not None and not self._ready and not self._taken
              and type(ack) is dict and ack == {
                "schema":"KE_PRIVATE_CANONICAL_DISPATCH_ACK_V2",
                "jobId":_decode(self._job.session._binding_json,_MAX_BINDING)["jobId"],
                "attemptId":self._job.session._attempt_id,"outcome":"ACKNOWLEDGED"})

    def authorize_ack(self, ack, *, deadline):
        """After the handler verifies its remaining budget, publish once."""
        with self._lock:
            self._match_ack(ack)
            _need(not self._closed and not self._stopping and deadline == self._job.session._deadline)
            self._job.session.admitted()  # Rechecks sender, lease and deadline.
            self._ready = True
            self._available.set()

    def withdraw_pending_ack(self, ack):
        """No ACK started: preserve intent but withhold the handoff."""
        with self._lock:
            self._match_ack(ack)
            self._job.session.close()
            self._job, self._taken, self._ready = None, False, False

    def wait_ready(self, stop):
        if stop.is_set():
            return False
        self._available.wait()
        return not stop.is_set()

    def stop_worker(self):
        with self._lock:
            self._stopping = True
            self._available.set()

    def take(self):
        with self._lock:
            self._available.clear()
            _need(not self._closed and not self._stopping and self._job is not None and self._ready and not self._taken)
            try:
                self._job.session.reconcile_checkpoint("inspect")
            except Exception:
                self._job.session.close()
                self._job, self._taken, self._ready = None, False, False
                raise EvidenceError("Canonical dispatch withheld") from None
            self._taken = True
            return self._job

    @property
    def result_enabled(self):
        return self._result_sender is not None

    def _stage_result(self, job, material):
        """Only the existing taken worker may stage its verified final bytes.

        The slot remains unreadable until finish closes the packet session.
        Never retain the packet capability or bearer with the material.
        """
        from knowledge_engine.canonical_case_read import canonical_subject_sha256
        with self._lock:
            _need(self.result_enabled and not self._closed and self._job is job
                  and self._taken and self._pending_result is None and type(material) is bytes)
            value = _result_material(material)
            machine = job.session._machine
            _need(type(value) is dict and set(value) == {"schema","binding","attemptId","leaseExpiresAt",
                "workload","custodySha256","admissionSha256","checkpointSha256","proposals"}
                  and value["schema"] == "KE_NATIVE_PENDING_RESULT_MATERIAL_V1"
                  and _binding(value["binding"]) == job.session._binding_json
                  and value["attemptId"] == job.session._attempt_id
                  and value["leaseExpiresAt"] == job.session._lease_expires_at
                  and value["workload"] == {"issuer":machine.issuer,
                      "subjectSha256":canonical_subject_sha256(machine.issuer,machine.subject),
                      "client":machine.client,"audience":machine.audience}
                  and all(_digest(value[k]) for k in ("custodySha256","admissionSha256","checkpointSha256"))
                  and type(value["proposals"]) is list and len(value["proposals"]) <= 1000)
            job.session._now()
            self._pending_result = material

    def pull_result(self, raw, *, sender_bearer, deadline):
        """Separate RESULT-only signed audience. Metadata probe or one exact lease take.

        BFF must independently observe current committed issuer binding before
        and after this TLS exchange. No SQL RESULT authority is derived here.
        """
        import time
        try:
            _need(self.result_enabled and type(deadline) is float
                  and 0 < deadline-time.monotonic() <= self.ACK_BUDGET_SECONDS)
            value = _decode(raw,512)
            _need(type(value) is dict and set(value) == {"schema","jobId","attemptId","leaseExpiresAt","nonce"}
                  and value["schema"] in (RESULT_PULL_SCHEMA, RESULT_READY_SCHEMA)
                  and all(_uuid(value[k]) for k in ("jobId","attemptId","nonce")))
            expiry = _expiry(value["leaseExpiresAt"])
            sender = self._result_sender.verify(sender_bearer,deadline=deadline)
            with self._lock:
                _need(not self._closed)
                if value["schema"] == RESULT_READY_SCHEMA:
                    # Metadata only. Never clear, take, return or log the slot;
                    # report pending only for the exact acknowledged live job.
                    if self._job is not None:
                        job = self._job
                        _need(self._ready and value["jobId"] == _decode(job.session._binding_json,_MAX_BINDING)["jobId"]
                              and value["attemptId"] == job.session._attempt_id
                              and value["leaseExpiresAt"] == job.session._lease_expires_at)
                        job.session._now()
                        outcome = "PENDING"
                    else:
                        _need(self._pending_result is not None)
                        material = _result_material(self._pending_result)
                        _need(value["jobId"] == material["binding"]["jobId"]
                              and value["attemptId"] == material["attemptId"]
                              and value["leaseExpiresAt"] == material["leaseExpiresAt"])
                        outcome = "READY"
                    now = datetime.now(timezone.utc)
                    _need(now < expiry and now.timestamp() < sender.expires_at and time.monotonic() < deadline)
                    from knowledge_engine.occurrence_compatibility import encode
                    body = encode({"schema":RESULT_READY_RESPONSE_SCHEMA,"jobId":value["jobId"],
                        "attemptId":value["attemptId"],"leaseExpiresAt":value["leaseExpiresAt"],
                        "nonce":value["nonce"],"outcome":outcome})
                    bearer,identity = self._result_grant.acquire(deadline=deadline)
                    now = datetime.now(timezone.utc)
                    _need(len(body) <= 512 and now < expiry
                          and now.timestamp() < min(sender.expires_at,identity.expires_at)
                          and time.monotonic() < deadline)
                    if self._job is not None:
                        self._job.session._now()
                    return body,bearer,min(expiry.timestamp(),sender.expires_at,identity.expires_at)
                _need(self._job is None and self._pending_result is not None)
                material = _result_material(self._pending_result)
                now = datetime.now(timezone.utc)
                if now >= _expiry(material["leaseExpiresAt"]):
                    self._pending_result = None
                    raise EvidenceError("Canonical result withheld")
                _need(value["jobId"] == material["binding"]["jobId"]
                      and value["attemptId"] == material["attemptId"]
                      and value["leaseExpiresAt"] == material["leaseExpiresAt"]
                      and now < expiry and now.timestamp() < sender.expires_at
                      and time.monotonic() < deadline)
                # Exclusive consume BEFORE signing/transmitting response.
                # Failure or ambiguous delivery can never be replayed.
                self._pending_result = None
                from knowledge_engine.occurrence_compatibility import encode
                response = encode({"schema":RESULT_RESPONSE_SCHEMA,"jobId":value["jobId"],
                    "attemptId":value["attemptId"],"nonce":value["nonce"],"material":material})
                _need(len(response) <= _RESULT_MAX)
                bearer,identity = self._result_grant.acquire(deadline=deadline)
                now = datetime.now(timezone.utc)
                _need(now < expiry and now.timestamp() < min(sender.expires_at,identity.expires_at)
                      and time.monotonic() < deadline)
                return response,bearer, min(expiry.timestamp(),sender.expires_at,identity.expires_at)
        except Exception:
            pass
        raise EvidenceError("Canonical result withheld") from None

    def finish(self, job):
        with self._lock:
            _need(job is self._job and self._taken)
            job.session.close()
            self._job, self._taken, self._ready = None, False, False

    def close(self):
        with self._lock:
            # Preserve intent on stop; no automatic recovery or reissue.
            self._closed = True
            if self._job is not None:
                self._job.session.close()
            self._grant.close()
            self._pending_result = None
            if self._result_grant is not None:
                self._result_grant.close()
