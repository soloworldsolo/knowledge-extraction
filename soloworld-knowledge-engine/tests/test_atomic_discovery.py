import hashlib
import json

import pytest

from knowledge_engine import cli
from knowledge_engine.atomic_discovery import RECEIPT_VERSION, discover, read_receipts
from knowledge_engine.evidence_client import EvidenceError


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def inputs(*pages):
    manifest = {key: sha(key) for key in ("document_id", "revision_id", "source_sha256", "snapshot_sha256")}
    return {**manifest, "page_count": len(pages)}, [
        {"document_id": manifest["document_id"], "revision_id": manifest["revision_id"],
         "physical_page": number, "text_sha256": sha(text), "text": text, "geometry": None,
         "extraction_status": status}
        for number, (text, status) in enumerate(pages, 1)]


def receipt(page, text, method, category, **extras):
    a = page["text"].index(text)
    return {"method": method, "category": category, "physical_page": page["physical_page"],
            "text_sha256": page["text_sha256"], "char_start": a, "char_end": a + len(text),
            "literal": text, **extras}


def test_broad_discovery_and_distinct_priority_in_existing_command(tmp_path, monkeypatch):
    m, p = inputs(("⚖️ Crime No. 89 of 2020. நீதிபதி. Alice Stone ordered a retrial. Bob Li appeared.",
                    "extracted_unverified"),
                    ("Crime No. 777 of 2024. Not eligible.", "partial"), ("", "empty"))
    rows = [receipt(p[0], "Alice Stone", "opennyai", "person"),
            receipt(p[0], "Alice Stone", "gliner", "person", confidence=.60),
            receipt(p[0], "Bob Li", "opennyai", "person"),
            receipt(p[0], "ordered", "grammar", "event_trigger"),
            receipt(p[1], "Crime No. 777 of 2024", "historical", "fir_crime")]
    rows.extend(rows[:2])
    packet = tmp_path / "receipts.json"
    raw = json.dumps({"version": RECEIPT_VERSION,
                      "binding": {key: val for key, val in m.items() if key != "page_count"}, "receipts": rows})
    packet.write_text(raw)
    packet.chmod(0o600)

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
    out = tmp_path.resolve() / "new_output"
    assert cli.main(["discover", "--document-id", m["document_id"], "--revision-id", m["revision_id"],
                    "--output", str(out), "--receipts", str(packet), "--receipts-sha256", sha(raw)]) == 0
    artifact = out / "atomic_discovery.json"
    result = json.loads(artifact.read_text())
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert result["pages_admitted"] == 1
    assert result["pages_withheld"] == {"partial": 1, "empty": 1}
    assert result["receipt_rejections"] == {"page_unavailable": 1}
    found = {row["literal"]: row for row in result["discovery"]}
    assert found["Alice Stone"]["id"] in result["priority_review_ids"]
    assert found["Bob Li"]["id"] not in result["priority_review_ids"]
    assert found["ordered"]["category"] == "event_trigger"
    assert found["ordered"]["id"] not in result["priority_review_ids"]
    assert found["Crime No. 89 of 2020"]["category"] == "fir_crime"
    assert all(not r["eligible_for_consolidation"] and not r["approved"]
               and not r["context_binding"] for r in result["discovery"])
    assert not (out / "knowledge_candidates.json").exists()
    assert all(p[0]["text"][r["char_start"]:r["char_end"]] == r["literal"] for r in found.values())


