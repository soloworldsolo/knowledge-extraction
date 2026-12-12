"""Development tests authored alongside v2, not independent evaluation."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import pytest

from knowledge_engine.structured_probe_v2 import mentions


def page(text, number=7):
    return {"document_id":"a"*64,"revision_id":"b"*64,"physical_page":number,
            "text_sha256":sha256(text.encode()).hexdigest(),"text":text}


def roster(text):
    rows = mentions(page(text))
    for row in rows:
        assert row["literal"] == text[row["char_start"]:row["char_end"]]
        assert row["exact_quote"] == text[row["quote_start"]:row["quote_end"]]
        assert row["physical_page"] == 7 and row["revision_id"] == "b"*64
    return Counter((r["category"], r["literal"]) for r in rows)


@pytest.mark.parametrize("example", [json.loads(line) for line in
    (Path(__file__).parent / "fixtures" / "ke003-fictional-controls.jsonl").read_text().splitlines()])
def test_v1_controls_preserved(example):
    assert roster(example["text"]) == Counter(
        (m["category"],m.get("value",m.get("literal"))) for m in example["expected"])


@pytest.mark.parametrize(("text", "category", "literal"), [
    ("Filed on 29 Feb. 2032.", "date", "29 Feb. 2032"),
    ("௨௯ பிப்ரவரி ௨௦௩௨ அன்று ஆணை பிறந்தது.", "date", "௨௯ பிப்ரவரி ௨௦௩௨"),
    ("Prior Case No. 12/2030 was mentioned.", "case_number", "Prior Case No. 12/2030"),
    ("வழக்கு எண்: ௭௭/௨௦௩௦.", "case_number", "வழக்கு எண்: ௭௭/௨௦௩௦"),
    ("W.P. Nos. 33 and 34 of 2032", "case_number", "W.P. Nos. 33 and 34 of 2032"),
    ("Qty 1,200 mm", "quantity", "1,200 mm"),
    ("Received four metal boxes.", "quantity", "four metal boxes"),
    ("Two pages show MO-1 to MO-3", "exhibit_document", "MO-1 to MO-3"),
    ("Sections 21(b)(ii) and 52 of the Water Act, 2071", "act_section",
     "Sections 21(b)(ii) and 52 of the Water Act, 2071"),
])
def test_exact_general_shapes(text, category, literal):
    assert roster(text) == {(category,literal):1}


@pytest.mark.parametrize("text", [
    "Tender line identifier 107/2034", "Exhibit M0-1", "Date: 2032-02-3x",
    "Unit price: ₹__; quantity —.", "Section 35(1)(2)(3)(4)(5).", "Loose number 71.20",
    "Unit table ends at __. Next row begins.",
])
def test_unsupported_or_corrupt_not_promoted(text):
    assert not roster(text)


def test_date_normalization_does_not_assign_numeric_locale_or_fix_invalid():
    rows=mentions(page("Dated 05/06/2032. Filed on 31 May 2032. Date 2033-02-29."))
    assert [(r["normalized"], r["status"]) for r in rows] == [
        (None,"ambiguous_date_order"),("2032-05-31","literal"),(None,"invalid")]


def test_same_text_positions_no_cross_page_or_changed_digest():
    text = "Exhibit P-17, then Exhibit P-17"
    a, b = mentions(page(text,1)), mentions(page(text,2))
    assert len(a) == len(b) == 2 and a[0]["char_start"] != a[1]["char_start"]
    assert a[0]["physical_page"] != b[0]["physical_page"]
    with pytest.raises(ValueError):
        mentions({**page(text), "text":text+" revised"})
