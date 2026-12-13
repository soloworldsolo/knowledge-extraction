"""Focused structural invariants. The blinded multilingual fixture is separate."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import pytest

from recovery import arm_result, spans


def config(text,q,attrs=None,partial=True):
    k=("test-document","test-revision",2); digest=sha256(text.encode()).hexdigest()
    p=dict(document_id=k[0],revision_id=k[1],physical_page=k[2],text_sha256=digest,
           extraction_status="partial" if partial else "extracted_unverified",text=text)
    r=dict(page_number=k[2],knowledge_type="statement",extracted_statement=q,attributes=attrs or {})
    hits=spans(text,q,align=False)
    c=dict(document_id=k[0],revision_id=k[1],page_number=k[2],text_sha256=digest,
           candidate_id="test",knowledge_type=r["knowledge_type"],exact_quote=q,extracted_statement=q,
           evidence_class="explicit_statement",page_extraction_status=p["extraction_status"],
           anchor_status="unresolved_text",validation_status="quarantined",char_start=None,char_end=None)
    c.update({f:v for f,v in (attrs or {}).items() if f in ("subject","predicate","object","attribution","evidence_class")})
    if len(hits)==1:
        lo,hi=hits[0]; c.update(anchor_status="exact_unique_text",validation_status="verified",char_start=lo,char_end=hi)
    return p,c,r,{k:digest}


def test_offsets_canonical_not_model_and_partial():
    case=config("நாள்:\t1 மே 2084.","நாள்: 1 மே 2084.",{"date":"1 மே 2084"})
    r=arm_result(*case,typed=True,anchor=True)
    assert r["anchor"]["model_quote"]!=r["anchor"]["canonical_quote"]
    assert r["fields"][0]["canonical_value"]=="1 மே 2084"
    assert all(not x["approved"] and not x["eligible_for_consolidation"] for x in [r["anchor"],*r["fields"]])


def test_context_is_not_typed():
    case=config("Date: 02 May 2050.","Date: 02 May 2050.",{})
    assert not arm_result(*case,typed=True,anchor=True)["fields"]


def test_no_mutation_and_two_disjoint_fields():
    case=config("Location: Hill Run. Date: 02 May 2050.","Location: Hill Run. Date: 02 May 2050.",
                {"location":"Hill Run","date":"02 May 2050","subject":"not a source claim",
                 "predicate":"seen","object":"another value","attribution":"test only"})
    snap=deepcopy(case)
    res=arm_result(*case,typed=True,anchor=False)
    assert len(res["fields"])==2 and case==snap
    assert all(not x["ownership_asserted"] for x in res["fields"])


@pytest.mark.parametrize("text,q",[
    ("Alpha 3. Alpha\t3.","Alpha  3."),
    ("Amount 100.","Amount 100!"),
    ("அளவு ௪.","அளவு 4."),
    ("Item 007.","Item O07."),
])
def test_ambiguous_or_nonwhitespace(text,q):
    assert arm_result(*config(text,q),typed=True,anchor=True)["anchor"] is None


@pytest.mark.parametrize("key,value",[("revision_id","wrong"),("document_id","wrong"),("page_number",True),("page_number",3),("text_sha256","0"*64)])
def test_wrong_provenance(key,value):
    p,c,r,h=config("Place. Date 02 May 2050.","Date 02 May 2050.",{"date":"02 May 2050"})
    c[key]=value
    o=arm_result(p,c,r,h,typed=True,anchor=True)
    assert o["anchor"] is None and not o["fields"]


def test_distinct_amounts_not_deduced_by_joining():
    case=config("Folio K: total payable 16 credits.\nFolio L: total payable 91 credits.",
                "Folio K: total payable 16 credits. Folio L: total payable 91 credits.",{"amount":"91 credits"})
    out=arm_result(*case,typed=True,anchor=True)
    assert out["anchor"] and not out["fields"]


def test_inherited_exact_stays_but_new_field_holds_on_whitespace_duplicate():
    case=config("Date: 02 May 2050.\nDate:  02 May 2050.","Date: 02 May 2050.",{"date":"02 May 2050"})
    out=arm_result(*case,typed=True,anchor=True)
    assert case[1]["anchor_status"]=="exact_unique_text"
    assert out["anchor"] is None and not out["fields"]
    assert out["reason"]=="new_field_quote_whitespace_ambiguous"