def test_binding_and_conflicts_are_fail_closed():
    m, p = inputs(("Alice Stone. Alice Stone. Mrs. Latha Raj. INR 42 lakh.", "extracted_unverified"))
    open_row = receipt(p[0], "Alice Stone", "opennyai", "person")
    gliner = receipt(p[0], "Alice Stone", "gliner", "person", confidence=.99)
    ambiguous = receipt(p[0], "Alice Stone", "gliner", "organization", confidence=.91)
    result = discover(m, p, [open_row, gliner, ambiguous,
                              {**open_row, "literal": "wrong"},
                              {**open_row, "text_sha256": sha("stale")},
                              {**open_row, "category": "judge"},
                              {**open_row, "approved": True},
                              receipt(p[0], "lice Stone", "opennyai", "person"),
                              receipt(p[0], "Mrs. Latha Raj", "gliner", "person", confidence=.9),
                              {**open_row, "char_start": 13, "char_end": 24}])
    persons = [r for r in result["discovery"] if r["category"] == "person"]
    assert len(persons) == 2
    assert all(r["id"] not in result["priority_review_ids"] for r in persons)
    assert result["receipt_rejections"] == {"source_span_unverified": 1, "page_digest_mismatch": 1,
        "unsupported_type": 1, "invalid_receipt": 1, "incomplete_boundary": 1,
        "unsupported_person_boundary": 1}
    assert all(r["normalized"] is None for r in result["discovery"] if r["category"] == "money")
    with pytest.raises(EvidenceError, match="canonical source"):
        discover(m, [{**p[0], "revision_id": sha("other")}])


def test_receipt_pin_and_revision_checked_before_import(tmp_path):
    m, p = inputs(("Alice Stone.", "extracted_unverified"))
    f = tmp_path / "receipt.json"
    raw = json.dumps({"version": RECEIPT_VERSION, "receipts": [],
                      "binding": {k: v for k, v in m.items() if k != "page_count"}})
    f.write_text(raw)
    f.chmod(0o600)
    with pytest.raises(EvidenceError, match="digest"):
        read_receipts(f, sha("different bytes"), m)
    with pytest.raises(EvidenceError, match="source binding"):
        read_receipts(f, sha(raw), {**m, "snapshot_sha256": sha("different snapshot")})
    assert read_receipts(f, sha(raw), m) == []


def test_incomplete_monetary_literal_is_not_priority():
    m, p = inputs(("Bid: INR 42 million.\nFee: INR 500.\n", "extracted_unverified"))
    result = discover(m, p)
    hits = {r["literal"]: r for r in result["discovery"] if r["category"] == "money"}
    assert hits["INR 42"]["id"] not in result["priority_review_ids"]
    assert hits["INR 500"]["id"] in result["priority_review_ids"]
    assert all(r["normalized"] is None and not r["approved"] for r in hits.values())


def test_case_and_tender_are_discovery_only():
    m, p = inputs(("Crl.A. No. 65 of 2023. Tender ID: 2026_MAWS_722326_3.", "extracted_unverified"))
    result = discover(m, p)
    assert {"case_identifier", "tender_contract"} <= {row["category"] for row in result["discovery"]}
    assert all(r["id"] not in result["priority_review_ids"] for r in result["discovery"]
               if r["category"] in {"case_identifier", "tender_contract"})


def test_literal_view_reuses_validated_scan_without_changing_results(monkeypatch):
    from knowledge_engine import atomic_literal, structured_probe_v2

    manifest, (page,) = inputs((
        "⚖️ Date: 13/03/2021. Date: 03/04/2021. Date: 31/02/2021. "
        "குற்ற எண் 77/2020. Term: 3 years. 5 people. "
        "Name: Latha Raj | Designation: Judge", "extracted_unverified"
    ))
    binding = tuple(page[name] for name in ("document_id", "revision_id", "physical_page", "text_sha256"))
    scan = structured_probe_v2.mentions
    calls = []

    def counted(actual):
        calls.append(actual)
        return scan(actual)

    monkeypatch.setattr(structured_probe_v2, "mentions", counted)
    bilingual = structured_probe_v2.bilingual_mentions(page, expected_binding=binding)
    assert len(calls) == 1
    calls.clear()
    rows = atomic_literal.derive(page, expected_binding=binding)
    assert len(calls) == 1
    assert {("3 years", "ke013.explicit_duration_scope"), ("5 people", "ke013.explicit_people_count")} <= {
        (row["literal"], row["rule_id"]) for row in rows
    }
    assert {row["literal"] for row in bilingual if row["category"] == "date"} >= {"13/03/2021", "03/04/2021"}
    assert "31/02/2021" not in {row["literal"] for row in bilingual}
    assert all(page["text"][row["char_start"]:row["char_end"]] == row["literal"] for row in rows)
    assert discover(manifest, [page])["pages_admitted"] == 1
    with pytest.raises(ValueError, match="binding mismatch"):
        atomic_literal.derive(page, expected_binding=(*binding[:-1], "0" * 64))


