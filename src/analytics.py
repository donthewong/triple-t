"""M5 — Gap & defect analytics.

Runs the analyses on top of M4's graph and emits a ranked findings.json. Two
kinds of check:

  * STRUCTURAL (pure graph / flags, no LLM, deterministic):
      orphan_requirement, childless_goal, dangling_requirement,
      duplicate_requirement, unfilled_template, unverifiable_language
  * SOURCE-LEVEL (need the raw records, since they're about the source text):
      broken_trace_link (a stated parent that does not resolve),
      unsafe_assumption (a silent dependency on the unpinned Master Parameter Table)

When a Claude key is present, M5 also *fills* gaps, not just finds them: for each
dangling requirement it proposes a verification method + success criterion. That
turns the tool from gap-finder into gap-filler — a stronger story given the EIC
public data is requirements-heavy and verification-light.
"""
from __future__ import annotations

import json

import config
from src import ingest
from src.graph_engine import TraceGraph
from src.llm import get_llm
from src.schema import CanonicalRecord, Finding, VERIFICATION_METHODS


def _short(text: str, n: int = 90) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


# --------------------------------------------------------------------------- #
# Structural + source-level detection
# --------------------------------------------------------------------------- #
def analyze(tg: TraceGraph, records: list[CanonicalRecord]) -> list[Finding]:
    findings: list[Finding] = []
    recs_by_id = {r.id: r for r in records}
    node_ids = set(tg.node_ids())

    # --- broken trace links (compute first; they pre-empt orphan reports) --- #
    broken_sources: set[str] = set()
    for rec in records:
        if rec.parent_hint and rec.parent_hint not in node_ids:
            broken_sources.add(rec.id)
            findings.append(Finding(
                kind="broken_trace_link", severity="high", node_ids=[rec.id],
                message=f"{rec.id} references parent '{rec.parent_hint}', which does "
                        f"not exist in the requirement set.",
                detail="Likely a typo'd ID — the trace link is dangling and the "
                       "requirement is effectively untraceable.",
            ))

    # --- orphan requirements --- #
    for nid in tg.orphans():
        if nid in broken_sources:
            continue  # already reported as a broken link (more specific)
        n = tg.node(nid)
        findings.append(Finding(
            kind="orphan_requirement", severity="medium", node_ids=[nid],
            message=f"{nid} has no traceability path to any mission goal.",
            detail=_short(n.get("text", "")),
        ))

    # --- childless goals --- #
    for gid in tg.childless_goals():
        findings.append(Finding(
            kind="childless_goal", severity="high", node_ids=[gid],
            message=f"Mission goal {gid} has no requirement implementing it.",
            detail=_short(tg.node(gid).get("text", "")),
        ))

    # --- flag-driven defects --- #
    template_ids = set(tg.flagged("unfilled_template"))
    for nid in tg.flagged("duplicate"):
        findings.append(Finding(
            kind="duplicate_requirement", severity="low", node_ids=[nid],
            message=f"{nid} duplicates the statement of another requirement.",
            detail=_short(tg.node(nid).get("text", "")),
        ))
    for nid in template_ids:
        findings.append(Finding(
            kind="unfilled_template", severity="medium", node_ids=[nid],
            message=f"{nid} is an unfilled template row (placeholder never completed).",
            detail=_short(tg.node(nid).get("text", "")),
        ))

    # --- dangling (no verification evidence) --- #
    # A template row is reported as a template, not double-reported as dangling.
    for nid in tg.dangling():
        if nid in template_ids:
            continue
        n = tg.node(nid)
        critical = tg.has_path_to_goal(nid) and (n.get("verifiable") is True)
        findings.append(Finding(
            kind="dangling_requirement",
            severity="high" if critical else "medium",
            node_ids=[nid],
            message=f"{nid} has no verification evidence linked to it.",
            detail=_short(n.get("text", "")),
        ))

    # --- unverifiable language --- #
    # Flag a requirement only when (a) it carries a vague-language smell at its
    # own level, or (b) it is a *leaf* requirement that is not measurable. A
    # global/functional requirement that is decomposed into measurable children
    # is fine at its own level and is not flagged just for lacking a number.
    for nid in tg.nodes_of_type(
        "GlobalRequirement", "FunctionalRequirement", "PerformanceRequirement"
    ):
        if nid in template_ids:
            continue
        n = tg.node(nid)
        is_vague = "vague_language" in (n.get("data_quality_flags") or [])
        unmeasurable_leaf = (
            n.get("verifiable") is False
            and tg.is_leaf(nid)
            and not tg.is_verified(nid)  # if it's already verified, it's testable in practice
            and n.get("type") in ("FunctionalRequirement", "PerformanceRequirement")
        )
        if is_vague or unmeasurable_leaf:
            findings.append(Finding(
                kind="unverifiable_language", severity="medium", node_ids=[nid],
                message=f"{nid} is not verifiable as written (no measurable criterion).",
                detail=_short(n.get("text", "")),
            ))

    # --- unsafe assumptions (unpinned external parameter sources) --- #
    for rec in records:
        if "external_reference" in rec.data_quality_flags:
            findings.append(Finding(
                kind="unsafe_assumption", severity="medium", node_ids=[rec.id],
                message=f"{rec.id} silently depends on an unpinned external source "
                        f"(e.g. the Master Parameter Table).",
                detail="If that source is not version-pinned, this requirement can "
                       "change meaning without notice.",
            ))

    _dedupe(findings)
    findings.sort(key=lambda f: (f.severity_rank, f.kind))
    return findings


