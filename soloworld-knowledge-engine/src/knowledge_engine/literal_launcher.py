"""Explicit local canonical literal launcher, using the existing protected HTTP service."""
import base64
from hashlib import sha256
from importlib import metadata, util
import json
from pathlib import Path
import ssl
import sys

from knowledge_engine.case_authority import _read_private_file
from knowledge_engine.evidence_client import EvidenceError, _unique_keys
from knowledge_engine.evidence_wire import canonical_sha256
from knowledge_engine.native_extraction_configuration import derive_literal_config, require_dispatch_config

_SCHEMA = "KE_PRIVATE_LITERAL_LAUNCH_V1"
_RULES = ("atomic_literal.py", "structured_bilingual_rules.py", "structured_probe.py",
          "structured_probe_v2.py", "occurrence_compatibility.py", "legal_caption.py")
# The explicit signed HTTPS dependency closure, not the legacy provider stack.
_DEPENDENCIES = ("PyJWT", "cryptography", "cffi", "pycparser", "aiohttp", "aiohappyeyeballs",
                 "aiosignal", "attrs", "frozenlist", "multidict", "propcache", "yarl", "idna",
                 "typing_extensions")


def _digest(raw):
    return sha256(raw).hexdigest()


def _require(ok):
    if not ok:
        raise ValueError("Literal runtime configuration withheld")


def observe_literal_config(packet_origin):
    """Observe actual package bytes and installed signed-transport closure.

    This is a local package/interpreter/transport observation, not OS
    attestation or proof of actual machine enrollment. The deployment owner
    must pin the independently reviewed digest; do not trust a supplied
    configuration dict as the worker's runtime observation.
    """
    root = Path(__file__).resolve().parent
    source = {p.relative_to(root).as_posix(): _digest(p.read_bytes())
              for p in sorted(root.rglob("*.py")) if p.resolve() == p}
    _require(set(_RULES) <= source.keys() and "private_canonical_evidence.py" in source)
    for name, module in tuple(sys.modules.items()):
        if name == "knowledge_engine" or name.startswith("knowledge_engine."):
            file = getattr(module, "__file__", None)
            if file:
                path = Path(file).resolve()
                _require(path.is_relative_to(root) and path.relative_to(root).as_posix() in source)
    dependencies = []
    names = _DEPENDENCIES + tuple(name for name in ("bcrypt",) if util.find_spec(name) is not None)
    for name in names:
        dist = metadata.distribution(name)
        entries = []
        paths = set()
        for record in dist.files or ():
            if record.hash is None:
                continue
            path = Path(dist.locate_file(record))
            raw = path.read_bytes()
            actual = sha256(raw).digest()
            _require(record.hash.mode == "sha256" and len(raw) == record.size
                      and base64.urlsafe_b64encode(actual).rstrip(b"=").decode() == record.hash.value)
            entries.append([str(record), actual.hex()])
            paths.add(path.resolve())
        _require(bool(entries))
        modules = {"PyJWT":("jwt",),"cffi":("cffi","_cffi_backend"),"attrs":("attrs","attr")}.get(name,(name,))
        for module in modules:
            spec = util.find_spec(module)
            _require(spec is not None and spec.origin is not None and Path(spec.origin).resolve() in paths)
        for module, instance in tuple(sys.modules.items()):
            if module.split(".",1)[0] in modules:
                filename = getattr(instance,"__file__",None)
                if filename:
                    _require(Path(filename).resolve() in paths)
        dependencies.append([name, dist.version, sorted(entries)])
    closure = canonical_sha256({"python":sys.version, "executable":_digest(Path(sys.executable).resolve().read_bytes()),
                                "source":source,"dependencies":dependencies})
    return derive_literal_config({"packetOrigin":packet_origin,
        "rulesSha256":canonical_sha256([[name,source[name]] for name in _RULES]),
        "parserSha256":source["private_canonical_evidence.py"],"runtimeClosureSha256":closure})


def _pinned_file(item, maximum):
    _require(type(item) is dict and set(item) == {"path","sha256"})
    path = Path(item["path"])
    raw = _read_private_file(path, maximum)
    _require(_digest(raw) == item["sha256"])
    return path, raw


