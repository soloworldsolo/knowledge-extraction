from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

from knowledge_engine.evidence_client import EvidenceClient, EvidenceError
from knowledge_engine.outputs import write_outputs
from knowledge_engine.pipeline import (ingest_revision, load_pages,
                                       run_pass_a, run_pass_b, validated_model_url, validated_provider_timeout,
                                       _private_output)



def configured_model(value: str | None, url: str | None) -> tuple[str, str]:
    if not value or not 1 <= len(value) <= 256 or any(
            not 33 <= ord(char) <= 126 or char in '@%?#\\' for char in value) or '://' in value:
        raise ValueError("Set a valid KE_LOCAL_MODEL or pass --model explicitly")
    if not url:
        raise ValueError("Set KE_LOCAL_MODEL_URL or pass --model-url explicitly")
    return value, validated_model_url(url)


def configured_output(value: str) -> Path:
    """Validate the standalone output location before any evidence/provider call.

    Require an operator-supplied canonical path and existing real ancestors.
    This is a preflight, not FD-pinned custody against concurrent directory swaps.
    The existing pipeline rechecks final directory ownership/mode before use.
    """
    message = "Use an explicit canonical absolute private output directory"
    if (type(value) is not str or not value or value != value.strip()
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value)):
        raise EvidenceError(message)
    path = Path(value)
    if not path.is_absolute() or path.anchor != "/" or str(path) != value or ".." in path.parts:
        raise EvidenceError(message)
    try:
        # Check from root to parent, refusing symlinks/non-directory nodes
        # rather than following an alias. Only the final leaf may be new.
        for parent in reversed(path.parents):
            if not stat.S_ISDIR(parent.lstat().st_mode):
                raise EvidenceError(message)
        # The final lstat guard must run before resolve could follow a symlink.
        _private_output(path, create=False, empty=True)
        if path.resolve(strict=False) != path:
            raise EvidenceError(message)
    except (OSError, RuntimeError, ValueError):
        # Do not echo a path or OS exception with private filesystem details.
        raise EvidenceError(message) from None
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="knowledge-engine")
    parser.add_argument("--evidence-origin", default=os.getenv("RAG_EVIDENCE_ORIGIN"),
                        help="RagPipeline evidence origin; read API key from RAG_EVIDENCE_API_KEY")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("documents", help="List authorized evidence document IDs")
    search = sub.add_parser("search", help="Explicitly search one immutable evidence revision")
    search.add_argument("--document-id", required=True)
    search.add_argument("--revision-id", required=True)
    search.add_argument("--query", required=True)
    search.add_argument("--top-k", type=int, default=5)

    for name in ("ingest", "smoke", "run"):
        command = sub.add_parser(name)
        command.add_argument("--document-id", required=True)
        command.add_argument("--revision-id", required=True)
        command.add_argument("--output", required=True, help="Canonical absolute private output directory")
        if name != "ingest":
            command.add_argument("--model", default=os.getenv("KE_LOCAL_MODEL"),
                                 help="Explicit model override; otherwise set KE_LOCAL_MODEL")
            command.add_argument("--model-url", default=os.getenv("KE_LOCAL_MODEL_URL"),
                                 help="Explicit inference origin override; otherwise set KE_LOCAL_MODEL_URL")
            command.add_argument("--timeout", type=int, default=600 if name == "smoke" else 300)

    discover = sub.add_parser("discover", help="Explicit provisional atomic discovery, without inference")
    discover.add_argument("--document-id", required=True)
    discover.add_argument("--revision-id", required=True)
    discover.add_argument("--output", required=True, help="Canonical absolute private output directory")
    discover.add_argument("--receipts", type=Path)
    discover.add_argument("--receipts-sha256")

    args = parser.parse_args(argv)
    try:
        model = model_url = None
        if args.command in {"run", "smoke"}:
            try:
                model, model_url = configured_model(args.model, args.model_url)
                validated_provider_timeout(args.timeout)
            except ValueError as exc:
                raise EvidenceError(str(exc)) from None
        output = configured_output(args.output) if args.command in {"ingest", "smoke", "run", "discover"} else None
        client = EvidenceClient(args.evidence_origin, os.getenv("RAG_EVIDENCE_API_KEY"))
        if args.command == "documents":
            print(json.dumps(client.documents(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "search":
            print(json.dumps(client.search(args.document_id, args.revision_id, args.query, args.top_k),
                             ensure_ascii=False, indent=2))
            return 0
        if args.command == "discover":
            from knowledge_engine.atomic_discovery import (discover, read_receipts, write_discovery)

            if bool(args.receipts) != bool(args.receipts_sha256):
                raise EvidenceError("Supply both --receipts and --receipts-sha256 or neither")
            manifest = ingest_revision(client, args.document_id, args.revision_id, output)
            pages = load_pages(output, manifest)
            receipts = read_receipts(args.receipts, args.receipts_sha256, manifest) if args.receipts else ()
            result = discover(manifest, pages, receipts)
            result["receipt_sha256"] = args.receipts_sha256
            write_discovery(output, result)
            print(json.dumps({"pages_admitted": result["pages_admitted"],
                              "pages_withheld": result["pages_withheld"],
                              "discovery": len(result["discovery"]),
                              "priority_review": len(result["priority_review_ids"]),
                              "receipt_rejections": result["receipt_rejections"]}))
            return 0
        manifest = ingest_revision(client, args.document_id, args.revision_id, output)
        if args.command == "ingest":
            print(json.dumps(manifest, ensure_ascii=False, indent=2))
            return 0
        pages = load_pages(output, manifest)
        smoke = args.command == "smoke"
        stats = []
        candidates = run_pass_a(pages, output, model, smoke=smoke, timeout=args.timeout,
                                model_url=model_url, stats=stats)
        relationships = [] if smoke else run_pass_b(pages, candidates, output, model,
                                                     timeout=args.timeout, model_url=model_url, stats=stats)
        benchmark = write_outputs(output, manifest, pages, candidates, relationships, smoke=smoke, stats=stats)
        print(json.dumps({"manifest": manifest["source_name"], "revision_id": manifest["revision_id"],
                          "page_count": manifest["page_count"], "output": str(output),
                          "status": benchmark["status"], "pass_counts": benchmark["pass_counts"]},
                         ensure_ascii=False, indent=2))
        if benchmark["status"] != "complete":
            return 2
    except (EvidenceError, OSError) as exc:
        print(f"Knowledge Engine: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
