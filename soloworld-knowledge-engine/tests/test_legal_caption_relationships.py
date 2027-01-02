"""Synthetic fixtures for the opt-in literal CORAM relation, not model output."""

import hashlib
import json

import pytest

from knowledge_engine import cli
from knowledge_engine.atomic_discovery import discover
from knowledge_engine.evidence_client import EvidenceError
from knowledge_engine.legal_caption import SCHEMA, printed_role_literals


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def inputs(*pages):
    manifest = {key: sha(key) for key in ("document_id", "revision_id", "source_sha256", "snapshot_sha256")}
    return {**manifest, "page_count": len(pages)}, [
        {"document_id": manifest["document_id"], "revision_id": manifest["revision_id"],
         "physical_page": n, "text_sha256": sha(text), "text": text,
         "geometry": None, "extraction_status": status}
        for n, (text, status) in enumerate(pages, 1)
    ]


CAPTION = ("BEFORE THE RIVER BENCH OF FICTIONAL HIGH COURT\n"
           "      RESERVED ON : 15-01-2024\n"
           "      PRONOUNCED ON : 17-01-2024\n"
           "                 CORAM\n"
           "       THE HON'BLE MR.JUSTICE A.CEDAR")


def observed(result):
    block = result["legal_caption_relationships"]
    assert block["schema"] == SCHEMA
    return block["observations"]


def test_caption_relation_opt_in_exact_endpoints_source_attribution_and_offsets():
    # Multibyte characters precede the caption, so codepoint and UTF-8
    # offsets are demonstrably different. Names and court are fictional.
    text = "தமிழ் ⚖️\n   " + CAPTION + "\nCase No. 11 of 2024"
    m, p = inputs((text, "extracted_unverified"))
    baseline = discover(m, p)
    assert "legal_caption_relationships" not in baseline
    result = discover(m, p, legal_caption_relationships=True)
    rows = observed(result)
    assert len(rows) == 1
    assert result["discovery"] == baseline["discovery"]
    assert result["priority_review_ids"] == baseline["priority_review_ids"]
    row = rows[0]
    assert row["relation"] == "NAMED_IN_CORAM_OF"
    assert row["subject"]["type"] == "PERSON" and row["subject"]["literal"] == "A.CEDAR"
    assert row["object"]["type"] == "COURT" and row["object"]["literal"] == "THE RIVER BENCH OF FICTIONAL HIGH COURT"
    assert row["cue"]["literal"] == "CORAM"
    assert row["source_attribution"] == "judgment_caption_explicit_role"
    assert row["scope"] is None and row["context_binding"] is None and row["identity_scope"] is None
    assert row["scope_missing"] is False
    assert row["status"] == "provisional" and row["fact_validation_status"] == "not_verified"
    assert not row["approved"] and not row["eligible_for_consolidation"]
    assert row["id"] not in result["priority_review_ids"]
    assert row["physical_page"] == 1 and row["text_sha256"] == sha(text)
    assert all(row[k] == m[k] for k in ("document_id", "revision_id", "source_sha256", "snapshot_sha256"))
    assert row["evidence"]["literal"] == CAPTION
    for field in ("subject", "object", "cue", "evidence"):
        s = row[field]
        a, b = s["char_start"], s["char_end"]
        assert text[a:b] == s["literal"]
        assert s["utf8_start"] == len(text[:a].encode())
        assert s["utf8_end"] == len(text[:b].encode())
        assert s["utf8_start"] > a
        assert text.encode()[s["utf8_start"]:s["utf8_end"]] == s["literal"].encode()
        assert s["sha256"] == sha(s["literal"])
    assert observed(discover(m, p, legal_caption_relationships=True)) == rows


