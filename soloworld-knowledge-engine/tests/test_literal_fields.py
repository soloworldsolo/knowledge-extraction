from knowledge_engine.literal_fields import literal_field_mentions
import pytest


@pytest.mark.parametrize(("sentence","attrs","expected"), [
    ("Name: Mira Sol; role: Registrar.", {"name":"Mira Sol","role":"Registrar"}, {"Mira Sol","Registrar"}),
    ("பெயர்: மலர் நாதன்; பதவி: ஆய்வாளர்.", {"name":"மலர் நாதன்","designation":"ஆய்வாளர்"}, {"மலர் நாதன்","ஆய்வாளர்"}),
    ("FIR No. 57/2025; Case No. P-81/2026.", {"fir_number":"57/2025","case_identifier":"P-81/2026"}, {"57/2025","P-81/2026"}),
    ("தேதி: 22-06-2025; வழக்கு: ௮௧/௨௦௨௬.", {"date":"22-06-2025","case_number":"௮௧/௨௦௨௬"}, {"22-06-2025","௮௧/௨௦௨௬"}),
    ("FIR No. 157/2025-A.", {"fir_number":"57/2025"}, set()),
    ("FIR No. 57/2025-A.", {"fir_number":"57/2025"}, set()),
    ("Date: 07/11/2025.", {"date":"2025-11-07"}, set()),
    ("Mira said Mira appeared.", {"name":"Mira"}, set()),
    ("Witness: Asha Pine.", {"designation":["Inspector",None],"name":{"text":"Asha Pine"}}, set()),
    ("Identity noted as unknown.", {"discovery_other":"unknown"}, set()),
])
def test_fresh_literal_field_controls(sentence,attrs,expected):
    text="Header\n"+sentence+"\nFooter: Mira."
    start=len("Header\n")
    result=literal_field_mentions(text,sentence,(start,start+len(sentence)),attrs)
    assert {x["literal"] for x in result}==expected
    assert all(text[x["char_start"]:x["char_end"]]==x["literal"] and x["status"]=="mention_only" for x in result)


def test_never_use_other_page_or_unanchored_candidate():
    text="Name: Mira Sol.\nName: Mari Vale."
    q="Name: Mira Sol."
    assert literal_field_mentions(text,q,None,{"name":"Mira Sol"})==[]
    assert literal_field_mentions(text,q,(0,len(q)),{"name":"Mari Vale"})==[]
    assert literal_field_mentions(text,q,(1,len(q)+1),{"name":"Mira Sol"})==[]
