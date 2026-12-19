import copy
from email.message import Message
from hashlib import sha256
import io
import json
from urllib.error import HTTPError
import pytest

from knowledge_engine.case_authority import CaseAuthorityGate, ROUTE
from knowledge_engine.collaborative import Principal, Workspace, WorkspaceError
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError, canonical_sha256
from knowledge_engine.regional_admission import (
    BINDING, COVERAGE, IDS, PROVENANCE, PUBLICATION, SCOPE, WIRE,
    RegionalAdmissionPin, regional_case_id,
)

CASE = "8afc8f99-e32b-4f23-9ca4-a4e56982ddd2"
ISSUER = "https://synthetic.invalid"


def sha(value):
    return sha256(value.encode()).hexdigest()


def payload():
    data = {k: sha("fictional region " + k) for k in IDS}
    data["case_id"] = regional_case_id(CASE)
    p = "₹ payment."
    span = dict(start=0, end=len(p), utf8_start=0, utf8_end=len(p.encode()), literal_sha256=sha(p),
                text=p, region=dict(id=sha("registered fictional coordinates"), review_receipt_sha256=sha("authority"),
                                    classification="visible_authoritative", coordinates=["1", "2", "3.5", "4"]))
    data.update(schema=WIRE, provenance=PROVENANCE, publication_schema=PUBLICATION, coverage=COVERAGE,
                page_count=2, pages=[dict(physical_page=1, raw_text_sha256=sha(p+" omitted"), spans=[span]),
                                     dict(physical_page=2, raw_text_sha256=sha("bound excluded material"), spans=[])],
                evidence_ready=True, vector_ready=False, ke_admission_ready=True, generation_authorized=False)
    roster = {"schema": SCOPE, "binding": {k: data[k] for k in BINDING}, "pages": [
        {"physical_page": 1, "raw_text_sha256": data["pages"][0]["raw_text_sha256"],
         "spans": [{"start": 0, "end": len(p), "region_id": span["region"]["id"]}]},
        {"physical_page": 2, "raw_text_sha256": data["pages"][1]["raw_text_sha256"], "spans": []}],
        **{k: data[k] for k in ("revision_id", "activation_id", "original_id", "review_sha256")}}
    data["scope_sha256"] = canonical_sha256(roster)
    return data, RegionalAdmissionPin(**{k: data[k] for k in IDS})


class Response(io.BytesIO):
    def __init__(self, data, url, *, cache="no-store", status=200):
        raw = data if type(data) is bytes else json.dumps(data, ensure_ascii=False).encode()
        super().__init__(raw)
        self.status, self.url = status, url
        self.headers = Message()
        for k, v in {"Content-Type": "application/json", "Cache-Control": cache,
                     "Content-Length": str(len(raw))}.items():
            self.headers[k] = v

    def geturl(self):
        return self.url


class GateWire:
    def __init__(self):
        self.calls = 0
        self.revoked = False

    def open(self, req, *, timeout):
        self.calls += 1
        assert req.full_url == "https://localhost:8444"+ROUTE and timeout == 4.0
        assert req.headers["X-api-key"] != req.headers["X-ke-case-job"]
        row = json.loads(req.data)
        return Response(dict(row, authorized=not self.revoked), req.full_url)


def gate(pin, wire):
    return CaseAuthorityGate(dict(document_id=pin.document_id, revision_id=pin.revision_id,
        source_sha256=pin.source_sha256, snapshot_sha256=pin.snapshot_sha256,
        guarded_original_id=pin.original_id, guarded_activation_lineage=pin.activation_id,
        case_id=CASE, issuer=ISSUER, actor_id=CASE, identity_epoch=CASE, recovery_generation=CASE,
        subject_sha256=sha("synthetic actor"), enrollment_revision=1,
        roster_generation_sha256=sha("roster"), extraction_config_sha256=sha("config")),
        ISSUER, sha("config"), "https://localhost:8444", "a"*32, "b"*40, None, _opener=wire)


class RagWire:
    def __init__(self, data, pin):
        self.data, self.pin = data, pin
        self.calls = 0
        self.cache = "no-store"
        self.status = 200
        self.ending = ""
        self.content_length = None
        self.before = lambda: None

    def open(self, req, *, timeout):
        self.calls += 1
        self.before()
        at = self.pin
        assert req.full_url == ("https://localhost:8443/v2/poppler-evidence/"
                  + f"{at.case_id}/{at.document_id}/{at.revision_id}/ke-admission?scope_sha256={at.scope_sha256}")
        assert req.method == "GET" and req.headers["X-api-key"] == "fictional-key"
        if self.status != 200:
            raise HTTPError(req.full_url, self.status, "fixture", Message(), None)
        r = Response(self.data, req.full_url + self.ending, cache=self.cache)
        if self.content_length is not None:
            r.headers.replace_header("Content-Length", self.content_length)
        return r


def workspace(home, pin, ev, cw):
    return Workspace(home, ev, lambda *_:pytest.fail("generation/discovery must not run"),
                     guarded_admission=True, activation_reconciliation=True, occurrence_compatibility=True,
                     reviewer_issuer=ISSUER, case_gate=gate(pin,cw), regional_admission=pin)


