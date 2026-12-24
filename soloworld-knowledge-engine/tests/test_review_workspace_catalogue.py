"""HTTP coverage for intentionally synthetic read-only, current KE snapshots."""
from contextlib import contextmanager
import json
import threading
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_collaborative import ADMIN, USER, CID, CID2, D, R, H, S, UNRES, REV, PAGE_DIGEST, PAGE_TEXT, Evidence, raw, review_path
from knowledge_engine.collaborative import Workspace
from knowledge_engine.collaborative_http import create_server

ROSTER = "/v1/workspace/revisions"
CANDIDATES = f"{ROSTER}/{D}/{R}/candidates"


@contextmanager
def client(workspace, enabled=True, approved_receipts=False):
    service = create_server(("127.0.0.1", 0), workspace, {"human-user":USER, "human-admin":ADMIN}.get,
                            poll_interval=None, review_catalogue=enabled, approved_receipts=approved_receipts)
    worker = threading.Thread(target=service.serve_forever)
    worker.start()
    def send(path, token="human-user", body=None, **headers):
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        request = Request(f"http://127.0.0.1:{service.server_port}" + path, headers=headers,
                          data=None if body is None else json.dumps(body).encode())
        try:
            with urlopen(request, timeout=3) as response:
                data = response.read()
                assert response.headers["Cache-Control"] == "no-store"
                return response.status, json.loads(data), len(data)
        except HTTPError as error:
            with error:
                return error.code, json.load(error), 0
    try:
        yield send
    finally:
        service.shutdown()
        service.server_close()
        worker.join()


def observed(cid, eligible, label, quote=None):
    record = raw(cid, eligible)
    quote = quote if quote is not None else record["exact_quote"]
    start=PAGE_TEXT.find(quote)
    # Custom read-only malformed/overlong synthetic rows retain their chosen
    # offset but are never treated as genuine current approval witnesses.
    start=start if start>=0 else 2
    return dict(record, knowledge_type=label, exact_quote=quote, extracted_statement=quote,
                char_start=start, char_end=start + len(quote))


def seed(path, evidence=None, rows=None):
    rows = rows if rows is not None else [observed(CID, True, "entity"),
                                         observed(CID2, True, "event"),
                                         observed(UNRES, False, "action")]
    workspace = Workspace(path, evidence or Evidence(), lambda *_: {"status":"complete", "candidates":rows})
    assert workspace.poll_once() == "complete"
    return workspace


def test_feature_default_off_and_legacy_api_still_works(tmp_path):
    with client(seed(tmp_path/"state"), enabled=False) as send:
        assert send(ROSTER)[0] == 404 and send(CANDIDATES+"?view=provisional")[0] == 404
        assert send("/v1/revisions")[1]["revisions"][0]["snapshot_sha256"] == S


def test_actual_workspace_http_scope_review_generation_and_bilingual_filter(tmp_path):
    with client(seed(tmp_path/"state")) as send:
        assert send(ROSTER, token=None, **{"X-API-Key":"synthetic machine"})[0] == 401
        assert send(ROSTER, token="synthetic-machine")[0] == 401
        status, body, _ = send(ROSTER)
        assert status == 200 and body["total"] == 1 and not body["withheld"]
        assert body["revisions"][0]["source_sha256"] == H
        start = send(CANDIDATES+"?view=provisional&limit=1")[1]
        assert start["total"] == 2 and start["next_offset"] == 1
        assert start["source_sha256"] == H and start["snapshot_sha256"] == S
        first = start["candidates"][0]
        proof = first["evidence"]
        assert first["candidate_id"] == CID and first["status"] == "provisional" and first["eligible"]
        assert proof["candidate_id"] == first["candidate_id"]
        assert proof["text_sha256"] == PAGE_DIGEST and proof["char_end"] - proof["char_start"] == len(proof["exact_quote"])
        next_page = CANDIDATES+"?"+urlencode({"view":"provisional","offset":1,"limit":1,"generation":start["generation"]})
        assert send(next_page)[1]["candidates"][0]["candidate_id"] == CID2
        status, match, _ = send(CANDIDATES+"?"+urlencode({"view":"provisional","kind":"event","q":"இனியா"}))
        assert status == 200 and match["candidates"][0]["candidate_id"] == CID2 and match["total"] == 1
        assert send(next_page+"&kind=entity")[0] == 409
        assert send(CANDIDATES+"?view=provisional&offset=1")[0] == 422
        denied = send(review_path(), "human-user", {"action":"approve","version":1,"reason":"test"},
                      **{"Content-Type":"application/json"})
        assert denied[0] == 403
        accepted = send(review_path(), "human-admin", {"action":"approve","version":1,"reason":"test"},
                        **{"Content-Type":"application/json"})
        assert accepted[0] == 200 and accepted[1]["candidate"]["status"] == "approved"
        assert send(next_page)[0] == 409
        assert send(CANDIDATES+"?view=approved")[1]["candidates"][0]["version"] == 2
        assert send(review_path(), "human-admin", {"action":"reject","version":1,"reason":"test"},
                    **{"Content-Type":"application/json"})[0] == 409


