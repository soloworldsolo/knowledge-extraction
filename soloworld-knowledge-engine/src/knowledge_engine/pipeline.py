from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Iterable

import langextract as lx
from pypdf import PdfReader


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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def synthetic_examples() -> list[lx.data.ExampleData]:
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


def ingest_pdf(pdf_path: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    reader = PdfReader(str(pdf_path))
    pages_path = output_dir / "pages.jsonl"
    manifest_path = output_dir / "document_manifest.json"
    records = []
    with pages_path.open("w", encoding="utf-8") as handle:
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            record = {
                "document_id": f"sha256:{sha256(pdf_path)}",
                "page_number": number,
                "text": text,
                "char_length": len(text),
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            records.append(record)
    manifest = {
        "source_path": str(pdf_path),
        "source_name": pdf_path.name,
        "sha256": sha256(pdf_path),
        "document_id": f"sha256:{sha256(pdf_path)}",
        "page_count": len(records),
        "extracted_characters": sum(r["char_length"] for r in records),
        "missing_pages": [r["page_number"] for r in records if not r["text"]],
        "parser": "pypdf",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def load_pages(output_dir: Path) -> list[dict]:
    return [json.loads(line) for line in (output_dir / "pages.jsonl").read_text(encoding="utf-8").splitlines()]


def exact_match(page_text: str, quote: str) -> tuple[int, int] | None:
    start = page_text.find(quote)
    if start < 0:
        return None
    return start, start + len(quote)


def run_pass_a(pages: list[dict], output_dir: Path, model: str = "qwen3.5:latest",
               smoke: bool = False, timeout: int = 300) -> list[dict]:
    raw_path = output_dir / "raw_extractions.jsonl"
    candidates: list[dict] = []
    selected = pages[:1] if smoke else pages
    examples = synthetic_examples()

    with raw_path.open("w", encoding="utf-8") as handle:
        for page in selected:
            started = time.monotonic()
            failure = None
            try:
                result = lx.extract(
                    text_or_documents=page["text"],
                    prompt_description=DISCOVERY_PROMPT,
                    examples=examples,
                    model_id=model,
                    model_url="http://127.0.0.1:11434",
                    language_model_params={"timeout": timeout, "num_ctx": 2048, "think": False},
                    temperature=0.0,
                    max_char_buffer=600,
                    extraction_passes=1,
                    batch_length=1,
                    max_workers=1,
                    show_progress=False,
                )
                for extraction in getattr(result, "extractions", []) or []:
                    interval = getattr(extraction, "char_interval", None)
                    quote = extraction.extraction_text
                    match = exact_match(page["text"], quote)
                    evidence_status = "verified" if match is not None else "quarantined"
                    if interval is not None and not match:
                        failure = "LangExtract quotation was not found exactly in source page"
                    candidate = {
                        "candidate_id": "",
                        "document_id": page["document_id"],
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
                        "validation_status": evidence_status,
                        "supporting_candidate_references": [],
                    }
                    candidate["candidate_id"] = "cand-" + hashlib.sha256(json.dumps(candidate, sort_keys=True).encode()).hexdigest()[:16]
                    candidates.append(candidate)
                    handle.write(json.dumps({
                        "page_number": page["page_number"],
                        "knowledge_type": extraction.extraction_class,
                        "extracted_statement": quote,
                        "attributes": extraction.attributes,
                        "char_interval": None if interval is None else {"start": interval.start_pos, "end": interval.end_pos},
                    }, ensure_ascii=False) + "\n")
            except Exception as exc:
                failure = f"{type(exc).__name__}: {exc}"

            elapsed = time.monotonic() - started
            handle.write(json.dumps({
                "page_number": page["page_number"],
                "pass": "A",
                "elapsed_seconds": round(elapsed, 3),
                "failure": failure,
                "discovered_count": len([c for c in candidates if c["page_number"] == page["page_number"]]),
            }, ensure_ascii=False) + "\n")
    return candidates


def run_pass_b(pages: list[dict], candidates: list[dict], output_dir: Path,
               model: str = "qwen3.5:latest", timeout: int = 300) -> list[dict]:
    relationship_candidates = []
    for page in pages:
        candidates_on_page = [c for c in candidates if c["page_number"] == page["page_number"]]
        if not candidates_on_page:
            continue
        context = "\n".join(f"- {c['extracted_statement']}" for c in candidates_on_page[:40])
        started = time.monotonic()
        try:
            result = lx.extract(
                text_or_documents=f"{page['text']}\n\nDiscovered statements:\n{context}",
                prompt_description=RELATION_PROMPT,
                examples=synthetic_examples(),
                model_id=model,
                model_url="http://127.0.0.1:11434",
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
                    "validation_status": "verified" if match else "quarantined",
                    "supporting_candidate_references": [],
                }
                candidate["candidate_id"] = "cand-" + hashlib.sha256(json.dumps(candidate, sort_keys=True).encode()).hexdigest()[:16]
                relationship_candidates.append(candidate)
        except Exception as exc:
            (output_dir / "failures.jsonl").open("a", encoding="utf-8").write(json.dumps({
                "pass": "B", "page_number": page["page_number"],
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "failure": f"{type(exc).__name__}: {exc}",
            }) + "\n")
    return relationship_candidates

