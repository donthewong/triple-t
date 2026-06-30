"""M4 — Graph engine (the integration hub).

Loads nodes.json + edges.json into a directed graph and exposes the query API
that the gap analytics (M5) and the frontend (M6) call. Everyone integrates
through this object, so the signatures here are the third load-bearing contract
(after the canonical record and the nodes/edges files).

Edge direction convention
    implements / refines :  child  -->  parent      (requirement -> goal)
    verifies             :  artifact --> requirement (the thing it proves)

So "walk up to the mission goal" follows outgoing implements/refines edges, and
"is this requirement verified" asks whether anything points a verifies edge at
it (or at one of its descendants).
"""
from __future__ import annotations

import json

import networkx as nx

import config
from src.schema import Node, Edge

_UP = ("implements", "refines")
_REQ_TYPES = ("GlobalRequirement", "FunctionalRequirement", "PerformanceRequirement")
_LEAF_REQ_TYPES = ("FunctionalRequirement", "PerformanceRequirement")


class TraceGraph:
    def __init__(self) -> None:
        self.g = nx.DiGraph()

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    def add_node(self, node: Node) -> None:
        self.g.add_node(node.id, **node.to_dict())

    def add_edge(self, edge: Edge) -> None:
        # Only connect edges whose endpoints exist (ontology integrity).
        if edge.source in self.g and edge.target in self.g:
            self.g.add_edge(edge.source, edge.target, **edge.to_dict())

    @classmethod
    def build(cls, nodes: list[Node], edges: list[Edge]) -> "TraceGraph":
        tg = cls()
        for n in nodes:
            tg.add_node(n)
        for e in edges:
            tg.add_edge(e)
        return tg

    @classmethod
    def load(cls) -> "TraceGraph":
        with open(config.NODES_JSON, "r", encoding="utf-8") as fh:
            nodes = [Node.from_dict(d) for d in json.load(fh)]
        with open(config.EDGES_JSON, "r", encoding="utf-8") as fh:
            edges = [Edge.from_dict(d) for d in json.load(fh)]
        return cls.build(nodes, edges)

    # ------------------------------------------------------------------ #
    # Basic accessors
    # ------------------------------------------------------------------ #
    def node(self, nid: str) -> dict:
        return self.g.nodes[nid]

    def has(self, nid: str) -> bool:
        return nid in self.g

    def node_ids(self) -> list[str]:
        return list(self.g.nodes)

    def nodes_of_type(self, *types: str) -> list[str]:
        return [n for n, d in self.g.nodes(data=True) if d.get("type") in types]

    def edges(self) -> list[dict]:
        return [{"source": u, "target": v, **d} for u, v, d in self.g.edges(data=True)]

    def _out_up(self, nid: str) -> list[str]:
        return [v for _, v, d in self.g.out_edges(nid, data=True) if d.get("type") in _UP]

    def _children(self, nid: str) -> list[str]:
        """Nodes one level below `nid` (they implement/refine it)."""
        return [u for u, _, d in self.g.in_edges(nid, data=True) if d.get("type") in _UP]

    def children(self, nid: str) -> list[str]:
        """Public: requirements that implement/refine `nid`."""
        return self._children(nid)

    def parents(self, nid: str) -> list[str]:
        """Public: the node(s) `nid` flows up to (implements/refines)."""
        return self._out_up(nid)

    def verifiers(self, nid: str) -> list[str]:
        """Verification artifacts pointing a `verifies` edge at `nid`."""
        return [u for u, _, d in self.g.in_edges(nid, data=True)
                if d.get("type") == "verifies"]

    def is_leaf(self, nid: str) -> bool:
        """No requirement decomposes this one further (nothing implements it)."""
        return not self._children(nid)

    # ------------------------------------------------------------------ #
    # Traceability queries
    # ------------------------------------------------------------------ #
    def goals_reached(self, nid: str) -> list[str]:
        """All mission goals reachable by walking up the flow-down from `nid`."""
        seen, stack, goals = set(), [nid], []
        while stack:
            cur = stack.pop()
            for parent in self._out_up(cur):
                if parent in seen:
                    continue
                seen.add(parent)
                if self.g.nodes[parent].get("type") == "MissionGoal":
                    goals.append(parent)
                stack.append(parent)
        return goals

    def has_path_to_goal(self, nid: str) -> bool:
        if self.g.nodes[nid].get("type") == "MissionGoal":
            return True
        return bool(self.goals_reached(nid))

    def is_directly_verified(self, nid: str) -> bool:
        return any(d.get("type") == "verifies" for _, _, d in self.g.in_edges(nid, data=True))

    def is_verified(self, nid: str) -> bool:
        """Directly verified, or some descendant requirement is verified."""
        seen, stack = set(), [nid]
        while stack:
            cur = stack.pop()
            if self.is_directly_verified(cur):
                return True
            for child in self._children(cur):
                if child not in seen:
                    seen.add(child)
                    stack.append(child)
        return False

    def path_to_goal(self, nid: str) -> list[str]:
        """A representative chain from `nid` up to a mission goal (or [])."""
        goals = set(self.nodes_of_type("MissionGoal"))
        seen = {nid}
        path = [nid]
        cur = nid
        while cur not in goals:
            parents = [p for p in self._out_up(cur) if p not in seen]
            if not parents:
                return [] if cur not in goals else path
            cur = parents[0]
            seen.add(cur)
            path.append(cur)
        return path

    # ------------------------------------------------------------------ #
    # Gap primitives (used by M5)
    # ------------------------------------------------------------------ #
    def orphans(self) -> list[str]:
        """Requirements / interfaces with no path up to any mission goal."""
        out = []
        for nid in self.nodes_of_type(*_REQ_TYPES, "Interface"):
            if not self.has_path_to_goal(nid):
                out.append(nid)
        return out

    def childless_goals(self) -> list[str]:
        return [g for g in self.nodes_of_type("MissionGoal") if not self._children(g)]

    def dangling(self) -> list[str]:
        """Leaf requirements with no verification evidence anywhere below them."""
        return [n for n in self.nodes_of_type(*_LEAF_REQ_TYPES) if not self.is_verified(n)]

    def flagged(self, flag: str) -> list[str]:
        return [n for n, d in self.g.nodes(data=True)
                if flag in (d.get("data_quality_flags") or [])]

    # ------------------------------------------------------------------ #
    # Summary
    # ------------------------------------------------------------------ #
    def summary(self) -> dict:
        from collections import Counter
        types = Counter(d.get("type") for _, d in self.g.nodes(data=True))
        etypes = Counter(d.get("type") for _, _, d in self.g.edges(data=True))
        return {
            "n_nodes": self.g.number_of_nodes(),
            "n_edges": self.g.number_of_edges(),
            "node_types": dict(types),
            "edge_types": dict(etypes),
        }


if __name__ == "__main__":
    tg = TraceGraph.load()
    print("Graph summary:", tg.summary())
    print("Orphans:", tg.orphans())
    print("Childless goals:", tg.childless_goals())
    print("Dangling:", tg.dangling())
