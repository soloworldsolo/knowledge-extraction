import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from knowledge_engine.collaborative import Workspace, WorkspaceError
from knowledge_engine.evidence_client import EvidenceClient, canonical_sha256
from knowledge_engine.experimental_authority import configuration, observe, checkpoint_factory, PERMIT


@pytest.fixture
def disposable(tmp_path):
    root = tmp_path.resolve()
    root.chmod(0o700)
    for name in ("workspace", "checkpoints"):
        (root / name).mkdir(mode=0o700)
    permit = root / ".ke-experimental-disposable"
    permit.write_bytes(PERMIT)
    permit.chmod(0o600)
    return root


def test_gate(disposable):
    e = {"KE_EXPERIMENTAL_DURABLE_ROOT": str(disposable), "KE_WORKSPACE": str(disposable / "workspace")}
    assert configuration(e, False) is None
    for value in ("", "true", "2", " 1"):
        with pytest.raises(ValueError):
            configuration({**e, "KE_EXPERIMENTAL_DURABLE_EXTRACTION": value}, True)
    e["KE_EXPERIMENTAL_DURABLE_EXTRACTION"] = "1"
    assert configuration(e, True) == disposable / "checkpoints"
    with pytest.raises(ValueError):
        configuration(e, False)
    with pytest.raises(ValueError):
        configuration({**e, "KE_WORKSPACE": str(disposable.parent)}, True)
    (disposable / ".ke-experimental-disposable").unlink()
    with pytest.raises(OSError):
        configuration(e, True)


@pytest.mark.parametrize("fault", [None, "wrong-machine-scope", "revoked", "reenrolled",
                                   "different-original", "wrong-snapshot", "unavailable"])
