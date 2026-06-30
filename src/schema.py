"""Data contracts shared across all six work-streams.

These three frozen shapes are the only things the work-streams must agree on:

  1. CanonicalRecord  (M1 -> everyone)   one raw requirement / mission goal row
  2. Node             (M2 -> M4)         a typed, attribute-rich graph node
  3. Edge             (M3 -> M4)         a typed, *grounded* trace link
  4. Finding          (M5 -> M6)         one detected gap / defect

Everything is a plain dataclass with `to_dict` / `from_dict` so the artifacts
serialize to the JSON files named in config.py. Keeping these dumb and explicit
means each lane can mock its upstream with a hand-written JSON file and develop
in parallel.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional

# --------------------------------------------------------------------------- #
# Ontology — the fixed vocabulary of node and edge types
# --------------------------------------------------------------------------- #
NODE_TYPES = [
    "MissionGoal",            # physics-level goal (Yellow Report / NAS)
    "GlobalRequirement",      # G-GBL-* facility-wide requirement
    "FunctionalRequirement",  # F-* what a subsystem must do
    "PerformanceRequirement", # P-* a measurable spec
    "Interface",              # a cross-subsystem interface
    "VerificationArtifact",   # a test / analysis / inspection that proves a req
]

EDGE_TYPES = [
    "implements",   # child requirement -> parent (req -> global -> goal)
    "refines",      # a more detailed restatement of a parent
    "verifies",     # verification artifact -> the requirement it proves
    "references",   # -> an external doc / parameter table
    "conflicts_with",
]

# Verification methods (the classic V&V quartet).
VERIFICATION_METHODS = ["Test", "Analysis", "Inspection", "Demonstration"]


# --------------------------------------------------------------------------- #
# 1. Canonical record  (M1 output)
# --------------------------------------------------------------------------- #
@dataclass
class CanonicalRecord:
    """One normalized row scraped from the EIC requirements DB (or a mission goal).

    M1 preserves messy reality on purpose: duplicates, typo'd IDs, and unfilled
    template rows are *flagged*, not dropped — they are the demo material.
    """

    id: str                          # e.g. "P-ESR-MAG-TD:273.01.01" or "MG-POL"
    type_prefix: str                 # "G", "F", "P", "MG", "V", "IF"
    text: str                        # the requirement statement
    wbs: str = ""                    # Work Breakdown Structure code
    status: str = ""                 # "Approved" / "In Process" / ...
    doc_refs: list[str] = field(default_factory=list)  # ["EIC-SEG-RSI-005"]
    tbd: bool = False                # the DB's "TBD" flag
    parent_hint: str = ""            # parent ID stated in the source, if any
    source: str = ""                 # URL / "golden" provenance
    last_updated: str = ""
    data_quality_flags: list[str] = field(default_factory=list)  # M1 normalization notes

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "CanonicalRecord":
        return CanonicalRecord(**d)


# --------------------------------------------------------------------------- #
# 2. Node  (M2 output)
# --------------------------------------------------------------------------- #
@dataclass
class Node:
    """A typed graph node with structured attributes extracted from the text."""

    id: str
    type: str                        # one of NODE_TYPES
    text: str
    wbs: str = ""
    status: str = ""
    subsystem: str = ""              # e.g. "ESR-MAG", "EIS-GUN"
    measurable_criterion: str = ""   # the testable clause, if any
    quantity: str = ""               # physical quantity, e.g. "polarization"
    units: str = ""                  # e.g. "%", "Gauss", "GeV"
    verification_method: str = ""    # inline V&V method if stated
    tbd: bool = False
    verifiable: Optional[bool] = None  # is this requirement testable as written?
    doc_refs: list[str] = field(default_factory=list)
    data_quality_flags: list[str] = field(default_factory=list)
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Node":
        return Node(**d)


# --------------------------------------------------------------------------- #
# 3. Edge  (M3 output)  — every edge is grounded and auditable
# --------------------------------------------------------------------------- #
@dataclass
class Edge:
    """A trace link. Grounding is mandatory: an edge must cite the two IDs it
    connects, carry a confidence score, and a one-line rationale, so a human
    reviewer can accept or reject it. This is what separates a defensible result
    from a hallucinating demo."""

    source: str                      # the "from" node id
    target: str                      # the "to" node id
    type: str                        # one of EDGE_TYPES
    confidence: float = 0.0          # 0..1
    rationale: str = ""              # one-line justification
    method: str = "heuristic"        # "llm" | "heuristic"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Edge":
        return Edge(**d)


# --------------------------------------------------------------------------- #
# 4. Finding  (M5 output)
# --------------------------------------------------------------------------- #
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

FINDING_KINDS = [
    "orphan_requirement",      # requirement with no path up to a mission goal
    "childless_goal",          # mission goal with no requirement implementing it
    "dangling_requirement",    # no verification evidence
    "broken_trace_link",       # references an ID that does not resolve
    "duplicate_requirement",   # same spec stated more than once
    "unverifiable_language",   # vague / not measurable as written
    "unfilled_template",       # placeholder row never completed
    "unsafe_assumption",       # silent dependency on an unpinned external value
    "conflict",                # two requirements in tension
]


@dataclass
class Finding:
    """One detected problem, pointing at specific node IDs and ranked by severity."""

    kind: str                        # one of FINDING_KINDS
    severity: str                    # "high" | "medium" | "low"
    node_ids: list[str]              # the requirement(s) implicated
    message: str                     # human-readable explanation
    detail: str = ""                 # optional supporting evidence
    method: str = "graph"            # "graph" | "llm"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Finding":
        return Finding(**d)

    @property
    def severity_rank(self) -> int:
        return SEVERITY_ORDER.get(self.severity, 3)
