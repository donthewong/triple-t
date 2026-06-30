"""Central configuration for the EIC Requirements Traceability & Gap Analyzer.

Everything that the six work-streams share — paths, the LLM model, and the
offline switch — lives here so there is a single source of truth.
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # python-dotenv not installed yet — fine, env vars still work
    pass

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
GOLDEN_DIR = DATA_DIR / "golden"
WHITEPAPER_DIR = DATA_DIR / "whitepaper"
OUTPUT_DIR = DATA_DIR / "output"
CUSTOM_DIR = DATA_DIR / "custom"

# Canonical artifacts that flow between work-streams (the "data contract" files).
REQUIREMENTS_JSON = GOLDEN_DIR / "requirements.json"      # M1 -> everyone
MISSION_GOALS_JSON = GOLDEN_DIR / "mission_goals.json"    # M1 -> M3
WHITEPAPER_JSON = WHITEPAPER_DIR / "knowledge.json"       # Theory Agent grounding
CUSTOM_REQUIREMENTS_JSON = CUSTOM_DIR / "requirements.json"  # user-authored reqs
NODES_JSON = OUTPUT_DIR / "nodes.json"                    # M2 -> M4
EDGES_JSON = OUTPUT_DIR / "edges.json"                    # M3 -> M4
FINDINGS_JSON = OUTPUT_DIR / "findings.json"              # M5 -> M6
ASSESSMENTS_JSON = OUTPUT_DIR / "assessments.json"        # Agents -> M6
EVAL_JSON = OUTPUT_DIR / "evaluation.json"                # M6

for _d in (GOLDEN_DIR, WHITEPAPER_DIR, OUTPUT_DIR, CUSTOM_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------- #
# Data source
# --------------------------------------------------------------------------- #
EIC_REQUIREMENTS_URL = "https://eic.jlab.org/Requirements/"

# --------------------------------------------------------------------------- #
# LLM
# --------------------------------------------------------------------------- #
# Default to the most capable Claude model. Override with TRACEGRAPH_MODEL.
MODEL = os.environ.get("TRACEGRAPH_MODEL", "claude-opus-4-8")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()

# OFFLINE mode uses deterministic heuristics instead of the API. It is enabled
# automatically when no key is present, or forced with TRACEGRAPH_OFFLINE=1.
OFFLINE = (
    os.environ.get("TRACEGRAPH_OFFLINE", "").strip() in ("1", "true", "True")
    or not ANTHROPIC_API_KEY
)

# When online, let the Theory Agent augment white-paper grounding with a live
# web/literature search (Claude server-side web_search tool). Best-effort: if it
# fails or we're offline, the agent falls back to the curated reference list.
WEB_SEARCH = os.environ.get("TRACEGRAPH_WEB_SEARCH", "1").strip() in ("1", "true", "True")


def mode() -> str:
    return "OFFLINE (heuristics)" if OFFLINE else f"ONLINE (Claude: {MODEL})"
