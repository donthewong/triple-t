"""M1 — Ingestion & schema (the data-contract owner).

Two jobs:

  1. Pull requirements out of the EIC requirements DB at eic.jlab.org/Requirements
     into one canonical JSON record per requirement.
  2. Normalize the messy realities — typo'd IDs, unfilled template rows,
     duplicates — by *flagging* them rather than dropping them. Those defects
     are the demo material, so we preserve them.

The live scraper is best-effort (the site is a tree of server-rendered HTML
pages with no API). The bundled golden dataset is the reliable path that
guarantees the demo runs with no network. `load_or_scrape()` prefers golden and
can fall back to (or be pointed at) the live site.
"""
from __future__ import annotations

import json
import re
from typing import Iterable

import config
from src.schema import CanonicalRecord

# --------------------------------------------------------------------------- #
# Normalization — the part of M1 that actually finds the warts
# --------------------------------------------------------------------------- #
_TYPO_PATTERNS = [
    r"\bcrequirment\b",
    r"\brequirment\b",
    r"\breqirement\b",
    r"\brequirment[s]?\b",
    r"\bteh\b",
]

# An unfilled template row: a "(Yes or No)" placeholder, a dangling capital
# variable, or naked TBD/TBR text.
_TEMPLATE_PATTERNS = [
    r"\(yes or no\)",
    r"\bfield\s+Y\b",
    r"\bTB[DR]\b",
    r"\bX\s*\(",
    r"\b<[^>]+>\b",            # <placeholder>
]

# Vague, unverifiable quantifiers — the classic requirement "smells".
_VAGUE_TERMS = [
    "sufficiently", "very low", "low enough", "as low as", "adequate",
    "acceptable", "wherever possible", "as needed", "minimum of cost",
    "stated tolerance", "high enough", "reasonably", "appropriate",
    "as required", "good", "robust",
]

# References to external parameter sets that, if unpinned, are silent
# dependencies ("unsafe assumptions").
_EXTERNAL_REF_TERMS = ["master parameter table", "parameter table", "mpt"]


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def flag_record(rec: CanonicalRecord) -> CanonicalRecord:
    """Populate `data_quality_flags` for a single record (idempotent)."""
    flags: set[str] = set(rec.data_quality_flags)
    low = _norm_text(rec.text)

    for pat in _TYPO_PATTERNS:
        if re.search(pat, low):
            flags.add("typo")
            break
    for pat in _TEMPLATE_PATTERNS:
        if re.search(pat, low, flags=re.IGNORECASE):
            flags.add("unfilled_template")
            break
    if any(term in low for term in _VAGUE_TERMS):
        flags.add("vague_language")
    if any(term in low for term in _EXTERNAL_REF_TERMS):
        flags.add("external_reference")
    if rec.tbd:
        flags.add("tbd")

    rec.data_quality_flags = sorted(flags)
    return rec


def normalize_records(records: Iterable[CanonicalRecord]) -> list[CanonicalRecord]:
    """Flag per-record smells and mark exact-duplicate statements across the set."""
    records = [flag_record(r) for r in records]

    seen: dict[str, str] = {}  # normalized text -> first id that used it
    for rec in records:
        key = _norm_text(rec.text)
        if len(key) < 12:  # ignore trivially short / placeholder text
            continue
        if key in seen and seen[key] != rec.id:
            if "duplicate" not in rec.data_quality_flags:
                rec.data_quality_flags = sorted(rec.data_quality_flags + ["duplicate"])
        else:
            seen[key] = rec.id
    return records


# --------------------------------------------------------------------------- #
# Live scraper (best-effort)
# --------------------------------------------------------------------------- #
_ID_RE = re.compile(r"^[A-Z]{1,4}-[A-Z0-9]+", re.IGNORECASE)


def _prefix_of(rid: str) -> str:
    head = rid.split("-", 1)[0].upper()
    return head if head in ("G", "F", "P", "MG", "V", "IF") else head[:1]


