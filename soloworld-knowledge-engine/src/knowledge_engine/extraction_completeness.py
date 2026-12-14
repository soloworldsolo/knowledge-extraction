"""Opt-in Pass A receipts using the pinned LangExtract chunk plan (KE-011)."""

from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import re

_PIN = "1.7.2"
_MAX_PAGE = 250_000
_MAX_REPLY = 65_536
_MAX_ROWS = 256
_HASH = re.compile(r"[0-9a-f]{64}")
GOOD = frozenset({"valid_nonempty", "valid_empty"})


def provider_request(model_id, model_url, timeout, examples):
    """Create the existing Ollama provider lazily, once per page; no added retries."""
    provider = None

    def request(prompt):
        nonlocal provider
        if provider is None:
            from langextract import factory
            candidate = factory.create_model(
                config=factory.ModelConfig(model_id=model_id, provider_kwargs={
                    "model_url": model_url, "base_url": model_url, "max_workers": 1,
                    "timeout": timeout, "num_ctx": 2048, "think": False, "temperature": 0.0,
                }),
                examples=examples, use_schema_constraints=True,
            )
            from langextract.providers.ollama import OllamaLanguageModel
            if not isinstance(candidate, OllamaLanguageModel) or candidate.requires_fence_output:
                raise ValueError("Unsupported completeness provider")
            provider = candidate
        outputs = list(provider.infer(batch_prompts=[prompt]))
        if len(outputs) != 1 or len(outputs[0]) != 1:
            raise ValueError("Unexpected provider output count")
        return outputs[0][0].output

    return request


def _timeout(exc):
    from requests.exceptions import Timeout
    # The pinned Ollama provider stores a typed requests timeout as original.
    carried = [exc]
    visited = set()
    while carried and len(visited) < 8:
        item = carried.pop()
        if not isinstance(item, BaseException) or id(item) in visited:
            continue
        if isinstance(item, (Timeout, TimeoutError)):
            return True
        visited.add(id(item))
        carried.extend((getattr(item, "original", None), item.__cause__, item.__context__))
    return False


def _unique_pairs(pairs):
    row = {}
    for key, value in pairs:
        if key in row:
            raise ValueError("Duplicate JSON key")
        row[key] = value
    return row


def _invalid_constant(_value):
    raise ValueError("Nonfinite JSON constant")


def _row_count(body, key, suffix):
    if type(body) is not str or len(body) > _MAX_REPLY or len(body.encode("utf-8")) > _MAX_REPLY:
        raise ValueError("Unsupported reply size")
    parsed = json.loads(body, object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)
    if type(parsed) is not dict or set(parsed) != {key} or type(parsed[key]) is not list:
        raise ValueError("Malformed extraction wrapper")
    count = 0
    for row in parsed[key]:
        if type(row) is not dict:
            raise ValueError("Malformed extraction row")
        labels = {k for k in row if not k.endswith(suffix)}
        if not labels or any(not k.strip() or type(row[k]) is not str or not row[k].strip() for k in labels):
            raise ValueError("Malformed extraction value")
        if any(k[:-len(suffix)] not in labels or (row[k] is not None and type(row[k]) is not dict)
               for k in row.keys() - labels):
            raise ValueError("Malformed extraction attributes")
        count += len(labels)
        if count > _MAX_ROWS:
            raise ValueError("Too many parsed rows")
    # Reject overflowing JSON floats (e.g. 1e999), too.
    json.dumps(parsed, allow_nan=False, ensure_ascii=False).encode('utf-8')
    return count


def blank_receipt(page, outcome):
    """Missing/unattempted source retains identity but never invented intervals."""
    return {
        "document_id": page.get("document_id"),
        "revision_id": page.get("revision_id"),
        "physical_page": page.get("physical_page"),
        "text_sha256": page.get("text_sha256"),
        "source_status": page.get("extraction_status"),
        "outcome": outcome, "retained_count": 0, "chunks": [],
    }


