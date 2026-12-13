"""Offline-only recovery on already parsed rows. No benchmark, provider or app imports."""
from collections import Counter
from hashlib import sha256
import re

STATUS = "unresolved_review_required"
# Generic identifier/value/actor/context are not enough to assign a semantic subtype.
FIELDS = {
    "date": "date", "start_date": "date", "end_date": "date",
    "time": "time", "start_time": "time", "end_time": "time",
    "person_name": "person", "name": "person", "judge": "person",
    "representative": "person", "companion": "person",
    "role": "designation", "party_role": "designation", "designation": "designation",
    "organization": "organization", "organisation": "organization", "court": "organization",
    "police_station": "police_station",
    "action": "action", "actions": "action", "legal_action": "action", "action_2": "action",
    "statement": "statement", "location": "location", "location_context": "location",
    "location_within_vehicle": "location", "destination": "location", "address": "address",
    "quantity": "quantity", "quantities": "quantity", "weight_per_bag": "quantity",
    "amount": "money", "money": "money", "monetary_amount": "money",
    "case_identifier": "case_identifier", "case_identifiers": "case_identifier",
    "current_case_number": "current_case", "prior_case_number": "prior_case",
    "cnr": "cnr", "fir": "fir_crime", "crime_number": "fir_crime",
    "government_order": "government_order", "tender_id": "tender_contract",
    "document_reference": "exhibit_document", "evidence_identifiers": "exhibit_document",
    "legal_provision": "act_section", "sections": "act_section",
    "vehicle_identifier": "vehicle_property", "property_identifier": "vehicle_property",
}
PROJECTED_FIELDS = ("subject", "predicate", "object", "attribution", "evidence_class")
ARMS = {"baseline": (False, False), "typed_only": (True, False),
        "anchor_only": (False, True), "combined": (True, True)}
# This is a deny guard: it never grants ownership or joins fragments.
OWNER = re.compile(r"(?im)^[^\S\n]*(?:(?:record|entry|பதிவு|உள்ளீடு)\s*[:#-]?\s+[^\n:—]{1,90}[:—]|(?:record owner|owner|பதிவின் உரிமையாளர்|உரிமையாளர்)\s*[:=])")
PARAGRAPH = re.compile(r"\n[^\S\n]*\n")
AMOUNTS = re.compile(r"(?i)(?:₹|\brs\.?\s*|\binr\s*)[\s]*[\d௦-௯][\d௦-௯,.]*")
# Alternate labelled record scopes and amount slots are ambiguous for
# a typed value even when the enclosing quotation itself is valid evidence.
FIELD_OWNER = re.compile(r"(?im)^[^\S\n]*(?:record|entry|docket|folio|register\s+entry|item|பதிவு|உள்ளீடு|கோப்பு)\s+(?:[\w-]+)[^:\n]{0,50}[:—]")
LABELLED_AMOUNT = re.compile(r"(?i)(?:\bamount\b|\btotal\s+(?:due|payable)\b|தொகை|கட்டணம்)[^\S\n]*[:=—]?[^\S\n]*(?:(?:₹|rs\.?|inr)\s*)?([\d௦-௯][\d௦-௯,.]*)")
SHA = re.compile(r"[0-9a-f]{64}")


def fold(value):
    return " ".join(value.split())


def spans(text, quote, *, align):
    """Map matching text to the original Unicode code-point intervals."""
    if not isinstance(quote, str) or not quote.strip():
        return []
    if not align:
        return [(m.start(), m.start()+len(quote)) for m in re.finditer("(?="+re.escape(quote)+")",text)]
    # Whitespace is the only allowed transformation; no case, OCR, punctuation or Unicode repair.
    pos=[]; words=[]
    for m in re.finditer(r"\S+", text):
        if pos:
            pos.append(m.start()-1)
        words.append(m.group())
        pos.extend(range(m.start(),m.end()))
    needle=fold(quote)
    return [(pos[m.start()],pos[m.start()+len(needle)-1]+1)
            for m in re.finditer("(?="+re.escape(needle)+")"," ".join(words))]


def validate_page(page, authority):
    if not isinstance(page,dict):
        return False
    key = (page.get("document_id"),page.get("revision_id"),page.get("physical_page"))
    # Type-exact page numbers avoid Boolean-as-integer equality.
    if not all(isinstance(s,str) and s for s in key[:2]) or type(key[2]) is not int or key[2]<1:
        return False
    digest=page.get("text_sha256")
    return (isinstance(digest,str) and SHA.fullmatch(digest) is not None
            and isinstance(page.get("text"),str) and authority.get(key)==digest
            and hashlib_digest(page["text"])==digest
            and page.get("extraction_status") in {"partial","extracted_unverified"}
            and type(page.get("page_number",key[2])) is int and page.get("page_number",key[2])==key[2])


def hashlib_digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def candidate_page_key(candidate):
    return candidate.get("document_id"),candidate.get("revision_id"),candidate.get("page_number")


def owner_check(page_text, bounds, attrs):
    lo, hi = bounds
    quote = page_text[lo:hi]
    if PARAGRAPH.search(quote):
        return False
    boundaries = [m for m in OWNER.finditer(page_text) if lo<m.start()<hi]
    if boundaries:
        # A single header preceded only by whitespace is not an inter-record join.
        if len(boundaries)>1 or page_text[lo:boundaries[0].start()].strip():
            return False
    subject=attrs.get("subject")
    if isinstance(subject,str) and subject.strip():
        found=spans(page_text,subject,align=True)
        # A named actor literally located on this page but only outside the quotation
        # cannot be attached to this source by lexical proximity.
        inside=[a for a in found if lo<=a[0] and a[1]<=hi]
        if found and len(inside)!=1:
            return False
    return True


