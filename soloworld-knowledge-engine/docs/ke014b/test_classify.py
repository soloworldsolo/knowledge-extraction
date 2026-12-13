import pytest
from pilot import packet
from classify import request,parse,envelope
X={"text":"A: G.O. 17. It was issued on 19 March. Other entry has a different date.","a":[3,10,"government_order"],"b":[29,37,"date"],"region":[0,37]}
def test_regions_are_bound_and_are_not_adjacent_text():
    p,b,r,rr=packet(X)
    assert "Other entry" in request("combined",p,b,r)
    assert "Other entry" not in request("scoped",p,b,r,rr)
    with pytest.raises(ValueError):request("scoped",p,b,r,rr|{"physical_page":2})
    with pytest.raises(ValueError):request("scoped",p,b,r,rr|{"end":13})
def test_no_approval_and_exact_slice():
    p,b,r,rr=packet(X)
    out=parse("combined",'{"direction":"ab","kind":"date","status":"record_fact","qualifier":"issue_date"}')
    f=envelope(p,b,r,out,rr)
    assert not f["approved"] and not f["eligible_for_consolidation"] and f["status"]=="unresolved"
    assert f["anchor"][2]==p["text"][:37]
    assert envelope(p,b,r,out|{"status":"unknown"}) is None
def test_no_fabricated_span_or_partial_pages():
    p,b,r,rr=packet(X)
    with pytest.raises(ValueError):request("combined",p,b,r|{"B":r["B"]|{"literal":"other"}})
    with pytest.raises(ValueError):packet(X|{"extraction_status":"partial"})
def test_malformed_is_not_unrelated():
    with pytest.raises(ValueError):parse("direction",'{"direction":"unrelated","direction":"ab","kind":"date"}')
    with pytest.raises(ValueError):parse("direction",'{"direction":"ab","kind":"invented"}')
    with pytest.raises(ValueError):parse("direction",'{"direction":"ab","kind":"date","approve":true}')
    assert parse("direction",'{"direction":"unrelated","kind":"not_applicable"}')["direction"]=="unrelated"
