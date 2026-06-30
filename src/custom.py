"""User-authored requirements — add your own and compare it to the EIC DB.

This is the "bring your own requirement" lane. A custom requirement is just a
`CanonicalRecord` like any scraped row, persisted to its own file
(`data/custom/requirements.json`) so it survives reruns and can be added either
from the Streamlit form or programmatically (e.g. an assistant adding one on
request). `ingest.load_or_scrape` merges these on top of the golden/live set, so
a custom requirement flows through the *entire* pipeline — node extraction, trace
inference, gap analytics and the multi-agent review — exactly like a real one.

It also answers the comparison question: "how does my requirement stack up
against what's already in the database?" — `similar_existing()` ranks the closest
existing requirements by keyword overlap so the UI (or the agents) can show
duplicates, the natural parent, and where it fits.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

import config
from src.schema import CanonicalRecord, NODE_TYPES

# Layer name -> ID prefix (the inverse of extract_nodes._PREFIX_TO_TYPE).
TYPE_TO_PREFIX = {
    "MissionGoal": "MG",
    "GlobalRequirement": "G",
    "FunctionalRequirement": "F",
    "PerformanceRequirement": "P",
    "Interface": "IF",
    "VerificationArtifact": "V",
}
PREFIX_TO_TYPE = {v: k for k, v in TYPE_TO_PREFIX.items()}

_WORD_RE = re.compile(r"[a-z0-9]+")
# Requirement-boilerplate words that carry no discriminating signal.
_STOP = {
    "the", "shall", "a", "an", "and", "or", "of", "to", "at", "in", "for", "be",
    "is", "are", "with", "as", "that", "this", "which", "by", "on", "from", "it",
    "its", "must", "should", "provide", "facility", "system", "requirement",
    "requirements", "eic", "within", "than", "not", "no", "least", "level",
}


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def load_custom() -> list[CanonicalRecord]:
    path = config.CUSTOM_REQUIREMENTS_JSON
    if not path.exists():
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return [CanonicalRecord.from_dict(d) for d in json.load(fh)]
    except Exception:
        return []


def save_custom(records: list[CanonicalRecord]) -> None:
    with open(config.CUSTOM_REQUIREMENTS_JSON, "w", encoding="utf-8") as fh:
        json.dump([r.to_dict() for r in records], fh, indent=2)


def add_custom(record: CanonicalRecord) -> list[CanonicalRecord]:
    """Add (or replace, by id) a custom requirement and persist. Returns the set."""
    records = [r for r in load_custom() if r.id != record.id]
    records.append(record)
    save_custom(records)
    return records


def remove_custom(rid: str) -> list[CanonicalRecord]:
    records = [r for r in load_custom() if r.id != rid]
    save_custom(records)
    return records


def clear_custom() -> None:
    save_custom([])


def custom_ids() -> set[str]:
    return {r.id for r in load_custom()}


# --------------------------------------------------------------------------- #
# Building a record from form / assistant input
# --------------------------------------------------------------------------- #
def make_record(
    rid: str,
    node_type: str,
    text: str,
    parent_hint: str = "",
    status: str = "Proposed (custom)",
    wbs: str = "",
    tbd: bool = False,
    doc_refs: Optional[list[str]] = None,
) -> CanonicalRecord:
    """Build a normalized CanonicalRecord from user input.

    `node_type` may be a NODE_TYPES name (e.g. "PerformanceRequirement") or an ID
    prefix (e.g. "P"). Data-quality flags are populated by the same normalizer the
    scraped rows go through, so a vague custom requirement is flagged just like a
    real one.
    """
    from src import ingest  # local import avoids a cycle

    if node_type in TYPE_TO_PREFIX:
        prefix = TYPE_TO_PREFIX[node_type]
    elif node_type.upper() in PREFIX_TO_TYPE:
        prefix = node_type.upper()
    else:
        prefix = "P"  # default to a performance spec

    rec = CanonicalRecord(
        id=rid.strip(),
        type_prefix=prefix,
        text=" ".join((text or "").split()),
        wbs=wbs,
        status=status,
        doc_refs=list(doc_refs or []),
        tbd=tbd,
        parent_hint=parent_hint.strip(),
        source="custom (user-authored)",
    )
    return ingest.flag_record(rec)


def suggest_id(node_type: str, existing_ids: set[str]) -> str:
    """A clean, unused id for a new custom requirement of the given layer."""
    prefix = TYPE_TO_PREFIX.get(node_type, "P")
    n = 1
    while True:
        rid = f"{prefix}-CUSTOM.{n:02d}"
        if rid not in existing_ids:
            return rid
        n += 1


# --------------------------------------------------------------------------- #
# Comparison against the existing database
# --------------------------------------------------------------------------- #
def _keywords(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall((text or "").lower())
            if len(w) > 2 and w not in _STOP}


def similarity(a: str, b: str) -> float:
    """Jaccard overlap of content keywords (0..1)."""
    ka, kb = _keywords(a), _keywords(b)
    if not ka or not kb:
        return 0.0
    inter = len(ka & kb)
    union = len(ka | kb)
    return inter / union if union else 0.0


def similar_existing(
    text: str, records: list[CanonicalRecord], k: int = 5,
    exclude_ids: Optional[set[str]] = None,
) -> list[dict[str, Any]]:
    """Rank existing requirements by keyword overlap with `text`.

    Returns dicts {id, type, text, score, shared} sorted high-to-low — the
    "compare to what's already in the database" answer.
    """
    exclude = exclude_ids or set()
    target_kw = _keywords(text)
    scored: list[dict[str, Any]] = []
    for r in records:
        if r.id in exclude:
            continue
        score = similarity(text, r.text)
        if score <= 0:
            continue
        shared = sorted(target_kw & _keywords(r.text))
        scored.append({
            "id": r.id,
            "type": PREFIX_TO_TYPE.get(r.type_prefix, r.type_prefix),
            "text": r.text,
            "score": round(score, 3),
            "shared": shared,
        })
    scored.sort(key=lambda d: d["score"], reverse=True)
    return scored[:k]


# Above this Jaccard, two requirements are likely the same spec said twice.
DUPLICATE_THRESHOLD = 0.6
