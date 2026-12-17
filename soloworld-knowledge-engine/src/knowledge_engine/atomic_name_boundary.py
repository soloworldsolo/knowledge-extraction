"""SK-027 research-only person-span abstention. Never changes a source span."""
import re
import unicodedata
THRESHOLD=0.80
TITLE=re.compile(r"^(?:(?:mr|mrs|ms|dr|prof|smt)\.\s*|(?:shri|sri|smt|justice|inspector|appellant|respondent|complainant|learned)\b\s+)",re.I)
GENERIC=re.compile(r"^(?:the\s+)?(?:appellants?|respondents?|complainants?|petitioners?|accused|deceased|witness(?:es)?|judge|court)(?:\s*\(s\))?(?:\s+(?:nos?\.?\s*)?\d+(?:\s+(?:and|to)\s+\d+)*)?$",re.I)
WITNESS_ID=re.compile(r"^(?:[pdr]\s*\.?\s*w\s*\.?)(?:\s*[-.]?\s*\d+)?$",re.I)
KINSHIP=re.compile(r"\b(?:son|daughter|wife|husband|father|mother|widow)\s+of\b",re.I)
def _is_word_character(c):
    return c=="_" or unicodedata.category(c)[0] in "LMN"


def reviewed_boundary(text,start,end):
    if type(start) is not int or type(end) is not int or not 0<=start<end<=len(text):
        return 'invalid_offsets'
    value=text[start:end]
    norm=' '.join(value.split())
    if not norm or value!=value.strip():return 'edge_whitespace'
    if (start and _is_word_character(text[start-1])) or (end<len(text) and _is_word_character(text[end])):
        return 'incomplete_native_token'
    if WITNESS_ID.fullmatch(norm):return 'witness_marker'
    if GENERIC.fullmatch(norm):return 'unnamed_role'
    if KINSHIP.search(norm):return 'cross_person_relation'
    if TITLE.match(norm):return 'attached_title_or_role'
    if any(ch.isdecimal() for ch in norm):return 'number_in_name_candidate'
    if norm[-1] in ',;:':return 'trailing_delimiter'
    if not any(ch.isalpha() for ch in norm):return 'no_letters'
    return None
def promote(text,start,end,score):
    # Research label only; False means leave original witness unresolved.
    if type(score) not in (float,int) or not THRESHOLD<=score<=1:return False
    return reviewed_boundary(text,start,end) is None
