"""Private, opt-in research resolution. Never establishes eligibility or facts."""
import json
import re

from knowledge_engine.occurrence_compatibility import BINDING, digest, encode, project, unique

SCHEMA = 1
MAX_ROWS = 1024
MAX_PAGE = 8192
MAX_QUERY = 512
MAX_PRODUCT = 1_000_000
MAX_WORK = 48_000_000
MAX_MATCHES = 128
MAX_OUTPUT = 2 * 1024 * 1024
MAX_REGIONS = 32
_TIERS = (("exact", False, False), ("whitespace", False, False),
          ("whitespace+entity", False, True), ("whitespace+case", True, False),
          ("whitespace+case+entity", True, True))
_PLAIN_TOKEN = re.compile(r"\s+|.", re.S)
_ENTITY_TOKEN = re.compile(r"\s+|&amp;|.", re.S)


class _Bound(ValueError):
    pass


def _require(ok):
    if not ok:
        raise ValueError("Evidence resolution scope or provenance withheld")


def _projection(text, case, entity):
    normalized, starts, ends = [], {}, {}
    i = 0
    for match in (_ENTITY_TOKEN if entity else _PLAIN_TOKEN).finditer(text):
        literal = match.group()
        value = " " if literal.isspace() else "&" if entity and literal == "&amp;" else literal
        value = value.casefold() if case else value
        starts[i] = match.start()
        i += len(value)
        ends[i] = match.end()
        normalized.append(value)
    return "".join(normalized), starts, ends


def _overlapping(text, literal):
    if not literal:
        return
    position = text.find(literal)
    while position >= 0:
        yield position, position + len(literal)
        position = text.find(literal, position + 1)


def _offsets(text, query, mode):
    kind, case, entity = mode
    if kind == "exact":
        yield from _overlapping(text, query)
        return
    transformed, starts, ends = _projection(text, case, entity)
    target, _, _ = _projection(query, case, entity)
    for a, b in _overlapping(transformed, target):
        if a in starts and b in ends:
            yield starts[a], ends[b]


def _bounded_query(text, query):
    if not (type(query) is str and query.strip() and len(query) <= MAX_QUERY
            and len(text) <= MAX_PAGE and len(text) * len(query) <= MAX_PRODUCT):
        raise _Bound("Resolution query bound")
    if len(query.encode()) > 4 * MAX_QUERY or len(text.encode()) > 4 * MAX_PAGE:
        raise _Bound("Resolution UTF-8 bound")


def _audit(text, query):
    """One complete audit of all five tiers; first populated tier stays preferred."""
    _bounded_query(text, query)
    primary = {}
    all_spans = {}
    for mode in _TIERS:
        tier = {}
        for interval in _offsets(text, query, mode):
            tier[interval] = None
            all_spans.setdefault(interval, []).append(mode[0])
            if len(all_spans) > MAX_MATCHES:
                raise _Bound("Resolution span bound")
        if not primary and tier:
            primary = dict.fromkeys(tier, (mode[0],))
    return primary, all_spans


def _witness(page, interval, modes=()):
    a, b = interval
    text = page["text"]
    _require(type(a) is int and type(b) is int and 0 <= a < b <= len(text))
    quote = text[a:b]
    return {"physical_page": page["physical_page"], "page_sha256": page["text_sha256"],
            "char_start": a, "char_end": b, "utf8_start": len(text[:a].encode()),
            "utf8_end": len(text[:b].encode()), "quote_sha256": digest(quote.encode()),
            "transformations": list(modes),
            "raw_entity_fragment": any(a < m.end() and b > m.start() and not (a <= m.start() and m.end() <= b)
                                       for m in re.finditer(r"&amp;", text))}


def _reviewed_span(page, span):
    _require(type(span) is dict and span.keys()=={"char_start","char_end","quote_sha256"})
    h,k=span["char_start"],span["char_end"]
    text=page["text"]
    _require(type(h) is int and type(k) is int and 0 <= h < k <= len(text))
    _require(len(text) <= MAX_PAGE and k-h <= MAX_QUERY)
    literal=text[h:k]
    _bounded_query(text,literal)
    _require(digest(literal.encode())==span["quote_sha256"]
             and text.find(literal)==h and text.find(literal,h+1)<0)
    return _witness(page,(h,k),("exact",))


