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
    return _project(bundle, candidates, item, pages, native=False)


def project_native_fixture(bundle, candidates, binding, pages):
    """Exact native UUID projection; actual admitted scope has literal evidence."""
    private, selected = _project(bundle, candidates, binding, pages, native=True)
    from knowledge_engine.native_extraction_configuration import CHECKPOINT_SCHEMA
    if binding["schema"] == CHECKPOINT_SCHEMA:
        private["provisional_legal_literals"] = native_legal_literals(binding,pages,selected)
        require(len(encode(private)) <= MAX_FRAME)
    return private, selected


def native_legal_literals(binding, pages, selected):
    """Exact native page envelope, no surrogate legacy IDs or model rows.

    This private provisional frame is part of the existing final checkpoint
    and recomputed on commit/ACK. It is not a stock extraction or acceptance
    import. A stock candidate at the same span is recorded as a source-span
    co-observation, not semantic/category or claim corroboration.
    """
    from knowledge_engine.atomic_literal import explicit_legal_proposals
    from knowledge_engine.native_extraction_configuration import CHECKPOINT_SCHEMA, LITERAL_CHECKPOINT_SCHEMA
    from knowledge_engine.structured_probe import PATTERNS, normalized
    require(binding.get("schema") in (CHECKPOINT_SCHEMA,LITERAL_CHECKPOINT_SCHEMA))
    if binding.get("schema") == LITERAL_CHECKPOINT_SCHEMA:
        require(type(selected) is list and not selected)
    publication = native_fixture_publication(binding,pages)
    stock = {}
    for row in selected:
        key = (row["page_number"],row["char_start"],row["char_end"])
        stock.setdefault(key,[]).append(row["candidate_id"])
    observations = []
    for page in pages:
        text = page["text"]
        proposals = list(explicit_legal_proposals(text))
        if binding["schema"] == LITERAL_CHECKPOINT_SCHEMA:
            # Reuse the existing bounded caption/counsel recognizers, but
            # emit only exact printed person slots, not relationship rows.
            from knowledge_engine.legal_caption import printed_role_literals
            proposals.extend(printed_role_literals(binding, page))
        # Same existing legacy exact FIR/CNR recognizers, with whole token
        # boundary on FIR labels for the native observation.
        for kind in ("fir_crime","cnr"):
            for m in PATTERNS[kind].finditer(text):
                a,b=m.span("value")
                if kind=="fir_crime" and a and (text[a-1].isalnum() or text[a-1] in "_./-"):
                    continue
                proposals.append((kind,a,b,"ke013.native_existing_"+kind,m.span(),
                                  normalized(kind,m["value"])[0]))
        require(len(proposals)+len(observations)<=10000)
        # One incremental Unicode→UTF-8 offset pass; no repeated full-page
        # prefix encoding for large native page rosters.
        offsets = {}
        prior = byte_count = 0
        for boundary in sorted({k for _,a,b,_,(qa,qb),_ in proposals for k in (a,b,qa,qb)}):
            byte_count += len(text[prior:boundary].encode())
            offsets[boundary] = byte_count
            prior = boundary
        seen = set()
        for kind,a,b,rule,(qa,qb),value in sorted(proposals,key=lambda r:(r[1],r[2],r[0],r[3])):
            require(0<=qa<=a<b<=qb<=len(text))
            span=(kind,a,b)
            if span in seen:
                continue
            seen.add(span)
            literal=text[a:b]
            page_number=page["physical_page"]
            same_span_stock=sorted(stock.get((page_number,a,b),[]))
            occurrence_id="literal-"+digest(encode([
                "KE_NATIVE_LEGAL_LITERAL_V1",binding,page["revision_id"],
                page_number,page["text_sha256"],kind,a,b]))
            observations.append({"occurrenceId":occurrence_id,"category":kind,"ruleId":rule,
                "documentId":publication["documentId"],"revisionId":page["revision_id"],
                "physicalPage":page_number,"pageTextSha256":page["text_sha256"],
                "codepoints":[a,b],"utf8":[offsets[a],offsets[b]],
                "quoteCodepoints":[qa,qb],"quoteUtf8":[offsets[qa],offsets[qb]],
                "exactQuote":text[qa:qb],"quoteSha256":digest(text[qa:qb].encode()),
                "literal":literal,"literalSha256":digest(literal.encode()),"normalized":value,
                "status":"provisional","approved":False,"eligibleForConsolidation":False,
                "factValidationStatus":"not_verified","identityScope":None,"contextBinding":None,
                "sameSpanRawStockIds":same_span_stock,"newSourceSpanCandidate":not same_span_stock})
            require(len(observations)<=10000)
    return {"schema":"KE_NATIVE_LEGAL_LITERAL_V1",
            "sourceBindingSha256":digest(encode(binding)),"observations":observations}


