import hashlib
import io
import json
import sys
from email.message import Message
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from knowledge_engine.cli import main
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError


DOC, REV = "a"*64, "b"*64
PATH = f"/v1/evidence/documents/{DOC}/revisions/{REV}"
MANIFEST = {"document_id": DOC, "revision_id": REV, "source_sha256":"c"*64, "page_count":2,"snapshot_sha256":"e"*64}


def page(number, text):
    return {"physical_page":number,"text":text,"text_sha256":hashlib.sha256(text.encode()).hexdigest(),
            "extraction_status":"extracted_unverified" if text else "empty","geometry":None}


def batch(pages, next_offset):
    return {"document_id":DOC,"revision_id":REV,"pages":pages,"next_offset":next_offset,"snapshot_sha256":"e"*64}


def response(value, content_type="application/json"):
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    stream = io.BytesIO(raw)
    stream.headers = Message()
    stream.headers["Content-Type"] = content_type
    return stream


def error(status):
    return HTTPError("http://localhost", status, "public", Message(), io.BytesIO(b"secret upstream diagnostic"))


def client(*responses):
    c = EvidenceClient("http://127.0.0.1:18359", "fictional-fixture")
    c._opener = Mock()
    c._opener.open.side_effect = responses
    return c


def test_ordered_physical_pages_authenticated_and_pinned():
    pages = [page(1,""), page(2,"உரை\r\nஅசல்")]
    c = client(response(MANIFEST), response(batch(pages[:1],1)), response(batch(pages[1:],None)),response(MANIFEST))
    assert c.read(DOC,REV,limit=1) == (MANIFEST,pages)
    sent = [call.args[0] for call in c._opener.open.call_args_list]
    assert [r.selector for r in sent] == [PATH,PATH+"/pages?offset=0&limit=1",PATH+"/pages?offset=1&limit=1",PATH]
    assert all(r.get_method() == "GET" and r.get_header("X-api-key") == "fictional-fixture" for r in sent)


@pytest.mark.parametrize("bad", [
    batch([page(2,"out of order"),page(1,"")],None),
    batch([page(1,"one")],0),
    batch([page(1,"one")],True),
    batch([page(1,"one")],None),
    batch([page(1,"one"),page(2,"two")],2),
    batch([dict(page(1,"one"),text_sha256="0"*64)],1),
    batch([dict(page(1,"one"),extraction_status="unknown")],1),
    batch([dict(page(1,"one"),geometry={"claimed":True})],1),
    dict(batch([page(1,"one")],1), revision_id="0"*64),
])
def test_malformed_pages_fail_closed(bad):
    c = client(response(MANIFEST), response(bad))
    with pytest.raises(EvidenceError):
        c.read(DOC,REV)
    assert c._opener.open.call_count == 2


def test_retry_transient_get_but_not_search(monkeypatch):
    pause = Mock()
    monkeypatch.setattr("knowledge_engine.evidence_client.time.sleep",pause)
    c = client(error(503),error(504),response(MANIFEST))
    assert c.revision(DOC,REV)==MANIFEST
    assert c._opener.open.call_count == 3
    assert [call.args[0] for call in pause.call_args_list] == [0.1,0.2]

    c = client(response(MANIFEST),error(503))
    with pytest.raises(EvidenceError, match="HTTP 503"):
        c.search(DOC,REV,"கேள்வி")
    assert c._opener.open.call_count == 2


@pytest.mark.parametrize("status", [302, 401, 404, 413, 422])
def test_nontransient_never_retries_or_exposes_upstream_response(status):
    c = client(error(status))
    with pytest.raises(EvidenceError, match=f"^Evidence API returned HTTP {status}$"):
        c.revision(DOC,REV)
    assert c._opener.open.call_count == 1


@pytest.mark.parametrize("raw", [b'{"document_id": 1, "document_id": 2}', b'{"number": NaN}', b'\xff'])
def test_ambiguous_or_nonfinite_json_is_rejected(raw):
    with pytest.raises(EvidenceError):
        client(response(raw)).revision(DOC,REV)


def test_wrong_revision_and_invalid_explicit_id_rejected():
    c = client(response(dict(MANIFEST,revision_id="f"*64)))
    with pytest.raises(EvidenceError,match="binding mismatch"):
        c.revision(DOC,REV)
    with pytest.raises(EvidenceError,match="Invalid evidence identifier"):
        c.revision("../documents",REV)