def _regions(policy, scope, by_page):
    if policy is None:
        return {}
    _require(type(policy) is dict and policy.keys() == {"scope", "regions"} and policy["scope"] == scope
             and type(policy["regions"]) is list and 1 <= len(policy["regions"]) <= MAX_REGIONS)
    grouped = {}
    for entry in policy["regions"]:
        _require(type(entry) is dict and entry.keys() ==
                 {"physical_page", "page_sha256", "start", "end", "field", "sibling_field", "heading", "mode", "governance"})
        n = entry["physical_page"]
        _require(type(n) is int and n in by_page)
        page = by_page[n]
        _require(len(page["text"]) <= MAX_PAGE and len(page["text"].encode()) <= 4 * MAX_PAGE)
        a,b = entry["start"],entry["end"]
        field,sibling = entry["field"],entry["sibling_field"]
        _require(entry["page_sha256"] == page["text_sha256"]
                 and type(a) is int and type(b) is int and 0 <= a < b <= len(page["text"])
                 and type(field) is str and type(sibling) is str
                 and 0 < len(field) <= 128 and 0 < len(sibling) <= 128 and field != sibling)
        header = entry["heading"]
        reviewed = entry["governance"]
        mode = entry["mode"]
        verified_header = verified_governance = None
        if mode == "ALL":
            _require(type(reviewed) is dict and reviewed.keys()=={"captions","connections","page_end"})
            captions, links = reviewed["captions"],reviewed["connections"]
            _require(type(captions) is list and type(links) is list and 2 <= len(captions) <= 8
                     and len(links)==len(captions)-1
                     and type(reviewed["page_end"]) is int and b==reviewed["page_end"]==len(page["text"]))
            verified_header=_reviewed_span(page,header)
            _require(verified_header["char_end"]==a)
            cap=[_reviewed_span(page,span) for span in captions]
            con=[_reviewed_span(page,span) for span in links]
            ordered=[x for pair in zip(cap,con) for x in pair]+[cap[-1],verified_header]
            _require(all(x["char_end"]<=y["char_start"] for x,y in zip(ordered,ordered[1:])))
            verified_governance={"captions":cap,"connections":con,"page_end":b,"heading":verified_header}
        else:
            _require(mode=="literal-context-only" and header is None and reviewed is None)
        bucket = grouped.setdefault((n,field),[])
        _require(all(b <= old[0] or a >= old[1] for old in bucket))
        bucket.append((a,b,sibling,mode,verified_header,verified_governance))
    return grouped


def _context(page, query, obj, regions, budget):
    """Resolve raw paired literal adjacency within separately reviewed regions; no attribution."""
    text = page["text"]
    proposals = {}
    for lo,hi,sibling,mode,heading,governance in regions:
        value = obj.get(sibling)
        if type(value) is not str or not value.strip():
            continue
        for separator in (" ", ", "):
            for literal in (value + separator + query, query + separator + value):
                _bounded_query(text,literal)
                budget[0] += len(text) * max(1,len(literal)) * len(_TIERS)
                if budget[0] > MAX_WORK:
                    raise ValueError("Resolution aggregate work bound")
                _, audited = _audit(text,literal)
                for ab,modes in audited.items():
                    a,b = ab
                    if not (lo <= a < b <= hi) or "\n" in text[a:b] or "\r" in text[a:b]:
                        continue
                    pair = _witness(page,ab,modes)
                    if pair["raw_entity_fragment"]:
                        continue
                    proposal = {"kind":"same-raw-object-literal-adjacency", "witness":pair,
                             "sibling_field":sibling, "reviewed_region":[lo,hi],
                             "policy":mode,"heading":heading,"governance":governance,
                             "individual_proceeding":None}
                    if ab in proposals and proposals[ab] != proposal:
                        return None
                    proposals[ab] = proposal
    return next(iter(proposals.values())) if len(proposals) == 1 else None


