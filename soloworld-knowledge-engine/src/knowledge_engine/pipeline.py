from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from contextlib import suppress
from tempfile import NamedTemporaryFile
import os
import stat
from urllib.parse import urlsplit

from knowledge_engine.evidence_client import _has_exact_authority
from knowledge_engine.extraction_anchors import exact_match, raw_candidate_id, _anchor_provenance
from knowledge_engine.tls_trust import reject_key_logging
from knowledge_engine.ollama_transport import extract_scoped



DEFAULT_MODEL_URL = None


def validated_model_name(value: str) -> str:
    """Require an explicit model identifier before initiating extraction."""
    if type(value) is not str or not 1 <= len(value) <= 256 or any(
            not 33 <= ord(char) <= 126 or char in '@%?#\\' for char in value) or '://' in value:
        raise ValueError("Set a valid explicit local model identifier")
    return value


def validated_provider_timeout(value: int) -> int:
    """Bound each standalone extraction call; collaborative discovery is separately capped at 300."""
    if type(value) is not int or not 1 <= value <= 600:
        raise ValueError("Extraction timeout must be 1–600 seconds")
    return value


def validated_model_url(value: str) -> str:
    """Allow an explicitly configured HTTPS or loopback inference origin."""
    if type(value) is not str or not value or any(
            c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 or c in "?#\\" for c in value):
        raise ValueError("Invalid model origin")
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError as exc:
        raise ValueError("Invalid model origin") from exc
    if (url.scheme not in {"http", "https"} or not _has_exact_authority(url) or port == 0
            or url.username is not None or url.password is not None or url.netloc.endswith(":")
            or url.path not in {"", "/"} or url.query or url.fragment
            or (url.scheme == "http" and url.hostname not in {"127.0.0.1", "::1", "localhost"})):
        raise ValueError("Use an HTTPS or loopback HTTP model origin without credentials")
    return value.rstrip("/")


DISCOVERY_PROMPT = """\
Discover meaningful knowledge independently from the supplied text.
Extract only verbatim statements that appear in the text. Do not paraphrase.
Identify entities and roles, relationships, events, chronology, actions,
attributed claims, legal/procedural developments, quantities, dates,
locations, identifiers, agreements, disagreements, and significant observations.
Do not use a domain-specific schema. The extraction classes and attributes
may be any precise natural-language labels.
For judicial text, distinguish prosecution allegations, defence submissions,
witness statements, documentary evidence, judicial observations, judicial
findings, and court directions. Never treat an allegation as a finding.
Do not infer that names or identifiers are aliases without explicit evidence.
"""

RELATION_PROMPT = """\
Discover relationships from the supplied text, and extract each relationship
as the shortest exact verbatim source statement that demonstrates it.
Use a precise extraction class for the relationship predicate, and attributes
with subject, predicate, object, evidence_class, and confidence.
Only include relationships supported by the quoted text.
"""


def synthetic_examples():
    reject_key_logging()
    import langextract as lx
    return [
        lx.data.ExampleData(
            text="The committee approved a lease on 14 May. A witness said the manager signed it.",
            extractions=[
                lx.data.Extraction(
                    extraction_class="event",
                    extraction_text="committee approved a lease on 14 May",
                    attributes={"evidence_class": "documentary_evidence", "subject": "committee", "predicate": "approved", "object": "lease", "date": "14 May"},
                ),
                lx.data.Extraction(
                    extraction_class="witness_claim",
                    extraction_text="A witness said the manager signed it",
                    attributes={"attribution": "witness", "evidence_class": "witness_statement", "subject": "manager", "predicate": "signed", "object": "lease"},
                ),
            ],
        ),
        lx.data.ExampleData(
            text="The purchaser refused delivery, but the supplier promised to deliver it in June.",
            extractions=[
                lx.data.Extraction(
                    extraction_class="disagreement",
                    extraction_text="purchaser refused delivery",
                    attributes={"evidence_class": "explicit_statement", "subject": "purchaser", "predicate": "refused", "object": "delivery"},
                ),
                lx.data.Extraction(
                    extraction_class="agreement",
                    extraction_text="supplier promised to deliver it in June",
                    attributes={"evidence_class": "explicit_statement", "subject": "supplier", "predicate": "promised", "object": "delivery", "date": "June"},
                ),
            ],
        ),
    ]