@pytest.mark.parametrize("text", [
    "The Court noted Justice A. Cedar appeared.\nCORAM",
    "CORAM\nTHE HON'BLE MR.JUSTICE A.CEDAR",
    CAPTION.replace("THE RIVER BENCH OF FICTIONAL HIGH COURT", "THE HIGH COURT"),
    CAPTION.replace("THE RIVER BENCH OF FICTIONAL HIGH COURT", "THE SAID HIGH COURT"),
    CAPTION.replace("RESERVED ON : 15-01-2024", "Counsel referred to another court"),
    CAPTION.replace("CORAM", "CORAM, as recited"),
    CAPTION.replace("A.CEDAR", "A. UNKNOWN"),
    CAPTION.replace("A.CEDAR", "A."),
    CAPTION.replace("A.CEDAR", "A. CEDAR AND B. WILLOW"),
    CAPTION.replace("A.CEDAR", "A. Cedar's"),
    CAPTION.replace("A.CEDAR", "A. Cedar’s"),
    CAPTION + "\n    Silva stated that.",
    CAPTION + "\n\n    de Silva stated that.",
    CAPTION + "\n\n" + CAPTION,
])
def test_unsupported_or_ambiguous_caption_withheld(text):
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []
    assert list(printed_role_literals(m, p[0])) == []


def test_caption_never_joins_physical_pages_or_admits_partial_or_tampered():
    a, b = CAPTION.split("CORAM", 1)
    m, p = inputs((a, "extracted_unverified"), ("CORAM" + b, "extracted_unverified"),
                  (CAPTION, "partial"), ("", "empty"))
    result = discover(m, p, legal_caption_relationships=True)
    assert observed(result) == []
    assert result["pages_withheld"] == {"partial": 1, "empty": 1}
    p[0]["text"] += "!"
    with pytest.raises(EvidenceError):
        discover(m, p, legal_caption_relationships=True)


