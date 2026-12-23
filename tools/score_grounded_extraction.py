"""Offline comparative evidence scoring. Never launches a provider or API."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def load(path, digest):
    data = Path(path).read_bytes()
    need(sha(data) == digest, "input pin mismatch")
    return json.loads(data)


def witness(page, start, end, digest):
    need(type(start) is int and type(end) is int and 0 <= start < end <= len(page),
         "invalid evidence offsets")
    quote = page[start:end]
    need(sha(quote) == digest and quote.strip(), "invalid evidence bytes")
    quote.decode("utf-8")
    page[:start].decode("utf-8")
    return (start, end, digest)


def verify_gold(ref, pages):
    need(len(pages) == ref["source"]["physical_pages"], "physical page count changed")
    index = {}
    for g in ref["facts"]:
        n = g["physical_page"]
        need(type(n) is int and 1 <= n <= len(pages) and g["id"] not in index,
             "invalid reference identity")
        p = pages[n-1]
        need(sha(p) == g["page_text_sha256"], "reference representation changed")
        text = p.decode("utf-8")
        gold = set()
        for a in g["evidence"]:
            s, e = a["start"], a["end"]
            need(type(s) is int and type(e) is int and 0 <= s < e <= len(text) and
                 text[s:e] == a["quote"], "reference quote changed")
            gold.add(witness(p, len(text[:s].encode()), len(text[:e].encode()), a["quote_sha256"]))
        need(len(gold) == len(g["evidence"]) and gold, "missing/duplicate reference evidence")
        index[g["id"]] = (n, g["expected_claim"], g["attribution"], gold)
    return index


def matched(options):
    pairs = {}
    def assign(index, seen):
        for label in options[index]:
            if label not in seen:
                seen.add(label)
                if label not in pairs or assign(pairs[label], seen):
                    pairs[label] = index
                    return True
        return False
    for i in range(len(options)):
        assign(i, set())
    return pairs


def score(gold, pages, result, document_sha, revisions):
    need(result["document_sha256"] == document_sha and
         result["arm"] in ("semantic-only", "deterministic-only", "combined"), "wrong result scope")
    need(set(revisions) == {str(i) for i in range(1,len(pages)+1)}, "revision map incomplete")
    measurements = result["measurements"]
    for key in ("wall_seconds", "peak_rss_bytes"):
        value = measurements[key]
        need(type(value) in (int,float) and math.isfinite(value) and value > 0, "invalid run receipt")
    claims, skipped = result["claims"], result["abstentions"]
    need(isinstance(claims,list) and len(claims)<=512 and isinstance(skipped,list)
         and len(set(skipped)) == len(skipped) and set(skipped)<=gold.keys(), "invalid candidate list")
    strict, whitespace = [], []
    invalid = 0
    for c in claims:
        try:
            n = c["page"]
            need(type(n) is int and 1 <= n <= len(pages), "invalid page")
            rev = revisions[str(n)]
            need(isinstance(rev["id"],str) and bool(rev["id"]) and c["revision_id"] == rev["id"]
                 and rev["text_sha256"] == sha(pages[n-1]), "wrong revision")
            pins = set(witness(pages[n-1],a["start_utf8"], a["end_utf8"],a["quote_sha256"])
                       for a in c["evidence"])
            need(pins and len(pins)==len(c["evidence"]), "missing/duplicate candidate evidence")
            line, attribution = c["claim"], c["attribution"]
            need(isinstance(line,str) and isinstance(attribution,str), "invalid claim")
        except (KeyError, ValueError, TypeError):
            invalid += 1
            strict.append([]);whitespace.append([])
            continue
        eligible=[(key, gline) for key,(p,gline,actor,anchors) in gold.items()
                  if p==n and actor==attribution and pins <= anchors]
        strict.append([key for key,gline in eligible if gline==line])
        whitespace.append([key for key,gline in eligible if gline.split()==line.split()])
    def summary(options):
        pairs=matched(options)
        hit=len(pairs)
        need(not set(pairs).intersection(skipped), "contradictory matched claim and abstention")
        return dict(matches=hit, precision=(hit/len(claims) if claims else None),
                    recall=(hit/len(gold) if gold else None),
                    f1=(2*hit/(len(claims)+len(gold)) if claims or gold else None),
                    unmatched=len(claims)-hit, duplicate_or_competing=sum(bool(x) for x in options)-hit,
                    missing=len(gold)-hit)
    return dict(status="RESULT_SCORED_NOT_AUTHORITY_ATTESTED", arm=result["arm"],
                measurements={k:measurements[k] for k in ("wall_seconds","peak_rss_bytes")}, strict=summary(strict), whitespace=summary(whitespace),
                invalid_evidence=invalid, explicit_abstentions=len(skipped),
                canonical_eligibility="NOT_ASSESSED")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for label in ("reference","page-text","pdf","revisions","result"):
        p.add_argument("--"+label)
        p.add_argument("--"+label+"-sha256")
    a=p.parse_args()
    ref=load(a.reference,a.reference_sha256)
    text=Path(a.page_text).read_bytes()
    pdf=Path(a.pdf).read_bytes()
    need(sha(text)==a.page_text_sha256 and sha(pdf)==a.pdf_sha256==ref["source"]["document_sha256"],
         "source pin mismatch")
    pages=text.split(b"\x0c")
    if pages[-1]==b"": pages.pop()
    gold=verify_gold(ref,pages)
    if a.result is None:
        receipt=dict(status="NOT_RUN", reference_claims=len(gold),
                     reference_anchors=sum(len(g[3]) for g in gold.values()),
                     retrieval_reference_questions=len(ref["queries"]),
                     canonical_eligibility="NOT_ASSESSED")
    else:
        receipt=score(gold,pages,load(a.result,a.result_sha256),a.pdf_sha256,
                      load(a.revisions,a.revisions_sha256))
    print(json.dumps(receipt,sort_keys=True,allow_nan=False))


if __name__ == "__main__":
    main()
