from hashlib import sha256
from copy import deepcopy

import pytest
from knowledge_engine.combined_research import combine

def page(text):
    return {"document_id":"a"*64,"revision_id":"b"*64,"physical_page":1,"page_number":1,
            "text":text,"text_sha256":sha256(text.encode()).hexdigest(),"extraction_status":"partial"}

def model(p):
    return {k:p[k] for k in ("document_id","revision_id","page_number","text_sha256")} | {
        "exact_quote":p["text"],"char_start":0,"char_end":len(p["text"]),
        "anchor_status":"exact_unique_text","status":"approved"}

def test_preserves_same_value_occurrences_and_never_promotes():
    p=page("FIR No. 123/2031. FIR No. 123/2031. Other item date: 2031-01-01.")
    r=model(p)
    old=deepcopy(r)
    out=combine([p],[r])
    assert len(out)==3 and list(o["extractor"] for o in out).count("deterministic-v2")==2
    assert all(o["status"]=="unresolved" for o in out)
    assert r==old and out[1]["evidence"]["char_start"]!=out[2]["evidence"]["char_start"]

def test_wrong_revision_or_changed_text_is_not_accepted():
    p=page("FIR No. 123/2031.")
    with pytest.raises(ValueError,match="Foreign"):
        combine([p],[model(p)|{"revision_id":"c"*64}])
    with pytest.raises(ValueError,match="invalid"):
        combine([p|{"text":"FIR No. 124/2031."}],[])

def test_bad_model_quote_survives_unresolved_without_literal_proof():
    p=page("CNR: ABFE019812342031.")
    out=combine([p],[model(p)|{"char_end":2}])
    assert not out[0]["literal_quote_anchored"]
    assert all(o["status"]=="unresolved" for o in out)