def pending_native_literal_proposals(binding, pages, private):
    """Project the existing complete native frame to SQL50's closed wire.

    Inputs must be supplied by the future independent result verifier, after
    authenticating the current binding and original sealed final checkpoint.
    This pure compatibility check neither establishes such authority nor
    writes results, permits recovery, or accepts a literal as a fact.
    """
    from datetime import datetime, timezone
    from knowledge_engine.canonical_job_packet import _expiry
    from knowledge_engine.native_extraction_configuration import CHECKPOINT_SCHEMA
    require(type(binding) is dict and binding.get("schema") == CHECKPOINT_SCHEMA
            and _expiry(binding["leaseExpiresAt"]) > datetime.now(timezone.utc)
            and type(private) is dict and set(private) == {"bundle", "provisional_occurrence_ids",
                "quarantined_occurrence_ids", "provisional_legal_literals"}
            and len(encode(private)) <= MAX_FRAME)
    bundle = private["bundle"]
    require(type(bundle) is dict and set(bundle) == {"binding", "rows", "raw_provider_groups"}
            and type(bundle["rows"]) is list and 1 <= len(bundle["rows"]) <= 10000)
    # Reuse the validated stock association and exact native page roster;
    # never trust an independently supplied list of literal observations.
    recomputed, _ = project_native_fixture(bundle,[row["engine"] for row in bundle["rows"]],binding,pages)
    require(encode(private) == encode(recomputed))
    return _pending_literal_wire(binding,recomputed["provisional_legal_literals"]["observations"])


def pending_provider_free_literals(binding, pages, frame):
    from knowledge_engine.native_extraction_configuration import LITERAL_CHECKPOINT_SCHEMA
    require(type(binding) is dict and binding.get("schema") == LITERAL_CHECKPOINT_SCHEMA
            and type(frame) is dict and len(encode(frame)) <= MAX_FRAME)
    recomputed = native_legal_literals(binding,pages,[])
    require(encode(recomputed) == encode(frame))
    return _pending_literal_wire(binding,recomputed["observations"])


def _pending_literal_wire(binding, rows):
    from datetime import datetime, timezone
    from knowledge_engine.canonical_job_packet import _expiry
    require(len(rows) <= 1000)
    allowed = {"person": {"ke013.printed_judge_slot", "ke013.printed_advocate_slot"},
               "fir_crime": {"ke013.explicit_fir_number", "ke013.native_existing_fir_crime"},
               "cnr": {"ke013.native_existing_cnr"}}
    output, ids, spans = [], set(), set()
    for row in rows:
        a,b = row["codepoints"]
        qa,qb = row["quoteCodepoints"]
        ua,ub = row["utf8"]
        uqa,uqb = row["quoteUtf8"]
        identity = row["occurrenceId"]
        span = (row["revisionId"],row["category"],a,b)
        require(row["ruleId"] in allowed.get(row["category"], set())
                and qb - qa <= 4000 and identity not in ids and span not in spans)
        ids.add(identity)
        spans.add(span)
        output.append({**{k:row[k] for k in ("occurrenceId", "category", "ruleId", "revisionId",
                "physicalPage", "pageTextSha256", "literal", "literalSha256", "quoteSha256")},
            "start":a, "end":b, "utf8Start":ua, "utf8End":ub,
            "quoteStart":qa, "quoteEnd":qb, "quoteUtf8Start":uqa, "quoteUtf8End":uqb})
    # SQL50 also independently checks its own JSONB byte length and lease.
    require(len(json.dumps(output,ensure_ascii=False,allow_nan=False).encode("utf-8")) <= 1048576
            and _expiry(binding["leaseExpiresAt"]) > datetime.now(timezone.utc))
    return output


