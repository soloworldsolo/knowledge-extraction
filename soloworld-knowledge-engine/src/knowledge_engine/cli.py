from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from knowledge_engine.pipeline import ingest_pdf, load_pages, run_pass_a, run_pass_b
from knowledge_engine.outputs import write_outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="knowledge-engine")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest")
    ingest.add_argument("pdf")
    ingest.add_argument("--output", default="outputs")

    smoke = sub.add_parser("smoke")
    smoke.add_argument("--pdf", default="data/rajkumar.pdf")
    smoke.add_argument("--output", default="outputs")
    smoke.add_argument("--model", default="qwen3.5:latest")
    smoke.add_argument("--timeout", type=int, default=600)

    run = sub.add_parser("run")
    run.add_argument("--pdf", default="data/rajkumar.pdf")
    run.add_argument("--output", default="outputs")
    run.add_argument("--model", default="qwen3.5:latest")
    run.add_argument("--timeout", type=int, default=300)

    args = parser.parse_args(argv)
    output = Path(args.output)
    if args.command == "ingest":
        manifest = ingest_pdf(Path(args.pdf), output)
        print(json.dumps(manifest, indent=2))
        return 0

    manifest = ingest_pdf(Path(args.pdf), output)
    pages = load_pages(output)
    if args.command == "smoke":
        candidates = run_pass_a(pages, output, args.model, smoke=True, timeout=args.timeout)
        write_outputs(output, manifest, pages, candidates, [], smoke=True)
    else:
        candidates = run_pass_a(pages, output, args.model, timeout=args.timeout)
        relationships = run_pass_b(pages, candidates, output, args.model, args.timeout)
        write_outputs(output, manifest, pages, candidates, relationships)
    print(json.dumps({"manifest": manifest["source_name"], "page_count": manifest["page_count"], "output": str(output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

