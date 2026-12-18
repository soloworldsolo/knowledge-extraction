"""Default-off lossless occurrence intake for guarded Workspace."""
from collections import Counter
import hashlib
import json
import re

from knowledge_engine.numeric_evidence import currency_unresolved

BINDING = ("document_id", "revision_id", "source_sha256", "snapshot_sha256",
           "guarded_activation_lineage", "guarded_original_id")
_HEX = re.compile(r"[0-9a-f]{64}")
_OCCURRENCE = re.compile(r"diagnostic-[0-9a-f]{64}")
_STOCK = re.compile(r"cand-[0-9a-f]{16}")
MAX_FRAME = 4 * 1024 * 1024


def require(condition):
    if not condition:
        raise ValueError("Private occurrence proof withheld")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def unique(items):
    result = dict(items)
    require(len(result) == len(items))
    return result


def eligible(row):
    return (row.get("anchor_status") == "exact_unique_text"
            and row.get("page_extraction_status") == "extracted_unverified"
            and row.get("validation_status") == "verified" and not currency_unresolved(row))


def raw_fields(groups, binding):
    fields = []
    for i, g in enumerate(groups, 1):
        require(type(g) is dict and g.get("group") == i and type(g.get("raw")) is str
                and digest(g["raw"].encode()) == g.get("sha256"))
        stage = g.get("stage", "A")
        page = g.get("page")
        require(stage in ("A","B") and (page is None or type(page) is int and 1 <= page <= 32))
        require(stage != "B" or page is not None)
        envelope = json.loads(g["raw"], object_pairs_hook=unique)
        require(envelope.get("model") == binding["model"])
        payload = json.loads(envelope["response"], object_pairs_hook=unique)["extractions"]
        require(type(payload) is list)
        for j, obj in enumerate(payload, 1):
            require(type(obj) is dict)
            fields.extend((i, j, digest(k.encode()), digest(encode(value)), stage, page, k, obj.get(k+"_attributes"))
                          for k, value in obj.items() if not k.endswith("_attributes"))
    return fields