def _project(bundle, candidates, item, pages, *, native):
    require(type(bundle) is dict and set(bundle) >= {"binding", "rows", "raw_provider_groups"})
    require(len(encode(bundle)) <= MAX_FRAME)
    binding = bundle["binding"]
    if native:
        require(binding == item and encode(binding) == encode(item))
        publication = native_fixture_publication(binding, pages)
        document, source, snapshot = (publication[k] for k in ("documentId", "sourceSha256", "snapshotSha256"))
    else:
        require(type(binding) is dict and all(binding.get(k) == item[k] for k in BINDING))
        require(all(type(binding.get(k)) is str and _HEX.fullmatch(binding[k]) is not None
                    for k in (*BINDING, "model_manifest_sha256", "parser_sha256")))
        document, source, snapshot = (item[k] for k in ("document_id", "source_sha256", "snapshot_sha256"))
    require(type(binding.get("model")) is str and 0 < len(binding["model"]) <= 256)
    groups, rows = bundle["raw_provider_groups"], bundle["rows"]
    require(type(groups) is list and 1 <= len(groups) <= 256 and type(rows) is list
            and 1 <= len(rows) == len(candidates) <= 10000)
    if native:
        require(all(type(g) is dict and set(g) == {"group","stage","page","sha256","raw"}
                    and type(g["group"]) is int and type(g["page"]) is int
                    for g in groups))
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
        if native:
            from knowledge_engine.extraction_anchors import raw_candidate_id
            require(raw_candidate_id(raw) == sid
                    and type(mapping.get("ordinal")) is int and type(mapping.get("page")) is int
                    and encode(mapping.get("engine")) == encode(raw)
                    and oid == "diagnostic-" + digest(encode([binding,ordinal,*field[:4]])))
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
        if native:
            require(encode([raw.get(k) for k in ("subject","predicate","object","attribution","evidence_class")])
                    == encode([attrs.get(k) for k in ("subject","predicate","object","attribution")]
                              + [attrs.get("evidence_class","explicit_statement")]))
        seen.add(oid)
        raw_bytes = encode(raw)
        require(stock_content.setdefault(sid, raw_bytes) == raw_bytes)
        n = raw["page_number"]
        require(type(n) is int and n in by_page)
        p = by_page[n]
        revision = p["revision_id"] if native else item["revision_id"]
        require(raw["document_id"] == document and raw["revision_id"] == revision
                and raw["text_sha256"] == p["text_sha256"] == digest(p["text"].encode())
                and raw["page_extraction_status"] == p["extraction_status"])
        require((mapping.get("document"), mapping.get("revision"), mapping.get("source"),
                 mapping.get("snapshot"), mapping.get("page"), mapping.get("page_digest"))
                == (document, revision, source, snapshot, n, p["text_sha256"]))
        qualified = eligible(raw)
        require(mapping.get("eligible") is qualified)
        if raw["anchor_status"] == "exact_unique_text":
            a, b = raw.get("char_start"), raw.get("char_end")
            text = p["text"]
            quote = raw["exact_quote"]
            require(type(a) is int and type(b) is int and 0 <= a < b <= len(text) and quote == text[a:b]
                    and text.find(quote) == a and text.find(quote, a + 1) < 0)
            coordinates = [len(text[:a].encode()), len(text[:b].encode()), digest(quote.encode())]
            require(mapping.get("codepoints") == [a, b] and mapping.get("utf8") == coordinates)
            if native:
                require(encode(mapping["codepoints"]) == encode([a,b])
                        and encode(mapping["utf8"]) == encode(coordinates))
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
    return _build_bundle(binding, groups, candidates, pages, native=False)


def build_native_fixture_bundle(binding, groups, candidates, pages):
    return _build_bundle(binding, groups, candidates, pages, native=True)