@pytest.mark.parametrize("text,first", [("அமைப்பு Stone", 1), ("A\u0301na Stone", 2), ("Alice2Stone", 6),
                                        ("Alice_Stone", 6)])
def test_unicode_native_word_rule_is_shared_without_rewriting_spans(text, first):
    from knowledge_engine import atomic_name_boundary

    manifest, (page,) = inputs((text, "extracted_unverified"))
    person = receipt(page, text[first:], "gliner", "person", confidence=.82)
    assert atomic_name_boundary.reviewed_boundary(text, first, len(text)) == "incomplete_native_token"
    assert discover(manifest, [page], [person])["receipt_rejections"] == {"incomplete_boundary": 1}


def test_explicit_legal_literal_gold_and_abstention():
    """Frozen fictional exact spans, no model, relationship or identity credit."""
    texts = [
        ("Judge: Hon'ble Justice A. Cedar\nAdvocate: Ms. Rowan Field\n"
         "FIR Number: 143/2024\nCrime Number 999 of 2023\n"
         "CNR No: TNMD000000012024\n", "extracted_unverified"),
        ("நீதிபதி: திரு. அ. மலர்\nஅரசு வழக்கறிஞர்: திருமதி. கலை மணி\n"
         "முதல் தகவல் அறிக்கை எண்: ௧௨/௨௦௨௪\n", "extracted_unverified"),
        ("Judge: Not Present\nJudge: Jane Field and Alex Field\n"
         "Advocate: No Appearance\nCounsel: unknown\nJudge: Cedar\n"
         "FIR Number: 143/20240\nCase Number: 143/2024\n"
         "The value 888/2024 is unrelated.\n"
         "Crime Number: 15/2024/9\n", "extracted_unverified"),
        ("Judge: A. Withheld\nFIR Number: 9/2024\n", "partial"),
    ]
    expected = {
        (1, "person", "A. Cedar"), (1, "person", "Rowan Field"),
        (1, "fir_crime", "FIR Number: 143/2024"),
        (1, "fir_crime", "Crime Number 999 of 2023"),
        (1, "cnr", "TNMD000000012024"),
        (2, "person", "அ. மலர்"), (2, "person", "கலை மணி"),
        (2, "fir_crime", "முதல் தகவல் அறிக்கை எண்: ௧௨/௨௦௨௪"),
    }
    manifest,pages=inputs(*texts)
    result=discover(manifest,pages)
    rows=[row for row in result["discovery"] if row["category"] in {"person","fir_crime","cnr"}]
    actual={(r["physical_page"], r["category"], r["literal"]) for r in rows}
    assert actual==expected
    assert len(rows)==len(expected)
    for row in rows:
        page=pages[row["physical_page"]-1]
        assert page["text"][row["char_start"]:row["char_end"]]==row["literal"]
        assert row["text_sha256"]==page["text_sha256"]
        assert not row["approved"] and not row["eligible_for_consolidation"]
        assert row["context_binding"] is None and row["identity_scope"] is None
        if row["category"]=="person":
            assert row["id"] not in result["priority_review_ids"]
            assert any(rule in {"ke013.printed_judge_slot","ke013.printed_advocate_slot"}
                       for rule in row["methods"]["deterministic"]["rules"])
    assert result["pages_withheld"]=={"partial":1}

def test_printed_legal_name_preserves_incumbent_overlap(monkeypatch):
    from knowledge_engine import atomic_literal

    _,(page,)=inputs(("Judge: Justice A. Cedar","extracted_unverified"))
    begin=page["text"].index("Justice")
    end=len(page["text"])
    incumbent=atomic_literal.literal_evidence(page,begin,end,"person","synthetic.incumbent")
    monkeypatch.setattr(atomic_literal.old,"_bilingual_and_base",
                        lambda *args,**kwargs: ([incumbent],[]))
    binding=tuple(page[name] for name in ("document_id","revision_id","physical_page","text_sha256"))
    persons=[r for r in atomic_literal.derive(page,expected_binding=binding) if r["category"]=="person"]
    assert [(r["char_start"],r["char_end"],r["rule_id"]) for r in persons]==[(begin,end,"synthetic.incumbent")]