# Native managed extraction only. Legacy CLI/collaborative prompts and examples
# above remain unchanged. This module's exact parser SHA also pins these bytes.
_NATIVE_EVIDENCE_PROMPT = """\
Return provisional evidence candidates, never established facts.
For extraction_text, copy one exact case-sensitive contiguous substring from the
original source text, preserving words, spelling and punctuation. Never output a
class label, normalized identifier, paraphrase or invented quotation as evidence.
Include attribution, evidence_class, subject, predicate and object only where
the exact quotation or its explicit source context supports them. Attribution
must name an explicitly identified speaker, reporting party or document voice;
do not guess a name, role or speaker. Preserve a person's literal name and
explicitly stated role, and each literal case, crime, exhibit or other identifier.
Distinguish allegations, submissions, testimony, documentary evidence, judicial
observations, findings and directions. An allegation is not a finding. If the
source does not support an interpretation, omit it; uncertainty is not a fact.
Do not infer identity aliases or merge distinct people. Emit compact candidates.
"""

NATIVE_DISCOVERY_PROMPT = _NATIVE_EVIDENCE_PROMPT + """\
Discover meaningful entities, relationships, events, dates and identifiers using
precise extraction classes. Keep the supporting words in each quotation.
"""

NATIVE_RELATION_PROMPT = _NATIVE_EVIDENCE_PROMPT + """\
Discover relationships from the original source text only. The appended
Discovered statements are hints, not a separate source, and cannot support an
extraction unless the quotation actually occurs in the original source text.
"""


def native_examples():
    reject_key_logging()
    import langextract as lx
    return [
        lx.data.ExampleData(
            text=("Fictional registry note: Clerk Iona filed Register Q-17. "
                  "Witness Pavel said the seal was broken. "
                  "The court stated that the allegation remained unproved."),
            extractions=[
                lx.data.Extraction(
                    extraction_class="documentary_record",
                    extraction_text="Fictional registry note: Clerk Iona filed Register Q-17",
                    attributes={"attribution": "Fictional registry note",
                                "evidence_class": "documentary_evidence",
                                "subject": "Clerk Iona", "predicate": "filed", "object": "Register Q-17"},
                ),
                lx.data.Extraction(
                    extraction_class="witness_claim",
                    extraction_text="Witness Pavel said the seal was broken",
                    attributes={"attribution": "Witness Pavel",
                                "evidence_class": "witness_statement",
                                "subject": "seal", "predicate": "was broken"},
                ),
                lx.data.Extraction(
                    extraction_class="judicial_observation",
                    extraction_text="The court stated that the allegation remained unproved",
                    attributes={"attribution": "court",
                                "evidence_class": "judicial_observation",
                                "subject": "allegation", "predicate": "remained unproved"},
                ),
            ],
        ),
    ]


def _write_atomic(path: Path, value: str) -> None:
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        if temporary is not None:
            with suppress(FileNotFoundError):
                temporary.unlink()


def _private_output(path: Path, *, create: bool, empty: bool = False) -> None:
    from knowledge_engine.evidence_client import EvidenceError

    try:
        info = path.lstat()
    except FileNotFoundError:
        if not create:
            if empty:
                return
            raise EvidenceError("Missing private evidence output directory") from None
        path.mkdir(mode=0o700)
        info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700
            or info.st_uid != os.geteuid()):
        raise EvidenceError("Evidence output directory must be owner-private mode 0700, not a symlink")
    if empty and any(path.iterdir()):
        raise EvidenceError("Use a new or empty private output directory")


def _owner_private_regular(info: os.stat_result) -> bool:
    """Share only the stat predicate, not file opening or durability policy."""
    return (stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_uid == os.geteuid())


def _private_read(path: Path, *, max_bytes: int | None = None) -> bytes:
    from knowledge_engine.evidence_client import EvidenceError

    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not _owner_private_regular(info):
            raise EvidenceError("Evidence files must be owner-private mode 0600")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            if max_bytes is None:
                return stream.read()
            value = stream.read(max_bytes + 1)
            if len(value) > max_bytes:
                raise EvidenceError("Private evidence file exceeds size limit")
            return value
    finally:
        os.close(fd)