def test_existing_discover_cli_optional_caption_artifact_no_model(tmp_path, monkeypatch, capsys):
    m, p = inputs((CAPTION + "\n\n" + COUNSEL_A, "extracted_unverified"))

    class Client:
        def __init__(self, *args):
            pass
        def read(self, doc, rev):
            assert (doc, rev) == (m["document_id"], m["revision_id"])
            return m, p

    def no_model(*args, **kwargs):
        pytest.fail("inference invoked by discover")

    monkeypatch.setattr(cli, "EvidenceClient", Client)
    monkeypatch.setattr(cli, "run_pass_a", no_model)
    monkeypatch.setattr(cli, "run_pass_b", no_model)
    out = tmp_path.resolve() / "caption_output"
    assert cli.main(["discover", "--document-id", m["document_id"], "--revision-id", m["revision_id"],
                     "--output", str(out), "--legal-caption-relationships"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["legal_caption_relationships"] == 2
    artifact = out / "atomic_discovery.json"
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert {r["relation"] for r in observed(json.loads(artifact.read_text()))} == {
        "NAMED_IN_CORAM_OF", "LISTED_COUNSEL_FOR"}
    assert not (out / "relationships.json").exists()
    assert not (out / "knowledge_candidates.json").exists()


COUNSEL_A = ("For Appellant :       Mr. A. Cedar\n"
             "                      Senior Advocate\n"
             "                      for B.Forest")
COUNSEL_B = ("For Respondent :     Ms.D.Rowan\n"
             "                      Government Advocate (Crl. Side)")


def test_counsel_scope_missing_exact_adjacent_block_and_no_secondary_inference():
    block = COUNSEL_A + "\n\n    " + COUNSEL_B
    # Earlier duplicate respondent listing is an ambiguous repeated quote:
    # no identity/scope is manufactured from that duplicate.
    text = "தமிழ்\n" + COUNSEL_B + "\n\nCrl A(MD) Nos. 11 of 2024\n\n    " + block
    m, p = inputs((text, "extracted_unverified"))
    result = discover(m, p, legal_caption_relationships=True)
    rows = observed(result)
    assert {(r["subject"]["literal"], r["object"]["literal"]) for r in rows} == {
        ("A. Cedar", "Appellant"), ("D.Rowan", "Respondent")}
    assert len(rows) == 2
    for row in rows:
        assert row["relation"] == "LISTED_COUNSEL_FOR"
        assert row["subject"]["type"] == "PERSON" and row["object"]["type"] == "PROCEEDING_PARTY"
        assert row["source_attribution"] == "judgment_caption_explicit_role"
        assert row["scope"] is None and row["scope_missing"] is True
        assert row["identity_scope"] is None and row["context_binding"] is None
        assert row["status"] == "provisional" and row["fact_validation_status"] == "not_verified"
        assert not row["approved"] and not row["eligible_for_consolidation"]
        assert row["id"] not in result["priority_review_ids"]
        assert row["evidence"]["literal"] == block
        for k in ("subject", "object", "cue", "evidence"):
            a = row[k]
            assert text[a["char_start"]:a["char_end"]] == a["literal"]
            assert text.encode()[a["utf8_start"]:a["utf8_end"]] == a["literal"].encode()
            assert a["sha256"] == sha(a["literal"])
        assert row["cue"]["literal"].startswith("For " + row["object"]["literal"])
    assert all(r["subject"]["literal"] != "B.Forest" for r in rows)


@pytest.mark.parametrize("text", [
    "For Appellant : Mr. Ashwin\n    Silva stated.\n    Senior Advocate",
    "For Appellant : Mr. A. Cedar and Ms. B. Forest\n    Senior Advocate",
    "For Appellant : Mr. A. Cedar\n    Unrelated material",
    "For Appellant : Mr. A. Cedar",
    "For Appellant : Mr. A. Cedar\n    Senior Advocate\n\n" + COUNSEL_A,
    "For Appellants : Mr. A. Cedar\n    Senior Advocate",
    "For Appellant : Mr. A. UNKNOWN\n    Senior Advocate",
    "For Appellant : Mr. A. Cedar's\n    Senior Advocate",
    "For Appellant : Mr. A. Cedar’s\n    Senior Advocate",
])
def test_incomplete_or_ambiguous_counsel_does_not_claim_relationship(text):
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []
    assert list(printed_role_literals(m, p[0])) == []


def test_single_complete_counsel_listing_keeps_scope_missing():
    m, p = inputs((COUNSEL_A, "extracted_unverified"))
    rows = observed(discover(m, p, legal_caption_relationships=True))
    assert len(rows) == 1
    assert rows[0]["evidence"]["literal"] == COUNSEL_A
    assert rows[0]["subject"]["literal"] == "A. Cedar"
    assert rows[0]["scope_missing"] is True


def test_internal_apostrophes_retained_with_explicit_caption_boundary():
    text = (CAPTION.replace("A.CEDAR", "A. O'Connor")
            + "\nCrl A(MD) Nos. 11 of 2024\n\n"
            + COUNSEL_A.replace("A. Cedar", "A. D’Silva"))
    m, p = inputs((text, "extracted_unverified"))
    rows = observed(discover(m, p, legal_caption_relationships=True))
    assert {(r["relation"], r["subject"]["literal"]) for r in rows} == {
        ("NAMED_IN_CORAM_OF", "A. O'Connor"), ("LISTED_COUNSEL_FOR", "A. D’Silva")}


@pytest.mark.parametrize("generic", ["HON'BLE", "HON’BLE", "HONBLE", "HONOURABLE",
                                     "HONORABLE", "HON.", "HON", "HON'BLE THE"])
def test_honorific_only_high_court_is_not_named_court(generic):
    text = CAPTION.replace("THE RIVER BENCH OF FICTIONAL HIGH COURT", f"THE {generic} HIGH COURT")
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


@pytest.mark.parametrize("designation", ["Senior Advocate", "Government Advocate",
                                         "Public Prosecutor", "Counsel",
                                         "Legal Aid Advocate", "Lawyer"])
def test_same_line_counsel_designation_not_a_person_name(designation):
    text = "For Appellant : Mr. A. Cedar " + designation + "\n    for B.Forest"
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


@pytest.mark.parametrize("text", [
    COUNSEL_A + "\n    For Appellant : Mr. B. Forest",
    "For Appellant : Mr. B. Forest\n    " + COUNSEL_A,
    COUNSEL_A + "\n    For Appellant : Mr. B. Unknown\n    Senior Advocate",
    COUNSEL_A + "\n    For Appellant :",
    COUNSEL_A + "\n    For Appellant : Mr. B. Forest Senior Advocate\n    for D.Rowan",
    COUNSEL_A + "\n    For Respondent : Mr. B. Forest",
])
def test_adjacent_incomplete_or_invalid_role_cue_withholds_whole_block(text):
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


@pytest.mark.parametrize("text", [
    COUNSEL_A + "\n\nCrl A(MD) Nos. 11 of 2024\n\nFor Appellant : Mr. B. Forest",
    "For Appellant : Mr. B. Forest\n\nCrl A(MD) Nos. 11 of 2024\n\n" + COUNSEL_A,
])
def test_nonadjacent_incomplete_role_does_not_suppress_other_case_listing(text):
    m, p = inputs((text, "extracted_unverified"))
    rows = observed(discover(m, p, legal_caption_relationships=True))
    assert len(rows) == 1 and rows[0]["subject"]["literal"] == "A. Cedar"
    assert rows[0]["evidence"]["literal"] == COUNSEL_A
    assert rows[0]["scope_missing"] is True


@pytest.mark.parametrize("text", [
    "For Appellant : Mr. ASH CEDAR OR BOB FOREST\n    Senior Advocate",
    "For Appellant : Mr. A. CEDAR UNVERIFIED\n    Senior Advocate",
    "For Appellant : Mr. ASH CEDAR ALLEGED\n    Senior Advocate",
    CAPTION.replace("A.CEDAR", "ASH CEDAR OR BOB FOREST"),
    CAPTION.replace("A.CEDAR", "A. CEDAR DISPUTED"),
])
def test_ambiguous_printed_caption_person_must_abstain(text):
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


@pytest.mark.parametrize("text", [
    CAPTION.replace("A.CEDAR", "A. CEDAR'S"),
    CAPTION.replace("A.CEDAR", "A. CEDAR’S"),
    "For Appellant : Mr. A. CEDAR'S\n    Senior Advocate",
    "For Appellant : Mr. A. CEDAR’S\n    Senior Advocate",
])
def test_terminal_uppercase_possessive_is_not_person_name(text):
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


@pytest.mark.parametrize("continuation", [
    "    with Ms. C. Rowan",
    "    unknown continuation",
    "    with Ms. C. Rowan\n\n",
])
def test_unsupported_counsel_continuation_withholds_duplicate_role_block(continuation):
    text = ("For Appellant : Mr. A. Cedar\n    Senior Advocate\n" + continuation
            + "\nFor Appellant : Mr. B. Forest\n    Senior Advocate")
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


@pytest.mark.parametrize("continuation", [
    "    with Ms. C. Rowan",
    "\n    de Silva",
])
def test_unsupported_counsel_continuation_withholds_single_listing(continuation):
    text = "For Appellant : Mr. A. Cedar\n    Senior Advocate\n" + continuation
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []

def test_explicit_printed_portal_footer_ends_complete_listing():
    footer = ("\n    __________\n    Page 1 of 22\n"
              "https://www.mhc.tn.gov.in/judis   ( Uploaded on: 01/01/2024 02:03:04 PM )")
    m, p = inputs((COUNSEL_A + footer, "extracted_unverified"))
    rows = observed(discover(m, p, legal_caption_relationships=True))
    assert len(rows) == 1 and rows[0]["evidence"]["literal"] == COUNSEL_A


@pytest.mark.parametrize("suffix", [
    "\n    __________\n    with Ms. C. Rowan",
    "\n\n    unknown heading\n" + COUNSEL_B,
])
def test_unrecognized_separator_does_not_validate_counsel_block(suffix):
    m, p = inputs((COUNSEL_A + suffix, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


@pytest.mark.parametrize("second", [
    CAPTION.replace("A.CEDAR", "B.FOREST AND C.ROWAN"),
    CAPTION.replace("A.CEDAR", "B."),
    CAPTION.replace("RESERVED ON : 15-01-2024", "Unrecognized layout"),
    "CORAM :\nTHE HON'BLE MR.JUSTICE B.FOREST",
    "BEFORE THE HIGH COURT",
])
def test_second_structural_caption_cue_withholds_singular_coram(second):
    text = CAPTION + "\nCrl A(MD) Nos. 11 of 2024\n\n" + second
    m, p = inputs((text, "extracted_unverified"))
    assert observed(discover(m, p, legal_caption_relationships=True)) == []


def test_printed_witness_designation_is_literal_provisional_edge():
    text = ("தமிழ்\nThe record states P.W-5\n\n    A. Willow, the Assistant Commissioner of Police.\n"
            "P.W-1 Sub Inspector -\n    B. Rowan, another officer.")
    m,p=inputs((text,"extracted_unverified"))
    baseline=discover(m,p)
    result=discover(m,p,legal_caption_relationships=True)
    assert {k:v for k,v in result.items() if k!="legal_caption_relationships"}==baseline
    rows=observed(result)
    assert {(r["relation"],r["subject"]["literal"],r["object"]["literal"]) for r in rows}=={
        ("DESIGNATED_AS","A. Willow","P.W-5"),("DESIGNATED_AS","B. Rowan","P.W-1")}
    for row in rows:
        assert row["subject"]["type"]=="PERSON" and row["object"]["type"]=="WITNESS_DESIGNATION"
        assert row["source_attribution"]=="judgment_printed_witness_designation"
        assert row["scope_missing"] is True
        assert row["scope"] is None and row["context_binding"] is None and row["identity_scope"] is None
        assert not row["approved"] and not row["eligible_for_consolidation"] and row["status"]=="provisional"
        assert row["id"] not in result["priority_review_ids"]
        for key in ("subject","object","cue","evidence"):
            span=row[key]; a,b=span["char_start"],span["char_end"]
            assert text[a:b]==span["literal"] and sha(span["literal"])==span["sha256"]
            assert text.encode()[span["utf8_start"]:span["utf8_end"]]==span["literal"].encode()
        assert row["cue"]=={k:v for k,v in row["object"].items() if k!="type"}
    assert observed(discover(m,p,legal_caption_relationships=True))==rows


@pytest.mark.parametrize("text",[
    "P.W-1 testified without a printed name.",
    "P.W-1 Police Inspector stated that.",
    "P.W-1 Mr. Unknown stated that.",
    "P.W-1 Mr. A. Willow's account.",
    "P.W-1 Mr. A. Willow stated that.\nPW 1 Mr. B. Rowan stated that.",
    "P.W-1 Mr. A. Willow stated that.\nP.W-1 Mr. A. Willow stated that.",
])
def test_printed_witness_designation_never_resolves_ambiguous_people_or_quote(text):
    m,p=inputs((text,"extracted_unverified"))
    assert observed(discover(m,p,legal_caption_relationships=True))==[]


def test_printed_witness_designation_rejects_ineligible_or_split_page():
    m,p=inputs(("P.W-1", "extracted_unverified"),
               ("Mr. A. Willow stated that.","extracted_unverified"),
               ("P.W-2 Mr. B. Rowan stated that.","partial"))
    assert observed(discover(m,p,legal_caption_relationships=True))==[]


FIR_EXHIBIT = "registered Ex.P-7 First\n\n   Information Report in Crime No. 17/2024"


def test_printed_fir_exhibit_relationship_is_provisional_exact_and_scope_missing():
    text = "தமிழ்\nThe officer " + FIR_EXHIBIT + " under the cited provision."
    m,p = inputs((text,"extracted_unverified"))
    baseline = discover(m,p)
    result = discover(m,p,legal_caption_relationships=True)
    assert {k:v for k,v in result.items() if k!="legal_caption_relationships"} == baseline
    rows=observed(result)
    assert len(rows)==1
    row=rows[0]
    assert (row["relation"],row["subject"]["type"],row["object"]["type"]) == (
        "FIR_EXHIBIT_REFERENCES_CRIME","EXHIBIT","CRIME_REFERENCE")
    assert row["evidence"]["literal"]==FIR_EXHIBIT
    assert row["cue"]["literal"]=="registered"
    assert row["source_attribution"]=="judgment_printed_fir_exhibit_reference"
    assert row["scope_missing"] and row["scope"] is None and row["identity_scope"] is None
    assert row["status"]=="provisional" and row["fact_validation_status"]=="not_verified"
    assert not row["approved"] and not row["eligible_for_consolidation"]
    for field in ("subject","object","cue","evidence"):
        span=row[field]; a,b=span["char_start"],span["char_end"]
        assert text[a:b]==span["literal"] and sha(span["literal"])==span["sha256"]
        assert len(text[:a].encode())==span["utf8_start"]
        assert len(text[:b].encode())==span["utf8_end"]
        assert text.encode()[span["utf8_start"]:span["utf8_end"]]==span["literal"].encode()


@pytest.mark.parametrize("text", [
    "He had not "+FIR_EXHIBIT, "Whether he "+FIR_EXHIBIT, FIR_EXHIBIT+" was disputed.",
    FIR_EXHIBIT+"\n"+FIR_EXHIBIT,
    FIR_EXHIBIT+"\n"+FIR_EXHIBIT.replace("17/2024","18/2024"),
    FIR_EXHIBIT+"\n"+FIR_EXHIBIT.replace("Ex.P-7","Ex.P8"),
    FIR_EXHIBIT.replace("17/2024","17/2024/1"),
    FIR_EXHIBIT.replace("registered","unregistered"),
    FIR_EXHIBIT.replace("First\n\n   Information","First\n\n\nInformation"),
])
def test_fir_exhibit_ambiguous_or_malformed_withheld(text):
    m,p=inputs((text,"extracted_unverified"))
    assert observed(discover(m,p,legal_caption_relationships=True))==[]


def test_fir_exhibit_never_joins_pages_or_emits_partial():
    a,b=FIR_EXHIBIT.split("Information")
    m,p=inputs((a,"extracted_unverified"),("Information"+b,"extracted_unverified"),
               (FIR_EXHIBIT,"partial"))
    assert observed(discover(m,p,legal_caption_relationships=True))==[]

def test_fir_exhibit_does_not_infer_speaker_from_printed_reference():
    text = "According to counsel the officer " + FIR_EXHIBIT + "."
    m,p=inputs((text,"extracted_unverified"))
    rows=observed(discover(m,p,legal_caption_relationships=True))
    assert len(rows)==1
    assert rows[0]["source_attribution"]=="judgment_printed_fir_exhibit_reference"
    assert rows[0]["scope_missing"] and rows[0]["scope"] is None


def test_fir_exhibit_long_malformed_whitespace_has_no_match():
    from knowledge_engine.legal_caption import _FIR_EXHIBIT
    # The formerly overlapping whitespace runs backtracked quadratically.
    text = "registered Ex.P-7 First" + " " * 250_000 + "\n" + " " * 250_000 + "Invalid"
    assert _FIR_EXHIBIT.search(text) is None

@pytest.mark.parametrize("prefix", ["He hasn't ", "He hasn’t ", "He didn't ", "He didn’t "])
def test_fir_exhibit_contracted_negation_withheld(prefix):
    m,p=inputs((prefix+FIR_EXHIBIT,"extracted_unverified"))
    assert observed(discover(m,p,legal_caption_relationships=True))==[]


def test_fir_exhibit_dotted_continuation_is_not_a_prefix():
    m,p=inputs((FIR_EXHIBIT+".1","extracted_unverified"))
    assert observed(discover(m,p,legal_caption_relationships=True))==[]


def test_fir_exhibit_sentence_period_does_not_extend_identifier():
    m,p=inputs(("The officer "+FIR_EXHIBIT+". Next sentence.","extracted_unverified"))
    rows=observed(discover(m,p,legal_caption_relationships=True))
    assert len(rows)==1
    assert rows[0]["object"]["literal"]=="Crime No. 17/2024"
    assert rows[0]["evidence"]["literal"]==FIR_EXHIBIT


def test_caption_literal_slots_reuse_exact_observations_without_relationship_output():
    text = "தமிழ் ⚖️\n" + CAPTION + "\nCase No. 11 of 2024\n\n" + COUNSEL_A + "\n\n" + COUNSEL_B
    binding, pages = inputs((text, "extracted_unverified"))
    roles = list(printed_role_literals(binding, pages[0]))
    assert {(text[a:b], rule) for kind, a, b, rule, quote, value in roles} == {
        ("A.CEDAR", "ke013.printed_judge_slot"),
        ("A. Cedar", "ke013.printed_advocate_slot"),
        ("D.Rowan", "ke013.printed_advocate_slot")}
    for kind, a, b, rule, (qa, qb), value in roles:
        assert kind == "person" and value is None
        assert qa <= a < b <= qb
        assert text[a:b] in text[qa:qb]
    assert not any(text[a:b] == "B.Forest" for _, a, b, _, _, _ in roles)
