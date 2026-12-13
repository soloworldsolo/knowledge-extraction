"""Offline audit. No model/provider calls; only aggregate data are public."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re

STAGES = ("retained_provisional_only", "rag_literal_value_absent",
          "chunk_boundary_reconstructed", "schema_attribute_dropped",
          "anchor_rejection", "unknown_before_or_at_parse", "unknown_after_parse")
DROPPED = {
    "date": {"date", "start_date", "end_date"}, "time": {"time", "start_time", "end_time"},
    "person": {"name", "actor", "agent", "judge", "representative", "companion"},
    "designation": {"role", "party_role", "title", "event_type"},
    "organization": {"court", "authority", "organization", "organizer"},
    "police_station": {"police_station"}, "action": {"action", "actions", "legal_action", "action_2", "event"},
    "statement": {"content", "conclusion", "statement"},
    "location": {"location", "location_context", "location_within_vehicle", "destination"},
    "address": {"address"}, "quantity": {"quantity", "quantities", "weight_per_bag"},
    "money": {"amount", "money", "monetary_amount"},
    "current_case": {"case_identifier", "case_identifiers", "identifier", "identifiers"},
    "prior_case": {"case_identifier", "case_identifiers", "identifier", "identifiers"},
    "cnr": {"cnr", "identifier", "identifiers"}, "fir_crime": {"fir", "crime_number", "identifier"},
    "misc_petition": {"case_identifier", "case_identifiers", "identifier"},
    "precedent": {"case_identifier", "case_identifiers", "reference", "legal_reference"},
    "vehicle_property": {"vehicle_identifier", "property_identifier", "identifier"},
    "government_order": {"government_order", "reference", "identifier"},
    "tender_contract": {"tender", "contract", "identifier"},
    "exhibit_document": {"document_reference", "evidence_identifiers", "reference", "identifier"},
    "act_section": {"legal_reference", "legal_provision", "sections", "legal_basis"},
}
CATS = tuple(DROPPED) + ("relationship",)
KEPT = {"subject", "predicate", "object", "attribution", "evidence_class"}
assert not any(v & KEPT for v in DROPPED.values())
GROUPS = {"people": {"person"}, "organizations": {"organization", "police_station"},
          "designations": {"designation"}, "dates": {"date"}, "amounts": {"money"},
          "identifiers": {"fir_crime", "current_case", "prior_case", "cnr", "misc_petition", "precedent",
                          "government_order", "tender_contract", "vehicle_property", "act_section", "exhibit_document"},
          "actions": {"action"}, "relationships": {"relationship"}}


def spans(text, target):
    """Return code-point spans allowing whitespace changes only (same KE-001 rule)."""
    if not target.strip():
        return []
    parts = list(re.finditer(r"\S+", text))
    flat = " ".join(m[0] for m in parts)
    wanted = " ".join(target.split())
    pos = []
    for m in parts:
        if pos:
            pos.append(m.start() - 1)
        pos.extend(range(m.start(), m.end()))
    return [(pos[m.start()], pos[m.start() + len(wanted) - 1] + 1)
            for m in re.finditer("(?=" + re.escape(wanted) + ")", flat)]


def contains(big, little):
    return big[0] <= little[0] and little[1] <= big[1]


def flat(s):
    return " ".join(s.split()) if isinstance(s, str) else ""


def strong_fields(attrs, keys, target):
    for k in keys:
        vals = attrs.get(k)
        if isinstance(vals, str):
            vals = [vals]
        if isinstance(vals, list) and any(flat(x) == flat(target) for x in vals):
            yield k


def classify(*, correct, has_rag_value, has_parsed_witness, split, projected_rejection, schema_drop):
    if correct:
        return STAGES[0]
    if not has_rag_value:
        return STAGES[1]
    if split and not has_parsed_witness:
        return STAGES[2]
    if projected_rejection:
        return STAGES[4]
    if schema_drop:
        return STAGES[3]
    return STAGES[6 if has_parsed_witness else 5]


def readjson(p):
    return json.loads(p.read_text())


def readlines(p):
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


def rows(p):
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def outcsv(p, entries):
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, entries[0].keys(), lineterminator=chr(10))
        w.writeheader()
        w.writerows(entries)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args):
    import fitz
    from langextract import chunking, tokenizer
    assert importlib.metadata.version("langextract") == "1.7.2"
    assert sha(args.pdf) == "601defbb8b389fafde01b02a375ea2d23f55940cd0a32b9b61a61fde1148c595"
    rr = rows(args.reference)
    coverage = {r["reference_id"]: r["native_export_match"] for r in rows(args.coverage)}
    # Verify the actual judged inputs, not just the inventory length.
    assert sha(args.reference) == "b8e481addfb1f4ada9a64276a81506810d7c355517bf1e2351c460a60d9cc15e" and len(rr) == 1000
    assert sha(args.predictions) == "56138eeead55be0237f2906b5dd264339eb67b851dfdd9e84719db165890e333"
    assert sha(args.coverage) == "fe21d056fa34d6a8eb07f70259352faff07b592bfcbe0c1e404df56fd6309eae"
    assert len({r["reference_id"] for r in rr}) == 1000 and set(coverage) == {r["reference_id"] for r in rr}
    a = args.archived
    with fitz.open(args.pdf) as pdf:
        physical = {i: p.get_text(sort=False) for i, p in enumerate(pdf, 1)}
    pages = {p["page_number"]: p for p in readlines(a/"pages.jsonl")}
    manifest = readjson(a/"document_manifest.json")
    assert manifest["source_sha256"] == sha(args.pdf)
    assert manifest["pages_jsonl_sha256"] == sha(a/"pages.jsonl")
    assert set(pages) == set(physical) == set(range(1, 23))
    assert all(p["extraction_status"] == "partial" and p["page_number"] == p["physical_page"]
               and p["text_sha256"] == hashlib.sha256(p["text"].encode()).hexdigest() for p in pages.values())
    text = {k: v["text"] for k, v in pages.items()}
    chunks = {}
    for k, t in text.items():
        cs = list(chunking.ChunkIterator(t, max_char_buffer=600, tokenizer_impl=tokenizer.RegexTokenizer()))
        chunks[k] = [(c.char_interval.start_pos, c.char_interval.end_pos) for c in cs]
        assert all(t[lo:hi] == c.chunk_text for (lo,hi), c in zip(chunks[k],cs))
        assert all(x[1] <= y[0] for x,y in zip(chunks[k],chunks[k][1:]))

    log = readlines(a/"raw_extractions.jsonl")
    parsed = [x for x in log if "knowledge_type" in x]; page_stats = [x for x in log if "pass" in x]
    candidates = readjson(a/"unverified_candidates.json")
    final = readjson(a/"knowledge_candidates.json")
    bench = readjson(a/"benchmark_report.json")
    assert len(parsed) == len(candidates) == 328 and len(page_stats) == 22
    assert not final and not readjson(a/"relationships.json") and bench["pass_counts"]["B"]["attempted"] == 0
    assert bench["pass_counts"]["A"]["succeeded"] == 22
    by_page = defaultdict(list); by_id = defaultdict(list)
    for x, c in zip(parsed, candidates, strict=True):
        assert all(x[k] == c[k] for k in ("page_number", "knowledge_type", "extracted_statement"))
        assert all(c[k] == pages[x["page_number"]][k] for k in ("text_sha256", "revision_id", "document_id"))
        attrs = x["attributes"] or {}
        assert all(c[k] == attrs.get(k, "explicit_statement" if k=="evidence_class" else None) for k in KEPT)
        k = x["page_number"]
        literal_starts = [m.start() for m in re.finditer("(?=" + re.escape(x["extracted_statement"]) + ")", text[k])] if x["extracted_statement"].strip() else []
        if len(literal_starts) == 1:
            expected_anchor = (literal_starts[0],literal_starts[0]+len(x["extracted_statement"]))
            assert (c["char_start"],c["char_end"]) == expected_anchor
            assert c["anchor_status"] == "exact_unique_text" and c["validation_status"] == "verified"
        else:
            assert c["char_start"] is None and c["char_end"] is None
            assert c["anchor_status"] == "unresolved_text" and c["validation_status"] == "quarantined"
        qhits = spans(physical[k], x["extracted_statement"])
        o = (x, c, attrs, qhits)
        by_page[k].append(o); by_id[c["candidate_id"]].append(o)
    assert len(by_id) == 312
    verified_anchor_rows = sum(c["anchor_status"] == "exact_unique_text" for c in candidates)
    assert verified_anchor_rows == 231

    preds = rows(args.predictions)
    assert len(preds) == 541
    pd = defaultdict(list)
    correct = set()
    for p in preds:
        assert p["candidate_id"] in by_id and int(p["page"]) == by_id[p["candidate_id"]][0][1]["page_number"]
        pd[(int(p["page"]), p["category"],flat(p["value"]))].append(p)
        if p["status"] == "correct":
            correct.add(p["reference_id"])
    assert len(correct) == 135 and correct == {r["reference_id"] for r in rr if r["status"] == "correct"}

    local = []
    for ref in rr:
        k = int(ref["page"]); z = ref["reference_id"]; cat = ref["category"]
        value, quote = ref["value"], ref["exact_quote"]
        orig = (int(ref["char_start"]), int(ref["char_end"]))
        assert flat(physical[k][orig[0]:orig[1]]) == flat(value)
        assert any(contains(s,orig) for s in spans(physical[k],quote))
        vh = spans(text[k],value); qh = spans(text[k],quote)
        expect = "quote_exact_mod_whitespace" if qh else "value_only_mod_whitespace" if vh else "not_literal_same_page"
        assert expect == coverage[z], (z,expect,coverage[z])
        if qh:
            # Use quote containment to reject unrelated equal values on the same page.
            bound = sorted({v for v in vh for q in qh if contains(q,v)})
        else:
            bound = vh
        cv = sum(any(contains(c,v) for c in chunks[k]) for v in bound)
        cq = sum(any(contains(c,v) for c in chunks[k]) for v in qh)
        split = bool(qh and len(bound)==1 and not cv)
        schema_hits=[]; rejected_ids=set(); reanchors=set(); parsed_strong=set(); enclosing=set()
        predicted = {p["candidate_id"] for p in pd[(k,cat,flat(value))]}
        for x,c,attrs,q_original in by_page[k]:
            if not (len(q_original) == 1 and contains(q_original[0],orig)):
                continue
            cid = c["candidate_id"]
            enclosing.add(cid)
            typed = cid in predicted
            keys = list(strong_fields(attrs, DROPPED.get(cat,set()), value))
            if typed or keys:
                parsed_strong.add(cid)
            if typed and c["anchor_status"] != "exact_unique_text":
                rejected_ids.add(cid)
                same_page_hits = spans(text[k],x["extracted_statement"])
                if (len(same_page_hits)==1 and len(bound)==1 and contains(same_page_hits[0],bound[0])
                    and flat(text[k][same_page_hits[0][0]:same_page_hits[0][1]])==flat(x["extracted_statement"])):
                    reanchors.add(cid)
            # Only count schema loss with an already-valid exact output anchor,
            # an explicit category field, and no historical retained prediction for that occurrence.
            if keys and not typed and c["anchor_status"] == "exact_unique_text" and not any(strong_fields(attrs,KEPT,value)):
                schema_hits.extend((cid,key) for key in keys)
        already = z in correct
        stage = classify(correct=already,has_rag_value=bool(vh),has_parsed_witness=bool(parsed_strong),
                         split=split, projected_rejection=bool(rejected_ids),schema_drop=bool(schema_hits))
        local.append(dict(reference_id=z, physical_page=k, category=cat, rag_status=expect,
                          source_value_hits=len(vh), quote_bound_value_hits=len(bound), reconstructed_single_chunk_value_hits=cv,
                          reconstructed_single_chunk_quote_hits=cq, historical_wire_prompt="not_retained",
                          raw_model_output="not_retained", parsed_explicit_witnesses=len(parsed_strong),
                          quote_context_only_candidates=len(enclosing - parsed_strong),
                          schema_drop_witnesses=len(set(schema_hits)), rejected_anchor_candidates=len(rejected_ids),
                          history_exact_provisional=already, eligible_for_consolidation=False,
                          emitted_consolidated=False, stage=stage,
                          first_confirmed_failure={
                              STAGES[0]:"partial_page_eligibility_not_provisional_loss", STAGES[1]:"rag_same_page_literal_loss",
                              STAGES[3]:"discarded_schema_attribute", STAGES[4]:"exact_anchor_rejection"
                          }.get(stage,"unknown"),
                          unique_exact_canonical_reslice=bool(reanchors) and stage==STAGES[4]))

    def tally(records):
        n = Counter(x["stage"] for x in records)
        return {"references":len(records), **{k:n[k] for k in STAGES}}
    per_category = {c:tally([r for r in local if r["category"]==c]) for c in CATS}
    groups = {g:tally([r for r in local if r["category"] in cs]) for g,cs in GROUPS.items()}
    outcome = {"scope":{"physical_pages":22,"references":1000,"historical_hypotheses_tested_without_model":True,
                        "new_model_calls":0,"relationship_reference_available":False},
               "historical_source":{"partial_pages":22,"source_branches":{"rag_run":"e0b8590","ke_run":"4fb891f",
                   "research_parent":"72dcbd91eb5798456816bfa71623c396040a56df"},"model":"Gemma 4 E2B",
                   "rag_coverage":dict(Counter(coverage.values())),"wire_model_requests_retained":False,
                   "wire_model_responses_retained":False,"raw_extractions_is_post_langextract":True,
                   "parsed_rows":328,"distinct_candidate_ids":312,"anchored_canonical_rows":verified_anchor_rows,
                   "literal_unresolved_rows":len(candidates)-verified_anchor_rows,"eligible_for_consolidation":0,"consolidated_rows":0,
                   "provisional_exact_reference_matches":135,"pass_b_calls":0,
                   "pass_a_relationship_label_rows":sum(r["knowledge_type"]=="relationship" for r in parsed)},
               "reconstruction":{"langextract_version":"1.7.2","max_char_buffer":600,"chunks":sum(map(len,chunks.values())),
                                 "split_value_exposures":sum(bool(x["quote_bound_value_hits"]==1
                                   and x["rag_status"]=="quote_exact_mod_whitespace"
                                   and not x["reconstructed_single_chunk_value_hits"]) for x in local),
                                 "full_quote_not_in_single_chunk":sum(x["rag_status"]=="quote_exact_mod_whitespace" and
                                     not x["reconstructed_single_chunk_quote_hits"] for x in local)},
               "offline_recovery_candidates":{
                   "anchored_dedicated_attributes":sum(x["stage"]==STAGES[3] for x in local),
                   "unique_whitespace_aligned_anchor_reslices":sum(x["unique_exact_canonical_reslice"] for x in local),
                   "already_provisional_matches_not_new_recovery":135},
               "total":tally(local),"requested_categories":groups,"frozen_categories":per_category}
    assert sum(outcome["total"][k] for k in STAGES) == 1000
    for g in (per_category, groups):
        assert all(sum(t[k] for k in STAGES)==t["references"] for t in g.values())
    assert sum(x["references"] for x in per_category.values()) == 1000
    args.public.mkdir(parents=True, exist_ok=True)
    args.local.mkdir(mode=0o700, exist_ok=True)
    (args.public/"aggregate.json").write_text(json.dumps(outcome,indent=2,sort_keys=True)+"\n")
    outcsv(args.public/"stages-by-category.csv",
           [dict(category=k,**v) for k,v in sorted(per_category.items())])
    outcsv(args.local/"reference-stage-ledger.csv",local)
    print(json.dumps({k:outcome[k] for k in ("total","reconstruction","requested_categories")},indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("pdf","reference","coverage","predictions","archived","public","local"):
        p.add_argument("--"+k,type=Path,required=True)
    args = p.parse_args()
    run(args)


if __name__ == "__main__":
    main()
