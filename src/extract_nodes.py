"""M2 — Node extraction (LLM).

Turn each raw canonical record into a typed Node with structured attributes:
  * classify the layer (MissionGoal / Global / Functional / Performance /
    Interface / Verification),
  * pull out the measurable criterion, physical quantity, units, subsystem,
  * judge whether the requirement is *verifiable as written*,
  * note any inline verification method.

When a Claude key is present it does this with the model; offline it falls back
to deterministic heuristics so the stage always produces a result.
"""
from __future__ import annotations

import json
import re

import config
from src import ingest
from src.llm import get_llm
from src.schema import CanonicalRecord, Node, NODE_TYPES, VERIFICATION_METHODS

# --------------------------------------------------------------------------- #
# Heuristic helpers (offline path)
# --------------------------------------------------------------------------- #
_PREFIX_TO_TYPE = {
    "MG": "MissionGoal",
    "G": "GlobalRequirement",
    "F": "FunctionalRequirement",
    "P": "PerformanceRequirement",
    "V": "VerificationArtifact",
    "IF": "Interface",
}

# number + unit, e.g. "10 Gauss", "70%", "20 to 140 GeV", "900 mm"
_UNIT = r"(?:%|Gauss|GeV|MeV|keV|eV|mm|cm|m|mrad|mbar|nTorr|Torr|kV|V|MHz|GHz|cm\^-2\s*s\^-1)"
_NUM_UNIT_RE = re.compile(rf"(\d[\d.,eE+\-]*)\s*(?:to\s*\d[\d.,eE+\-]*\s*)?({_UNIT})")
_COMPARATOR_RE = re.compile(
    r"(shall not exceed|at least|no more than|greater than|less than|within|>=|<=|>|<)",
    re.IGNORECASE,
)


def _subsystem(rid: str) -> str:
    """ESR-MAG from 'P-ESR-MAG-TD:273.01.01'; EIS-GUN from 'F-EIS-GUN.01'."""
    body = rid.split("-", 1)[1] if "-" in rid else rid
    tokens = []
    for tok in body.split("-"):
        if ":" in tok or re.match(r"^[\d.]+$", tok) or tok.upper() == "TD":
            break
        tokens.append(tok.split(".")[0])
    return "-".join(tokens).upper()


def _verification_method(text: str) -> str:
    for m in VERIFICATION_METHODS:
        if re.search(rf"\b{m}\b", text, re.IGNORECASE):
            return m
    return ""


def _heuristic_node(rec: CanonicalRecord) -> Node:
    ntype = _PREFIX_TO_TYPE.get(rec.type_prefix, "PerformanceRequirement")
    text = rec.text

    m = _NUM_UNIT_RE.search(text)
    quantity, units, criterion = "", "", ""
    if m:
        units = m.group(2)
        # The clause around the number is the measurable criterion.
        start = max(0, m.start() - 60)
        criterion = text[start:m.end() + 10].strip()

    # Verifiable iff there is a concrete number/unit or a comparator, and the
    # text is not a vague placeholder.
    is_template = "unfilled_template" in rec.data_quality_flags
    is_vague = "vague_language" in rec.data_quality_flags
    has_measure = bool(m) or bool(_COMPARATOR_RE.search(text))
    if ntype in ("MissionGoal", "Interface"):
        verifiable = None
    elif ntype == "VerificationArtifact":
        verifiable = True
    else:
        verifiable = bool(has_measure and not is_template and not (is_vague and not m))

    return Node(
        id=rec.id,
        type=ntype,
        text=rec.text,
        wbs=rec.wbs,
        status=rec.status,
        subsystem=_subsystem(rec.id),
        measurable_criterion=criterion,
        quantity=quantity,
        units=units,
        verification_method=_verification_method(text),
        tbd=rec.tbd,
        verifiable=verifiable,
        doc_refs=list(rec.doc_refs),
        data_quality_flags=list(rec.data_quality_flags),
        source=rec.source,
    )


# --------------------------------------------------------------------------- #
# LLM path
# --------------------------------------------------------------------------- #
_SYSTEM = (
    "You are a systems-engineering analyst for particle-accelerator facilities "
    "(EIC at BNL/JLab). You extract structured attributes from one requirement "
    "statement. Judge 'verifiable' strictly: a requirement is verifiable only if "
    "it states a measurable, testable criterion (a number with units, or an "
    "explicit pass/fail condition). Vague quantifiers like 'sufficiently high', "
    "'very low', 'adequate', 'wherever possible' are NOT verifiable."
)

_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "type": {"type": "string", "enum": NODE_TYPES},
        "subsystem": {"type": "string"},
        "quantity": {"type": "string"},
        "units": {"type": "string"},
        "measurable_criterion": {"type": "string"},
        "verification_method": {"type": "string"},
        "verifiable": {"type": "boolean"},
    },
    "required": [
        "type", "subsystem", "quantity", "units",
        "measurable_criterion", "verification_method", "verifiable",
    ],
}


def _llm_node(rec: CanonicalRecord, llm) -> Node | None:
    prompt = (
        f"Requirement ID: {rec.id}\n"
        f"ID prefix: {rec.type_prefix} (MG=mission goal, G=global, F=functional, "
        f"P=performance, V=verification, IF=interface)\n"
        f"Status: {rec.status or 'unknown'}\n"
        f"Statement: {rec.text}\n\n"
        "Classify the requirement type and extract its attributes. "
        "verification_method must be one of Test/Analysis/Inspection/Demonstration "
        "or empty."
    )
    data = llm.structured(_SYSTEM, prompt, _SCHEMA, max_tokens=1024)
    if not data:
        return None
    base = _heuristic_node(rec)  # fill defaults, then overlay LLM fields
    base.type = data.get("type", base.type)
    base.subsystem = data.get("subsystem") or base.subsystem
    base.quantity = data.get("quantity", base.quantity)
    base.units = data.get("units", base.units)
    base.measurable_criterion = data.get("measurable_criterion", base.measurable_criterion)
    base.verification_method = data.get("verification_method", base.verification_method)
    base.verifiable = data.get("verifiable", base.verifiable)
    return base


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def extract_nodes(records: list[CanonicalRecord]) -> list[Node]:
    llm = get_llm()
    nodes: list[Node] = []
    for rec in records:
        node = _llm_node(rec, llm) if llm.online else None
        nodes.append(node or _heuristic_node(rec))
    return nodes


def run() -> list[Node]:
    """Read M1 output, extract nodes, write nodes.json."""
    reqs, goals = ingest.load_or_scrape(prefer_live=False)
    nodes = extract_nodes(goals + reqs)
    with open(config.NODES_JSON, "w", encoding="utf-8") as fh:
        json.dump([n.to_dict() for n in nodes], fh, indent=2)
    return nodes


if __name__ == "__main__":
    out = run()
    print(f"Extracted {len(out)} nodes -> {config.NODES_JSON}  [{config.mode()}]")