def test_search_is_explicit_and_hash_checked():
    point = {**page(1,"உரை"),"id":"i","chunk_id":"c","score":0.95}
    result = {"document_id":DOC,"revision_id":REV,"points":[point],"snapshot_sha256":"e"*64}
    c = client(response(MANIFEST),response(result),response(MANIFEST))
    assert c.search(DOC,REV,"கேள்வி",3)==result
    sent = c._opener.open.call_args_list[1].args[0]
    assert c._opener.open.call_args.args[0].selector == PATH
    assert sent.selector=="/v1/evidence/search" and sent.get_method()=="POST"
    assert json.loads(sent.data)=={"document_id":DOC,"revision_id":REV,"query":"கேள்வி","top_k":3}
    point["text"] = "different"
    with pytest.raises(EvidenceError, match="search text hash mismatch"):
        client(response(MANIFEST),response(result)).search(DOC,REV,"q")


def test_disabled_cli_fails_without_network_or_fallback(monkeypatch, capsys):
    monkeypatch.delenv("RAG_EVIDENCE_ORIGIN", raising=False)
    monkeypatch.delenv("RAG_EVIDENCE_API_KEY", raising=False)
    assert main(["documents"])==1
    assert "evidence origin" in capsys.readouterr().err


def test_list_returns_explicit_authorized_ids_only():
    result = {"documents":[{"document_id":DOC,"revision_id":REV,"source_sha256":"c"*64,"snapshot_sha256":"e"*64,"available":True},
                           {"document_id":"d"*64,"revision_id":None,"source_sha256":None,"available":False}]}
    c = client(response(result))
    assert c.documents()==result
    assert c._opener.open.call_args.args[0].selector == "/v1/evidence/documents"


GEOMETRY = {"source":"pdf_mediabox", "coordinate_system":"pdf_user_space_bottom_left",
            "bounds":[5,6,105,206], "rotation_degrees":90, "user_unit_points":1.25,
            "width_points":125,"height_points":250}


def test_actual_page_geometry_is_retained_without_claiming_text_bounds():
    item = dict(page(1,"உரை"), geometry=GEOMETRY,
                provenance={"physical_page_mapping":"isolated_physical_page","source_content_verified":False})
    c = client(response(dict(MANIFEST,page_count=1)), response(batch([item],None)),response(dict(MANIFEST,page_count=1)))
    assert c.read(DOC,REV)[1] == [item]


@pytest.mark.parametrize("changes", [
    {"bounds":[0,0,0,1]}, {"bounds":[False,0,10,20]}, {"rotation_degrees":45}, {"width_points":0},
    {"source":"claimed_text_region"}, {"coordinate_system":"wrong"},
])
def test_malformed_page_geometry_fails(changes):
    item = dict(page(1,"fictional"), geometry=dict(GEOMETRY, **changes))
    c = client(response(dict(MANIFEST,page_count=1)), response(batch([item],None)),response(dict(MANIFEST,page_count=1)))
    with pytest.raises(EvidenceError):
        c.read(DOC,REV)


@pytest.mark.parametrize("offsets,okay", [((3,6),True), ((None,None),True), ((3,None),False), ((3,8),False)])
def test_search_offsets_use_code_point_lengths(offsets,okay):
    a,b=offsets
    point=dict(page(1,"abc"),id="i",chunk_id="c",score=0.95,start=a,end=b)
    result={"document_id":DOC,"revision_id":REV,"points":[point],"snapshot_sha256":"e"*64}
    c=client(response(MANIFEST),response(result),response(MANIFEST))
    if okay:
        assert c.search(DOC,REV,"q") == result
    else:
        with pytest.raises(EvidenceError,match="offsets"):
            c.search(DOC,REV,"q")


def test_required_snapshot_binding_and_manifest_stability():
    one = dict(MANIFEST,page_count=1)
    good_pages = batch([page(1,"text")],None)
    cases = [(dict(good_pages,snapshot_sha256="d"*64), one, "page snapshot"),
             (good_pages,dict(one, source_sha256="f"*64), "changed before publication")]
    for pages, final, expected in cases:
        c = client(response(one),response(pages),response(final))
        with pytest.raises(EvidenceError,match=expected):
            c.read(DOC,REV)
    invalid = dict(one)
    del invalid["snapshot_sha256"]
    with pytest.raises(EvidenceError,match="revision manifest"):
        client(response(invalid)).revision(DOC,REV)


def test_proxy_environment_does_not_affect_evidence_client(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY","http://127.0.0.1:9999")
    monkeypatch.setenv("HTTPS_PROXY","http://127.0.0.1:9999")
    c = EvidenceClient("http://127.0.0.1:19491","fixture")
    assert not any(hasattr(handler,"proxies") and handler.proxies for handler in c._opener.handlers)
