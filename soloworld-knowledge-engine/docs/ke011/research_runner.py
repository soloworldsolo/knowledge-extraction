"""KE-011 offline Pass A research runner. No provider/network or application entry point."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import logging
import re
from time import monotonic_ns
from uuid import uuid4

MAX_PAGE_CHARS = 250_000
MAX_REPLY_BYTES = 65_536
MAX_ROWS = 256
PROFILE = "ke011-langextract-1.7.2-pass-a-no-context-json"
TERMINAL_REASONS = {"invalid_reply", "correlation_mismatch", "reply_too_large", "provider_error"}
RETRYABLE_REASONS = {"timeout", "connection", "transient", "truncated", "malformed", "schema", "parse_loss"}


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Page:
    document_id: str
    revision_id: str
    physical_page: int
    text_sha256: str
    status: str
    text: str


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Request:
    request_id: str
    chunk_id: str
    attempt: int
    chunk: Chunk
    prompt: str


@dataclass(frozen=True)
class Reply:
    request_id: str
    body: str = ""
    transport_status: str = "ok"  # Only enum values, never an exception or provider text.
    stop_status: str = "unknown"  # end, length, unknown
    provider_response_id: str | None = None


class InvalidPairs(ValueError):
    pass


def pairs_or_raise(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise InvalidPairs()
        result[k] = v
    return result


def invalid_constant(_):
    raise InvalidPairs()


def discover(*, page, expected_digest, provider, sink, description, examples,
             max_retries=1, retry_budget=16, max_char_buffer=600, run_id=None):
    """Return provisional rows and finishes. The injected provider is a test transport.

    All offsets are Unicode code-point indexes into the original canonical page.
    The authority digest must come from an independently verified page receipt.
    """
    from importlib.metadata import version
    from langextract import chunking, prompting, resolver
    from langextract.core import data, format_handler, tokenizer

    if version("langextract") != "1.7.2":
        raise RuntimeError("requires pinned LangExtract 1.7.2")
    # LangExtract's resolver would log input content when debug logging is enabled.
    if logging.getLogger().isEnabledFor(logging.DEBUG):
        raise RuntimeError("debug logging disabled for this private runner")
    if (type(max_retries) is not int or not 0 <= max_retries <= 2
            or type(retry_budget) is not int or not 0 <= retry_budget <= 128
            or type(max_char_buffer) is not int or not 64 <= max_char_buffer <= 600):
        raise ValueError("invalid research bounds")
    if (not isinstance(page, Page) or type(page.physical_page) is not int or page.physical_page < 1
            or not all(isinstance(k, str) and 0 < len(k) <= 128 for k in (page.document_id, page.revision_id))
            or not isinstance(page.text, str) or len(page.text) > MAX_PAGE_CHARS
            or page.status not in {"extracted_unverified", "partial", "empty"}
            or (page.status == "empty" and page.text.strip())
            or digest(page.text) != page.text_sha256 or page.text_sha256 != expected_digest):
        raise ValueError("page evidence mismatch")
    if run_id is None:
        run_id = uuid4().hex
    if not isinstance(run_id, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,64}", run_id):
        raise ValueError("invalid run ID")
    format_ = format_handler.FormatHandler(format_type=data.FormatType.JSON,
                                           use_wrapper=True, wrapper_key=data.EXTRACTIONS_KEY,
                                           use_fences=False, attribute_suffix=data.ATTRIBUTE_SUFFIX)
    parse = resolver.Resolver(format_handler=format_)
    generator = prompting.QAPromptGenerator(
        template=prompting.PromptTemplateStructured(description=description, examples=list(examples)),
        format_handler=format_,
    )
    builder = prompting.ContextAwarePromptBuilder(generator, context_window_chars=None)
    chunks = []
    for i, c in enumerate(chunking.ChunkIterator(page.text, max_char_buffer, tokenizer.RegexTokenizer())):
        a, b = c.char_interval.start_pos, c.char_interval.end_pos
        if not (0 <= a < b <= len(page.text) and page.text[a:b] == c.chunk_text
                and (not chunks or a >= chunks[-1].end)):
            raise ValueError("chunk offsets do not match canonical page")
        chunks.append(Chunk(i, a, b, c.chunk_text))

    piece = dict(run_id=run_id, profile=PROFILE, page=page.physical_page, page_sha256=page.text_sha256,
                 scope_sha256=digest(json.dumps([page.document_id,page.revision_id,page.physical_page,page.text_sha256],
                                                 ensure_ascii=False,separators=(",", ":"))),
                 page_evidence_status=page.status)
    def note(event, **fields):
        sink(dict(piece, event=event, **fields))

    note("page_planned", planned_chunks=len(chunks), max_retries=max_retries, retry_budget=retry_budget,
         max_char_buffer=max_char_buffer)
    entries=[]; finished=[]; retries=0
    for c in chunks:
        chunk_hash=digest(c.text)
        cid=digest(f"{piece['scope_sha256']}:{c.ordinal}:{c.start}:{c.end}:{chunk_hash}")
        meta=dict(chunk_id=cid, ordinal=c.ordinal, char_start=c.start, char_end=c.end, chunk_sha256=chunk_hash)
        note("chunk_planned", **meta)
        prompt=builder.build_prompt(c.text, piece["scope_sha256"], None)
        code=None; got=[]
        for n in range(1,max_retries+2):
            rid=digest(f"{run_id}:{cid}:{n}")
            request=Request(rid,cid,n,c,prompt)
            attempt=dict(meta, request_id=rid,attempt=n,prompt_sha256=digest(prompt))
            note("request_started", **attempt)
            started=monotonic_ns()
            code=None; response_hash=None; response_bytes=None; provider_id_hash=None; stop="unknown"
            try:
                reply=provider(request)
            except TimeoutError:
                code="timeout"
            except ConnectionError:
                code="connection"
            else:
                if (not isinstance(reply,Reply) or not isinstance(reply.body,str)
                        or reply.transport_status not in ("ok","transient","permanent")
                        or reply.stop_status not in ("end","length","unknown")
                        or (reply.provider_response_id is not None and
                            (not isinstance(reply.provider_response_id,str) or len(reply.provider_response_id)>512))):
                    code="invalid_reply"
                elif reply.request_id!=rid:
                    code="correlation_mismatch"
                else:
                    if reply.provider_response_id:
                        provider_id_hash=digest(reply.provider_response_id)
                    stop=reply.stop_status
                    remaining=reply.body
                    if len(remaining)>MAX_REPLY_BYTES:
                        code="reply_too_large"
                    else:
                        try:
                            encoded=remaining.encode("utf-8")
                        except UnicodeEncodeError:
                            code="malformed"
                        else:
                            response_bytes=len(encoded)
                            if response_bytes>MAX_REPLY_BYTES:
                                code="reply_too_large"
                            else:
                                response_hash=sha256(encoded).hexdigest()
                    code=code or {"transient":"transient","permanent":"provider_error","ok":None}[reply.transport_status]
                    if not code and stop=="length":
                        code="truncated"
                    if not code:
                        count=0
                        try:
                            raw=json.loads(reply.body,object_pairs_hook=pairs_or_raise,parse_constant=invalid_constant)
                        except (ValueError,RecursionError):
                            code="malformed"
                        else:
                            if type(raw) is not dict or set(raw)!={data.EXTRACTIONS_KEY}:
                                code="schema"
                            elif type(raw[data.EXTRACTIONS_KEY]) is not list or len(raw[data.EXTRACTIONS_KEY])>MAX_ROWS:
                                code="schema"
                            else:
                                for row in raw[data.EXTRACTIONS_KEY]:
                                    if type(row) is not dict:
                                        code="schema"; break
                                    classes={k for k in row if not k.endswith(data.ATTRIBUTE_SUFFIX)}
                                    if not classes or any(not k.strip() or type(row[k]) is not str or not row[k].strip() for k in classes):
                                        code="schema"; break
                                    if any(k[:-len(data.ATTRIBUTE_SUFFIX)] not in classes or
                                           (row[k] is not None and type(row[k]) is not dict)
                                           for k in row if k.endswith(data.ATTRIBUTE_SUFFIX)):
                                        code="schema"; break
                                    count+=len(classes)
                                    if count>MAX_ROWS:
                                        code="schema"; break
                        if not code:
                            try:
                                parsed=parse.resolve(reply.body, suppress_parse_errors=False)
                            except (resolver.ResolverParsingError,ValueError,RecursionError):
                                code="schema"
                            else:
                                if len(parsed)!=count:
                                    code="parse_loss"
                                else:
                                    got=[]
                                    for value in parsed:
                                        quote=value.extraction_text
                                        first=c.text.find(quote)
                                        off=c.start+first
                                        exact=(first>=0 and page.text.find(quote)==off
                                               and page.text.find(quote,off+1)<0 and page.text[off:off+len(quote)]==quote)
                                        got.append(dict(class_name=value.extraction_class, model_quote=quote,
                                                        attributes=value.attributes, chunk_id=cid,
                                                        canonical_start=off if exact else None,
                                                        canonical_end=off+len(quote) if exact else None,
                                                        status="unverified", eligibility_changed=False))
            # Provider exceptions beyond the explicitly modeled transport classes
            # deliberately escape: an unmatched started receipt cannot mean success.
            retry=bool(code in RETRYABLE_REASONS and n<=max_retries and retries<retry_budget)
            note("attempt_finished", **attempt, response_sha256=response_hash,response_bytes=response_bytes,
                 response_id_sha256=provider_id_hash, stop_status=stop,
                 elapsed_ms=(monotonic_ns()-started)//1_000_000,
                 result=code or ("parsed_nonempty" if got else "parsed_empty"),retry_scheduled=retry,
                 row_count=len(got) if not code else 0)
            if not retry:
                break
            retries+=1
        if not code:
            entries.extend(got)
        result=code or ("parsed_nonempty" if got else "parsed_empty")
        finished.append(result)
        note("chunk_finished", **meta, result=result, attempts=n,
             status="incomplete" if code else "parsed", row_count=len(got) if not code else 0)
    failures=sum(x not in {"parsed_nonempty","parsed_empty"} for x in finished)
    status="incomplete" if failures else "empty_page" if not chunks else "complete"
    note("page_finished", status=status, total_chunks=len(chunks), failed_chunks=failures,
         parsed_empty_chunks=finished.count("parsed_empty"), retained_rows=len(entries), retries=retries,
         approval_changes=0, eligibility_changes=0)
    return {"execution_status":status,"source_evidence_status":page.status,"rows":entries,
            "chunks":dict(Counter(finished)),"retries":retries}