def test_numbered_witness_printed_names_no_type_or_identity_admission():
    # Fictional names only. These exercise explicit printed role/name
    # adjacency and extracted page layout, not a general NER rule.
    text=("P.W-11\n\n    Marlow, the Assistant Commissioner of Police, appeared.\n"
          "P.W-12 Sub Inspector -\n\n    Ashwin, was examined.\n"
          "P.W-13 Cedar - Head Constable and another officer.\n"
          "P.W-14 Mr.Rowan stated that he arrived.\n"
          "P.W-15 Ms. A. Forest deposed.\n")
    negatives=("P.W-16 Inspector of Police.\n"
               "P.W-17 Head Constable -\n\n    Unknown,\n"
               "P.W-18 Officer - Head Constable.\n"
               "P.W-19 Mr. Justice stated.\n"
               "P.W-20 A. was absent.\n"
               "P.W-21 Cedar and Rowan were examined.\n"
               "P.W-22 Cedar.Forest was examined.\n"
               "P.W-23 Sub Inspector -\n\n\n    Willow,\n"
               "P.W-24 Marlow - unrelated department.\n"
               "Ex.P.W-25 Mr.Hazel stated.\n"
               "P.W-26 Mr. and Mrs. Forest appeared.\n")
    manifest,pages=inputs((text,"extracted_unverified"),(negatives,"extracted_unverified"),
                          ("P.W-27 Mr.Alder stated.","partial"))
    result=discover(manifest,pages)
    rows=[row for row in result["discovery"] if row["category"]=="person"]
    assert {r["literal"] for r in rows}=={"Marlow","Ashwin","Cedar","Rowan","A. Forest"}
    assert len(rows)==5
    assert result["pages_withheld"]=={"partial":1}
    from knowledge_engine import atomic_literal
    binding=tuple(pages[0][name] for name in ("document_id","revision_id","physical_page","text_sha256"))
    raw=atomic_literal.derive(pages[0],expected_binding=binding)
    raw_by_span={(r["char_start"],r["char_end"]):r for r in raw if r["category"]=="person"}
    for row in rows:
        assert row["physical_page"]==1
        assert text[row["char_start"]:row["char_end"]]==row["literal"]
        witness=raw_by_span[(row["char_start"],row["char_end"])]
        assert text[witness["quote_start"]:witness["quote_end"]]==witness["exact_quote"]
        assert witness["exact_quote"].startswith("P.W-")
        assert row["text_sha256"]==pages[0]["text_sha256"]
        assert row["methods"]["deterministic"]["rules"]==["ke013.printed_witness_name"]
        assert row["context_binding"] is None and row["identity_scope"] is None
        assert not row["approved"] and not row["eligible_for_consolidation"]
        assert row["id"] not in result["priority_review_ids"]


def test_numbered_witness_preserves_nonidentical_incumbent_overlap(monkeypatch):
    from knowledge_engine import atomic_literal
    _,(page,)=inputs(("P.W-14 Mr.Rowan stated.","extracted_unverified"))
    start=page["text"].index("Mr.")
    incumbent=atomic_literal.literal_evidence(page,start,start+len("Mr.Rowan"),"person","synthetic.incumbent")
    monkeypatch.setattr(atomic_literal.old,"_bilingual_and_base",lambda *args,**kwargs:([incumbent],[]))
    binding=tuple(page[name] for name in ("document_id","revision_id","physical_page","text_sha256"))
    rows=[r for r in atomic_literal.derive(page,expected_binding=binding) if r["category"]=="person"]
    assert [(r["literal"],r["rule_id"]) for r in rows]==[("Mr.Rowan","synthetic.incumbent")]