def _build_bundle(binding, groups, candidates, pages, *, native):
    if native:
        publication = native_fixture_publication(binding, pages)
        document, source, snapshot = (publication[k] for k in ("documentId", "sourceSha256", "snapshotSha256"))
    else:
        document, source, snapshot = (binding[k] for k in ("document_id", "source_sha256", "snapshot_sha256"))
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
                     "document":document,"revision":p["revision_id"] if native else binding["revision_id"],
                     "source":source,"snapshot":snapshot,
                     "page":page,"page_digest":p["text_sha256"],"codepoints":[a,b],"utf8":utf8,
                     "eligible":eligible(raw)})
    return {"binding":binding,"rows":rows,"raw_provider_groups":groups}


_NATIVE_BINDING = {"schema", "job_binding", "attemptId", "leaseExpiresAt",
                   "model", "model_manifest_sha256", "parser_sha256"}


def native_fixture_publication(binding, pages):
    """Verify the exact native page UUID roster against expected V2 publication."""
    from knowledge_engine.canonical_job_packet import _binding, _expiry
    from knowledge_engine.private_canonical_evidence import _uuid, verify_projection
    from knowledge_engine.native_extraction_configuration import LITERAL_CHECKPOINT_SCHEMA, checkpoint_literal_config
    require(type(binding) is dict and _uuid(binding.get("attemptId")))
    if binding.get("schema") == LITERAL_CHECKPOINT_SCHEMA:
        require(checkpoint_literal_config(binding) is not None)
    elif binding.get("schema") == "KE_CANONICAL_DISPATCH_FIXTURE_CHECKPOINT_V2":
        require(type(binding.get("model")) is str and 0 < len(binding["model"]) <= 256)
        require(set(binding) == _NATIVE_BINDING and
                all(type(binding[k]) is str and _HEX.fullmatch(binding[k])
                    for k in ("model_manifest_sha256", "parser_sha256")))
    else:
        from knowledge_engine.native_extraction_configuration import CHECKPOINT_SCHEMA, require_native_config
        require(type(binding.get("model")) is str and 0 < len(binding["model"]) <= 256
                and binding.get("schema") == CHECKPOINT_SCHEMA and
                set(binding) == {"schema","job_binding","attemptId","leaseExpiresAt","model","nativeExtractionConfig"})
        config = require_native_config(binding["nativeExtractionConfig"],
            expected_sha256=binding["job_binding"]["extractionConfigSha256"])
        require(config["model"] == binding["model"])
    _binding(binding["job_binding"])
    _expiry(binding["leaseExpiresAt"])
    publication = binding["job_binding"]["publication"]
    require(type(pages) is list and 1 <= len(pages) <= 32)
    packet = {k: publication[k] for k in ("caseId", "documentId", "indexJobId",
              "sourceSha256", "nativePacketSha256", "snapshotSha256")}
    wire_pages = []
    for p in pages:
        require(type(p) is dict and set(p) == {"document_id", "revision_id", "physical_page",
                "page_number", "text", "text_sha256", "char_length", "extraction_status"}
                and p["document_id"] == publication["documentId"]
                and type(p["page_number"]) is int and p["page_number"] == p["physical_page"]
                and type(p["char_length"]) is int and type(p["text"]) is str
                and p["char_length"] == len(p["text"])
                and p["extraction_status"] == "extracted_unverified")
        wire_pages.append({"physicalPage": p["physical_page"], "revisionId": p["revision_id"],
                           "text": p["text"], "textSha256": p["text_sha256"]})
    packet["pages"] = wire_pages
    verify_projection(packet, publication_before=publication, publication_after=publication)
    return publication