def ingest_revision(client, document_id: str, revision_id: str, output_dir: Path, *,
                    expected_source_binding=None) -> dict:
    """Commit independently read evidence only after any extra source pins match."""
    from knowledge_engine.evidence_client import EvidenceError, _id

    _private_output(output_dir, create=False, empty=True)
    if expected_source_binding is not None:
        # Optional specialist receipt pins are a restriction, never authority.
        # Copy the closed scalar binding so it cannot change during the read.
        if (type(expected_source_binding) is not dict or set(expected_source_binding) != {
                "document_id", "revision_id", "source_sha256", "snapshot_sha256"}
                or expected_source_binding["document_id"] != document_id
                or expected_source_binding["revision_id"] != revision_id):
            raise EvidenceError("Invalid specialist receipt source binding")
        expected_source_binding = {key: _id(value) for key, value in expected_source_binding.items()}
    manifest, pages = client.read(document_id, revision_id)
    if expected_source_binding is not None and any(
            manifest.get(key) != value for key, value in expected_source_binding.items()):
        raise EvidenceError("Specialist receipt source binding changed")
    records = [{
        **page,
        "document_id": document_id,
        "revision_id": revision_id,
        "page_number": page["physical_page"],
        "char_length": len(page["text"]),
    } for page in pages]
    local = {
        **manifest,
        "source_name": manifest.get("source_name", document_id),
        "sha256": manifest["source_sha256"],
        "extracted_characters": sum(page["char_length"] for page in records),
        "missing_pages": [page["physical_page"] for page in records if not page["text"].strip()
                          or page["extraction_status"] == "empty"],
        "parser": "ragpipeline-evidence-v1",
    }
    # Do not publish partial source evidence on transport or integrity failures.
    # The manifest is the commit marker; consumers re-check exact revision/pages.
    _private_output(output_dir, create=True, empty=True)
    serialized = "".join(json.dumps(page, ensure_ascii=False) + "\n" for page in records)
    local["pages_jsonl_sha256"] = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    _write_atomic(output_dir / "pages.jsonl", serialized)
    _write_atomic(output_dir / "document_manifest.json",
                  json.dumps(local, ensure_ascii=False, indent=2) + "\n")
    return local


def load_pages(output_dir: Path, expected_manifest: dict) -> list[dict]:
    from knowledge_engine.evidence_client import EvidenceError

    _private_output(output_dir, create=False)
    try:
        manifest = json.loads(_private_read(output_dir / "document_manifest.json"))
        raw = _private_read(output_dir / "pages.jsonl")
        if (manifest != expected_manifest
                or hashlib.sha256(raw).hexdigest() != manifest["pages_jsonl_sha256"]):
            raise EvidenceError("Stored evidence does not match the committed revision or exact bytes")
        pages = [json.loads(line) for line in raw.splitlines()]
        if len(pages) != manifest["page_count"] or any(
            page["document_id"] != manifest["document_id"] or page["revision_id"] != manifest["revision_id"]
            or page["page_number"] != number or page["physical_page"] != number
            or hashlib.sha256(page["text"].encode("utf-8")).hexdigest() != page["text_sha256"]
            for number, page in enumerate(pages, 1)
        ):
            raise EvidenceError("Stored evidence does not match the committed revision")
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError) as exc:
        if isinstance(exc, EvidenceError):
            raise
        raise EvidenceError("Invalid locally committed evidence") from None
    return pages


def _record_attempt(stats, stage, page, status):
    if stats is not None:
        stats.append({"pass": stage, "physical_page": page["page_number"], "status": status,
                      "extraction_status": page.get("extraction_status")})


