"""Pure raw-occurrence anchor helpers; neither eligibility nor authorization."""
from __future__ import annotations

import hashlib
import json


def exact_match(page_text: str, quote: str) -> tuple[int, int] | None:
    """Return exact Unicode code-point offsets only for a unique literal quote."""
    if type(quote) is not str or not quote.strip():
        return None
    start = page_text.find(quote)
    # A second occurrence may overlap the first (e.g. "aa" in "aaa").
    if start < 0 or page_text.find(quote, start + 1) >= 0:
        return None
    return start, start + len(quote)


def raw_candidate_id(candidate: dict) -> str:
    """Existing deterministic Pass A/B raw-row identifier (not authorization).

    The ID field is blank in the original producer framing. Recompute with
    that same field for exact pre-consolidation rows without mutating the input.
    """
    return "cand-" + hashlib.sha256(json.dumps({**candidate, "candidate_id": ""},
        sort_keys=True).encode()).hexdigest()[:16]


def _anchor_provenance(page, match):
    return {
        "page_extraction_status": page.get("extraction_status"),
        "anchor_status": "exact_unique_text" if match is not None else "unresolved_text",
        "fact_validation_status": "not_verified",
    }