def run_literal_launcher(env, create_server):
    """Use one exact reviewed literal manifest, never fall back to legacy routes."""
    from knowledge_engine.canonical_dispatch import CanonicalDispatchAdmission
    from knowledge_engine.canonical_machine_auth import MachineJwtProfile, MachineJwtVerifier, MachineClientGrant
    from knowledge_engine.canonical_worker import CanonicalNativeWorker
    from knowledge_engine.protected_https import ProtectedHttps
    from knowledge_engine.collaborative_http import _ACTIVE_SWITCHES, _configured_port
    admission = None
    try:
        _require(all(env.get(name,"0") == "0" for name in _ACTIVE_SWITCHES
                     if name != "KE_CANONICAL_MACHINE_DISPATCH"))
        raw = _read_private_file(Path(env["KE_LITERAL_LAUNCH_FILE"]),65536)
        _require(_digest(raw) == env["KE_LITERAL_LAUNCH_SHA256"])
        manifest = json.loads(raw, object_pairs_hook=_unique_keys)
        _require(type(manifest) is dict and set(manifest) == {"schema","configSha256","packetOrigin","issuer",
                 "sender","worker","issuerCa","packetCa","tlsCert","tlsKey","workerSecretFile","checkpointRoot"}
                 and manifest["schema"] == _SCHEMA)
        port = _configured_port(env)
        config = observe_literal_config(manifest["packetOrigin"])
        config = require_dispatch_config(config, expected_sha256=manifest["configSha256"])
        _,issuer_ca = _pinned_file(manifest["issuerCa"],65536)
        _,packet_ca = _pinned_file(manifest["packetCa"],65536)
        cert,cert_bytes = _pinned_file(manifest["tlsCert"],65536)
        key,key_bytes = _pinned_file(manifest["tlsKey"],65536)
        secret_path = Path(manifest["workerSecretFile"])
        _require(len({cert,key,secret_path}) == 3)
        secret = _read_private_file(secret_path,512).decode("ascii")
        def profiles(item, base_scope, result_scope):
            _require(type(item) is dict and set(item) == {"subject","client","audience","resultAudience"})
            return tuple(MachineJwtProfile(manifest["issuer"],item["subject"],item["client"],item[aud],scope)
                         for aud,scope in (("audience",base_scope),("resultAudience",result_scope)))
        sender,result_sender = profiles(manifest["sender"],"ke-dispatch","ke-result-pull")
        worker,result_worker = profiles(manifest["worker"],"ke-packet","ke-result-response")
        auth = {"ca_pem":issuer_ca,"ca_sha256":manifest["issuerCa"]["sha256"]}
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_3
        tls.load_cert_chain(cert,key)
        _require(_read_private_file(cert,65536)==cert_bytes and _read_private_file(key,65536)==key_bytes)
        admission = CanonicalDispatchAdmission(sender=MachineJwtVerifier(sender,**auth),
            grant=MachineClientGrant(worker,secret=secret,**auth),
            result_sender=MachineJwtVerifier(result_sender,**auth),
            result_grant=MachineClientGrant(result_worker,secret=secret,**auth),
            packet_transport=ProtectedHttps(manifest["packetOrigin"],ca_pem=packet_ca,
                                           ca_sha256=manifest["packetCa"]["sha256"]),
            checkpoint_root=Path(manifest["checkpointRoot"]),native_config=config)
        def prove():
            return require_dispatch_config(observe_literal_config(manifest["packetOrigin"]),
                                           expected_sha256=manifest["configSha256"])
        worker = CanonicalNativeWorker(admission,prove)
        with create_server(("127.0.0.1",port),None,None,protected_dispatch=admission,
                           dispatch_tls=tls,canonical_worker=worker) as server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    except (EvidenceError,KeyError,TypeError,ValueError,OSError,metadata.PackageNotFoundError):
        raise SystemExit("Incomplete or invalid private Knowledge Extraction configuration") from None
    finally:
        if admission is not None:
            admission.close()
    return 0
