"""Pipeline orchestrator — runs M1 -> M5 end to end and writes every artifact.

The critical path is a straight spine:
    M1 ingest -> M2 extract -> M3 infer -> M4 graph -> M5 analyze
M6 (frontend + eval) hangs off the result of this.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import config
from src import ingest, extract_nodes, infer_edges, analytics
from src.graph_engine import TraceGraph
from src.schema import CanonicalRecord, Node, Edge, Finding


@dataclass
class PipelineResult:
    records: list[CanonicalRecord]
    nodes: list[Node]
    edges: list[Edge]
    findings: list[Finding]
    graph: TraceGraph

    @property
    def summary(self) -> dict:
        return self.graph.summary()


def run_pipeline(prefer_live: bool = False, enrich: bool = True) -> PipelineResult:
    # M1
    reqs, goals = ingest.load_or_scrape(prefer_live=prefer_live)
    records = goals + reqs

    # M2
    nodes = extract_nodes.extract_nodes(records)
    _dump(config.NODES_JSON, [n.to_dict() for n in nodes])

    # M3
    edges = infer_edges.infer_edges(nodes, records)
    _dump(config.EDGES_JSON, [e.to_dict() for e in edges])

    # M4
    graph = TraceGraph.build(nodes, edges)

    # M5
    findings = analytics.analyze(graph, records)
    if enrich:
        findings = analytics.enrich_with_vv(findings, graph)
    _dump(config.FINDINGS_JSON, [f.to_dict() for f in findings])

    return PipelineResult(records, nodes, edges, findings, graph)


def _dump(path, obj) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)


if __name__ == "__main__":
    print(f"Running pipeline [{config.mode()}] ...")
    res = run_pipeline()
    s = res.summary
    print(f"  nodes: {s['n_nodes']}  edges: {s['n_edges']}")
    print(f"  node types: {s['node_types']}")
    print(f"  findings: {len(res.findings)}")
    from collections import Counter
    for kind, c in Counter(f.kind for f in res.findings).most_common():
        print(f"    {c:>2}  {kind}")
