import pytest
from replay import h,verify_pair

def paper():
    p={"physical_page":1,"document_id":h("d"),"revision_id":h("old"),"text":"Body","text_sha256":h("Body"),"extraction_status":"partial"}
    source=h("PDF")
    b=[p["document_id"],p["revision_id"],source,1,p["text_sha256"]]
    s={"binding":b,"verified":[{"id":"f1","source_id":"physical","binding":b,"text":"Page: 1","kind":"printed_page",
        "physical_page":1,"lane":"verified_footer_metadata","eligible_for_semantic_extraction":False,
        "eligible_for_consolidation":False,"approved":False}]}
    new="Body\nPage: 1"
    x={"source_sha256":source,"physical_page":1,"parent_revision_id":p["revision_id"],"parent_page_sha256":p["text_sha256"],
       "experimental_revision_id":h("new"),"text":new,"text_sha256":h(new),"body_range":[0,4],"extraction_status":"partial",
       "new_semantic_eligibility":False,"approved":False,"regions":[{"native_item_id":"f1","source_line_id":"physical","lane":"verified_footer_metadata","canonical_span":[5,len(new)]}]}
    return p,s,x,source

def test_exact_offline_scope():
    p,s,x,src=paper()
    assert verify_pair(p,s,x,src)[0][:2]==(5,12)

def test_experimental_source_never_overrides_baseline():
    p,s,x,src=paper()
    for change in ({"new_semantic_eligibility":True},{"extraction_status":"extracted_unverified"},
                   {"text":"Altered","text_sha256":h("Altered")},{"parent_revision_id":h("wrong")},{"regions":[]}):
        with pytest.raises(ValueError):verify_pair(p,s,x|change,src)