def _dedupe(findings: list[Finding]) -> None:
    seen: set[tuple] = set()
    keep = []
    for f in findings:
        key = (f.kind, tuple(f.node_ids))
        if key not in seen:
            seen.add(key)
            keep.append(f)
    findings[:] = keep


# --------------------------------------------------------------------------- #
# LLM enrichment — propose the missing verification (gap-filling)
# --------------------------------------------------------------------------- #
_VV_SYSTEM = (
    "You are a V&V engineer for particle-accelerator systems. For a requirement "
    "with no verification evidence, propose the most appropriate verification "
    "method and a concrete, measurable success criterion."
)
_VV_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "method": {"type": "string", "enum": VERIFICATION_METHODS},
        "success_criterion": {"type": "string"},
    },
    "required": ["method", "success_criterion"],
}


def enrich_with_vv(findings: list[Finding], tg: TraceGraph) -> list[Finding]:
    llm = get_llm()
    if not llm.online:
        return findings
    for f in findings:
        if f.kind != "dangling_requirement":
            continue
        nid = f.node_ids[0]
        text = tg.node(nid).get("text", "")
        data = llm.structured(
            _VV_SYSTEM,
            f"Requirement {nid}: {text}\nPropose a verification method and "
            f"success criterion.",
            _VV_SCHEMA, max_tokens=512,
        )
        if data:
            f.detail += (f"  ▸ Proposed V&V: {data['method']} — "
                         f"{data['success_criterion']}")
            f.method = "llm"
    return findings


# --------------------------------------------------------------------------- #
def run() -> list[Finding]:
    tg = TraceGraph.load()
    reqs, goals = ingest.load_or_scrape(prefer_live=False)
    findings = analyze(tg, goals + reqs)
    findings = enrich_with_vv(findings, tg)
    with open(config.FINDINGS_JSON, "w", encoding="utf-8") as fh:
        json.dump([f.to_dict() for f in findings], fh, indent=2)
    return findings


if __name__ == "__main__":
    out = run()
    print(f"Found {len(out)} issues -> {config.FINDINGS_JSON}  [{config.mode()}]")
    from collections import Counter
    for kind, c in Counter(f.kind for f in out).most_common():
        print(f"  {c:>2}  {kind}")
