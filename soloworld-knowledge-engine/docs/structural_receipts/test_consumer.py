import pytest
from consumer import digest,observe

def shape():
    t="Record: R-7 | Order number: GO 123 | Issue date: 1 April"
    a={"document_id":digest("x"),"revision_id":digest("rev"),"source_sha256":digest("PDF"),"physical_page":1,
       "text_sha256":digest(t),"text":t,"redacted":False,"extraction_status":"extracted_unverified"}
    f={"fragment_id":0,"canonical_span":[0,len(t)],"anchor_status":"exact_unique","text":t}
    fields=[]
    for label,value,kind in (("Record","R-7","record_id"),("Order number","GO 123","order_number"),("Issue date","1 April","issue_date")):
        l=t.index(label);v=t.index(value)
        fields.append({"kind":kind,"fragment_id":0,"label_span":[l,l+len(label)],"value_span":[v,v+len(value)],
                      "assertion":"literal_printed_label_only"})
    b={k:v for k,v in a.items() if k not in ("text","extraction_status")}|{"schema":"rag.structural_evidence_receipt.v1",
       "page_status":"extracted_unverified","observation_only":True,"eligible_for_semantic_extraction":False,"eligible_for_consolidation":False,
       "approved":False,"fragments":[f],"explicit_fields":fields,"explicit_record_bounds":[{"fragment_id":0,"canonical_span":[0,len(t)],
       "authority":"same_line_explicit_fields_only","record_value_span":fields[0]["value_span"]}]}
    return a,b

def test_only_context_pairs():
    a,b=shape(); c=observe(a,b)
    assert len(c["endpoints"])==2 and c["context_pairs"][0]["relation_candidate"]=="order_number:issue_date"
    assert not c["context_pairs"][0]["eligible_for_approval"]

def test_partial_and_experimental_held():
    a,b=shape()
    assert observe(a|{"extraction_status":"partial"},b|{"page_status":"partial"})["hold"]=="partial"
    with pytest.raises(ValueError):observe(a,b|{"revision_id":digest("wrong")})
    with pytest.raises(ValueError):observe(a,b|{"experimental_revision_id":digest("new")})
    with pytest.raises(ValueError):observe(a,b|{"eligible_for_semantic_extraction":True})
def test_another_row_cannot_supply_field():
    a,b=shape()
    b["explicit_fields"][1]["fragment_id"]=20
    with pytest.raises(ValueError):observe(a,b)