def resolve(bundle, candidates, item, pages, *, context_policy=None):
    """Return deterministic private diagnostics with unchanged native eligibility.

    context_policy is an independently supplied, fixture-reviewed exact scope
    plus page regions. It is not a case grant and must not be derived from
    candidates. No field names, parties or document layouts are built in.
    """
    _require(type(candidates) is list and 0 < len(candidates) <= MAX_ROWS
             and type(pages) is list and 0 < len(pages) <= 32)
    scope = {key:item[key] for key in BINDING}
    private, _ = project(bundle,candidates,item,pages)
    by_page = {page["physical_page"]:page for page in pages}
    _require(len(by_page)==len(pages) and all(
        type(page.get("physical_page")) is int and 1 <= page["physical_page"] <= 32
        and type(page.get("text")) is str and digest(page["text"].encode())==page["text_sha256"]
        for page in pages))
    region_map = _regions(context_policy,scope,by_page)
    objects = {}
    for i, group in enumerate(bundle["raw_provider_groups"],1):
        outer = json.loads(group["raw"],object_pairs_hook=unique)
        entries = json.loads(outer["response"],object_pairs_hook=unique)["extractions"]
        objects.update(((i,j),obj) for j,obj in enumerate(entries,1))
    output=[]
    budget=[0]
    counts={"existing":0,"reversible":0,"contextual":0,"withheld":0}
    size=0
    for row,candidate in zip(private["bundle"]["rows"],candidates,strict=True):
        page=by_page[row["page"]]
        obj=objects[(row["group"],row["object_ordinal"])]
        field_matches=[field for field in obj if digest(field.encode())==row["field_name_sha256"]]
        _require(len(field_matches)==1)
        field=field_matches[0]
        query=candidate["exact_quote"]
        proposal=None
        preference,audit=[],[]
        status="existing" if row["eligible"] else "withheld"
        reason="source-not-qualified"
        if page.get("redacted") is False and page.get("extraction_status") == "extracted_unverified":
            try:
                _bounded_query(page["text"],query)
                budget[0]+=len(page["text"])*max(1,len(query))*len(_TIERS)
                if budget[0]>MAX_WORK:
                    raise ValueError("Resolution aggregate work bound")
                b,z=_audit(page["text"],query)
                preference=[_witness(page,ab,modes) for ab,modes in sorted(b.items())]
                audit=[_witness(page,ab,modes) for ab,modes in sorted(z.items())]
                reason="existing-exact" if row["eligible"] else "ambiguous-or-absent"
                if not row["eligible"]:
                    if (len(preference)==len(audit)==1 and preference[0]["transformations"]!=["exact"]
                            and not audit[0]["raw_entity_fragment"]):
                        status="reversible"
                        proposal={"witness":audit[0]}
                        reason="unique-reversible-navigation"
                    else:
                        contextual=_context(page,query,obj,region_map.get((row["page"],field),()),budget)
                        if contextual is not None:
                            status="contextual"
                            reason="reviewed-region-context-only"
                            proposal=contextual
            except _Bound:
                reason="bounded-withhold"
                preference,audit=[],[]
        result={"occurrence_id":row["occurrence_id"],"stock_id":row["stock_id"],"physical_page":row["page"],
                "raw_group":row["group"],"raw_object":row["object_ordinal"],
                "raw_field_sha256":row["field_name_sha256"],"raw_object_sha256":digest(encode(obj)),
                "eligible_unchanged":row["eligible"],"original_codepoints":list(row["codepoints"]),
                "original_utf8":None if row["utf8"] is None else list(row["utf8"]),
                "status":status,"reason":reason,"preferred":preference,"audited":audit,"proposal":proposal,
                "accepted":False}
        size+=len(encode(result))+1
        _require(size<=MAX_OUTPUT)
        output.append(result)
        counts[status]+=1
    return {"schema":SCHEMA,"research_only":True,"scope":scope,
            "context_policy_sha256":None if context_policy is None else digest(encode(context_policy)),
            "rows":output,"counts":counts}
