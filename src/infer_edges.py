"""M3 — Trace-link inference (LLM, grounded).

Build the edges of the traceability graph:
  * mission goal  <- implements -  global requirement
  * global req    <- implements -  functional / performance requirement
  * requirement   <- verifies   -  verification artifact

Two sources of edges:
  1. EXPLICIT links the EIC DB states (a row's parent reference). High
     confidence; these are facts, not inference.
  2. INFERRED links for requirements that state no parent. This is the hard,
     high-value part and is exactly where hallucination is a risk — so every
     inferred edge is *grounded*: the model may only choose a parent from the
     real catalog, and must cite both IDs, a confidence, and a one-line
     rationale. Offline, we make no inferences (explicit links only), which
     keeps the gap analysis honest.

A parent reference that does not resolve to a real node yields NO edge here —
that is left for M5 to report as a broken trace link.
"""
from __future__ import annotations

import json

import config
from src import ingest
from src.llm import get_llm
from src.schema import CanonicalRecord, Node, Edge, EDGE_TYPES


def _edge_type(child: Node, parent: Node) -> str:
    if child.type == "VerificationArtifact":
        return "verifies"
    if child.type == parent.type:
        return "refines"
    return "implements"


# --------------------------------------------------------------------------- #
# Explicit links from the source DB
# --------------------------------------------------------------------------- #
def _explicit_edges(records: list[CanonicalRecord], nodes_by_id: dict[str, Node]) -> list[Edge]:
    edges: list[Edge] = []
    for rec in records:
        if not rec.parent_hint:
            continue
        parent = nodes_by_id.get(rec.parent_hint)
        child = nodes_by_id.get(rec.id)
        if parent is None or child is None:
            continue  # unresolved parent -> M5 reports broken_trace_link
        edges.append(Edge(
            source=rec.id, target=rec.parent_hint, type=_edge_type(child, parent),
            confidence=1.0, method="heuristic",
            rationale="Parent reference stated explicitly in the requirements DB.",
        ))
    return edges


# --------------------------------------------------------------------------- #
# Inferred links (online only) for requirements with no resolved parent
# --------------------------------------------------------------------------- #
_SYSTEM = (
    "You are a systems-engineering analyst building a requirements traceability "
    "graph for the EIC particle-accelerator facility. Given one child requirement "
    "and a catalog of candidate parents, decide which single parent it most "
    "directly flows up to (implements/refines), or whether none fits. Only choose "
    "an ID that appears in the catalog. Be conservative: if there is no clear "
    "parent, return an empty parent_id rather than guessing."
)


def _catalog(nodes: list[Node], allowed_types: set[str]) -> str:
    lines = []
    for n in nodes:
        if n.type in allowed_types:
            lines.append(f"- {n.id} [{n.type}]: {n.text}")
    return "\n".join(lines)


def _inferred_edges(
    records: list[CanonicalRecord], nodes_by_id: dict[str, Node], resolved: set[str]
) -> list[Edge]:
    llm = get_llm()
    if not llm.online:
        return []

    nodes = list(nodes_by_id.values())
    # Candidate parents by child layer (one level up the flow-down).
    parents_for = {
        "GlobalRequirement": {"MissionGoal"},
        "FunctionalRequirement": {"GlobalRequirement"},
        "PerformanceRequirement": {"GlobalRequirement", "FunctionalRequirement"},
        "Interface": {"GlobalRequirement", "MissionGoal"},
    }
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "parent_id": {"type": "string"},
            "edge_type": {"type": "string", "enum": EDGE_TYPES},
            "confidence": {"type": "number"},
            "rationale": {"type": "string"},
        },
        "required": ["parent_id", "edge_type", "confidence", "rationale"],
    }

    edges: list[Edge] = []
    for rec in records:
        child = nodes_by_id.get(rec.id)
        if child is None or rec.id in resolved:
            continue
        allowed = parents_for.get(child.type)
        if not allowed:
            continue
        catalog = _catalog(nodes, allowed)
        prompt = (
            f"Child requirement {rec.id} [{child.type}]: {rec.text}\n\n"
            f"Candidate parents:\n{catalog}\n\n"
            "Pick the single best parent ID (or empty if none fits)."
        )
        data = llm.structured(_SYSTEM, prompt, schema, max_tokens=1024)
        if not data:
            continue
        pid = (data.get("parent_id") or "").strip()
        if pid and pid in nodes_by_id and pid != rec.id:
            edges.append(Edge(
                source=rec.id, target=pid,
                type=data.get("edge_type", "implements"),
                confidence=float(data.get("confidence", 0.5)),
                method="llm",
                rationale=data.get("rationale", ""),
            ))
    return edges


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def infer_edges(nodes: list[Node], records: list[CanonicalRecord]) -> list[Edge]:
    nodes_by_id = {n.id: n for n in nodes}
    explicit = _explicit_edges(records, nodes_by_id)
    resolved = {e.source for e in explicit}
    inferred = _inferred_edges(records, nodes_by_id, resolved)
    return explicit + inferred


def run() -> list[Edge]:
    reqs, goals = ingest.load_or_scrape(prefer_live=False)
    with open(config.NODES_JSON, "r", encoding="utf-8") as fh:
        nodes = [Node.from_dict(d) for d in json.load(fh)]
    edges = infer_edges(nodes, goals + reqs)
    with open(config.EDGES_JSON, "w", encoding="utf-8") as fh:
        json.dump([e.to_dict() for e in edges], fh, indent=2)
    return edges


if __name__ == "__main__":
    out = run()
    print(f"Inferred {len(out)} edges -> {config.EDGES_JSON}  [{config.mode()}]")