def run_page(page, *, request, description, examples):
    """Return (parsed rows with actual source bounds, content-free page receipt)."""
    text = page.get("text")
    n = page.get("physical_page")
    status = page.get("extraction_status")
    if (type(n) is not int or n < 1 or type(page.get("page_number")) is not int or page["page_number"] != n
            or not all(type(page.get(k)) is str and _HASH.fullmatch(page[k])
                       for k in ("document_id", "revision_id", "text_sha256"))
            or type(text) is not str or status not in ("empty", "partial", "extracted_unverified")):
        return [], blank_receipt(page, "unprocessed")
    try:
        if sha256(text.encode("utf-8")).hexdigest() != page["text_sha256"]:
            return [], blank_receipt(page, "unprocessed")
    except UnicodeEncodeError:
        return [], blank_receipt(page, "unprocessed")
    if status == "empty" and text.strip():
        return [], blank_receipt(page, "unprocessed")
    if not text.strip():
        return [], blank_receipt(page, "unavailable")
    try:
        pinned = version("langextract") == _PIN
    except PackageNotFoundError:
        pinned = False
    if len(text) > _MAX_PAGE or not pinned:
        return [], blank_receipt(page, "unprocessed")

    from langextract import chunking, prompting, resolver
    from langextract.core import data, format_handler, tokenizer
    token = tokenizer.RegexTokenizer()
    fmt = format_handler.FormatHandler(
        format_type=data.FormatType.JSON, use_wrapper=True, use_fences=False,
        wrapper_key=data.EXTRACTIONS_KEY, attribute_suffix=data.ATTRIBUTE_SUFFIX,
    )
    parser = resolver.Resolver(format_handler=fmt)
    builder = prompting.ContextAwarePromptBuilder(
        prompting.QAPromptGenerator(
            template=prompting.PromptTemplateStructured(description=description, examples=list(examples)),
            format_handler=fmt,
        ), context_window_chars=None,
    )
    # Validate the full plan before any invocation, including gaps. Tokenizer
    # whitespace does not fabricate a chunk or a source interval.
    plan = []
    last = 0
    try:
        for chunk in chunking.ChunkIterator(text, 600, token):
            a, b = chunk.char_interval.start_pos, chunk.char_interval.end_pos
            if not (type(a) is int and type(b) is int and last <= a < b <= len(text)
                    and text[a:b] == chunk.chunk_text and not text[last:a].strip()):
                return [], blank_receipt(page, "unprocessed")
            plan.append((chunk, a, b))
            last = b
    except (ValueError, TypeError, AttributeError, IndexError):
        return [], blank_receipt(page, "unprocessed")
    if not plan or text[last:].strip():
        return [], blank_receipt(page, "unprocessed")

    receipt = blank_receipt(page, "unprocessed")
    rows = []
    for ordinal, (chunk, a, b) in enumerate(plan):
        outcome = "unprocessed"
        attempted = False
        got = []
        if b - a <= 8192:
            try:
                prompt = builder.build_prompt(chunk.chunk_text, page["text_sha256"], None)
            except Exception:
                pass
            else:
                attempted = True
                try:
                    reply = request(prompt)
                except Exception as exc:
                    outcome = "timeout" if _timeout(exc) else "failed"
                else:
                    try:
                        count = _row_count(reply, data.EXTRACTIONS_KEY, data.ATTRIBUTE_SUFFIX)
                        parsed = parser.resolve(reply, suppress_parse_errors=False)
                        if len(parsed) != count:
                            raise ValueError("Resolver discarded extraction rows")
                        got = list(parser.align(parsed, chunk.chunk_text, chunk.token_interval.start_index, a,
                                                tokenizer_inst=token))
                        if len(got) != count:
                            raise ValueError("Alignment discarded extraction rows")
                    except (ValueError, TypeError, RecursionError, resolver.ResolverParsingError):
                        outcome = "malformed"
                        got = []
                    except Exception:
                        outcome = "failed"
                        got = []
                    else:
                        outcome = "valid_nonempty" if got else "valid_empty"
        rows.extend((row, (a, b)) for row in got)
        receipt["chunks"].append({"ordinal": ordinal, "char_start": a, "char_end": b,
                                  "attempted": attempted, "outcome": outcome, "retained_count": len(got)})

    outcomes = {chunk["outcome"] for chunk in receipt["chunks"]}
    if status == "partial":
        outcome = "partial"
    elif outcomes <= GOOD:
        outcome = "valid_nonempty" if rows else "valid_empty"
    elif len(outcomes) == 1:
        outcome = next(iter(outcomes))
    else:
        outcome = "partial"
    receipt.update(outcome=outcome, retained_count=len(rows))
    return rows, receipt