def test_archive_wire_gate(disposable, fault):
    doc, rev, source, snapshot, original, lineage = [c*64 for c in "abcdef"]
    row = dict(document_id=doc, revision_id=rev, source_sha256=source, snapshot_sha256=snapshot)
    item = {**row, "guarded_original_id": original, "guarded_activation_lineage": lineage}
    quote = "Actual fixture quote"
    page = dict(physical_page=1,text=quote,text_sha256=hashlib.sha256(quote.encode()).hexdigest(),
                extraction_status="extracted_unverified",geometry=None,redacted=False)
    calls = []
    phase_revocation = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, value, status=200):
            body = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if fault == "wrong-machine-scope" or not self.headers.get("X-Api-Key"):
                self.send({}, 403)
            elif "/pages?" in self.path:
                self.send({"document_id":doc,"revision_id":rev,"pages":[page],"next_offset":None,
                           "snapshot_sha256":snapshot})
            else:
                self.send({**row, "page_count":1, "snapshot_sha256":"1"*64 if fault=="wrong-snapshot" else snapshot})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(body)
            if fault == "unavailable":
                return self.send({}, 503)
            bound = dict(body)
            if fault == "different-original":
                bound["original_id"] = "0"*64
            withhold = phase_revocation or fault in ("revoked","reenrolled")
            l = "0"*64 if fault == "reenrolled" else lineage
            result = dict(revision_current=True, activation_continuity="verified" if l==lineage else "changed",
                          activation_lineage=l, withhold=withhold, pages=[dict(physical_page=1,
                          digest_matches=True, extraction_eligible=True,withhold=withhold,
                          reasons=["ACTIVATION_RETIRED"] if withhold else [])])
            if not withhold:
                result.update(binding=bound,binding_sha256=canonical_sha256(bound))
            self.send(result)

    server = HTTPServer(("127.0.0.1",0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        client = EvidenceClient(f"http://127.0.0.1:{server.server_port}", "fixture-key")
        workspace = Workspace(disposable/"workspace",client,None,guarded_admission=True,
                              activation_reconciliation=True,reviewer_issuer="https://fixture.invalid")
        if fault is None:
            assert observe(workspace,item) is None
            assert len(calls)==1 and {k:calls[0][k] for k in row}==row
            assert calls[0]["original_id"]==original and calls[0]["expected_activation_lineage"]==lineage
            from knowledge_engine import pipeline
            from knowledge_engine.durable_extraction import DurableHold
            from pathlib import Path
            env = {"KE_EXPERIMENTAL_DURABLE_EXTRACTION":"1", "KE_EXPERIMENTAL_DURABLE_ROOT":str(disposable),
                   "KE_WORKSPACE":str(disposable/"workspace"), "KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256":"0"*64,
                   "KE_EXPERIMENTAL_PARSER_SHA256":hashlib.sha256(Path(pipeline.__file__).read_bytes()).hexdigest(),
                   "KE_LOCAL_MODEL":"fixture-model","KE_LOCAL_MODEL_URL":"http://127.0.0.1:9",
                   "RAG_EVIDENCE_ORIGIN":f"http://127.0.0.1:{server.server_port}",
                   "KE_OIDC_ISSUER":"https://fixture.invalid","KE_OIDC_HUMAN_CLIENT_ID":"fixture"}
            with pytest.raises(ValueError, match="parser digest mismatch"):
                checkpoint_factory(disposable/"checkpoints",{**env,"KE_EXPERIMENTAL_PARSER_SHA256":"0"*64},lambda:workspace)
            factory = checkpoint_factory(disposable/"checkpoints",env,lambda:workspace)
            checkpoint = factory(item,None)
            assert checkpoint.reconcile("inspect") is None
            phase_revocation = True
            for phase in ("commit","release","recovery"):
                with pytest.raises(DurableHold):
                    checkpoint.reconcile(phase)
        else:
            with pytest.raises(WorkspaceError):
                observe(workspace,item)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)
        assert not thread.is_alive()


def test_actual_startup_flag_before_client(monkeypatch):
    from knowledge_engine import collaborative_http

    def never(*_, **__):
        pytest.fail("client or server touched before startup validation")

    monkeypatch.setattr(collaborative_http, "EvidenceClient", never)
    monkeypatch.setattr(collaborative_http, "create_server", never)
    for value in ("unexpected", "1"):
        monkeypatch.setattr(collaborative_http.os, "environ",
                            {"KE_EXPERIMENTAL_DURABLE_EXTRACTION":value})
        with pytest.raises(SystemExit,match="invalid private"):
            collaborative_http.main()


@pytest.mark.parametrize("enabled",[False,True])
def test_main_dispatch_configuration(monkeypatch, disposable, enabled):
    from contextlib import contextmanager
    from pathlib import Path
    from knowledge_engine import collaborative_http, pipeline

    env = {"KE_WORKSPACE":str(disposable/"workspace"),
           "KE_EXPERIMENTAL_DURABLE_ROOT":str(disposable),
           "KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256":"1"*64,
           "KE_EXPERIMENTAL_PARSER_SHA256":hashlib.sha256(Path(pipeline.__file__).read_bytes()).hexdigest(),
           "KE_GUARDED_EVIDENCE_ADMISSION":"1","KE_RAG_ACTIVATION_RECONCILIATION":"1",
           "KE_LOCAL_MODEL":"gemma4:e2b","KE_LOCAL_MODEL_URL":"http://127.0.0.1:9",
           "RAG_EVIDENCE_ORIGIN":"https://127.0.0.1:9443","RAG_EVIDENCE_API_KEY":"fixture-evidence",
           "KE_OIDC_HUMAN_CLIENT_ID":"fixture-human","KE_OIDC_CLIENT_ID":"fixture",
           "KE_OIDC_AUDIENCE":"fixture","KE_OIDC_CLIENT_SECRET":"fixture-oidc-secret",
           "KE_OIDC_ISSUER":"https://fixture.invalid/realms/test",
           "KE_OIDC_INTROSPECTION_URL":"https://fixture.invalid/realms/test/protocol/openid-connect/token/introspect","KE_COLLABORATIVE_PORT":"12345"}
    if enabled:
        env["KE_EXPERIMENTAL_DURABLE_EXTRACTION"] = "1"
    calls = []
    class FakeServer:
        def serve_forever(self):
            calls.append("dispatch")
    @contextmanager
    def capture(address, workspace, verify, **_):
        assert address == ("127.0.0.1",12345)
        assert workspace._occurrence_compatibility is enabled
        assert workspace._evidence._origin == env["RAG_EVIDENCE_ORIGIN"]
        assert isinstance(workspace._evidence, collaborative_http.MeasuredEvidenceClient) is enabled
        assert verify._human_client_id == "fixture-human"
        yield FakeServer()
    monkeypatch.setattr(collaborative_http.os,"environ",env)
    monkeypatch.setattr(collaborative_http,"create_server",capture)
    assert collaborative_http.main() == 0
    assert calls == ["dispatch"]
