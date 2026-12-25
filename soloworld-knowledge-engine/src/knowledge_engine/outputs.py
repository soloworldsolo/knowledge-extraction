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


def _markdown_literal(value) -> str:
    """Render untrusted dynamic text as inline literal text, not Markdown syntax.

    Preserve Unicode and the literal characters when rendered; source JSON
    remains the exact citation authority. Newlines and control characters cannot
    create headings, blocks, or link destinations in this generated report.
    """
    syntax = frozenset("&<>\\`*_{}[]()#!|~:=\"'./@+-")
    return "".join(f"&#{ord(char)};" if char in syntax or ord(char) < 32
                   or 127 <= ord(char) <= 159 or ord(char) in (0x2028, 0x2029) else char for char in str(value))


def _proposed_label(value) -> str:
    # Never derive an actor from subject/object, quote or author metadata.
    return value if type(value) is str and value.strip() else "Not specified"


def _page_outcome_roster(pages, stats, *, smoke):
    """Check processing telemetry against the exact selected physical roster.

    This is internal processing coverage, not proof of model identity, source
    authority or semantic correctness. Duplicate/missing/unexpected events
    cannot turn a partial processing run into a complete one.
    """
    selected = pages[:1] if smoke else pages
    expected = {}
    for number, page in enumerate(selected, 1):
        if (type(page.get("page_number")) is not int or page["page_number"] != number
                or page.get("extraction_status") not in ("extracted_unverified", "partial", "empty")):
            return False, 0
        expected[number] = page["extraction_status"]
    if not expected:
        return False, 0
    stages = ("A",) if smoke else ("A", "B")
    order = {(stage, n): i for i, (stage, n) in enumerate(
        (stage, n) for stage in stages for n in expected)}
    observed = {key: [] for key in order}
    invalid_keys = set()
    valid = True
    last = -1
    for event in stats:
        stage, page = event.get("pass"), event.get("physical_page")
        if type(stage) is not str or type(page) is not int or (stage, page) not in order:
            valid = False
            continue
        key = (stage, page)
        position = order[key]
        if position < last or event.get("extraction_status") != expected[page]:
            valid = False
            invalid_keys.add(key)
        last = max(last, position)
        observed[key].append(event.get("status"))
    processed = 0
    for (stage, page), sequence in observed.items():
        if expected[page] == "empty":
            # The optional Pass A completeness engine may explicitly attempt
            # and fail on unavailable text. It is never a successful page.
            allowed = (["empty"], ["attempted", "failed"]) if stage == "A" else (["empty"],)
        else:
            allowed = (["attempted", "succeeded"], ["attempted", "failed"])
            if stage == "B":
                allowed += (["no_eligible_anchor"],)
        if sequence not in allowed:
            valid = False
        if (stage == "A" and (stage, page) not in invalid_keys and expected[page] != "empty"
                and sequence == ["attempted", "succeeded"]):
            processed += 1
    return valid, processed


def write_outputs(output: Path, manifest: dict, pages: list[dict], candidates: list[dict],
                  relationships: list[dict], smoke: bool = False, *, stats=()) -> dict:
    from knowledge_engine.evidence_client import EvidenceError

    # Retain every observed telemetry row in the report. Materialize once so
    # a one-shot iterable cannot create different counts and page outcomes.
    stats = list(stats)
    if any(type(event) is not dict for event in stats):
        raise EvidenceError("Invalid extraction outcome telemetry")
    output.mkdir(parents=True, exist_ok=True)
    all_candidates = candidates + relationships
    verified = [c for c in all_candidates if c["validation_status"] == "verified"]
    eligible = [c for c in verified if c.get("anchor_status") == "exact_unique_text"
                and c.get("page_extraction_status") == "extracted_unverified"
                and not currency_unresolved(c)]
    quarantined = [c for c in all_candidates if c not in eligible]
    consolidated = deduplicate(eligible)
    pass_counts = {
        stage: {status: sum(e.get("pass") == stage and e.get("status") == status for e in stats)
                for status in ("attempted", "succeeded", "failed", "empty", "no_eligible_anchor")}
        for stage in ("A", "B")
    }
    statuses = {p["page_number"]: p.get("extraction_status") for p in (pages[:1] if smoke else pages)}
    completeness = Counter(e["completeness"] for e in stats if "completeness" in e)
    pass_b_unclassified = bool(completeness and pass_counts["B"]["attempted"])
    outcomes_complete, pages_processed = _page_outcome_roster(pages, stats, smoke=smoke)
    incomplete = (not outcomes_complete or pages_processed == 0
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
        "pages_processed": pages_processed,
        "page_outcomes_complete": outcomes_complete,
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
        f"- Document: {_markdown_literal(manifest['source_name'])}",
        f"- SHA-256: {_markdown_literal(manifest['sha256'])}",
        f"- Status: {benchmark['status']}",
        f"- Pages: {benchmark['pages_processed']} / {benchmark['pages_total']}",
        f"- Raw candidates: {benchmark['raw_candidate_count']}",
        f"- Consolidated candidates: {benchmark['consolidated_candidate_count']}",
        f"- Unique entities: {benchmark['unique_entity_count']}",
        f"- Unique exact text anchors (not fact verification): {benchmark['exact_evidence_grounding_success_rate']:.1%}",
        "",
        "## Provisional candidates",
        "",
        "Evidence classes and attributed actors are proposed labels, not independently verified facts.",
        "",
    ]
    if not consolidated:
        lines.append("No source-anchored candidates were discovered.")
    else:
        for candidate in consolidated[:200]:
            status = "TEXT ANCHOR MATCHED" if candidate["validation_status"] == "verified" else "QUARANTINED"
            lines.append(
                f"- **{_markdown_literal(candidate['knowledge_type'])}** "
                f"(page {_markdown_literal(candidate['page_number'])}, {status}): "
                f"{_markdown_literal(candidate['extracted_statement'])}  "
                f"\n  Proposed evidence class: {_markdown_literal(_proposed_label(candidate.get('evidence_class')))}; "
                f"proposed attribution: {_markdown_literal(_proposed_label(candidate.get('attribution')))}. "
                "Fact status: not independently verified."
            )
    lines.extend(["", "## Safeguards", "", "- All findings remain provisional.", "- Allegations are not presented as established facts.", "- Exact grounding does not establish truth.", "- Uncertain entity identity is not resolved automatically.", ""])
    (output / "knowledge_report.md").write_text("\n".join(lines), encoding="utf-8")

    def h(value):
        return escape(str(value), quote=True)

    html_rows = "".join(
        f"<li><strong>{h(c['knowledge_type'])}</strong> (p. {h(c['page_number'])}): "
        f"<mark>{h(c['extracted_statement'])}</mark>"
        f"<p>Proposed evidence class: {h(_proposed_label(c.get('evidence_class')))}; "
        f"proposed attribution: {h(_proposed_label(c.get('attribution')))}. "
        "Fact status: not independently verified.</p></li>"
        for c in consolidated
    )
    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>Knowledge Visualization</title>
<style>body{{font-family:system-ui;margin:2rem}} mark{{background:#fff4a3}} li{{margin:.5rem 0}}</style></head>
<body><h1>{h(manifest['source_name'])}</h1><p>Provisional candidate evidence quotations. Proposed evidence classes and attributed actors are not independently verified facts.</p><ol>{html_rows}</ol></body></html>"""
    (output / "knowledge_visualization.html").write_text(html, encoding="utf-8")
    return benchmark
