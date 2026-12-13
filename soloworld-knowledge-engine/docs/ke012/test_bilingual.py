"""Development examples, not held-out labels; all values are fictional."""
from hashlib import sha256

import pytest
from knowledge_engine.structured_probe_v2 import bilingual_mentions, mentions
from knowledge_engine.structured_probe import mentions as v1_mentions


def page(s,state="partial"):
    p=dict(document_id="a"*64,revision_id="b"*64,physical_page=7,text=s,
           text_sha256=sha256(s.encode()).hexdigest(),extraction_status=state)
    return p,tuple(p[x] for x in ("document_id","revision_id","physical_page","text_sha256"))


def find(s):
    p,b=page(s)
    return bilingual_mentions(p,expected_binding=b)


@pytest.mark.parametrize("text,cat,value",[
    ("Government Order No. 178, dated 2033-10-08.","government_order","Government Order No. 178"),
    ("அரசாணை (நிலை) எண்: ௫௯; தேதி: ௧௬/௦௨/௨௦௪௧.","government_order","அரசாணை (நிலை) எண்: ௫௯"),
    ("புல எண்: ௬௬/௩ஆ; Adjacent ditch.","survey_number","புல எண்: ௬௬/௩ஆ"),
    ("Sub-division No. 62/8C; noise.","survey_number","Sub-division No. 62/8C"),
    ("ஒப்பந்தப்புள்ளி எண்: 2089_MOCK_123455_2","tender_contract","ஒப்பந்தப்புள்ளி எண்: 2089_MOCK_123455_2"),
    ("Work Order No.: INFRA/2063/022.","tender_contract","Work Order No.: INFRA/2063/022"),
    ("Patta No. 705/9.","property_identifier","Patta No. 705/9"),
    ("நேரம்: ௧௨:௪௫ மாலை.","time","௧௨:௪௫ மாலை"),
    ("Payment: ரூபாய் ௯.௨௫ கோடி.","money","ரூபாய் ௯.௨௫ கோடி"),
    ("Demo: 4.25 lakh rupees.","money","4.25 lakh rupees"),
    ("Prior Case No. 35 of 2083","prior_case","Prior Case No. 35 of 2083"),
    ("Trial Case No. 55 of 2083","case_identifier","Trial Case No. 55 of 2083"),
    ("தற்போதைய வழக்கு எண்: ௨௬/௨௦௪௯","current_case","தற்போதைய வழக்கு எண்: ௨௬/௨௦௪௯"),
    ("Evidence: சான்று ஆவணம் எண் P-௮.","exhibit_document","சான்று ஆவணம் எண் P-௮"),
    ("பிரிவு ௮(௨); தலைப்பு.","act_section","பிரிவு ௮(௨)"),
    ("Title: Sub-Inspector of Police, Person Z","designation","Sub-Inspector of Police"),
    ("துறை: வருவாய் மற்றும் பேரிடர் மேலாண்மைத் துறை;","department","வருவாய் மற்றும் பேரிடர் மேலாண்மைத் துறை"),
    ("௧௪.௫ சதவீதம் என்ற வரம்பு.","quantity","௧௪.௫ சதவீதம்"),
])
def test_development_controls(text,cat,value):
    got=[x for x in find(text) if x["category"]==cat]
    assert value in {x["literal"] for x in got}
    for x in got:
        assert text[x["char_start"]:x["char_end"]]==x["literal"]
        assert text[x["quote_start"]:x["quote_end"]]==x["exact_quote"]
        assert not x["approved"] and not x["ownership_asserted"] and not x["eligible_for_consolidation"]


def test_confirmed_case_labels_are_not_inferred_from_neighbors():
    s="Appeal Case No. 42 of 2073\nCurrent record: Case No. 53 of 2042"
    r=[x for x in find(s) if x["category"]=="case_identifier"]
    assert {(x["literal"],x["printed_case_role"]) for x in r}=={
        ("Appeal Case No. 42 of 2073","appellate"),("Case No. 53 of 2042",None)
    }


def test_exact_monetary_representation_and_ambiguous_date():
    r=find("தேதி: ௦௩/04/௨௦௪௦; ரூ. 1,௨௩,456.75; ₹1,2,345; 6 lakh chairs.")
    dates=[x for x in r if x["category"]=="date"]
    assert [(x["literal"],x["normalized"]) for x in dates]==[("௦௩/04/௨௦௪௦",None)]
    money=[x for x in r if x["category"]=="money"]
    assert [(x["literal"],x["normalized"]) for x in money]==[("ரூ. 1,௨௩,456.75",{"currency":"INR","amount":"123456.75"})]


def test_repeat_and_cross_revision_are_not_collapsed():
    p,b=page("புல எண்: 25/2A\nபுல எண்: 25/2A")
    old=bilingual_mentions(p,expected_binding=b)
    assert len(old)==2 and old[0]["char_start"]!=old[1]["char_start"]
    p["revision_id"]="c"*64
    with pytest.raises(ValueError): bilingual_mentions(p,expected_binding=b)


@pytest.mark.parametrize("s",["Survey No. 22/OX/","Patta No. 74/??","Tender ID: 2041_ABCD_00O39_1",
"Current Case No. 44 / 20O4","Date: 31/02/2073","Time: 23:87","G.O. No. 84/O",
"அரசாணை எண்: 1௦O","Department:\nCivil Supplies Department","₹1,2,345"])
def test_no_prefix_hallucination_or_ocr_repair(s):
    assert not find(s)


def test_order_header_date_is_linked_only_through_printed_marker():
    a=find("G.O. (Ms) No. 217, dated 2077-01-08.\nDate: 2077-01-14.")
    dates=[d for d in a if d["category"]=="date"]
    assert len(dates)==2 and dates[0]["printed_order_context"]["literal"]=="G.O. (Ms) No. 217"
    assert "printed_order_context" not in dates[1]


def test_previously_qualified_sidecar_dimensions_stable():
    p,b=page("Crime No. 73/2036; குற்ற எண்: ௨௩/௨௦௬௫. CNR No.: BCTS010005902066. Crime No. 73/2036.")
    keys=("category","char_start","char_end","quote_start","quote_end","literal","exact_quote","normalized")
    extract=lambda xs:[tuple(r[k] for k in keys) for r in xs if r["category"] in {"fir_crime","cnr"}]
    target=extract(v1_mentions(p))
    assert len(target)==4 and target==extract(mentions(p))==extract(bilingual_mentions(p,expected_binding=b))
