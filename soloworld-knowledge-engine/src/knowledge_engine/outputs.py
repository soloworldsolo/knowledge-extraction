from __future__ import annotations

import json
from html import escape
import re
from collections import Counter
from pathlib import Path

from knowledge_engine.numeric_evidence import currency_unresolved


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def deduplicate(candidates: list[dict]) -> list[dict]:
    """Consolidate display-equivalent candidates without erasing attribution.

    This is not raw occurrence deduplication or a fact assertion. Keep exact
    evidence class, attributable actor and document/revision scope distinct;
    retain incumbent coalescing across physical pages for equivalent statements
    and preserve all supporting candidate references in insertion order.
    """
    groups: dict[str, dict] = {}
    for candidate in candidates:
        key = (
            candidate.get("document_id"),
            candidate.get("revision_id"),
            candidate.get("evidence_class"),
            candidate.get("attribution"),
            candidate["knowledge_type"],
            candidate["subject"],
            candidate["predicate"],
            candidate["object"],
            re.sub(r"\s+", " ", candidate["extracted_statement"].lower()).strip(),
        )
        key_text = json.dumps(key, ensure_ascii=False, sort_keys=True)
        if key_text not in groups:
            groups[key_text] = dict(candidate)
            groups[key_text]["supporting_candidate_references"] = []
        groups[key_text]["supporting_candidate_references"].append(candidate["candidate_id"])
    return list(groups.values())


def write_outputs(output: Path, manifest: dict, pages: list[dict], candidates: list[dict],
                  relationships: list[dict], smoke: bool = False, *, stats=()) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    all_candidates = candidates + relationships
    verified = [c for c in all_candidates if c["validation_status"] == "verified"]
    eligible = [c for c in verified if c.get("anchor_status") == "exact_unique_text"
                and c.get("page_extraction_status") == "extracted_unverified"
                and not currency_unresolved(c)]
    quarantined = [c for c in all_candidates if c not in eligible]
    consolidated = deduplicate(eligible)
    pass_counts = {
        stage: {status: sum(e["pass"] == stage and e["status"] == status for e in stats)
                for status in ("attempted", "succeeded", "failed", "empty", "no_eligible_anchor")}
        for stage in ("A", "B")
    }
    statuses = {p["page_number"]: p.get("extraction_status") for p in (pages[:1] if smoke else pages)}
    completeness = Counter(e["completeness"] for e in stats if "completeness" in e)
    pass_b_unclassified = bool(completeness and pass_counts["B"]["attempted"])
    incomplete = (pass_counts["A"]["succeeded"] == 0
                  or pass_b_unclassified
                  or any(phase["failed"] for phase in pass_counts.values())
                  or "partial" in statuses.values()
                  or bool(quarantined))
    status = "incomplete" if incomplete else "complete"

    entities = {}
    for candidate in consolidated:
        for role in ("subject", "object"):
            name = candidate.get(role)
            if isinstance(name, str) and name.strip():
                entities.setdefault(name.strip(), {"name": name.strip(), "candidate_references": [], "potential_aliases": []})
                entities[name.strip()]["candidate_references"].append(candidate["candidate_id"])

    timeline = [
        c for c in consolidated
        if c["knowledge_type"].lower() in {"event", "chronology", "date", "timeline"}
        or any(token in c["extracted_statement"].lower() for token in ("on ", "dated ", "at around"))
    ]
    claims = [
        c for c in consolidated
        if "claim" in c["knowledge_type"].lower()
        or c["evidence_class"] in {"witness_statement", "prosecution_allegation", "defence_submission", "judicial_finding", "court_direction"}
    ]

    write_json(output / "knowledge_candidates.json", consolidated)
    write_json(output / "entities.json", list(entities.values()))
    write_json(output / "relationships.json", [c for c in consolidated if c["pass"] == "B" or c["knowledge_type"] == "relationship"])
    write_json(output / "timeline.json", timeline)
    write_json(output / "claims.json", claims)
    write_json(output / "contradictions.json", [c for c in consolidated if "disagreement" in c["knowledge_type"].lower() or "contradiction" in c["knowledge_type"].lower()])
    write_json(output / "unverified_candidates.json", quarantined)

    evidence_rate = len(verified) / len(all_candidates) if all_candidates else 0
    type_counts = Counter(c["knowledge_type"] for c in consolidated)
    benchmark = {
        "document": manifest,
        "smoke_test": smoke,
        "pages_total": len(pages),
        "pages_processed": pass_counts["A"]["succeeded"],
        "status": status,
        "pass_counts": pass_counts,
        "page_outcomes": list(stats),
        "fact_validation_status": "not_verified",
        "raw_candidate_count": len(all_candidates),
        "consolidated_candidate_count": len(consolidated),
        "unique_entity_count": len(entities),
        "relationship_count": sum(1 for c in consolidated if c["pass"] == "B"),
        "exact_evidence_grounding_success_rate": round(evidence_rate, 4),
        "verified_candidate_count": len(verified),
        "quarantined_candidate_count": len(quarantined),
        "knowledge_type_counts": dict(type_counts),
        "primary_bottleneck": "Local model inference latency" if not smoke else "To be measured on complete run",
    }
    if completeness:
        benchmark["pass_a_completeness"] = dict(completeness)
        benchmark["pass_b_completeness_unclassified"] = pass_b_unclassified
    write_json(output / "benchmark_report.json", benchmark)

    lines = [
        "# SoloWorld Knowledge Engine Report",
        "",
        f"- Document: `{manifest['source_name']}`",
        f"- SHA-256: `{manifest['sha256']}`",
        f"- Status: {benchmark['status']}",
        f"- Pages: {benchmark['pages_processed']} / {benchmark['pages_total']}",
        f"- Raw candidates: {benchmark['raw_candidate_count']}",
        f"- Consolidated candidates: {benchmark['consolidated_candidate_count']}",
        f"- Unique entities: {benchmark['unique_entity_count']}",
        f"- Unique exact text anchors (not fact verification): {benchmark['exact_evidence_grounding_success_rate']:.1%}",
        "",
        "## Findings",
        "",
    ]
    if not consolidated:
        lines.append("No source-anchored candidates were discovered.")
    else:
        for candidate in consolidated[:200]:
            status = "TEXT ANCHOR MATCHED" if candidate["validation_status"] == "verified" else "QUARANTINED"
            lines.append(f"- **{candidate['knowledge_type']}** (page {candidate['page_number']}, {status}): {candidate['extracted_statement']}")
    lines.extend(["", "## Safeguards", "", "- All findings remain provisional.", "- Allegations are not presented as established facts.", "- Exact grounding does not establish truth.", "- Uncertain entity identity is not resolved automatically.", ""])
    (output / "knowledge_report.md").write_text("\n".join(lines), encoding="utf-8")

    def h(value):
        return escape(str(value), quote=True)

    html_rows = "".join(
        f"<li><a href='#p{h(c['page_number'])}'>{h(c['knowledge_type'])}</a> (p. {h(c['page_number'])}): "
        f"<mark>{h(c['extracted_statement'])}</mark></li>"
        for c in consolidated
    )
    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>Knowledge Visualization</title>
<style>body{{font-family:system-ui;margin:2rem}} mark{{background:#fff4a3}} li{{margin:.5rem 0}}</style></head>
<body><h1>{h(manifest['source_name'])}</h1><p>Candidate evidence quotations</p><ol>{html_rows}</ol></body></html>"""
    (output / "knowledge_visualization.html").write_text(html, encoding="utf-8")
    return benchmark
