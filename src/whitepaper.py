"""White-paper knowledge base — the Theory Agent's grounding.

Loads the curated corpus distilled from the EIC White Paper
(`data/whitepaper/knowledge.json`) and exposes small retrieval helpers so the
Theory Agent can, for any requirement or mission goal, find:

  * which physics thrust it serves (what we WANT to build, and why),
  * the capabilities that thrust requires,
  * the instrumentation / materials / limitations of actually implementing it,
  * the baseline EPIC "manual" specs to check the requirement against,
  * real literature references to cite.

Retrieval is deliberately simple (keyword overlap + explicit goal/subsystem
maps) so it runs offline and is fully inspectable — no vector DB, no network.
This is what makes the Theory Agent *grounded* rather than free-associating.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any, Optional

import config

_WORD_RE = re.compile(r"[a-z0-9]+")


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    with open(config.WHITEPAPER_JSON, "r", encoding="utf-8") as fh:
        return json.load(fh)


def thrusts() -> list[dict[str, Any]]:
    return load().get("thrusts", [])


def references() -> list[dict[str, Any]]:
    return load().get("references", [])


def manual() -> dict[str, Any]:
    return load().get("implementation_manual", {})


def thrust_by_id(tid: str) -> Optional[dict[str, Any]]:
    return next((t for t in thrusts() if t["id"] == tid), None)


def thrusts_for_goal(goal_id: str) -> list[dict[str, Any]]:
    """Physics thrusts that explicitly flow down from a mission goal."""
    return [t for t in thrusts() if goal_id in t.get("mission_goals", [])]


# --------------------------------------------------------------------------- #
# Keyword retrieval — the offline "search" over the corpus
# --------------------------------------------------------------------------- #
def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall((text or "").lower()))


def _score(thrust: dict[str, Any], toks: set[str], subsystem: str) -> int:
    score = 0
    for kw in thrust.get("keywords", []):
        kw_toks = _tokens(kw)
        if kw_toks and kw_toks <= toks:           # full keyword phrase present
            score += 3
        elif kw_toks & toks:                       # partial overlap
            score += 1
    # Subsystem token bonus (e.g. "ESR-MAG" hitting an IR/imaging thrust).
    sub = (subsystem or "").upper()
    for s in thrust.get("subsystems", []):
        if sub and (sub in s or s in sub):
            score += 4
    return score


def best_thrust(text: str, subsystem: str = "", goal_hint: str = "") -> Optional[dict[str, Any]]:
    """Return the single most relevant thrust for a piece of requirement text.

    A mission-goal hint (if the requirement traces to one) wins ties — that keeps
    the Theory Agent consistent with the traceability graph.
    """
    if goal_hint:
        for t in thrusts_for_goal(goal_hint):
            return t  # the goal-aligned thrust is authoritative
    toks = _tokens(text)
    ranked = sorted(thrusts(), key=lambda t: _score(t, toks, subsystem), reverse=True)
    if ranked and _score(ranked[0], toks, subsystem) > 0:
        return ranked[0]
    return None


def manual_facts_for(subsystem: str, text: str = "") -> list[str]:
    """Pull the most relevant baseline-EPIC 'manual' facts for a subsystem/text.

    Lets the Theory Agent answer "are we following our manuals?" with the actual
    EPIC baseline numbers.
    """
    sub = (subsystem or "").upper()
    toks = _tokens(f"{subsystem} {text}")
    keymap = {
        "polarimetry": {"pol", "polarization", "polarized", "spin", "snake"},
        "tracking": {"track", "tracker", "vertex", "diag", "bpm", "position", "monitor"},
        "pid": {"pid", "rich", "dirc", "particle", "identification", "kaon"},
        "calorimetry": {"calorimeter", "ecal", "emcal", "energy", "fringe", "field", "mag"},
        "far_forward": {"forward", "roman", "zdc", "b0", "ff", "ir", "mdi", "diffract"},
        "accelerator": {"rf", "luminosity", "cavity", "crab", "cooling", "ecm", "energy"},
    }
    out: list[str] = []
    man = manual()
    for area, keys in keymap.items():
        if area not in man:
            continue
        hit = bool(keys & toks) or any(k.upper() in sub for k in keys if len(k) > 2)
        if hit:
            entry = man[area]
            out.append(f"[{entry.get('manual', area)}] " + "; ".join(entry.get("facts", [])))
    return out[:2]  # keep it focused


def reference_lines() -> list[str]:
    out = []
    for r in references():
        loc = r.get("arxiv") and f"arXiv:{r['arxiv']}" or r.get("doi", "")
        out.append(f"[{r['tag']}] {r['cite']} ({loc})".strip())
    return out


# --------------------------------------------------------------------------- #
# Cross-facility precedent — EXTERNAL traceability (RHIC / LHC / NSLS-II / ...)
# --------------------------------------------------------------------------- #
def cross_facility() -> dict[str, Any]:
    return load().get("cross_facility", {})


def facilities() -> list[dict[str, Any]]:
    return cross_facility().get("facilities", [])


def precedents_for(subsystem: str, text: str = "") -> list[str]:
    """Analogous-facility data/architecture that cross-references this requirement.

    The point: a requirement with no *internal* verification artifact can still be
    *externally* traceable to sibling accelerators (the EIC sits in the RHIC
    tunnel, echoes NSLS-II magnets, inherits LHC IR/crab solutions, follows HERA
    as the only prior ep collider). Returns short precedent strings.
    """
    cf = cross_facility()
    by_sub = cf.get("by_subsystem", {})
    sub = (subsystem or "").upper()
    out: list[str] = []
    # Exact / containment subsystem match: "ESR-MAG" key hits "ESR-MAG-TD",
    # but ESR-RF must NOT pull ESR-MAG precedents.
    for key, items in by_sub.items():
        k = key.upper()
        if sub and (k == sub or k in sub or sub in k):
            out.extend(items)
    # Keyword backstops so even un-mapped subsystems get a precedent.
    toks = _tokens(f"{subsystem} {text}")
    if not out:
        if {"fringe", "field", "magnet", "dipole", "quadrupole", "gradient"} & toks:
            out = by_sub.get("ESR-MAG", [])
        elif {"polarization", "polarized", "spin", "snake"} & toks:
            out = by_sub.get("HSR-POL", []) + by_sub.get("ESR-POL", [])
        elif {"vacuum", "pressure", "beam-gas", "background"} & toks:
            out = by_sub.get("ESR-VAC", [])
        elif {"rf", "voltage", "cavity", "accelerating"} & toks:
            out = by_sub.get("ESR-RF", [])
        elif {"interface", "mdi", "interaction"} & toks:
            out = by_sub.get("IR-MDI", [])
    # De-dup, keep order, cap.
    seen, uniq = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq[:3]


def facility_names_for(subsystem: str, text: str = "") -> list[str]:
    """Short facility tags (RHIC, LHC, NSLS-II) implied by the precedents."""
    precs = " ".join(precedents_for(subsystem, text)).upper()
    return [f["id"] for f in facilities() if f["id"].upper() in precs]


if __name__ == "__main__":
    kb = load()
    print(f"White-paper KB: {len(thrusts())} physics thrusts, "
          f"{len(references())} references, manual areas: {list(manual())}")
    for t in thrusts():
        print(f"  - {t['id']:14} {t['name']}  -> goals {t['mission_goals']}")
