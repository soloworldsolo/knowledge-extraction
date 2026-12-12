from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

import pytest

from knowledge_engine.structured_probe import mentions

FIXTURES = Path(__file__).parent / "fixtures" / "ke003-fictional-controls.jsonl"
CASES = [json.loads(line) for line in FIXTURES.read_text().splitlines()]

def page(text):
    return {"document_id":"a"*64,"revision_id":"b"*64,"physical_page":7,
            "text_sha256":sha256(text.encode()).hexdigest(),"text":text}

@pytest.mark.parametrize("sample", CASES)
def test_frozen_fictional_controls(sample):
    text=sample["text"]
    result=mentions(page(text))
    def normalized(x):
        return x.get("normalized") if x["category"]=="date" else None
    assert Counter((r["category"],r["literal"],normalized(r)) for r in result)==Counter(
        (r["category"],r.get("literal",r.get("value")),normalized(r)) for r in sample["expected"]
    )
    for r in result:
        assert text[r["char_start"]:r["char_end"]]==r["literal"]
        assert text[r["quote_start"]:r["quote_end"]]==r["exact_quote"]
        assert r["physical_page"]==7 and r["revision_id"]=="b"*64

def test_changed_page_digest_refused():
    with pytest.raises(ValueError,match="Unverified"):
        mentions({**page("FIR No. 22/2031"),"text":"FIR No. 21/2031"})

def test_ambiguous_numeric_date_never_guessed():
    x,=mentions(page("Date: 04/07/2032."))
    assert x["status"]=="ambiguous_date_order" and x["normalized"] is None

def test_indian_currency_normalization_keeps_raw_tamil_digits():
    x,=mentions(page("₹௧,௨௫௦.௫௦"))
    assert x["literal"]=="₹௧,௨௫௦.௫௦"
    assert x["normalized"]=={"currency":"INR","amount":"1250.50"}
