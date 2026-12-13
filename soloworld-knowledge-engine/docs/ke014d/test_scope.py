from pilot import packet
from scope_pilot import choose_scope
CASE={"text":"Permit X belongs to Ada. Permit Y belongs to Veena.","a":[0,8,"property_identifier"],"b":[20,23,"person"]}
def test_two_different_rows_reject():
    p,b,pair,_=packet(CASE|{"b":[45,50,"person"]})
    assert choose_scope(p,b,pair,[{"start":0,"end":24},{"start":25,"end":51}])[1] is None
def test_narrow_reviewed_scope():
    p,b,pair,_=packet(CASE)
    r=choose_scope(p,b,pair,[{"start":0,"end":24}])[1]
    assert r["start"]==0 and r["end"]==24
    assert choose_scope(p,b,pair,[{"start":0,"end":24},{"start":17,"end":50}])[0]=="ambiguous_overlap"
