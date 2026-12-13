"""Fictional development probes, separate from the blinded qualification panel."""
from hashlib import sha256
import pytest

from contextual import derive
from knowledge_engine.structured_probe import mentions


def envelope(text):
    p=dict(document_id="a"*64,revision_id="b"*64,physical_page=2,text_sha256=sha256(text.encode()).hexdigest(),
           text=text,extraction_status="partial")
    return p,(p["document_id"],p["revision_id"],p["physical_page"],p["text_sha256"])


def get(text, active=True):
    p,b=envelope(text)
    return derive(p,expected_binding=b,contextual=active)


def edge_types(r):
    return [x["relationship_type"] for x in r["relationships"]]


@pytest.mark.parametrize("text,predicate",[
    ("Person: Elin R. | Designation: Deputy Tahsildar","has_designation"),
    ("பெயர்: செல்வி கயல் | பதவி: மண்டல அலுவலர்","has_designation"),
    ("Representative: Nora J. | Organization: Lantern Works","affiliated_with"),
    ("Tender ID: 2038_TSTX_00059_1 | Estimated amount: ₹32,000","has_amount"),
    ("அரசாணை எண்: ௪௩ | வெளியிட்ட துறை: நிதித் துறை | வழங்கிய தேதி: ௧௩/௦௮/௨௦௪௧","issued_by"),
    ("Government order: G.O. No. 46 | Issue date: 17/08/2042","dated"),
    ("Property ID: CH/17/2039 | Owner: Kavi Das","owned_by"),
    ("Event: Permit issued | Time: 16:58","occurred_at"),
    ("Actor: Mira Q. | Action: approved | Object: water permit","performed"),
    ("Actor: Mira Q. | Action: approved | Object: water permit","acted_on"),
    ("Current case: Crl.A. No. 75 of 2045 | Appealed from: C.C. No. 80 of 2040","appealed_from"),
])
def test_explicit_structured_pairs(text,predicate):
    r=get(text)
    assert predicate in edge_types(r)
    occ={x["occurrence_id"]:x for x in r["observations"]}
    for link in r["relationships"]:
        assert not link["approved"] and not link["eligible_for_consolidation"]
        a,z=link["char_start"],link["char_end"]
        assert text[a:z]==link["exact_quote"]
        for n in ("subject_occurrence_id","object_occurrence_id"):
            o=occ[link[n]]
            assert a<=o["char_start"]<o["char_end"]<=z
            assert o["text_sha256"]==link["text_sha256"]


@pytest.mark.parametrize("text",[
    "Person: Vera M.\nDesignation: Deputy Tahsildar",
    "Person: Vera M. | Designation: Deputy Tahsildar | Remark: disputed",
    "Person: Vera M. | Person: A. Vel | Designation: Deputy Tahsildar",
    "Person: Vera M. or A. Vel | Designation: Deputy Tahsildar",
    "Property ID: CX/17/2039 | Person: Kavi Das",
    "Person: Mira Q. | Action: approved | Object: grant application",
    "Tender ID: 2038_TSTX_00059_1 | Amount: ₹32,000",
    "Tender ID: 2038_TSTX_00059_1 | Contract value: ₹32,000\nTender ID: 2038_TSTX_00059_1 | Contract value: ₹53,000",
    "Person: “Vera M.” | Designation: Deputy Tahsildar",
    "Current case: Crl.A. No. 75 of 2045 | Previous case: C.C. No. 80 of 2040",
])
def test_ambiguity_never_asserts_a_relationship(text):
    assert get(text)["relationships"]==[]


def test_proceeding_type_is_separate_from_case_role():
    text="Trial case: C.C. No. 75 of 2045\nPrevious case: Crl.A. No. 80 of 2040"
    r=get(text)
    assert {(x["role"],x["role_kind"]) for x in r["roles"]}=={("trial","proceeding_type"),("previous","contextual_role")}
    assert not r["relationships"]


def test_measurement_and_title_boundaries():
    r=get("5G signal reaches the Deputy Tahsildar; 5kg parcel. Time: 08:30 PM. Duration: 8 years. Head count: 12 persons.")
    obs={(x["category"],x["literal"]) for x in r["observations"]}
    assert ("quantity","5G") not in obs and ("quantity","5kg") in obs
    assert ("designation","Deputy Tahsildar") in obs and ("designation","Tahsildar") not in obs
    assert ("time","08:30 PM") in obs and ("time","08:30 PM.") not in obs
    assert ("quantity","8 years") in obs and ("quantity","12 persons") in obs


def test_fir_cnr_and_exact_offsets_unchanged():
    p,env=envelope("Crime No. 18/2044; CNR No.: ZPGL010020212041; குற்ற எண்: ௧௨/௨௦௪௬.")
    key=lambda x:(x["category"],x["char_start"],x["char_end"],x["literal"],x["exact_quote"])
    assert {key(x) for x in mentions(p) if x["category"] in {"fir_crime","cnr"}}=={
        key(x) for x in derive(p,expected_binding=env,contextual=True)["observations"] if x["category"] in {"fir_crime","cnr"}}
    with pytest.raises(ValueError):
        derive(p,expected_binding=(env[0],"c"*64,*env[2:]),contextual=True)


def test_distinct_namesake_occurrences_and_never_auto_approve():
    text="Person: Sola N. | Designation: Deputy Tahsildar\nPerson: Sola N. | Designation: Assistant Engineer"
    r=get(text)
    assert len(r["relationships"])==2
    assert len({e["subject_occurrence_id"] for e in r["relationships"]})==2
    assert all(not x["approved"] and not x["eligible_for_consolidation"] for x in r["observations"])
    assert not get(text,False)["relationships"]