def test_unresolved_and_rejected_never_publish_hidden_text(tmp_path):
    with client(seed(tmp_path/"state")) as send:
        hit = send(CANDIDATES+"?view=unresolved")[1]["candidates"][0]
        assert not hit["eligible"] and hit["evidence"]["knowledge_type"] == "action"
        assert "exact_quote" not in hit["evidence"] and "extracted_statement" not in hit["evidence"]
        assert send(CANDIDATES+"?"+urlencode({"view":"unresolved","q":"தமிழ் evidence"}))[1]["total"] == 0
        rejected = send(review_path(CID), "human-admin", {"action":"reject","version":1,"reason":"test"},
                        **{"Content-Type":"application/json"})
        assert rejected[0] == 200
        assert send(CANDIDATES+"?view=rejected")[1]["candidates"] == [
            {"candidate_id":CID,"version":2,"status":"rejected"}]
        assert send(CANDIDATES+"?view=rejected&q=Iniya")[1]["total"] == 0


def test_managed_withholding_does_not_leak_historical_original(tmp_path):
    path = tmp_path/"state"
    seed(path)
    class Unavailable:
        def documents(self):
            raise AssertionError("Guarded roster must not access or admit authority")
        def reconcile(self, *_):
            raise AssertionError("Catalogue cannot use reconciliation as admission")
    guarded = Workspace(path, Unavailable(), lambda *_: None, activation_reconciliation=True)
    with client(guarded) as send:
        expected = {"total":0,"next_offset":None,"generation":None,"withheld":True}
        assert send(ROSTER)[1] == dict(expected, revisions=[])
        assert send(CANDIDATES+"?view=provisional")[1] == dict(expected, candidates=[],
                                                              source_sha256=None, snapshot_sha256=None)
        rejected = send(review_path(CID), "human-admin", {"action":"reject","version":1,"reason":"test"},
                        **{"Content-Type":"application/json"})
        assert rejected[1] == {"candidate":{"candidate_id":CID,"version":2,"status":"rejected"}}
        assert send(CANDIDATES+"?view=rejected")[1]["total"] == 0


def test_stale_and_concurrent_revision_change_fails_closed(tmp_path):
    class Source:
        def __init__(self):
            self.calls = 0
            self.retired = False
            self.restart_fence = False
        def documents(self):
            self.calls += 1
            if self.retired or (self.restart_fence and self.calls % 2 == 0):
                return {"documents":[dict(REV, snapshot_sha256="7"*64)]}
            return {"documents":[REV]}
    authority = Source()
    with client(seed(tmp_path/"state", authority)) as send:
        authority.calls = 0
        authority.restart_fence = True
        assert send(CANDIDATES+"?view=provisional")[0] == 409
        authority.retired = True
        status, response, _ = send(CANDIDATES+"?view=provisional")
        assert status == 404 and "candidates" not in response


def test_wire_bound_shortens_page_without_skipping_records(tmp_path):
    # Two same-length evidence strings per row; ensure each item fits alone,
    # but returned page must split before exceeding the byte bound.
    rows = [observed(f"cand-{i:016x}", True, "statement", str(i)+"x"*7100) for i in range(9)]
    with client(seed(tmp_path/"state", rows=rows)) as send:
        offset = 0
        visited = []
        params = {"view":"provisional", "limit":40}
        while offset is not None:
            status, body, size = send(CANDIDATES+"?"+urlencode(dict(params,offset=offset)))
            assert status == 200 and size <= 48*1024 and body["total"] == len(rows)
            assert body["candidates"]
            visited.extend(x["candidate_id"] for x in body["candidates"])
            params["generation"] = body["generation"]
            offset = body["next_offset"]
        assert visited == [x["candidate_id"] for x in rows]
        assert send(CANDIDATES+"?view=provisional&limit=41")[0] == 422
        assert send(CANDIDATES+"?view=provisional&view=approved")[0] == 422
        assert send(ROSTER+"?q=hidden")[0] == 422
