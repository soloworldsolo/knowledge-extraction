"""Offline research adapter. Does not write or change application status."""
from collections import defaultdict
from hashlib import sha256

from knowledge_engine.structured_probe import mentions

# Narrow allowlist after independent literal controls only. No semantic approval.
STRUCTURED_KINDS=frozenset({"fir_crime","cnr"})

def combine(pages, model_rows):
    envelope={}
    for p in pages:
        n=p["physical_page"]
        fingerprint=sha256(p["text"].encode("utf-8")).hexdigest()
        k=(p["document_id"],p["revision_id"],n,p["text_sha256"])
        if k in envelope or fingerprint!=p["text_sha256"]:
            raise ValueError("Ambiguous or invalid physical page")
        envelope[k]=p
    retained=[]
    for row in model_rows:
        k=(row["document_id"],row["revision_id"],row["page_number"],row["text_sha256"])
        p=envelope.get(k)
        if p is None:
            raise ValueError("Foreign model observation")
        a,b=row.get("char_start"),row.get("char_end")
        exact=(type(a) is int and type(b) is int and 0<=a<b<=len(p["text"])
                and p["text"][a:b]==row["exact_quote"]
                and row.get("anchor_status")=="exact_unique_text")
        retained.append({"extractor":"langextract","evidence":row,"literal_quote_anchored":exact,
                         "status":"unresolved"})
    extra=[]
    for page in pages:
        for row in mentions(page):
            if row["category"] in STRUCTURED_KINDS:
                extra.append({"extractor":"deterministic-v2","evidence":row,"literal_quote_anchored":True,
                              "status":"unresolved"})
    return retained+extra
