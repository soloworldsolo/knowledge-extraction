"""Public minimal reproduction; private checkpoint files preserve the original fixture slices."""
import json
import pytest
from hybrid import KEYS,classify,digest,register

class StillAcceptsWrongClass(AssertionError):
    pass


@pytest.mark.xfail(strict=True,raises=StillAcceptsWrongClass,reason="KE-014 exact evidence gate does not independently establish statement class")
def test_exact_order_issue_date_cannot_be_upgraded_to_finding():
    t="Government order: G.O. No. 15/2026 | Issue date: 18.03.2026"
    b=(digest("fictional"),digest("revision"),1,digest(t))
    p=dict(zip(KEYS,b))|{"text":t,"extraction_status":"extracted_unverified"}
    e=register(p,b)
    s=next(i for i,r in e.items() if r["category"]=="government_order")
    o=next(i for i,r in e.items() if r["category"]=="date")
    r=[dict(zip(KEYS,b))|{"start":0,"end":len(t),"kind":"verified_table_row"}]
    good={"subject":s,"object":o,"type":"dated","classification":"record_fact","quote":t}
    wrapped=lambda x:json.dumps({"relations":[x],"abstention":None})
    assert len(classify(p,b,e,wrapped(good),r)[1])==1
    # This deliberately wrong class represents the failure family, not Qwen's unrecoverable raw label.
    bad=good|{"classification":"finding"}
    if classify(p,b,e,wrapped(bad),r)[1]:
        raise StillAcceptsWrongClass("a verbatim issue-date record is not an adjudicated finding")