def project(bundle, candidates, item, pages):
    """Return full private frame and eligible singleton raw stock candidates only."""
    require(type(bundle) is dict and set(bundle) >= {"binding", "rows", "raw_provider_groups"})
    require(len(encode(bundle)) <= MAX_FRAME)
    binding = bundle["binding"]
    require(type(binding) is dict and all(binding.get(k) == item[k] for k in BINDING))
    require(all(type(binding.get(k)) is str and _HEX.fullmatch(binding[k])
                for k in (*BINDING, "model_manifest_sha256", "parser_sha256")))
    require(type(binding.get("model")) is str and 0 < len(binding["model"]) <= 256)
    groups, rows = bundle["raw_provider_groups"], bundle["rows"]
    require(type(groups) is list and 1 <= len(groups) <= 256 and type(rows) is list
            and 1 <= len(rows) == len(candidates) <= 10000)
    fields = raw_fields(groups, binding)
    require(len(fields) == len(rows))
    cohorts = Counter(x.get("candidate_id") for x in candidates)
    seen = set()
    stock_content = {}
    selected = []
    quarantine = []
    by_page = {p["physical_page"]: p for p in pages}
    for ordinal, (mapping, raw, field) in enumerate(zip(rows, candidates, fields, strict=True), 1):
        oid = mapping.get("occurrence_id")
        sid = mapping.get("stock_id")
        require(type(oid) is str and _OCCURRENCE.fullmatch(oid) and oid not in seen)
        require(type(sid) is str and _STOCK.fullmatch(sid) and sid == raw.get("candidate_id"))
        require(mapping.get("ordinal") == ordinal and mapping.get("engine") == raw
                and mapping.get("row_sha256") == digest(encode(raw)))
        require(tuple(mapping.get(k) for k in ("group", "object_ordinal", "field_name_sha256", "value_sha256")) == field[:4])
        stage,page,label,attrs = field[4:]
        require(raw.get("pass") == stage and (page is None or raw.get("page_number") == page)
                and digest(encode(raw["exact_quote"])) == mapping["value_sha256"]
                and raw["extracted_statement"] == raw["exact_quote"]
                and raw.get("knowledge_type") == (label if stage == "A" else "relationship"))
        require(attrs is None or type(attrs) is dict)
        attrs = attrs or {}
        require(all(raw.get(k) == attrs.get(k) for k in ("subject","predicate","object","attribution"))
                and raw.get("evidence_class") == attrs.get("evidence_class","explicit_statement"))
        seen.add(oid)
        raw_bytes = encode(raw)
        require(stock_content.setdefault(sid, raw_bytes) == raw_bytes)
        n = raw["page_number"]
        require(type(n) is int and n in by_page)
        p = by_page[n]
        require(raw["document_id"] == item["document_id"] and raw["revision_id"] == item["revision_id"]
                and raw["text_sha256"] == p["text_sha256"] == digest(p["text"].encode())
                and raw["page_extraction_status"] == p["extraction_status"])
        require((mapping.get("document"), mapping.get("revision"), mapping.get("source"),
                 mapping.get("snapshot"), mapping.get("page"), mapping.get("page_digest"))
                == (item["document_id"], item["revision_id"], item["source_sha256"],
                    item["snapshot_sha256"], n, p["text_sha256"]))
        qualified = eligible(raw)
        require(mapping.get("eligible") is qualified)
        if raw["anchor_status"] == "exact_unique_text":
            a, b = raw.get("char_start"), raw.get("char_end")
            text = p["text"]
            quote = raw["exact_quote"]
            require(type(a) is int and type(b) is int and 0 <= a < b <= len(text) and quote == text[a:b]
                    and text.find(quote) == a and text.find(quote, a + 1) < 0)
            require(mapping.get("codepoints") == [a, b] and mapping.get("utf8") ==
                    [len(text[:a].encode()), len(text[:b].encode()), digest(quote.encode())])
        else:
            require(raw.get("char_start") is None and raw.get("char_end") is None
                    and mapping.get("codepoints") == [None, None] and mapping.get("utf8") is None)
        if qualified:
            require(cohorts[sid] == 1)
            selected.append(raw)
        else:
            quarantine.append(oid)
    return {"bundle": bundle, "provisional_occurrence_ids": [
                m["occurrence_id"] for m in rows if m["eligible"]],
            "quarantined_occurrence_ids": quarantine}, selected


def build_bundle(binding, groups, candidates, pages):
    """Build one-to-one provider association; if parser ordering diverges, hold."""
    fields = raw_fields(groups, binding)
    require(len(fields) == len(candidates))
    coordinates = {page["physical_page"]:page for page in pages}
    rows = []
    for ordinal,(field,raw) in enumerate(zip(fields,candidates,strict=True),1):
        group,obj,field_sha,value_sha,stage,page,label,_ = field
        require(stage == raw["pass"] and page == raw["page_number"])
        p = coordinates[page]
        a,b = raw["char_start"],raw["char_end"]
        utf8 = ([len(p["text"][:a].encode()),len(p["text"][:b].encode()),
                 digest(raw["exact_quote"].encode())] if a is not None else None)
        oid = "diagnostic-" + digest(encode([binding,ordinal,group,obj,field_sha,value_sha]))
        rows.append({"occurrence_id":oid,"stock_id":raw["candidate_id"],"ordinal":ordinal,
                     "unit":stage,"group":group,"object_ordinal":obj,"field_name_sha256":field_sha,
                     "value_sha256":value_sha,"engine":raw,"row_sha256":digest(encode(raw)),
                     "document":binding["document_id"],"revision":binding["revision_id"],
                     "source":binding["source_sha256"],"snapshot":binding["snapshot_sha256"],
                     "page":page,"page_digest":p["text_sha256"],"codepoints":[a,b],"utf8":utf8,
                     "eligible":eligible(raw)})
    return {"binding":binding,"rows":rows,"raw_provider_groups":groups}
