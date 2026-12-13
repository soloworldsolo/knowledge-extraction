import pytest
import json
from hybrid import KEYS,digest,register,classify,discover,verified_regions

TEXT="Tender ID: AB-240/2026 | Estimate: ₹50,000\nManager: N. Kala"
def make(text=TEXT,status="extracted_unverified"):
    p=dict(zip(KEYS,(digest("doc"),digest("rev"),1,digest(text))))|{"text":text,"extraction_status":status}
    return p,tuple(p[k] for k in KEYS)
def fields(p,b,end=None):
    return [dict(zip(KEYS,b))|{"start":0,"end":end or len(p["text"]),"kind":"verified_table_row"}]
def body(s,o,quote=TEXT.splitlines()[0],t="estimate",c="record_fact"):
    return json.dumps({"relations":[dict(subject=s,object=o,quote=quote,type=t,classification=c)],"abstention":None})
def pair(e):
    return next(k for k,x in e.items() if x["category"]=="tender_contract"),next(k for k,x in e.items() if x["category"]=="money")
def test_valid():
    p,b=make(); e=register(p,b); s,o=pair(e); out=classify(p,b,e,body(s,o),fields(p,b))
    assert len(out[0])==len(out[1])==1
    row=out[1][0]
    assert row["status"]=="provisional" and not row["approved"] and not row["eligible_for_consolidation"]
    assert p["text"][row["char_start"]:row["char_end"]]==row["exact_quote"]
def test_no_trusted_structure():
    p,b=make(); e=register(p,b); s,o=pair(e); out=classify(p,b,e,body(s,o))
    assert len(out[0])==1 and not out[1] and out[2]["no_common_verified_record"]
def test_reverse():
    p,b=make(); e=register(p,b); s,o=pair(e)
    assert classify(p,b,e,body(o,s),fields(p,b))[2]["incompatible_endpoint"]
def test_neighboring():
    s="Tender ID: AB-240/2026\nEstimate: ₹50,000"
    p,b=make(s); e=register(p,b); si,oi=pair(e)
    r=fields(p,b,s.index("\n"))
    assert classify(p,b,e,body(si,oi,s),r)[2]["no_common_verified_record"]
def test_modified_quote():
    p,b=make(); e=register(p,b)
    assert classify(p,b,e,body(*pair(e),TEXT.splitlines()[0].replace("50,000","50,001")),fields(p,b))[2]["quote_not_unique_exact"]
def test_unknown_endpoint():
    p,b=make();e=register(p,b)
    assert classify(p,b,e,body("e999",pair(e)[1]),fields(p,b))[2]["invalid_id_or_type"]
def test_source_mismatch():
    p,b=make(); e=register(p,b);e[pair(e)[1]]["physical_page"]=99
    with pytest.raises(ValueError): classify(p,b,e,body(*pair(e)),fields(p,b))
def test_partial_and_digest():
    p,b=make(status="partial")
    with pytest.raises(ValueError): register(p,b)
    p,b=make(); p["text"]+="."
    with pytest.raises(ValueError): register(p,b)
def test_wrong_region():
    p,b=make(); r=fields(p,b); r[0]["revision_id"]="other"
    with pytest.raises(ValueError): verified_regions(p,b,r)
def test_mixed_unicode_and_repetition():
    p,b=make("Order: அழகுநகர் office. Kala acted; Kala filed.")
    out=discover(p,b,json.dumps({"entities":[{"literal":"அழகுநகர்","category":"organization"},
        {"literal":"Kala","category":"person"},{"literal":"நகர்","category":"organization"}]},ensure_ascii=False))
    assert [x["literal"] for x in out]==["அழகுநகர்"]
def test_valid_empty_vs_abstention():
    p,b=make(); e=register(p,b)
    assert classify(p,b,e,'{"abstention":null,"relations":[]}')[3]=="empty"
    assert classify(p,b,e,'{"abstention":"ambiguous","relations":[]}')[3]=="ambiguous"
def test_duplicate_keys_and_approval_rejected():
    p,b=make(); e=register(p,b)
    with pytest.raises(ValueError): classify(p,b,e,'{"abstention":null,"relations":[],"relations":[]}')
    obj=json.loads(body(*pair(e))); obj["relations"][0]["approved"]=True
    assert classify(p,b,e,json.dumps(obj),fields(p,b))[2]["row_schema"]
def test_quoted_allegation_not_finding():
    p,b=make(TEXT.splitlines()[0]+"; claimed by an unverified witness.")
    e=register(p,b)
    assert classify(p,b,e,body(*pair(e),c="finding"),fields(p,b))[2]["negated_or_status_uncertain"]
def test_sibling_success_preserved():
    p,b=make();e=register(p,b); o=json.loads(body(*pair(e)))
    o["relations"].insert(0,{"subject":"missing"})
    x=classify(p,b,e,json.dumps(o),fields(p,b))
    assert len(x[1])==1 and x[2]["row_schema"]==1