def scrape_eic(url: str = config.EIC_REQUIREMENTS_URL, max_pages: int = 40) -> list[CanonicalRecord]:
    """Crawl the EIC requirements tree and parse HTML tables into records.

    Returns [] on any failure — callers fall back to the golden dataset. This is
    intentionally defensive: a jam demo must never crash because a public site
    changed its markup or the network is down.
    """
    try:
        import requests
        from bs4 import BeautifulSoup
        from urllib.parse import urljoin, urlparse
    except Exception:
        return []

    records: list[CanonicalRecord] = []
    seen_ids: set[str] = set()
    base_host = urlparse(url).netloc
    to_visit = [url]
    visited: set[str] = set()

    session = requests.Session()
    session.headers.update({"User-Agent": "TraceGraph/0.1 (AI-Jam prototype)"})

    while to_visit and len(visited) < max_pages:
        page = to_visit.pop(0)
        if page in visited:
            continue
        visited.add(page)
        try:
            resp = session.get(page, timeout=15)
            resp.raise_for_status()
        except Exception:
            continue

        soup = BeautifulSoup(resp.text, "html.parser")

        # Parse any table whose rows start with a requirement-like ID.
        for row in soup.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
            if len(cells) < 2:
                continue
            rid = cells[0].strip()
            if not _ID_RE.match(rid) or rid in seen_ids:
                continue
            # Heuristic column mapping: [id, (wbs?), text, (date?), (status?), (tbd?)]
            text = max(cells[1:], key=len)  # the longest cell is the statement
            wbs = next((c for c in cells[1:] if re.match(r"^[\d.]+$", c)), "")
            status = next((c for c in cells if c in ("Approved", "In Process", "Draft")), "")
            tbd = any(c.strip().lower() in ("tbd", "yes", "true") for c in cells[-2:])
            rec = CanonicalRecord(
                id=rid, type_prefix=_prefix_of(rid), text=text, wbs=wbs,
                status=status, tbd=tbd, source=page,
            )
            records.append(rec)
            seen_ids.add(rid)

        # Follow links that stay on the same host under /Requirements.
        for a in soup.find_all("a", href=True):
            nxt = urljoin(page, a["href"])
            p = urlparse(nxt)
            if p.netloc == base_host and "requirements" in p.path.lower():
                if nxt not in visited:
                    to_visit.append(nxt)

    return normalize_records(records)


# --------------------------------------------------------------------------- #
# Golden dataset I/O
# --------------------------------------------------------------------------- #
def _load_json(path) -> list[CanonicalRecord]:
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as fh:
        return [CanonicalRecord.from_dict(d) for d in json.load(fh)]


def _save_json(path, records: list[CanonicalRecord]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump([r.to_dict() for r in records], fh, indent=2)


def load_requirements() -> list[CanonicalRecord]:
    return _load_json(config.REQUIREMENTS_JSON)


def load_mission_goals() -> list[CanonicalRecord]:
    return _load_json(config.MISSION_GOALS_JSON)


def save_requirements(records: list[CanonicalRecord]) -> None:
    _save_json(config.REQUIREMENTS_JSON, records)


def save_mission_goals(records: list[CanonicalRecord]) -> None:
    _save_json(config.MISSION_GOALS_JSON, records)


def load_or_scrape(
    prefer_live: bool = False, include_custom: bool = True
) -> tuple[list[CanonicalRecord], list[CanonicalRecord]]:
    """Return (requirements, mission_goals).

    If `prefer_live`, attempt a live scrape of the EIC site first and merge any
    rows it finds with the golden set (deduping by id); otherwise just use the
    bundled golden dataset. If `include_custom`, user-authored requirements from
    `data/custom/requirements.json` are merged on top (deduping by id) so they
    flow through the whole pipeline like real rows. Mission-goal-typed custom
    records are routed into the goals list, everything else into requirements.
    """
    reqs = load_requirements()
    goals = load_mission_goals()

    if prefer_live:
        live = scrape_eic()
        if live:
            existing = {r.id for r in reqs}
            reqs = reqs + [r for r in live if r.id not in existing]

    if include_custom:
        from src import custom  # local import avoids a cycle
        existing = {r.id for r in reqs} | {g.id for g in goals}
        for rec in custom.load_custom():
            if rec.id in existing:
                continue
            if rec.type_prefix == "MG":
                goals.append(rec)
            else:
                reqs.append(rec)

    reqs = normalize_records(reqs)
    return reqs, goals