def test_current_pinned_region_read_is_not_whole_page_or_discovery(tmp_path):
    d, pin = payload()
    rw, cw = RagWire(d,pin), GateWire()
    c = EvidenceClient("https://localhost:8443","fictional-key");c._opener=rw
    w = workspace(tmp_path/"ws",pin,c,cw)
    assert w.poll_once() == "withheld"
    assert w.admit_regional(Principal("synthetic actor","USER")) == d
    assert rw.calls == 2 and cw.calls == 6
    assert not w._state.exists()
    with pytest.raises(WorkspaceError, match="withheld"):
        w._require_admission({})
    with pytest.raises(WorkspaceError, match="legacy roster"):
        w._scoped_roster()
    assert rw.calls == 2 and cw.calls == 6


def test_opt_in_requires_native_case_gate_and_never_falls_back(tmp_path):
    d,pin = payload()
    rw = RagWire(d,pin)
    c = EvidenceClient("https://localhost:8443", "fictional-key");c._opener=rw
    w = Workspace(tmp_path/"off",c,lambda *_:pytest.fail("unexpected discovery"))
    with pytest.raises(WorkspaceError) as err:
        w.admit_regional(Principal("synthetic actor","USER"))
    assert err.value.code == 404 and rw.calls == 0
    with pytest.raises(ValueError,match="explicitly enrolled"):
        Workspace(tmp_path/"no-gate",c,lambda *_:None,regional_admission=pin)
    with pytest.raises(EvidenceError):
        EvidenceClient("http://localhost:8443","fictional-key").admit_regional(pin)


@pytest.mark.parametrize("mode", ["wrong-source","wrong-case","activation","scope","map","policy","review","snapshot",
 "original","provenance","schema","public","vector","generation","partial","missing-page","duplicate-page",
 "bool-page","scope-page","offset","utf8","text","digest","region","empty-roster","exclusion","clipped","coordinates",
 "span-field","response-field","status","cache","redirect","content-length","duplicate-key","nonfinite"])
def test_malformed_or_unapproved_region_refused_without_retry(mode):
    d, pin = payload()
    rw = RagWire(d,pin)
    c = EvidenceClient("https://localhost:8443","fictional-key",attempts=3);c._opener=rw
    span = d["pages"][0]["spans"][0]
    ids = {"wrong-source":"source_sha256","wrong-case":"case_id","activation":"activation_id","scope":"scope_sha256",
           "map":"region_map_sha256","policy":"policy_sha256","review":"review_sha256","snapshot":"snapshot_sha256",
           "original":"original_id","provenance":"provenance","schema":"schema","public":"publication_schema",
           "vector":"vector_ready","generation":"generation_authorized","partial":"coverage"}
    if mode in ids:d[ids[mode]]=sha("alien")
    if mode=="missing-page":d["pages"].pop()
    if mode=="duplicate-page":d["pages"][1]["physical_page"]=1
    if mode=="bool-page":d["pages"][0]["physical_page"]=True
    if mode=="scope-page":d["pages"][1]["raw_text_sha256"]=sha("changed roster")
    if mode=="offset":span["start"]=-1
    if mode=="utf8":span["utf8_end"]-=1
    if mode=="text":span["text"]="2 payment."
    if mode=="digest":span["literal_sha256"]=sha("altered")
    if mode=="region":span["region"]["id"]=sha("substituted")
    if mode=="empty-roster":d["pages"][0]["spans"]=[]
    if mode=="exclusion":span["region"]["classification"]="visible_review_only"
    if mode=="clipped":span["region"]["classification"]="clipped"
    if mode=="coordinates":span["region"]["coordinates"][2]="NaN"
    if mode=="span-field":span["offset"]=0
    if mode=="response-field":d["whole_page"]="should not be accepted"
    if mode=="status":rw.status=503
    if mode=="cache":rw.cache="public"
    if mode=="redirect":rw.ending="&redirect=1"
    if mode=="content-length":rw.content_length="999"
    if mode=="duplicate-key":rw.data=b'{"schema":1,"schema":2}'
    if mode=="nonfinite":rw.data=b'{"nonfinite":NaN}'
    with pytest.raises(EvidenceError):
        c.admit_regional(pin)
    assert rw.calls==1


@pytest.mark.parametrize("failure",["wrong-actor","revoked","revoked-after-rag","changed-after-first"])
def test_authority_checked_before_and_after_delivery(tmp_path,failure):
    d,pin = payload(); rw,cw=RagWire(d,pin),GateWire()
    c=EvidenceClient("https://localhost:8443","fictional-key");c._opener=rw
    w=workspace(tmp_path/"ws",pin,c,cw)
    actor=Principal("not enrolled" if failure=="wrong-actor" else "synthetic actor","USER")
    if failure=="revoked":cw.revoked=True
    def change():
        if failure=="revoked-after-rag":cw.revoked=True
        if failure=="changed-after-first" and rw.calls==2:
            rw.data=copy.deepcopy(d)
            rw.data["pages"][0]["spans"][0]["region"]["coordinates"][2]="3.7"
    rw.before = change
    with pytest.raises(WorkspaceError,match="withheld"):
        w.admit_regional(actor)
    assert rw.calls == {"wrong-actor":0,"revoked":0,"revoked-after-rag":1,"changed-after-first":2}[failure]
    assert not w._state.exists()