def run_pass_a(pages: list[dict], output_dir: Path, model: str,
               smoke: bool = False, timeout: int = 300, *,
               model_url: str | None = DEFAULT_MODEL_URL, stats: list | None = None,
               completeness: bool = False, checkpoint=None, benchmark_capture=None) -> list[dict]:
    model = validated_model_name(model)
    model_url = validated_model_url(model_url)
    timeout = validated_provider_timeout(timeout)
    if checkpoint and completeness:
        raise ValueError("durable extraction does not support alternate completeness transport")
    if benchmark_capture is not None:
        from knowledge_engine.benchmark_occurrence_capture import BenchmarkOccurrenceCapture
        if type(benchmark_capture) is not BenchmarkOccurrenceCapture:
            raise ValueError("Invalid benchmark occurrence capture")
        _private_output(output_dir, create=False)
        benchmark_capture.begin("A", pages, smoke=smoke, completeness=completeness)
    if checkpoint:
        checkpoint.stage("INPUT_BOUND", pages)
    reject_key_logging()
    import langextract as lx
    from knowledge_engine.extraction_completeness import GOOD, blank_receipt, provider_request, run_page

    raw_path = output_dir / "raw_extractions.jsonl"
    candidates: list[dict] = []
    selected = pages[:1] if smoke else pages
    examples = synthetic_examples()
    receipts = []

    with raw_path.open("w", encoding="utf-8") as handle:
        for page in selected:
            if not completeness and (page.get("extraction_status") == "empty" or not page["text"].strip()):
                _record_attempt(stats, "A", page, "empty")
                continue
            _record_attempt(stats, "A", page, "attempted")
            started = time.monotonic()
            failure = None
            page_receipt = None
            failed = False
            initial_count = len(candidates)
            try:
                if completeness:
                    rows, page_receipt = run_page(
                        page, request=provider_request(model, model_url, timeout, examples),
                        description=DISCOVERY_PROMPT, examples=examples,
                    )
                    failed = page_receipt["outcome"] not in GOOD
                    chunk_receipts = {(c["char_start"], c["char_end"]): c for c in page_receipt["chunks"]}
                    for chunk_receipt in chunk_receipts.values():
                        chunk_receipt["retained_count"] = 0
                        chunk_receipt["duplicate_count"] = 0
                    page_receipt["retained_count"] = 0
                    ids = set()
                    if failed:
                        failure = "Incomplete Pass A source scope"
                else:
                    extract = (lambda **kw: extract_scoped(lx, **kw)) if checkpoint is None else lambda **kw: checkpoint.extract(lx, ["A", page["page_number"]], **kw)
                    result = extract(
                        text_or_documents=page["text"],
                        prompt_description=DISCOVERY_PROMPT,
                        examples=examples,
                        model_id=model,
                        model_url=model_url,
                        language_model_params={"timeout": timeout, "num_ctx": 2048, "think": False},
                        temperature=0.0,
                        max_char_buffer=600,
                        extraction_passes=1,
                        batch_length=1,
                        max_workers=1,
                        show_progress=False,
                    )
                    rows = ((extraction, None) for extraction in getattr(result, "extractions", []) or [])
                for extraction, scope in rows:
                    interval = getattr(extraction, "char_interval", None)
                    quote = extraction.extraction_text
                    match = exact_match(page["text"], quote)
                    if scope is not None and match is not None and not scope[0] <= match[0] < match[1] <= scope[1]:
                        match = None
                    evidence_status = "verified" if match is not None else "quarantined"
                    if interval is not None and not match:
                        failure = "LangExtract quotation has no unique exact source-page anchor"
                    candidate = {
                        "candidate_id": "",
                        "document_id": page["document_id"],
                        "revision_id": page["revision_id"],
                        "text_sha256": page["text_sha256"],
                        "pass": "A",
                        "knowledge_type": extraction.extraction_class,
                        "extracted_statement": quote,
                        "subject": (extraction.attributes or {}).get("subject"),
                        "predicate": (extraction.attributes or {}).get("predicate"),
                        "object": (extraction.attributes or {}).get("object"),
                        "page_number": page["page_number"],
                        "exact_quote": quote,
                        "char_start": match[0] if match else None,
                        "char_end": match[1] if match else None,
                        "attribution": (extraction.attributes or {}).get("attribution"),
                        "evidence_class": (extraction.attributes or {}).get("evidence_class", "explicit_statement"),
                        # Historical field is text-anchor status only, not semantic approval.
                        "validation_status": evidence_status,
                        **_anchor_provenance(page, match),
                        "supporting_candidate_references": [],
                    }
                    candidate["candidate_id"] = raw_candidate_id(candidate)
                    if benchmark_capture is not None:
                        benchmark_capture.record(candidate)
                    if scope is None:
                        candidates.append(candidate)
                    elif candidate["candidate_id"] in ids:
                        chunk_receipts[scope]["duplicate_count"] += 1
                    else:
                        ids.add(candidate["candidate_id"])
                        candidate["_pass_a_chunk"] = scope
                        candidates.append(candidate)
                        chunk_receipts[scope]["retained_count"] += 1
                        page_receipt["retained_count"] += 1
                    handle.write(json.dumps({
                        "page_number": page["page_number"],
                        "knowledge_type": extraction.extraction_class,
                        "extracted_statement": quote,
                        "attributes": extraction.attributes,
                        "char_interval": None if interval is None else {"start": interval.start_pos, "end": interval.end_pos},
                    }, ensure_ascii=False) + "\n")
            except Exception as exc:
                if benchmark_capture is not None:
                    benchmark_capture.withhold()
                    raise
                if checkpoint:
                    raise
                failed = True
                del candidates[initial_count:]
                failure = f"{type(exc).__name__}: {exc}" if not completeness else "Pass A processing failed"
                if completeness:
                    if page_receipt is None:
                        page_receipt = blank_receipt(page, "failed")
                    page_receipt.update(outcome="failed", retained_count=0)
                    for chunk in page_receipt["chunks"]:
                        chunk.update(retained_count=0)
            if benchmark_capture is not None:
                if failed:
                    benchmark_capture.withhold()
                    raise ValueError("Incomplete benchmark occurrence capture")
                benchmark_capture.page_complete("A", page["page_number"])
            _record_attempt(stats, "A", page, "failed" if failed else "succeeded")
            if completeness:
                receipts.append(page_receipt)
                if stats is not None:
                    stats[-1]["completeness"] = page_receipt["outcome"]

            elapsed = time.monotonic() - started
            handle.write(json.dumps({
                "page_number": page["page_number"],
                "pass": "A",
                "elapsed_seconds": round(elapsed, 3),
                "failure": failure,
                "discovered_count": len([c for c in candidates if c["page_number"] == page["page_number"]]),
            }, ensure_ascii=False) + "\n")
    if completeness:
        for page in pages[len(selected):]:
            receipts.append(blank_receipt(page, "unprocessed"))
            _record_attempt(stats, "A", page, "failed")
            if stats is not None:
                stats[-1]["completeness"] = "unprocessed"
        _write_atomic(output_dir / "extraction_completeness.json",
                      json.dumps({"stage": "A", "pages": receipts}, ensure_ascii=False))
    if checkpoint:
        checkpoint.stage("PARSED_GROUPED", [{"group": g["group"], "page": g["page"], "sha256":g["sha256"]} for g in checkpoint.raw_groups() if g["stage"]=="A"])
        checkpoint.stage("ORDERED_A_COMMITTED", candidates)
    if benchmark_capture is not None:
        benchmark_capture.finish("A")
    return candidates


