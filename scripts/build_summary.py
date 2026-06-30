"""Generate the executive-summary PDF for the project.

A short (3-4 page) summary: briefly how the code works, but mostly *where every
part of the demo came from* — the provenance of the mission goals, the
requirements list, and the White-Paper knowledge base — how items were
categorized, and an honest map of how our 21-requirement demo slice compares to
the much larger live EIC requirements database at eic.jlab.org/Requirements.

Live numbers (node/finding counts, recall, coverage) are pulled from the
pipeline so the document never goes stale. The structure of the live EIC DB was
read from eic.jlab.org/Requirements on 2025-06 and is summarized in the coverage
table.

Run:  python -m scripts.build_summary
Output: EIC_TraceGraph_Executive_Summary.pdf in the project root.
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, HRFlowable)

import config
from src import ingest, agents
from src.pipeline import run_pipeline

# Palette
INK = colors.HexColor("#111827")
AMBER = colors.HexColor("#B45309")
BLUE = colors.HexColor("#1D4ED8")
PURPLE = colors.HexColor("#7E22CE")
GREY = colors.HexColor("#6B7280")
LIGHT = colors.HexColor("#F3F4F6")
LINE = colors.HexColor("#D1D5DB")


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("H1", parent=ss["Heading1"], textColor=INK, fontSize=17,
                          spaceAfter=2, leading=20))
    ss.add(ParagraphStyle("Sub", parent=ss["Normal"], textColor=AMBER, fontSize=10,
                          spaceAfter=8))
    ss.add(ParagraphStyle("H2", parent=ss["Heading2"], textColor=BLUE, fontSize=12.5,
                          spaceBefore=10, spaceAfter=4))
    ss.add(ParagraphStyle("Body", parent=ss["Normal"], textColor=INK, fontSize=9.5,
                          leading=13.5, alignment=TA_LEFT, spaceAfter=5))
    ss.add(ParagraphStyle("Small", parent=ss["Normal"], textColor=GREY, fontSize=8,
                          leading=10.5))
    ss.add(ParagraphStyle("Cell", parent=ss["Normal"], textColor=INK, fontSize=8,
                          leading=10))
    ss.add(ParagraphStyle("CellH", parent=ss["Normal"], textColor=colors.white,
                          fontSize=8, leading=10, fontName="Helvetica-Bold"))
    return ss


def _table(data, col_widths, ss, header_bg=INK):
    rows = []
    for i, row in enumerate(data):
        style = "CellH" if i == 0 else "Cell"
        rows.append([Paragraph(str(c), ss[style]) for c in row])
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def build() -> Path:
    res = run_pipeline(enrich=False)
    reqs, goals = ingest.load_or_scrape(prefer_live=False)
    from src import evaluation
    ev = evaluation.run()
    cov = agents.coverage_report(res.graph)
    facility_pct = round(sum(c.coverage_pct for c in cov) / len(cov)) if cov else 0
    n_findings = len(res.findings)
    kinds = Counter(f.kind for f in res.findings)

    ss = _styles()
    story = []

    # ---- Header ---- #
    story.append(Paragraph("EIC TraceGraph &mdash; Executive Summary", ss["H1"]))
    story.append(Paragraph(
        "A multi-agent reviewer for the EIC requirements database &nbsp;&middot;&nbsp; "
        "GENESIS Mission, Challenge 13 (Enhancing Particle Accelerators for Discovery)",
        ss["Sub"]))
    story.append(HRFlowable(width="100%", thickness=1, color=LINE, spaceAfter=8))

    # ---- 1. What it is ---- #
    story.append(Paragraph("1. What the project is", ss["H2"]))
    story.append(Paragraph(
        "The EIC requirements database (eic.jlab.org/Requirements) is a large, "
        "still-incomplete engineering catalog. <b>TraceGraph organizes it into a "
        "mission-goal &rarr; requirement &rarr; verification knowledge graph and "
        "reviews it with a small team of LLM agents</b> grounded on the EIC White "
        "Paper. The result is a map of where the flow-down is broken and where the "
        "database has not yet caught up to the physics we actually want to do.",
        ss["Body"]))
    story.append(Paragraph(
        "<b>Agent architecture.</b> One <font color='#B45309'><b>orchestrator</b></font> "
        "delegates to two sub-agents that talk to each other: a "
        "<font color='#1D4ED8'><b>verifiable agent</b></font> (what we <i>have</i> &mdash; "
        "the database) with three reviewer experts (<b>General / Functional / "
        "Performance</b>), and a <font color='#7E22CE'><b>theory agent</b></font> (what "
        "we <i>want</i> &mdash; the White Paper, plus live web/literature search). The "
        "experts read each requirement off the graph and ask the theory agent how it "
        "is actually built, with what materials and instrumentation, whether it follows "
        "the EPIC baseline, and whether the planned data can answer the physics. The "
        "orchestrator writes the verdict.",
        ss["Body"]))

    # ---- 2. How the code works (brief) ---- #
    story.append(Paragraph("2. How the code works (briefly)", ss["H2"]))
    story.append(Paragraph(
        "A short pipeline does the organizing, then the agents reason over it:",
        ss["Body"]))
    for line in [
        "<b>Ingest</b> normalizes each row and <i>flags</i> (never drops) typos, "
        "unfilled templates, duplicates, vague language, and unpinned external "
        "references &mdash; these are the defects to catch.",
        "<b>Extract</b> classifies each requirement's layer and pulls its measurable "
        "criterion / units, judging whether it is verifiable as written.",
        "<b>Infer</b> builds trace links: explicit parent references from the DB, plus "
        "(online) LLM-proposed links &mdash; every link cites the two real IDs, a "
        "confidence, and a one-line rationale.",
        "<b>Graph + analytics</b> (networkx) compute orphans, childless goals, dangling "
        "(unverified) requirements, broken links, and unsafe assumptions.",
        "<b>Agents</b> add the physics review and the theory-vs-reality coverage. "
        "Everything runs offline from a bundled knowledge base; a Claude key swaps in "
        "live model reasoning and web search.",
    ]:
        story.append(Paragraph("&bull; " + line, ss["Body"]))

    # ---- 3. Provenance ---- #
    story.append(Paragraph("3. Where every part came from (data provenance)", ss["H2"]))
    story.append(Paragraph(
        "<b>Mission goals (5).</b> The top-level physics goals are taken from the EIC "
        "science case in the <b>NAS report</b> and the <b>EIC Yellow Report / White "
        "Paper</b> &mdash; highly polarized beams (&ge;70%), high luminosity "
        "(10<super>33</super>&ndash;10<super>34</super>), variable center-of-mass energy "
        "(20&ndash;140 GeV), large-acceptance / far-forward detection, and radiation "
        "tolerance. They live in <font name='Courier'>data/golden/mission_goals.json</font>.",
        ss["Body"]))
    story.append(Paragraph(
        "<b>Requirements (21).</b> The requirements list is a <b>curated, hand-authored "
        "corpus</b> (built by <font name='Courier'>scripts/build_golden_data.py</font>), "
        "modeled closely on the live EIC database: the same ID schemes "
        "(<font name='Courier'>G-GBL-*, F-*, P-ESR-MAG-TD:*</font>), WBS codes, and "
        "statuses (&ldquo;In Process&rdquo; / &ldquo;Approved&rdquo;). It deliberately "
        "reproduces the database's <b>real, visible defects</b> (a duplicated "
        "<font name='Courier'>P-ESR-MAG-TD:273</font>, an unfilled "
        "&ldquo;&hellip; field Y (Yes or No)&rdquo; template, a "
        "<font name='Courier'>crequirment</font> typo, vague "
        "&ldquo;very low level / wherever possible&rdquo; language, and Master-Parameter-"
        "Table dependencies) so the analyzer has something to find. <b>It is not a live "
        "scrape:</b> the portal is server-rendered HTML with no API, so a best-effort "
        "scraper exists in <font name='Courier'>src/ingest.py</font> but is off by "
        "default; the bundled corpus is what guarantees the demo runs.",
        ss["Body"]))
    story.append(Paragraph(
        "<b>White-Paper knowledge base.</b> The theory agent's grounding "
        "(<font name='Courier'>data/whitepaper/knowledge.json</font>) is distilled from "
        "<i>White Paper on the Electron-Ion Collider in Preparation for the NSAC Long "
        "Range Plan</i> (EIC User Group, Jan 2023): six physics thrusts (nucleon spin, "
        "mass, 3D tomography, gluon saturation, electroweak/BSM, detector &amp; "
        "radiation), each with its required capabilities, instrumentation, materials, "
        "limitations, and real literature references.",
        ss["Body"]))

    # Our requirement set, grouped
    by_layer = defaultdict(list)
    layer_name = {"G": "Global (G-GBL-*)", "F": "Functional (F-*)",
                  "P": "Performance (P-*)", "IF": "Interface (IF-*)",
                  "V": "Verification (V-*)"}
    for r in reqs:
        by_layer[r.type_prefix].append(r.id)
    rows = [["Layer", "Count", "Example IDs in the demo"]]
    for pref in ("G", "F", "P", "IF", "V"):
        ids = by_layer.get(pref, [])
        if ids:
            rows.append([layer_name.get(pref, pref), str(len(ids)),
                         ", ".join(ids[:4]) + (" &hellip;" if len(ids) > 4 else "")])
    rows.append(["Mission goals (MG-*)", str(len(goals)),
                 ", ".join(g.id for g in goals)])
    story.append(Spacer(1, 3))
    story.append(_table(rows, [1.7 * inch, 0.6 * inch, 4.2 * inch], ss))

    # ---- 4. Categorization ---- #
    story.append(Paragraph("4. How everything was categorized", ss["H2"]))
    for line in [
        "<b>Node type</b> comes from the ID prefix: MG&rarr;MissionGoal, "
        "G&rarr;GlobalRequirement, F&rarr;FunctionalRequirement, "
        "P&rarr;PerformanceRequirement, IF&rarr;Interface, V&rarr;VerificationArtifact.",
        "<b>Agent owner</b> follows the layer: General expert reviews goals/globals, "
        "Functional expert reviews functional/interface, Performance expert reviews "
        "performance/verification.",
        "<b>Subsystem</b> is parsed from the ID body (e.g. "
        "<font name='Courier'>P-ESR-MAG-TD:273</font> &rarr; ESR-MAG); "
        "<b>verifiability</b> is judged from the text (a number+units or explicit "
        "pass/fail = verifiable; vague quantifiers = not).",
        "<b>Physics thrust</b> is mapped by the theory agent: a requirement is matched "
        "to the White-Paper thrust of the mission goal it traces to (or by keyword "
        "overlap if it is an orphan).",
        "<b>Trace edges</b> are either explicit (a parent ID stated in the DB) or "
        "LLM-inferred (constrained to real IDs, with a confidence) &mdash; a stated "
        "parent that does not resolve is reported as a broken link, not silently fixed.",
    ]:
        story.append(Paragraph("&bull; " + line, ss["Body"]))

    # ---- 5. Coverage vs. the live DB ---- #
    story.append(Paragraph(
        "5. What the live EIC database has that this demo does not", ss["H2"]))
    story.append(Paragraph(
        "Read directly from <b>eic.jlab.org/Requirements</b>, the live catalog is far "
        "larger than our slice. Its <b>Global</b> system alone lists <b>~182 "
        "requirements across 24 areas</b> &mdash; including <b>68 environmental</b> and "
        "<b>~50 safety / compliance</b> requirements &mdash; <i>before</i> the "
        "Electron-Injector (EIS) and Electron-Storage-Ring (ESR) subsystem trees, each "
        "of which expands into magnets, power supplies, vacuum, instrumentation, "
        "controls and RF with many parameter rows. Our demo intentionally models a "
        "<b>21-requirement representative slice</b> that (a) spans the physics-driven "
        "flow-down and (b) reproduces the real data-quality defects. The table below "
        "shows what is sampled vs. left out.",
        ss["Body"]))

    crows = [["Live EIC DB area (eic.jlab.org/Requirements)", "~Count", "In demo?", "Note"]]
    cdata = [
        ("Global: GBL-BEAMPOL (beam polarization)", "7", "Yes", "sampled (G-GBL-BEAMPOL.04)"),
        ("Global: GBL-LUMI (luminosity)", "7", "Yes", "sampled (G-GBL-LUMI.01)"),
        ("Global: GBL-CENMASSENG (CoM energy)", "8", "Yes", "sampled as G-GBL-ECM.01"),
        ("Global: GBL-BACKGRDS (backgrounds)", "4", "Yes", "sampled (G-GBL-BACKGRDS.01)"),
        ("Global: GBL-DETACCEPT (detector acceptance)", "7", "Partial", "via IR / MDI interface node"),
        ("Global: GBL-OPEREFF / EFFICIENCY_REDUNDANCY", "11", "Partial", "reliability & tech reqs"),
        ("Global: GBL-BUNCHPARAMS / IONSPEC / INTEGRAT / UPGRADES", "20", "No", "not modeled"),
        ("Global: GBL-ENVIRON (environmental)", "68", "No", "regulatory checklist, out of scope"),
        ("Global: GBL-SAFETY_* (12 sub-areas)", "~50", "No", "safety/compliance, out of scope"),
        ("Electron Injector System: EIS-GUN", "&mdash;", "Yes", "sampled (F-EIS-GUN.01)"),
        ("EIS: RCS / HETL / METL / LINAC / MPS trees", "many", "No", "magnets, PS, vacuum, RF, controls"),
        ("Electron Storage Ring: ESR-MAG-TD:273 (long dipoles)", "many", "Yes", "sampled (P-ESR-MAG-TD:273.*)"),
        ("ESR: MAG-TD:89, QN:80, Q:50/60/80 (other magnets)", "many", "No", "not modeled"),
        ("ESR: VAC / RF / DIAG components", "many", "Partial", "one representative req each"),
        ("Hadron Storage Ring (HSR) & EPIC detector", "&mdash;", "Partial", "one HSR polarization req (illustrative)"),
    ]
    for r in cdata:
        crows.append(list(r))
    story.append(Spacer(1, 3))
    story.append(_table(crows, [3.0 * inch, 0.6 * inch, 0.7 * inch, 2.2 * inch], ss))
    story.append(Paragraph(
        "The environmental and safety/compliance requirements (~118 of the 182 Global "
        "rows) are deliberately out of scope: they are regulatory checklists rather than "
        "physics flow-down. The same tool would apply to them, but they are not where "
        "traceability-to-physics analysis adds value. <b>Takeaway:</b> the demo is a "
        "faithful, defect-accurate <i>sample</i>; scaling to the full catalog is an "
        "ingestion exercise (point the scraper at the live tree), not an architecture "
        "change.",
        ss["Body"]))

    # ---- 6. Result ---- #
    story.append(Paragraph("6. Result (measured)", ss["H2"]))
    story.append(Paragraph(
        f"On the demo corpus the analyzer organizes <b>{res.summary['n_nodes']} nodes</b> "
        f"and <b>{res.summary['n_edges']} trace links</b> and flags <b>{n_findings} "
        f"gaps</b> (" + ", ".join(f"{k}&times;{v}" for k, v in kinds.most_common()) +
        f"). In a controlled test that injects one known defect at a time into a clean "
        f"set, it recovers <b>{int(round(ev['tracegraph']['recall']*100))}%</b> of "
        f"defect types (recall {ev['tracegraph']['recall']}) versus "
        f"<b>{int(round(ev['baseline']['recall']*100))}%</b> for a string-matching "
        f"baseline. The theory-vs-reality view shows the corpus covers only "
        f"<b>~{facility_pct}%</b> of the White-Paper capabilities each mission goal "
        f"needs &mdash; a concrete map of what is left to specify.",
        ss["Body"]))

    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=0.6, color=LINE, spaceAfter=4))
    story.append(Paragraph(
        "Stack: Python &middot; networkx &middot; Claude (Opus 4.8) &middot; Streamlit. "
        "Live DB structure read from eic.jlab.org/Requirements. Physics grounding: EIC "
        "White Paper (NSAC Long Range Plan, EIC User Group, Jan 2023).",
        ss["Small"]))

    out = config.ROOT / "EIC_TraceGraph_Executive_Summary.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter,
                            leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                            topMargin=0.6 * inch, bottomMargin=0.6 * inch,
                            title="EIC TraceGraph — Executive Summary")
    doc.build(story)
    return out


if __name__ == "__main__":
    path = build()
    print(f"Wrote executive summary -> {path}")