def arm_result(page,candidate,parsed,authority,*,typed,anchor):
    """Return unresolved evidence observations. Never selects or promotes a fact."""
    stop=lambda reason: {"anchor":None,"fields":[],"reason":reason}
    if not validate_page(page,authority):
        return stop("invalid_page_or_authority")
    key=candidate_page_key(candidate)
    if (type(key[2]) is not int or key!=(page["document_id"],page["revision_id"],page["physical_page"])
        or candidate.get("text_sha256")!=page["text_sha256"]
        or candidate.get("page_extraction_status")!=page["extraction_status"]):
        return stop("candidate_binding_mismatch")
    q=candidate.get("exact_quote")
    if (not isinstance(q,str) or not q.strip() or candidate.get("extracted_statement")!=q
        or parsed.get("extracted_statement")!=q or type(parsed.get("page_number")) is not int
        or parsed["page_number"]!=key[2] or parsed.get("knowledge_type")!=candidate.get("knowledge_type")):
        return stop("parsed_binding_mismatch")
    # A typed field is accepted only from this same parsed row, never from loose quote text.
    attrs=parsed.get("attributes")
    if attrs is None:
        attrs={}
    if not isinstance(attrs,dict) or any(candidate.get(k)!=attrs.get(k,"explicit_statement" if k=="evidence_class" else None) for k in PROJECTED_FIELDS):
        return stop("projection_binding_mismatch")
    t=page["text"]; exact=spans(t,q,align=False)
    recovered=False
    if candidate.get("anchor_status")=="exact_unique_text":
        if (len(exact)!=1 or exact[0]!=(candidate.get("char_start"),candidate.get("char_end"))
            or candidate.get("validation_status")!="verified"
            or any(type(candidate.get(k)) is not int for k in ("char_start","char_end"))):
            return stop("inconsistent_existing_anchor")
        b=exact[0]
    else:
        if (candidate.get("anchor_status")!="unresolved_text" or candidate.get("validation_status")!="quarantined"
            or candidate.get("char_start") is not None or candidate.get("char_end") is not None or len(exact)==1):
            return stop("inconsistent_missing_anchor")
        if not anchor:
            return stop("anchor_not_enabled")
        found=spans(t,q,align=True)
        if len(found)!=1:
            return stop("anchor_ambiguous_or_not_literal")
        b=found[0]
        if fold(t[b[0]:b[1]])!=fold(q) or t[b[0]:b[1]]==q:
            return stop("anchor_not_whitespace_only")
        recovered=True
    if not owner_check(t,b,attrs):
        return stop("competing_record_or_actor")
    lo,hi=b
    base={"document_id":key[0],"revision_id":key[1],"physical_page":key[2],"text_sha256":page["text_sha256"],
          "page_extraction_status":page["extraction_status"],"candidate_id":candidate["candidate_id"],
          "canonical_quote_start":lo,"canonical_quote_end":hi,"canonical_quote":t[lo:hi],
          "model_quote":q,"status":STATUS,"eligible_for_consolidation":False,
          "approved":False,"ownership_asserted":False}
    fields=[]
    quote=t[lo:hi]
    multiple_field_owners=len({fold(m.group()).casefold() for m in FIELD_OWNER.finditer(quote)})>1
    # The same amount expressed with both a label and currency symbol is one slot.
    numeric_amounts={m.group(1).rstrip(".,") for m in LABELLED_AMOUNT.finditer(quote)}
    numeric_amounts.update(re.search(r"[\d௦-௯][\d௦-௯,.]*",m.group()).group().rstrip(".,") for m in AMOUNTS.finditer(quote))
    # A legacy byte-exact quotation remains accepted by the original artifact.
    # New typed observations need a stronger uniqueness test, because another
    # occurrence might differ only in Unicode whitespace on that same page.
    unique_for_new_fields = not typed or len(spans(t,q,align=True))==1
    if typed and not unique_for_new_fields:
        return {"anchor":None,"fields":[],"reason":"new_field_quote_whitespace_ambiguous"}
    if typed and not multiple_field_owners:
        for k in sorted(FIELDS.keys() & attrs.keys()):
            values=attrs[k] if isinstance(attrs[k],list) else [attrs[k]]
            for value in values:
                if not isinstance(value,str) or not value.strip():
                    continue
                # Require unique explicit location of the value within the preserved quote.
                matches=spans(t[lo:hi],value,align=True)
                if len(matches)!=1:
                    continue
                if FIELDS[k]=="money" and len(numeric_amounts)>1:
                    continue
                a,z=matches[0]
                a+=lo;z+=lo
                fields.append(dict(base, category=FIELDS[k],field_provenance=k,
                                   original_value=value,canonical_value=t[a:z],char_start=a,char_end=z))
    return {"anchor":dict(base,anchor_status="whitespace_aligned_exact_slice") if recovered else None,
            "fields":fields,"reason":"processed"}


def execute(pages,authority,pairs,arm):
    """Pairs (candidate, parsed) must come from a verified history adapter."""
    typed,anchor=ARMS[arm]
    by_key={}
    for p in pages:
        k=p["document_id"],p["revision_id"],p["physical_page"]
        if k in by_key or not validate_page(p,authority):
            raise ValueError("ambiguous or invalid page authority")
        by_key[k]=p
    outcomes=Counter(); anchors=[]; fields=[]
    for c,r in pairs:
        result=arm_result(by_key.get(candidate_page_key(c)),c,r,authority,typed=typed,anchor=anchor)
        outcomes[result["reason"]]+=1
        if result["anchor"] is not None:
            anchors.append(result["anchor"])
        fields.extend(result["fields"])
    return {"anchors":anchors,"fields":fields,"outcomes":dict(outcomes)}