class NativeWorkspaceFixture:
    """Explicit prepared synthetic scope; not enrollment, not a runtime gate.

    Reuses an open existing DurableExtraction checkpoint and the fixture's
    exact fresh observe callback. No real provider or legacy fallback.
    """
    def __init__(self, session, checkpoint, pages):
        from knowledge_engine.canonical_dispatch import CanonicalDispatchFixture
        from knowledge_engine.durable_extraction import DurableExtraction
        require(type(session) is CanonicalDispatchFixture and type(checkpoint) is DurableExtraction
                and checkpoint.reconcile == session.reconcile_checkpoint and checkpoint.fd is not None)
        binding = checkpoint.binding_data
        expected = session.checkpoint_binding()
        require({k: binding[k] for k in expected} == expected)
        publication = native_fixture_publication(binding, pages)
        self._session, self._checkpoint = session, checkpoint
        self._binding = encode(binding)
        self._pages = encode(pages)
        self._key = "native-v2:" + ":".join([publication["caseId"], publication["documentId"],
            publication["snapshotSha256"], binding["job_binding"]["jobId"], binding["attemptId"]])
        self.current("inspect")

    @property
    def key(self):
        return self._key

    @property
    def binding(self):
        return json.loads(self._binding)

    @property
    def pages(self):
        return json.loads(self._pages)

    @property
    def checkpoint(self):
        return self._checkpoint

    def current(self, phase):
        require(self._checkpoint.fd is not None and encode(self._checkpoint.binding_data) == self._binding
                and self._checkpoint.reconcile == self._session.reconcile_checkpoint)
        self._checkpoint._assert_custody()
        self._session.reconcile_checkpoint(phase)


class NativeAdmittedWorkspace(NativeWorkspaceFixture):
    """Exact single admitted job scope; distinct from synthetic fixture mode.

    The current owner proof is an external enrolled prerequisite. It must
    return exact reviewed model/runtime/closure/config material, not an
    assertion of successful model execution. The standard launcher does not
    supply it or enable this scope.
    """
    def __init__(self, job, prove_runtime):
        from knowledge_engine.canonical_dispatch import AdmittedCanonicalJob, _ProtectedDispatchSession
        from knowledge_engine.durable_extraction import DurableExtraction
        from knowledge_engine.native_extraction_configuration import require_native_config
        require(type(job) is AdmittedCanonicalJob and type(job.session) is _ProtectedDispatchSession
                and type(job.checkpoint) is DurableExtraction and job.checkpoint.fd is None
                and job.checkpoint.reconcile == job.session.reconcile_checkpoint and callable(prove_runtime))
        binding = job.session.checkpoint_binding()
        require(encode(job.checkpoint.binding_data) == encode(binding))
        self._session, self._prove_runtime = job.session, prove_runtime
        self._config = require_native_config(binding["nativeExtractionConfig"],
            expected_sha256=binding["job_binding"]["extractionConfigSha256"])
        publication = native_fixture_publication(binding, job.pages)
        self._binding, self._pages = encode(binding), encode(job.pages)
        self._key = "native-v2:" + ":".join([publication["caseId"], publication["documentId"],
            publication["snapshotSha256"], binding["job_binding"]["jobId"], binding["attemptId"]])
        # Same exact admitted checkpoint on disk, with additional current
        # owner model/runtime witness on every protected operation.
        self._checkpoint = DurableExtraction(job.checkpoint.directory,binding,self.reconcile,
                                             provider_current=self.provider_current)
        self.reconcile("inspect")

    def reconcile(self, phase):
        self._session.reconcile_checkpoint(phase)
        observed = self._prove_runtime()
        require(type(observed) is dict and encode(observed) == encode(self._config))

    def provider_current(self, timeout):
        from knowledge_engine.canonical_job_packet import _expiry
        require(type(timeout) is int and timeout == self._config["timeoutSeconds"])
        self.reconcile("commit")
        # Do not start a configured provider timeout that cannot fit inside
        # the remaining admitted lease; a late result stays withheld.
        remaining = (_expiry(self.binding["leaseExpiresAt"])-self._session._now()).total_seconds()
        require(remaining > timeout)

    def current(self, phase):
        require(self._checkpoint.fd is not None and encode(self._checkpoint.binding_data) == self._binding
                and self._checkpoint.reconcile == self.reconcile
                and self._checkpoint._provider_current == self.provider_current)
        self._checkpoint._assert_custody()
        self.reconcile(phase)
