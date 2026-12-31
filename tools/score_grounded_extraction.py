"""Offline comparative evidence scoring. Never launches a provider or API."""
import argparse
import hashlib
import json
import math
from uuid import UUID
from pathlib import Path


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def bounded_read(path, limit):
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    need(len(data) <= limit, "input size exceeds limit")
    return data


def load(path, digest):
    def pairs(items):
        row = dict(items)
        need(len(row) == len(items), "duplicate JSON key")
        return row
    def invalid_constant(value):
        raise ValueError("nonfinite JSON constant")
    data = bounded_read(path, 2 * 1024 * 1024)
    need(sha(data) == digest, "input pin mismatch")
    return json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_constant=invalid_constant)


def fields(value, names):
    need(type(value) is dict and set(value) == set(names.split()), "unexpected field shape")


def uuid(value):
    need(type(value) is str and str(UUID(value)) == value and UUID(value).int != 0,
         "noncanonical UUID")
    return value


def candidate_digest(candidate):
    return sha(json.dumps(candidate, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8"))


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


def score(gold, pages, result, document_sha, revisions, review=None, review_pins=None, *, roster=None):
    fields(result,"document_sha256 arm measurements claims abstentions")
    need(result["document_sha256"] == document_sha and
         result["arm"] in ("semantic-only", "deterministic-only", "combined"), "wrong result scope")
    need(set(revisions) == {str(i) for i in range(1,len(pages)+1)}, "revision map incomplete")
    identifiers = set()
    for n,p in enumerate(pages,1):
        rev = revisions[str(n)]
        fields(rev, "id text_sha256")
        ID = uuid(rev["id"])
        need(ID not in identifiers and rev["text_sha256"] == sha(p), "invalid revision scope")
        identifiers.add(ID)
    measurements = result["measurements"]
    fields(measurements,"wall_seconds peak_rss_bytes")
    wall, rss = measurements["wall_seconds"], measurements["peak_rss_bytes"]
    need(type(wall) in (int,float) and 0 < wall <= 365*86400 and math.isfinite(wall)
         and type(rss) is int and 0 < rss <= 2**63-1, "invalid run receipt")
    claims, skipped = result["claims"], result["abstentions"]
    need(type(claims) is list and len(claims)<=512 and type(skipped) is list
         and all(type(i) is str for i in skipped) and len(set(skipped)) == len(skipped)
         and set(skipped)<=gold.keys(), "invalid candidate list")
    candidate_ids = set()
    verified = {}
    strict, whitespace = [], []
    invalid = 0
    for c in claims:
        fields(c, "id claim attribution page revision_id evidence")
        candidate = uuid(c["id"])
        need(candidate not in candidate_ids, "duplicate candidate identity")
        candidate_ids.add(candidate)
        need(type(c["evidence"]) is list and len(c["evidence"]) <= 128, "invalid evidence list")
        for a in c["evidence"]:
            fields(a,"start_utf8 end_utf8 quote_sha256")
        try:
            n = c["page"]
            need(type(n) is int and 1 <= n <= len(pages), "invalid page")
            rev = revisions[str(n)]
            need(isinstance(rev["id"],str) and bool(rev["id"]) and c["revision_id"] == rev["id"]
                 and rev["text_sha256"] == sha(pages[n-1]), "wrong revision")
            witness_pins = set(witness(pages[n-1],a["start_utf8"], a["end_utf8"],a["quote_sha256"])
                       for a in c["evidence"])
            need(witness_pins and len(witness_pins)==len(c["evidence"]), "missing/duplicate candidate evidence")
            line, attribution = c["claim"], c["attribution"]
            need(type(line) is str and 0 < len(line) <= 8192 and type(attribution) is str
                 and 0 < len(attribution) <= 1024, "invalid claim")
        except (KeyError, ValueError, TypeError):
            invalid += 1
            strict.append([]);whitespace.append([])
            continue
        verified[candidate]=(n, attribution, witness_pins)
        eligible=[(key, gline) for key,(p,gline,actor,anchors) in gold.items()
                  if p==n and actor==attribution and witness_pins <= anchors]
        strict.append([key for key,gline in eligible if gline==line])
        whitespace.append([key for key,gline in eligible if gline.split()==line.split()])
    def summary(options):
        pairs=matched(options)
        hit=len(pairs)
        need(not set(pairs).intersection(skipped), "contradictory matched claim and abstention")
        anchor_hits=sum(len(verified[claims[i]["id"]][2]) for i in pairs.values())
        full=sum(verified[claims[i]["id"]][2] == gold[key][3] for key,i in pairs.items())
        return dict(matches=hit, anchors_covered=anchor_hits,
                    reference_anchors=sum(len(g[3]) for g in gold.values()), fully_witnessed=full, precision=(hit/len(claims) if claims else None),
                    recall=(hit/len(gold) if gold else None),
                    f1=(2*hit/(len(claims)+len(gold)) if claims or gold else None),
                    unmatched=len(claims)-hit, duplicate_or_competing=sum(bool(x) for x in options)-hit,
                    missing=len(gold)-hit)
    receipt = dict(status="RESULT_SCORED_NOT_AUTHORITY_ATTESTED", arm=result["arm"],
                measurements={k:measurements[k] for k in ("wall_seconds","peak_rss_bytes")}, strict=summary(strict), whitespace=summary(whitespace),
                invalid_evidence=invalid, explicit_abstentions=len(skipped),
                semantic=semantic(gold, claims, verified, skipped, review, review_pins),
                canonical_eligibility="NOT_ASSESSED")
    if roster is not None:
        receipt["roster"] = score_roster(gold, claims, verified, roster, skipped=skipped)
    return receipt


def score_roster(gold, claims, verified, roster, *, skipped=()):
    """Opt-in exact, role/attribution-bound identity coverage, not semantic review.

    Gold facts already underwent verify_gold. Several exact page witnesses may
    refer to one explicitly curated roster identity. No fuzzy or inferred alias.
    An ambiguous match across identities earns no credit. All raw predictions
    remain the denominator; duplicate/invalid/quarantined rows never disappear.
    """
    need(type(roster) is list and 0 < len(roster) <= 512, "invalid reference roster")
    labels, categories = {}, {}
    for item in roster:
        fields(item, "gold_id roster_id category aliases")
        key, identity, category, aliases = (item[k] for k in
            ("gold_id", "roster_id", "category", "aliases"))
        need(type(key) is str and key in gold and key not in labels
             and type(identity) is str and 0 < len(identity) <= 128
             and type(category) is str and 0 < len(category) <= 128
             and type(aliases) is list and len(aliases) <= 32
             and all(type(alias) is str and 0 < len(alias) <= 8192 for alias in aliases)
             and len(aliases) == len(set(aliases)), "invalid reference roster")
        need(identity not in categories or categories[identity] == category,
             "conflicting roster category")
        categories[identity] = category
        labels[key] = (identity, frozenset([gold[key][1], *aliases]))
    need(set(labels) == set(gold), "incomplete reference roster")
    covered, complete = set(), set()
    invalid = ambiguous = duplicate = unmatched = 0
    for candidate in claims:
        proof = verified.get(candidate["id"])
        if proof is None:
            invalid += 1
            continue
        page, actor, witnesses = proof
        options, full = set(), set()
        for key, (identity, strings) in labels.items():
            expected_page, _, expected_actor, expected = gold[key]
            if (page == expected_page and actor == expected_actor
                    and witnesses <= expected and candidate["claim"] in strings):
                need(key not in skipped, "contradictory roster claim and abstention")
                options.add(identity)
                if witnesses == expected:
                    full.add(identity)
        if len(options) != 1:
            ambiguous += len(options) > 1
            unmatched += not options
            continue
        identity = next(iter(options))
        duplicate += identity in covered
        covered.add(identity)
        complete.update(full)
    counts = {}
    for identity, category in categories.items():
        row = counts.setdefault(category, dict(reference_identities=0, covered_identities=0,
                                                fully_witnessed_identities=0))
        row["reference_identities"] += 1
        row["covered_identities"] += identity in covered
        row["fully_witnessed_identities"] += identity in complete
    for row in counts.values():
        row["coverage"] = row["covered_identities"] / row["reference_identities"]
    hit = len(covered)
    return dict(status="EXACT_ROSTER_COVERAGE_NOT_SEMANTIC_ADJUDICATION",
                raw_predictions=len(claims), reference_identities=len(categories),
                covered_identities=hit, fully_witnessed_identities=len(complete),
                coverage=hit / len(categories), raw_prediction_precision=hit / len(claims) if claims else None,
                invalid_or_quarantined=invalid, ambiguous_identity=ambiguous,
                duplicate_identity=duplicate, unmatched=unmatched, categories=counts)


def semantic(gold, claims, verified, skipped, review, pins):
    if review is None:
        return {"status":"NOT_ADJUDICATED"}
    fields(review,"reviewer_id reference_sha256 result_sha256 revisions_sha256 decisions")
    uuid(review["reviewer_id"])
    need(tuple(review[k] for k in ("reference_sha256","result_sha256","revisions_sha256")) == pins,
         "review input pins disagree")
    decisions = review["decisions"]
    need(type(decisions) is list and len(decisions) == len(claims), "incomplete reviewer decisions")
    candidates={c["id"]:c for c in claims}
    hits, seen = set(), set()
    unsupported=abstain=anchors=full=0
    for d in decisions:
        fields(d,"candidate_id candidate_sha256 gold_id decision")
        cid=d["candidate_id"]
        need(type(cid) is str and cid in candidates and cid not in seen, "invalid reviewer candidate")
        seen.add(cid)
        need(d["candidate_sha256"] == candidate_digest(candidates[cid]), "review candidate content changed")
        label=d["gold_id"]
        if d["decision"] == "SUPPORTED":
            need(type(label) is str and label in gold and label not in hits and label not in skipped
                 and cid in verified, "invalid/overlapping supported review")
            n,actor,witnesses=verified[cid]
            page,_,attribution,expected=gold[label]
            need(n==page and actor==attribution and witnesses <= expected,
                 "review evidence or attribution mismatch")
            hits.add(label)
            anchors+=len(witnesses)
            full+=witnesses==expected
        else:
            need(label is None and d["decision"] in ("UNSUPPORTED","ABSTAIN"), "invalid review disposition")
            unsupported+=d["decision"]=="UNSUPPORTED"
            abstain+=d["decision"]=="ABSTAIN"
    hit=len(hits)
    predictions=len(claims)-abstain
    return dict(status="ADJUDICATED_RECEIPT_SCORED_NOT_AUTHORITY_ATTESTED", matches=hit,
                unsupported=unsupported, reviewer_abstentions=abstain,
                missing=len(gold)-hit, anchors_covered=anchors, fully_witnessed=full,
                reference_anchors=sum(len(g[3]) for g in gold.values()),
                precision=hit/predictions if predictions else None,
                recall=hit/len(gold) if gold else None,
                f1=2*hit/(predictions+len(gold)) if predictions or gold else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for label in ("reference","page-text","pdf","revisions","result","review"):
        p.add_argument("--"+label)
        p.add_argument("--"+label+"-sha256")
    a=p.parse_args()
    ref=load(a.reference,a.reference_sha256)
    text=bounded_read(a.page_text, 4 * 1024 * 1024)
    pdf=bounded_read(a.pdf, 25 * 1024 * 1024)
    need(sha(text)==a.page_text_sha256 and sha(pdf)==a.pdf_sha256==ref["source"]["document_sha256"],
         "source pin mismatch")
    pages=text.split(b"\x0c")
    if pages[-1]==b"": pages.pop()
    gold=verify_gold(ref,pages)
    if "roster" in ref:
        score_roster(gold, [], {}, ref["roster"])  # validate before any result
    if a.result is None:
        need(a.review is None, "review requires an exact result")
        receipt=dict(status="NOT_RUN", reference_claims=len(gold),
                     reference_anchors=sum(len(g[3]) for g in gold.values()),
                     retrieval_reference_questions=len(ref["queries"]),
                     canonical_eligibility="NOT_ASSESSED")
    else:
        receipt=score(gold,pages,load(a.result,a.result_sha256),a.pdf_sha256,
                      load(a.revisions,a.revisions_sha256),
                      load(a.review,a.review_sha256) if a.review is not None else None,
                      (a.reference_sha256,a.result_sha256,a.revisions_sha256),
                      roster=ref["roster"] if "roster" in ref else None)
    print(json.dumps(receipt,sort_keys=True,allow_nan=False))


if __name__ == "__main__":
    main()
