"""Default-off, physical-page-local segmentation for LangExtract Pass A."""
from __future__ import annotations

from bisect import bisect_right
import re
from typing import NamedTuple


class Segment(NamedTuple):
    start: int
    end: int
    text: str


# These are useful boundary hints, not a language/format parser. Whitespace
# and punctuation are retained, and hard wraps are measured explicitly.
_BOUNDARY = re.compile(r"(?<=[.!?。！？])(?=\s)|\r?\n[ \t]*\r?\n")


def segments(text: str, limit: int = 600) -> list[Segment]:
    if type(limit) is not int or limit < 1:
        raise ValueError("segment limit must be a positive integer")
    ends = [m.end() for m in _BOUNDARY.finditer(text)]
    if not ends or ends[-1] != len(text):
        ends.append(len(text))
    answer = []
    start = 0
    while start < len(text):
        permitted = min(start + limit, len(text))
        i = bisect_right(ends, permitted)
        cut = ends[i - 1] if i and ends[i - 1] > start else 0
        if not cut:
            cut = next((i for i in range(permitted, start, -1) if text[i - 1].isspace()), permitted)
        # Do not emit an isolated whitespace chunk when the incoming range
        # starts with whitespace but can also accommodate substantive text.
        if not text[start:cut].strip() and text[start:permitted].strip():
            cut = permitted
        answer.append(Segment(start, cut, text[start:cut]))
        start = cut
    return answer
