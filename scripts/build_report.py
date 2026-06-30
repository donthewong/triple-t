"""Generate the comprehensive technical report (PDF).

Where the one-slide deck is the pitch and the executive summary covers data
provenance, this report explains the system in depth: every capability, what it
consumes and produces, and how the capabilities interconnect into one pipeline +
agent organization. Live numbers are pulled from the pipeline.

Run:  python -m scripts.build_report
Output: EIC_TraceGraph_Technical_Report.pdf in the project root.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, HRFlowable, KeepTogether)

import config
from src import ingest, agents, whitepaper, evaluation
from src.pipeline import run_pipeline

INK = colors.HexColor("#111827")
AMBER = colors.HexColor("#B45309")
BLUE = colors.HexColor("#1D4ED8")
PURPLE = colors.HexColor("#7E22CE")
GREEN = colors.HexColor("#15803D")
GREY = colors.HexColor("#6B7280")
LIGHT = colors.HexColor("#F3F4F6")
LINE = colors.HexColor("#D1D5DB")


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("H1", parent=ss["Heading1"], textColor=INK, fontSize=18,
                          spaceAfter=2, leading=21))
    ss.add(ParagraphStyle("Sub", parent=ss["Normal"], textColor=AMBER, fontSize=10, spaceAfter=8))
    ss.add(ParagraphStyle("H2", parent=ss["Heading2"], textColor=BLUE, fontSize=13,
                          spaceBefore=11, spaceAfter=4, leading=15))
    ss.add(ParagraphStyle("H3", parent=ss["Heading3"], textColor=PURPLE, fontSize=10.5,
                          spaceBefore=7, spaceAfter=2, leading=13))
    ss.add(ParagraphStyle("Body", parent=ss["Normal"], textColor=INK, fontSize=9.5,
                          leading=13.5, alignment=TA_LEFT, spaceAfter=5))
    ss.add(ParagraphStyle("Small", parent=ss["Normal"], textColor=GREY, fontSize=8, leading=10.5))
    ss.add(ParagraphStyle("Cell", parent=ss["Normal"], textColor=INK, fontSize=7.8, leading=9.8))
    ss.add(ParagraphStyle("CellH", parent=ss["Normal"], textColor=colors.white, fontSize=7.8,
                          leading=9.8, fontName="Helvetica-Bold"))
    ss.add(ParagraphStyle("Mono", parent=ss["Normal"], textColor=INK, fontSize=8.2,
                          leading=12, fontName="Courier"))
    return ss


def _table(data, col_widths, ss, header_bg=INK):
    rows = [[Paragraph(str(c), ss["CellH" if i == 0 else "Cell"]) for c in row]
            for i, row in enumerate(data)]
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def _bullets(story, ss, items):
    for it in items:
        story.append(Paragraph("&bull;&nbsp; " + it, ss["Body"]))


def build() -> Path:
    res = run_pipeline(enrich=False)
    ev = evaluation.run()
    cov = agents.coverage_report(res.graph)
    facility_pct = round(sum(c.coverage_pct for c in cov) / len(cov)) if cov else 0
    n_findings = len(res.findings)
    kinds = Counter(f.kind for f in res.findings)
    n_thrusts = len(whitepaper.thrusts())
    n_fac = len(whitepaper.facilities())
    summ = res.summary

    ss = _styles()
    S = []

    S.append(Paragraph("EIC TraceGraph &mdash; Technical Report", ss["H1"]))
    S.append(Paragraph(
        "Capabilities and how they interconnect &nbsp;&middot;&nbsp; GENESIS Mission, "
        "Challenge 13 &nbsp;&middot;&nbsp; grounded on the EIC White Paper", ss["Sub"]))
    S.append(HRFlowable(width="100%", thickness=1, color=LINE, spaceAfter=8))

    # ---- Overview ---- #
    S.append(Paragraph("1. Overview", ss["H2"]))
    S.append(Paragraph(
        "TraceGraph turns the EIC requirements database into a reviewed, navigable "
        "<b>knowledge graph</b> and runs a <b>team of LLM agents</b> over it. It has two "
        "halves that interlock: a deterministic <b>pipeline</b> that organizes and "
        "structurally checks the database, and an <b>agent organization</b> that reasons "
        "about each requirement against the physics (the White Paper) and against "
        "<b>sibling accelerators</b> (RHIC, LHC, NSLS-II, HERA, CEBAF). The pipeline "
        "produces the graph the agents reason over; the agents add physics rationale, "
        "external traceability, and validity judgements the pipeline cannot. Everything "
        "runs offline from bundled knowledge bases; a Claude API key swaps in live model "
        "reasoning and web search.", ss["Body"]))

    # ---- Data flow ---- #
    S.append(Paragraph("2. How the pieces connect (data flow)", ss["H2"]))
    S.append(Paragraph(
        "Four <b>frozen data contracts</b> let each capability develop and run "
        "independently while snapping together end to end:", ss["Body"]))
    S.append(Paragraph(
        "CanonicalRecord &rarr; Node &rarr; Edge &rarr; (Graph) &rarr; Finding &amp; Assessment",
        ss["Mono"]))
    _bullets(S, ss, [
        "<b>CanonicalRecord</b> &mdash; one normalized DB row (ingest output); messy "
        "reality is <i>flagged</i>, never dropped.",
        "<b>Node</b> &mdash; a typed, attribute-rich requirement (extraction output).",
        "<b>Edge</b> &mdash; a grounded trace link with a confidence + rationale "
        "(inference output).",
        "<b>Finding</b> &mdash; one structural gap (analytics output); <b>Assessment</b> "
        "&mdash; one agent review with a full dialogue (agents output).",
    ])
    S.append(Paragraph(
        "The <b>graph engine</b> is the integration hub: extraction and inference write "
        "into it, and both the analytics and the agents read from it through the same "
        "query API (orphans, childless goals, parents/children, verifiers, paths to "
        "goal). That single hub is why a structural finding and an agent verdict always "
        "agree on the facts.", ss["Body"]))

    # ---- Capability matrix ---- #
    S.append(Paragraph("3. Capabilities and their interconnections", ss["H2"]))
    S.append(Paragraph(
        "Each capability is a separable unit with explicit inputs and outputs. The table "
        "is the interconnection map &mdash; read &ldquo;consumes&rdquo; / "
        "&ldquo;produces&rdquo; to see the wiring.", ss["Body"]))
    cap_rows = [["Capability (file)", "What it does", "Consumes -> Produces"]]
    caps = [
        ("Ingest &amp; normalize (src/ingest.py)",
         "Loads DB rows; flags typos, unfilled templates, duplicates, vague language, "
         "unpinned external refs. Never drops a defect.",
         "raw DB / golden set -> CanonicalRecord[]"),
        ("Node extraction (src/extract_nodes.py)",
         "Classifies layer (goal/global/functional/performance/interface/verification), "
         "pulls quantity/units/criterion, judges 'verifiable as written'.",
         "CanonicalRecord[] -> Node[]"),
        ("Trace inference (src/infer_edges.py)",
         "Builds implements/refines/verifies edges: explicit parent refs + (online) "
         "LLM-proposed links, each citing two real IDs + confidence.",
         "Node[] + records -> Edge[]"),
        ("Graph engine (src/graph_engine.py)",
         "networkx digraph + query API: paths to goal, orphans, childless goals, "
         "parents/children, verifiers. The hub everyone reads.",
         "Node[] + Edge[] -> TraceGraph"),
        ("Gap analytics (src/analytics.py)",
         "Deterministic structural checks: orphan, childless, dangling, broken link, "
         "duplicate, template, vague, unsafe assumption.",
         "TraceGraph + records -> Finding[]"),
        ("White-Paper KB (src/whitepaper.py)",
         f"{n_thrusts} physics thrusts + EPIC baseline 'manual' facts; keyword/goal "
         "retrieval. Grounds the Theory Agent's physics answers.",
         "knowledge.json -> thrust + manual facts"),
        ("Cross-facility precedent (src/whitepaper.py)",
         f"{n_fac} sibling accelerators mapped by subsystem (RHIC/LHC/NSLS-II/...). "
         "Supplies EXTERNAL traceability.",
         "knowledge.json -> precedent list + facility tags"),
        ("Agent organization (src/agents.py)",
         "Orchestrator routes; verifiable experts (General/Functional/Performance) "
         "question; Theory Agent answers + rationale + precedent; validity + verdict.",
         "TraceGraph + 2 KBs -> Assessment[]"),
        ("LLM client (src/llm.py)",
         "Single Claude integration: schema-structured output, free-text, web search. "
         "Falls back to heuristics offline.",
         "prompt + schema -> JSON / text / web answer"),
        ("Frontend (app.py)",
         "Six views incl. the live agent dialogue, graph with parent/child hover, and "
         "theory-vs-reality coverage.",
         "Assessment[] + TraceGraph -> UI"),
        ("Evaluation (src/evaluation.py)",
         "Injects one known defect at a time into a clean set; scores recall vs a "
         "string baseline.",
         "clean set + injections -> precision/recall"),
    ]
    for r in caps:
        cap_rows.append(list(r))
    S.append(_table(cap_rows, [1.85 * inch, 3.0 * inch, 2.15 * inch], ss))

    # ---- The two knowledge sources ---- #
    S.append(Paragraph("4. The two knowledge sources behind the Theory Agent", ss["H2"]))
    S.append(Paragraph(
        "<b>(a) The White Paper (what we WANT).</b> Distilled into "
        f"{n_thrusts} physics thrusts &mdash; nucleon spin, mass, 3D tomography, gluon "
        "saturation, electroweak/BSM, detector &amp; radiation &mdash; each carrying its "
        "required capabilities, instrumentation, materials, limitations, the EPIC "
        "baseline ('our manuals'), and literature references. A requirement is mapped to "
        "the thrust of the mission goal it traces to (or by keyword overlap).", ss["Body"]))
    S.append(Paragraph(
        "<b>(b) Sibling accelerators (external traceability).</b> A requirement absent "
        "from our database is not necessarily un-traceable. The EIC is built in the RHIC "
        "tunnel and reuses its hadron ring; its magnet field-quality echoes NSLS-II; its "
        "IR fringe-field and crab-crossing problems were solved at the LHC; it succeeds "
        "HERA as the only prior ep collider; its polarized source and SRF follow CEBAF. "
        f"These {n_fac} facilities are mapped by subsystem, so the Theory Agent can cite "
        "<b>global-source + accelerator-architecture precedent</b> as cross-referenceable "
        "(not identical) evidence. <i>Example:</i> the IR magnet fringe-field spec "
        "(P-ESR-MAG-TD:273) has no internal V&amp;V artifact, yet it is externally "
        "traceable to NSLS-II ring-magnet field maps, RHIC IR fringe-field measurements, "
        "and LHC triplet shielding studies.", ss["Body"]))

    # ---- The agent loop ---- #
    S.append(Paragraph("5. The agent dialogue, step by step", ss["H2"]))
    S.append(Paragraph(
        "For one requirement, the orchestrator runs this interconnected exchange "
        "(each step feeds the next):", ss["Body"]))
    _bullets(S, ss, [
        "<b>Route</b> &mdash; orchestrator picks the verifiable expert by layer and "
        "looks up the physics thrust.",
        "<b>Review + questions</b> &mdash; the expert reads graph facts (traceable? "
        "measurable? verified?) and poses implementation questions.",
        "<b>Theory answer</b> &mdash; grounded on the matched thrust + EPIC baseline: the "
        "physics, how to build it, materials/instrumentation, manuals, data sufficiency.",
        "<b>Rationale</b> &mdash; WHY the requirement exists (the failure mode it "
        "prevents) and how the bound makes it checkable.",
        "<b>External sources</b> &mdash; cross-facility precedent that makes it "
        "externally traceable even with no internal artifact.",
        "<b>Literature</b> &mdash; curated White-Paper references (offline) or a live "
        "web/paper search (online).",
        "<b>Validity</b> &mdash; is it logically consistent (grounded vs. questionable) "
        "given its flow-down, measurability, duplicates, and assumptions?",
        "<b>Verdict + actions</b> &mdash; the orchestrator's decision and the concrete "
        "next steps, now aware of external traceability.",
    ])

    # ---- New reasoning layers ---- #
    S.append(Paragraph("6. Three reasoning layers added on top of the graph", ss["H2"]))
    S.append(Paragraph(
        "<b>Internal vs. external traceability.</b> Structural analytics still flags a "
        "requirement with no parent or no V&amp;V (deterministic, kept for the measured "
        "evaluation), but the agent verdict now distinguishes &lsquo;orphaned with no "
        "basis&rsquo; from &lsquo;internally orphaned but externally traceable to "
        "RHIC/LHC/NSLS-II&rsquo; &mdash; a very different action.", ss["Body"]))
    S.append(Paragraph(
        "<b>Rationale.</b> Every requirement gets a stated reason-for-existence derived "
        "from its subsystem failure mode and the physics thrust it serves &mdash; so a "
        "reviewer can judge whether the requirement is pulling its weight.", ss["Body"]))
    S.append(Paragraph(
        "<b>Validity.</b> A logical-consistency check: a requirement is &lsquo;grounded&rsquo; "
        "when it has a physics motivation, a trace (internal or external), and a concrete "
        "non-conflicting bound; otherwise it is flagged &lsquo;questionable&rsquo; with "
        "the specific reasons.", ss["Body"]))

    # ---- Result + LLM usage ---- #
    S.append(Paragraph("7. Result and how LLMs are used", ss["H2"]))
    S.append(Paragraph(
        f"On the demo corpus the system organizes <b>{summ['n_nodes']} nodes</b> and "
        f"<b>{summ['n_edges']} trace links</b>, flags <b>{n_findings} gaps</b> (" +
        ", ".join(f"{k}&times;{v}" for k, v in kinds.most_common()) +
        f"), and shows the database covers only <b>~{facility_pct}%</b> of the "
        f"White-Paper capabilities each goal needs. In a controlled test it recovers "
        f"<b>{int(round(ev['tracegraph']['recall']*100))}%</b> of injected defect types "
        f"(recall {ev['tracegraph']['recall']}) vs. "
        f"<b>{int(round(ev['baseline']['recall']*100))}%</b> for a string baseline.",
        ss["Body"]))
    S.append(Paragraph(
        "<b>Models.</b> The agents are custom orchestration code (no agent framework); "
        "the reasoning model is <b>Claude (default claude-opus-4-8, set by "
        "TRACEGRAPH_MODEL)</b> via the official <font name='Courier'>anthropic</font> "
        "SDK in src/llm.py. Three call types: schema-structured output (extraction, "
        "inference), free-text (Theory answer, verdict), and the server-side "
        "<font name='Courier'>web_search</font> tool (live literature). Offline, every "
        "agent reasons deterministically from the knowledge bases, so the demo always "
        "runs and the structural result is reproducible.", ss["Body"]))

    S.append(Spacer(1, 6))
    S.append(HRFlowable(width="100%", thickness=0.6, color=LINE, spaceAfter=4))
    S.append(Paragraph(
        "Companion docs: EIC_TraceGraph_OneSlide.pptx (pitch), "
        "EIC_TraceGraph_Executive_Summary.pdf (data provenance &amp; coverage vs. the "
        "live DB). Stack: Python &middot; networkx &middot; Claude (Opus 4.8) &middot; "
        "Streamlit &middot; reportlab.", ss["Small"]))

    out = config.ROOT / "EIC_TraceGraph_Technical_Report.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter, leftMargin=0.7 * inch,
                            rightMargin=0.7 * inch, topMargin=0.6 * inch,
                            bottomMargin=0.6 * inch,
                            title="EIC TraceGraph — Technical Report")
    doc.build(S)
    return out


if __name__ == "__main__":
    print(f"Wrote technical report -> {build()}")