def test_witness_name_particles_are_complete_or_withheld():
    text=("P.W-31 Mr. Ashwin de Silva stated that.\n"
          "P.W-32 Ms. A. Cedar van der Brook deposed.\n"
          "P.W-33 Mr. Ashwin de silva stated that.\n"
          "P.W-34 Mr. Cedar van der stated that.\n")
    manifest,pages=inputs((text,"extracted_unverified"))
    rows=[r for r in discover(manifest,pages)["discovery"] if r["category"]=="person"]
    assert {row["literal"] for row in rows}=={"Ashwin de Silva","A. Cedar van der Brook"}
    assert len(rows)==2
    assert all(text[r["char_start"]:r["char_end"]]==r["literal"] for r in rows)


def test_witness_possessive_is_withheld_but_internal_apostrophes_remain():
    text=("P.W-31 Mr. Ashwin's statement.\n"
          "P.W-32 Mr. Ashwin’s statement.\n"
          "P.W-33 Mr. O'Connor stated that.\n"
          "P.W-34 Ms. D’Silva deposed.\n"
          "P.W-35 Mr. O'Connor's statement.\n"
          "P.W-36 Mr. Ashwin’s Statement, the Assistant Commissioner of Police.\n")
    manifest,pages=inputs((text,"extracted_unverified"))
    rows=[r for r in discover(manifest,pages)["discovery"] if r["category"]=="person"]
    assert {row["literal"] for row in rows}=={"O'Connor","D’Silva"}
    assert len(rows)==2
    assert all(text[r["char_start"]:r["char_end"]]==r["literal"] for r in rows)


def test_witness_gap_does_not_backtrack_across_long_pdf_indentation():
    # An adversarial but page-size-compliant whitespace run is deterministically
    # absent. Isolate the parser in a child so a regression cannot indefinitely
    # hold the test runner; generous deadline versus normal subsecond execution.
    import os
    from pathlib import Path
    import subprocess
    import sys

    code="""from knowledge_engine.atomic_literal import printed_witness_names
for tail in ("notaname", "Mr. Unknown stated.", "\\n\\n    Rowan,"):
    assert list(printed_witness_names("P.W-41\\n" + " " * 16000 + tail)) == []
assert list(printed_witness_names("P.W." + " " * 16000 + "notanumber")) == []
"""
    root=Path(__file__).resolve().parents[1]
    env=dict(os.environ,PYTHONPATH=str(root/"src"),PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable,"-B","-c",code],cwd=root,env=env,check=True,timeout=4)


def test_witness_discovery_does_not_expand_native_explicit_roster():
    from knowledge_engine.atomic_literal import explicit_legal_proposals, printed_witness_names

    text="Judge: Justice A. Cedar\nP.W-41 Mr. Willow stated that.\nFIR Number: 14/2024"
    assert {text[a:b] for a,b,_ in printed_witness_names(text)}=={"Willow"}
    assert {(kind,text[a:b],rule) for kind,a,b,rule,_,_ in explicit_legal_proposals(text)}=={
        ("person","A. Cedar","ke013.printed_judge_slot"),
        ("fir_crime","FIR Number: 14/2024","ke013.explicit_fir_number")}


def test_witness_line_end_abstains_on_possible_multiline_name_continuation():
    text=("P.W-51 Mr. Ashwin\nSilva stated that.\n"
          "P.W-52 Sub Inspector - Ashwin\nSilva, was examined.\n"
          "P.W-53 Mr. Ashwin\r\n    de Silva deposed.\n"
          "P.W-54 Mr. Ashwin\n\n    SILVA stated that.\n"
          "P.W-55 Mr. Ashwin\n    A. Silva stated that.\n"
          "P.W-56 Mr. Rowan\n    stated that he arrived.\n"
          "P.W-57 Sub Inspector - Forest,\n    Silva also appeared.\n"
          "P.W-58 Mr. Cedar\nP.W-59 Mr. Marlow stated that.\n")
    manifest,pages=inputs((text,"extracted_unverified"))
    rows=[r for r in discover(manifest,pages)["discovery"] if r["category"]=="person"]
    assert {row["literal"] for row in rows}=={"Rowan","Forest","Cedar","Marlow"}
    assert len(rows)==4
    assert all(text[r["char_start"]:r["char_end"]]==r["literal"] for r in rows)