def run_pass_b(pages: list[dict], candidates: list[dict], output_dir: Path,
               model: str, timeout: int = 300, *,
               model_url: str | None = DEFAULT_MODEL_URL, stats: list | None = None,
               checkpoint=None, benchmark_capture=None) -> list[dict]:
    model = validated_model_name(model)
    model_url = validated_model_url(model_url)
    timeout = validated_provider_timeout(timeout)
    if benchmark_capture is not None:
        from knowledge_engine.benchmark_occurrence_capture import BenchmarkOccurrenceCapture
        if type(benchmark_capture) is not BenchmarkOccurrenceCapture:
            raise ValueError("Invalid benchmark occurrence capture")
        _private_output(output_dir, create=False)
        benchmark_capture.begin("B", pages)
    reject_key_logging()
    import langextract as lx

    def eligible(page):
        return [
            c for c in candidates
            if c["page_number"] == page["page_number"]
            and c.get("validation_status") == "verified" and c.get("anchor_status") == "exact_unique_text"
            and c.get("revision_id") == page["revision_id"] and c.get("text_sha256") == page["text_sha256"]
            and c.get("document_id") == page["document_id"]
            and page.get("extraction_status") == "extracted_unverified"
            and exact_match(page["text"], c.get("extracted_statement")) == (c.get("char_start"), c.get("char_end"))
        ]

    if checkpoint:
        plan = []
        for page in pages:
            candidates_on_page = eligible(page) if page.get("extraction_status") != "empty" and page["text"].strip() else []
            chosen = candidates_on_page[:40]
            plan.append({"page": page["page_number"], "page_sha256": page["text_sha256"], "chosen": chosen,
                         "context": "\n".join(f"- {c['extracted_statement']}" for c in chosen)})
        checkpoint.stage("B_INPUT_PLAN", plan)

    relationship_candidates = []
    for page in pages:
        if page.get("extraction_status") == "empty" or not page["text"].strip():
            _record_attempt(stats, "B", page, "empty")
            continue
        candidates_on_page = eligible(page)
        if not candidates_on_page:
            _record_attempt(stats, "B", page, "no_eligible_anchor")
            if benchmark_capture is not None:
                benchmark_capture.page_complete("B", page["page_number"])
            continue
        if benchmark_capture is not None:
            benchmark_capture.before_b_attempt()
        _record_attempt(stats, "B", page, "attempted")
        context = "\n".join(f"- {c['extracted_statement']}" for c in candidates_on_page[:40])
        if checkpoint:
            checkpoint.stage(f"B_INPUT_PLAN/{page['page_number']}", {"chosen": candidates_on_page[:40], "text": context})
        started = time.monotonic()
        initial_count = len(relationship_candidates)
        try:
            extract = (lambda **kw: extract_scoped(lx, **kw)) if checkpoint is None else lambda **kw: checkpoint.extract(lx, ["B", page["page_number"]], **kw)
            result = extract(
                text_or_documents=f"{page['text']}\n\nDiscovered statements:\n{context}",
                prompt_description=RELATION_PROMPT,
                examples=synthetic_examples(),
                model_id=model,
                model_url=model_url,
                language_model_params={"timeout": timeout, "num_ctx": 8192, "think": False},
                temperature=0.0,
                max_char_buffer=3000,
                extraction_passes=1,
                batch_length=1,
                max_workers=1,
                show_progress=False,
            )
            for extraction in getattr(result, "extractions", []) or []:
                quote = extraction.extraction_text
                match = exact_match(page["text"], quote)
                candidate = {
                    "candidate_id": "",
                    "document_id": page["document_id"],
                    "revision_id": page["revision_id"],
                    "text_sha256": page["text_sha256"],
                    "pass": "B",
                    "knowledge_type": "relationship",
                    "extracted_statement": quote,
                    "subject": (extraction.attributes or {}).get("subject"),
                    "predicate": (extraction.attributes or {}).get("predicate"),
                    "object": (extraction.attributes or {}).get("object"),
                    "page_number": page["page_number"],
                    "exact_quote": quote,
                    "char_start": match[0] if match else None,
                    "char_end": match[1] if match else None,
                    "attribution": (extraction.attributes or {}).get("attribution"),
                    "evidence_class": (extraction.attributes or {}).get("evidence_class", "explicit_statement"),
                    # Historical field is text-anchor status only, not semantic approval.
                    "validation_status": "verified" if match else "quarantined",
                    **_anchor_provenance(page, match),
                    "supporting_candidate_references": [],
                }
                candidate["candidate_id"] = raw_candidate_id(candidate)
                if benchmark_capture is not None:
                    benchmark_capture.record(candidate)
                relationship_candidates.append(candidate)
            if benchmark_capture is not None:
                benchmark_capture.page_complete("B", page["page_number"])
            _record_attempt(stats, "B", page, "succeeded")
        except Exception as exc:
            if benchmark_capture is not None:
                benchmark_capture.withhold()
                raise
            if checkpoint:
                raise
            del relationship_candidates[initial_count:]
            _record_attempt(stats, "B", page, "failed")
            (output_dir / "failures.jsonl").open("a", encoding="utf-8").write(json.dumps({
                "pass": "B", "page_number": page["page_number"],
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "failure": f"{type(exc).__name__}: {exc}",
            }) + "\n")
    if checkpoint:
        checkpoint.stage("B_OUTPUTS", relationship_candidates)
    if benchmark_capture is not None:
        benchmark_capture.finish("B")
    return relationship_candidates

