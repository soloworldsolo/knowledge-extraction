"""Compare exact structured-discovery artifacts from isolated source trees; no inference."""
import ast
import hashlib
import json
import pathlib
import statistics
import sys
import time
import tomllib
from collections import Counter


def source_metrics(parent):
    package = parent / "src" / "knowledge_engine"
    metrics = {}
    for directory, name in ((package, "production"), (parent / "tests", "test")):
        paths = sorted(directory.glob("*.py"))
        metrics[f"{name}_files"] = len(paths)
        metrics[f"{name}_physical_loc"] = sum(len(path.read_bytes().splitlines()) for path in paths)
    functions = [node for path in package.glob("*.py") for node in ast.walk(ast.parse(path.read_text()))
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    bodies = Counter(ast.dump(ast.Module(body=node.body, type_ignores=[])) for node in functions)
    metrics["duplicate_body_copies"] = sum(count - 1 for count in bodies.values() if count > 1)
    metrics["production_callable_definitions"] = len(functions)
    branches = (ast.If, ast.For, ast.While, ast.AsyncFor, ast.IfExp, ast.ExceptHandler, ast.comprehension)
    def local_branches(function):
        stack = list(function.body)
        total = 1
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            total += int(isinstance(node, branches))
            if isinstance(node, ast.BoolOp):
                total += len(node.values) - 1
            stack.extend(ast.iter_child_nodes(node))
        return total
    scores = [local_branches(node) for node in functions]
    metrics["branch_score_sum"] = sum(scores)
    metrics["branch_score_max"] = max(scores)
    deps = tomllib.loads((parent / "pyproject.toml").read_text())["project"]
    metrics["direct_runtime_dependencies"] = len(deps["dependencies"])
    metrics["direct_test_dependencies"] = len(deps["optional-dependencies"]["test"])
    return metrics


def main(source):
    parent = pathlib.Path(source).resolve()
    sys.path.insert(0, str(parent / "src"))
    from knowledge_engine import atomic_discovery, atomic_literal, structured_probe, structured_probe_v2

    def sha(value):
        return hashlib.sha256(value.encode()).hexdigest()

    manifest = {name: sha(name) for name in (
        "document_id", "revision_id", "source_sha256", "snapshot_sha256"
    )}
    clauses = (
        "⚖️ Name: Alice Stone | Designation: Judge. Tamil prefix: நீதிபதி. Ána Unknown.",
        "Date: 13/03/2021; Date: 03/04/2021; Date: 31/02/2021.",
        "FIR No. 34/2021. குற்ற எண் 77/2020. Crl.A. Nos. 3 and 7 of 2024.",
        "Term: 3 years. 5 people. 81 months later. 8 packs. 15kg. 14:29 PM.",
        "G.O. No. AB/874 dated 7th July 2024. Govt order and Section 37(b).",
        "Cost: ₹7,234.24. INR 42 lakh. 5௦ நபர்கள். Latha Raj appeared.",
        "Property ID: CAD-32. F. No. TEST/RD/2021. File No. 14/12/2023.",
        "Current case: Crl. A. No. 83/2024. Previous case: S.C. No. 14/2022.",
    )
    eligible = ["\n".join((f"Record: {i}", clauses[i % len(clauses)],
                           clauses[(i // len(clauses)) % len(clauses)])) for i in range(64)]
    pages = [{**{k: manifest[k] for k in ("document_id", "revision_id")},
              "physical_page": n, "text_sha256": sha(text), "text": text, "geometry": None,
              "extraction_status": status}
             for n, (text, status) in enumerate(
                 [(s, "extracted_unverified") for s in eligible] + [("withheld", "partial"), ("", "empty")], 1)]
    manifest["page_count"] = len(pages)

    def binding(page):
        return tuple(page[k] for k in ("document_id", "revision_id", "physical_page", "text_sha256"))

    payload = {"v1": [], "v2": [], "bilingual": [], "literal": [], "receipts": {}}
    for p in pages:
        payload["v1"].append(structured_probe.mentions(p))
        payload["v2"].append(structured_probe_v2.mentions(p))
        payload["bilingual"].append(structured_probe_v2.bilingual_mentions(p, expected_binding=binding(p)))
        payload["literal"].append(atomic_literal.derive(p, expected_binding=binding(p)))
    payload["receipts"] = atomic_discovery.discover(manifest, pages)
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    samples = []
    for _ in range(9):
        start = time.process_time()
        for p in pages:
            atomic_literal.derive(p, expected_binding=binding(p))
        samples.append((time.process_time() - start) * 1_000)
    print(json.dumps({
        "metrics": source_metrics(parent),
        "exact_artifact_sha256": hashlib.sha256(encoded).hexdigest(),
        "exact_artifact_bytes": len(encoded),
        "observation_count": len(payload["receipts"]["discovery"]),
        "reference_fixture_pages": len(pages),
        "derive_cpu_ms_median": round(statistics.median(samples), 4),
        "derive_cpu_ms_samples": [round(x, 4) for x in samples],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
