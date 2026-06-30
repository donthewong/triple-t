"""Generate the plain-language explainer (PDF) — "explain it like I'm 5,
but with enough detail to turn around and explain it to experts."

This is the long-form companion to the one-slide deck and the technical report.
Where the technical report is dense and assumes systems-engineering vocabulary,
this document builds every idea from zero: what the machine is, what a
"requirement" is, why a messy database is dangerous, and how TraceGraph turns
that mess into a reviewed family tree that a team of AI agents argues over.

It is deliberately long (target 8-10 pages). Live numbers are pulled from the
pipeline so the prose can never drift from what the code actually produces.

Run:  python -m scripts.build_explainer
Output: EIC_TraceGraph_Explained.pdf in the project root.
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
                                TableStyle, HRFlowable, ListFlowable, ListItem)

import config
from src import agents, whitepaper, evaluation
from src.pipeline import run_pipeline

INK = colors.HexColor("#111827")
AMBER = colors.HexColor("#B45309")
BLUE = colors.HexColor("#1D4ED8")
PURPLE = colors.HexColor("#7E22CE")
GREEN = colors.HexColor("#15803D")
GREY = colors.HexColor("#6B7280")
LIGHT = colors.HexColor("#F3F4F6")
TINT = colors.HexColor("#EFF6FF")
LINE = colors.HexColor("#D1D5DB")


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("H1", parent=ss["Heading1"], textColor=INK, fontSize=20,
                          spaceAfter=2, leading=23))
    ss.add(ParagraphStyle("Sub", parent=ss["Normal"], textColor=AMBER, fontSize=10.5,
                          spaceAfter=8, leading=14))
    ss.add(ParagraphStyle("H2", parent=ss["Heading2"], textColor=BLUE, fontSize=14,
                          spaceBefore=13, spaceAfter=4, leading=16))
    ss.add(ParagraphStyle("H3", parent=ss["Heading3"], textColor=PURPLE, fontSize=11,
                          spaceBefore=8, spaceAfter=2, leading=13))
    ss.add(ParagraphStyle("Body", parent=ss["Normal"], textColor=INK, fontSize=10,
                          leading=14.5, alignment=TA_LEFT, spaceAfter=6))
    ss.add(ParagraphStyle("Lead", parent=ss["Normal"], textColor=INK, fontSize=10.5,
                          leading=15, alignment=TA_LEFT, spaceAfter=6))
    ss.add(ParagraphStyle("Eli5", parent=ss["Normal"], textColor=GREEN, fontSize=10,
                          leading=14, alignment=TA_LEFT, spaceAfter=6,
                          leftIndent=8, borderColor=GREEN, borderWidth=0,
                          fontName="Helvetica-Oblique"))
    ss.add(ParagraphStyle("Small", parent=ss["Normal"], textColor=GREY, fontSize=8.5,
                          leading=11))
    ss.add(ParagraphStyle("Cell", parent=ss["Normal"], textColor=INK, fontSize=8.4,
                          leading=11))
    ss.add(ParagraphStyle("CellH", parent=ss["Normal"], textColor=colors.white,
                          fontSize=8.4, leading=11, fontName="Helvetica-Bold"))
    ss.add(ParagraphStyle("Mono", parent=ss["Normal"], textColor=INK, fontSize=9,
                          leading=13, fontName="Courier"))
    return ss


def _callout(text, ss, bg=TINT, bar=BLUE):
    """A tinted box used for 'In plain words' / key-idea asides."""
    p = Paragraph(text, ss["Body"])
    t = Table([[p]], colWidths=[7.0 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), 3, bar),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def _bullets(ss, items, color=INK):
    flow = ListFlowable(
        [ListItem(Paragraph(it, ss["Body"]), leftIndent=14, value="•")
         for it in items],
        bulletType="bullet", start="•", leftIndent=14,
    )
    return flow


def _table(data, col_widths, ss, header_bg=INK):
    rows = [[Paragraph(str(c), ss["CellH" if i == 0 else "Cell"]) for c in row]
            for i, row in enumerate(data)]
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def build() -> Path:
    # ---- live numbers (identical online or offline) ---------------------- #
    res = run_pipeline(enrich=False)
    ev = evaluation.run()
    cov = agents.coverage_report(res.graph)
    facility_pct = round(sum(c.coverage_pct for c in cov) / len(cov)) if cov else 0
    n_findings = len(res.findings)
    kinds = Counter(f.kind for f in res.findings)
    n_thrusts = len(whitepaper.thrusts())
    n_fac = len(whitepaper.facilities())
    s = res.summary
    tg_recall = int(round(ev["tracegraph"]["recall"] * 100))
    base_recall = int(round(ev["baseline"]["recall"] * 100))

    ss = _styles()
    S = []

    # ====================================================================== #
    # TITLE
    # ====================================================================== #
    S.append(Paragraph("EIC TraceGraph, Explained From Scratch", ss["H1"]))
    S.append(Paragraph(
        "Start at zero, end able to brief an expert &nbsp;&middot;&nbsp; GENESIS "
        "Mission, Challenge 13 &mdash; Enhancing Particle Accelerators for Discovery",
        ss["Sub"]))
    S.append(HRFlowable(width="100%", thickness=1, color=LINE, spaceAfter=8))
    S.append(Paragraph(
        "This document explains the whole project in plain language. Every section "
        "has two layers: a green <i>In plain words</i> line you could read to a "
        "curious 10-year-old, and the surrounding paragraphs that give an engineer "
        "or physicist the precise version. Read it top to bottom and you will be able "
        "to explain TraceGraph &mdash; what it is, why it exists, and exactly how it "
        "works &mdash; to anyone in the room.", ss["Lead"]))

    # ====================================================================== #
    # 1. THE 30-SECOND VERSION
    # ====================================================================== #
    S.append(Paragraph("1. The whole thing in 30 seconds", ss["H2"]))
    S.append(Paragraph(
        "The Electron-Ion Collider (EIC) is a giant new physics machine being built "
        "at Brookhaven National Laboratory. Before you build a machine that big, you "
        "write down thousands of <b>requirements</b> &mdash; precise statements of "
        "what every part must do. Those requirements live in an online database. The "
        "problem: a database is just a long flat list. It does not tell you whether "
        "the list is <b>complete</b>, whether every promise is actually <b>checked</b>, "
        "or whether two entries quietly <b>contradict</b> each other. Miss one of "
        "those and you find out years later, in steel and cryogenics, when it is "
        "expensive to fix.", ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> A particle collider needs a giant to-do list. Our tool "
        "reads the to-do list, draws it as a family tree so you can see what connects "
        "to what, circles every item that is missing, untested, or contradictory, and "
        "then puts a team of AI “experts” around the table to argue about "
        "whether each item is actually a good idea.", ss, bg=colors.HexColor("#ECFDF5"),
        bar=GREEN))
    S.append(Paragraph(
        f"On the demo data set, TraceGraph organizes <b>{s['n_nodes']} requirements</b> "
        f"into a tree with <b>{s['n_edges']} trace links</b>, automatically flags "
        f"<b>{n_findings} problems</b> across eight categories, and shows that the "
        f"database currently covers only about <b>{facility_pct}%</b> of the physics "
        f"capabilities the mission actually needs. In a controlled test it catches "
        f"<b>{tg_recall}%</b> of planted defects versus <b>{base_recall}%</b> for an "
        f"ordinary keyword search.", ss["Body"]))

    # ====================================================================== #
    # 2. WHAT IS THE EIC
    # ====================================================================== #
    S.append(Paragraph("2. What is the EIC, and why does it need a to-do list?", ss["H2"]))
    S.append(Paragraph(
        "Almost all the visible mass in the universe &mdash; you, the planet, the stars "
        "&mdash; is made of protons and neutrons, and those are made of quarks held "
        "together by gluons. Strangely, the quarks themselves weigh almost nothing; "
        "nearly all of a proton's mass and all of its <i>spin</i> come from the "
        "violent, glue-filled interior. We do not actually understand how that "
        "interior works. The EIC is a machine built to look inside: it smashes "
        "high-energy electrons into protons and heavier ions to make a 3-D map of the "
        "quarks and gluons. It is, in effect, the world's most powerful microscope for "
        "the strong force.", ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> Everything around you is mostly made of tiny things "
        "called quarks and “glue.” We barely understand the glue. The EIC is "
        "a 2.4-mile-long microscope that lets us finally watch it.", ss,
        bg=colors.HexColor("#ECFDF5"), bar=GREEN))
    S.append(Paragraph(
        "A machine this ambitious is built by hundreds of people across many labs over "
        "many years. They cannot all keep the design in their heads. So they write it "
        "down as a hierarchy of requirements, and that written hierarchy <i>is</i> the "
        "design contract: if it is wrong or incomplete, the steel that gets built is "
        "wrong or incomplete too.", ss["Body"]))

    # ====================================================================== #
    # 3. WHAT IS A REQUIREMENT
    # ====================================================================== #
    S.append(Paragraph("3. What is a “requirement,” really?", ss["H2"]))
    S.append(Paragraph(
        "A requirement is a single, testable promise about the machine. Good ones are "
        "specific and measurable, e.g. <i>“the electron beam polarization shall be "
        "at least 70%.”</i> Requirements come in layers, like a family tree:",
        ss["Body"]))
    S.append(_bullets(ss, [
        "<b>Mission goals</b> &mdash; the physics we came to do (“measure the "
        "proton's spin”). The top of the tree.",
        "<b>Global requirements</b> &mdash; what the whole facility must do to make a "
        "goal possible (“deliver polarized electron beams”).",
        "<b>Functional &amp; performance requirements</b> &mdash; what a specific "
        "subsystem must do, and how well, with numbers and units.",
        "<b>Interfaces</b> &mdash; promises about where two subsystems meet (the place "
        "the accelerator hands off to the detector).",
        "<b>Verification artifacts</b> &mdash; the evidence (a test, a simulation, a "
        "measurement) that proves a requirement was actually met.",
    ]))
    S.append(_callout(
        "<b>In plain words:</b> A requirement is one promise the machine has to keep, "
        "like “the beam must be at least 70% lined up.” Big promises at the "
        "top (“study the proton”) break down into smaller promises "
        "underneath, and at the very bottom there should be a receipt proving each "
        "promise was kept.", ss, bg=colors.HexColor("#ECFDF5"), bar=GREEN))
    S.append(Paragraph(
        "The crucial word is <b>traceability</b>: every low-level promise should trace "
        "<i>upward</i> to a goal that needs it, and every goal should trace "
        "<i>downward</i> to the promises that deliver it and the receipts that prove "
        "it. When that chain is unbroken, the project can prove it is building the "
        "right machine. When it has holes, nobody can.", ss["Body"]))

    # ====================================================================== #
    # 4. THE PROBLEM
    # ====================================================================== #
    S.append(Paragraph("4. The problem: a list is not a tree", ss["H2"]))
    S.append(Paragraph(
        "The real EIC requirements live at eic.jlab.org as ordinary web pages &mdash; a "
        "flat, server-rendered list with no programming interface to query it. Read it "
        "as a human and it looks fine. But a flat list hides exactly the failures that "
        "matter, because those failures are about <i>relationships between entries</i>, "
        "not the entries themselves:", ss["Body"]))
    S.append(_table([
        ["What can silently go wrong", "Why it is dangerous"],
        ["An <b>orphan</b>: a requirement that traces to no goal",
         "You are spending money and risk on something nothing actually needs."],
        ["A <b>childless goal</b>: a mission goal with nothing under it",
         "You promised the science but never wrote the engineering to deliver it."],
        ["A <b>dangling</b> requirement: no verification evidence",
         "A promise nobody ever plans to check &mdash; it can quietly be false."],
        ["A <b>broken trace link</b>: it points to an ID that doesn't exist",
         "The family tree is cut; reviewers think coverage exists when it doesn't."],
        ["A <b>duplicate</b>: the same promise written twice, slightly differently",
         "Two specs drift apart; two teams build to two different numbers."],
        ["An <b>unfilled template</b>: leftover “TBD / &lt;insert&gt;” text",
         "A placeholder masquerading as a finished, approved requirement."],
        ["<b>Vague language</b>: “adequate,” “as needed,” "
         "“minimal”",
         "Not measurable, so it can never truly be passed or failed."],
        ["An <b>unsafe assumption</b>: depends on an unpinned external number",
         "Someone else changes that number; your requirement silently becomes wrong."],
    ], [2.7 * inch, 4.3 * inch], ss))
    S.append(_callout(
        "<b>In plain words:</b> If your to-do list is just one long column, you can't "
        "see that item #19 was never connected to any real goal, that #7 has no way to "
        "be checked, or that #12 and #44 are secretly the same thing fighting each "
        "other. Those gaps between items are invisible in a list and obvious in a tree.",
        ss, bg=colors.HexColor("#ECFDF5"), bar=GREEN))

    # ====================================================================== #
    # 5. THE IDEA
    # ====================================================================== #
    S.append(Paragraph("5. The idea: two halves that snap together", ss["H2"]))
    S.append(Paragraph(
        "TraceGraph answers two different questions, and it takes two different kinds "
        "of machinery to answer them honestly.", ss["Body"]))
    S.append(Paragraph(
        "<b>Question A &mdash; “Is what we HAVE well organized?”</b> This is a "
        "structural, checkable question. It is answered by a deterministic "
        "<b>pipeline</b>: code that rebuilds the family tree and runs fixed rules over "
        "it. Deterministic means it gives the same answer every time and never makes "
        "anything up &mdash; essential when the output is a defect list people will act "
        "on.", ss["Body"]))
    S.append(Paragraph(
        "<b>Question B &mdash; “Is what we have what we actually WANT?”</b> "
        "This is a judgement question &mdash; about physics, about whether a number is "
        "wise, about whether the database is even asking for the right things. It is "
        "answered by an <b>organization of AI agents</b> that reason over the tree, "
        "grounded in the EIC science case and in how sister accelerators solved the "
        "same problems.", ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> One half is a careful robot librarian that re-files the "
        "to-do list into a tidy tree and circles everything broken &mdash; it never "
        "guesses. The other half is a panel of AI experts that looks at the tidy tree "
        "and argues about whether the plan is actually any good. The librarian builds "
        "the tree the experts argue over.", ss, bg=colors.HexColor("#ECFDF5"),
        bar=GREEN))

    # ====================================================================== #
    # 6. THE PIPELINE STEP BY STEP
    # ====================================================================== #
    S.append(Paragraph("6. Half one: the robot librarian (the pipeline)", ss["H2"]))
    S.append(Paragraph(
        "The pipeline is a straight assembly line. Each station takes the previous "
        "station's output and adds one thing, so the data only ever moves forward. The "
        "hand-offs are <b>frozen data contracts</b> &mdash; fixed shapes &mdash; which "
        "is why each piece could be built and tested on its own:", ss["Body"]))
    S.append(Paragraph(
        "raw web pages &rarr; CanonicalRecord &rarr; Node &rarr; Edge &rarr; Graph "
        "&rarr; Finding", ss["Mono"]))

    S.append(Paragraph("6a. Ingest &amp; normalize &mdash; tidy without lying", ss["H3"]))
    S.append(Paragraph(
        "The first station reads the requirements (from a saved copy of the real "
        "database, or live) and cleans each row into one standard shape, a "
        "<i>CanonicalRecord</i>. The golden rule here is <b>flag, never drop</b>: if a "
        "row has a typo, a leftover template, or a vague word, the cleaner does not fix "
        "it or delete it &mdash; it attaches a flag and keeps the mess, because the "
        "mess is exactly the evidence the rest of the system is hunting for.", ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> Like copying everyone's messy notes onto identical "
        "index cards &mdash; but instead of secretly correcting their spelling, you put "
        "a sticky note on each mistake so you can find it again later.", ss,
        bg=colors.HexColor("#ECFDF5"), bar=GREEN))

    S.append(Paragraph("6b. Extract nodes &mdash; figure out what each card IS", ss["H3"]))
    S.append(Paragraph(
        "The second station reads each card and decides what kind of requirement it is "
        "(goal? performance? interface? verification?), and pulls out the measurable "
        "core: the quantity, the number, the units, the pass/fail criterion. It also "
        "judges whether the requirement is even <b>verifiable as written</b> &mdash; if "
        "the only content is “adequate cooling,” there is no number to ever "
        "test. The result is a typed, attribute-rich <i>Node</i>. Offline, this is done "
        "with robust text heuristics; online, Claude does the same classification with "
        "a strict JSON schema so the output is always machine-readable.", ss["Body"]))

    S.append(Paragraph("6c. Infer edges &mdash; reconnect the family tree", ss["H3"]))
    S.append(Paragraph(
        "The third station draws the <b>links</b>: which requirement <i>implements</i> "
        "which goal, which one <i>refines</i> a parent, which verification "
        "<i>verifies</i> a requirement. Some links are stated explicitly in the data "
        "(“parent: MG-2”). Others have to be inferred from meaning. Every "
        "edge it draws must cite two real IDs and carries a <b>confidence</b> and a "
        "one-line reason &mdash; the tool never invents a connection it cannot point at.",
        ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> This is the station that actually turns the list into a "
        "tree &mdash; it draws the lines connecting each small promise up to the big "
        "promise it serves, and writes a little note next to each line saying why it's "
        "there.", ss, bg=colors.HexColor("#ECFDF5"), bar=GREEN))

    S.append(Paragraph("6d. Graph engine &mdash; the shared map everyone reads", ss["H3"]))
    S.append(Paragraph(
        "The nodes and edges are loaded into a real graph (using the networkx library) "
        "with a query interface: <i>what are this node's parents? its children? does it "
        "reach a goal? what verifies it? which goals have nothing under them?</i> This "
        "graph is the single hub. Both the rule-checker and the AI agents read the same "
        "map through the same questions &mdash; which is why a structural finding and an "
        "agent's verdict can never disagree about the basic facts.", ss["Body"]))

    S.append(Paragraph("6e. Gap analytics &mdash; circle everything broken", ss["H3"]))
    S.append(Paragraph(
        "The last station walks the graph and applies fixed rules to produce a list of "
        "<i>Findings</i> &mdash; one per problem &mdash; in the eight categories from "
        "Section 4. Because the rules are deterministic, this list is reproducible and "
        f"defensible. On the demo data it produces <b>{n_findings} findings</b>:",
        ss["Body"]))
    nice = {
        "orphan_requirement": "orphan (traces to no goal)",
        "childless_goal": "childless goal (no requirements under it)",
        "dangling_requirement": "dangling (no verification evidence)",
        "broken_trace_link": "broken trace link (points to a missing ID)",
        "duplicate_requirement": "duplicate (same promise twice)",
        "unfilled_template": "unfilled template (leftover TBD / placeholder)",
        "unverifiable_language": "vague / unverifiable wording",
        "unsafe_assumption": "unsafe assumption (unpinned external number)",
    }
    find_rows = [["Problem type", "Count", "Plain meaning"]]
    for kind, c in kinds.most_common():
        label, _, meaning = nice.get(kind, (kind, "", kind)).partition(" (")
        meaning = meaning.rstrip(")") if meaning else nice.get(kind, kind)
        find_rows.append([kind.replace("_", " "), str(c), nice.get(kind, kind)])
    S.append(_table(find_rows, [2.2 * inch, 0.7 * inch, 4.1 * inch], ss))

    # ====================================================================== #
    # 7. THE TWO KNOWLEDGE BASES
    # ====================================================================== #
    S.append(Paragraph("7. Half two, part 1: what the AI experts KNOW", ss["H2"]))
    S.append(Paragraph(
        "Before the AI panel can judge anything, it needs grounding &mdash; trusted "
        "reference knowledge so it reasons from facts instead of vibes. TraceGraph "
        "gives it two libraries.", ss["Body"]))
    S.append(Paragraph(
        f"<b>(a) The EIC White Paper &mdash; “what we WANT.”</b> The official "
        f"science case is distilled into <b>{n_thrusts} physics thrusts</b> (nucleon "
        f"spin, mass, 3-D tomography, gluon saturation, electroweak/beyond-Standard-"
        f"Model, and the detector &amp; radiation environment). Each thrust carries the "
        f"capabilities it requires, the instrumentation and materials it needs, its "
        f"known limitations, the baseline detector design (the team's “manual”), "
        f"and literature references. This is the yardstick of completeness: it says what "
        f"the database <i>should</i> contain.", ss["Body"]))
    S.append(Paragraph(
        f"<b>(b) Sibling accelerators &mdash; external traceability.</b> A requirement "
        f"missing from <i>our</i> database is not automatically baseless &mdash; it may "
        f"be well-established somewhere else. The EIC is built in the RHIC tunnel and "
        f"reuses its hadron ring; its magnet field quality echoes NSLS-II; its "
        f"interaction-region fringe fields and crab-crossing were tackled at the LHC; it "
        f"succeeds HERA, the only previous electron-proton collider; its polarized "
        f"source and superconducting RF follow CEBAF. TraceGraph maps <b>{n_fac} sister "
        f"facilities</b> by subsystem, so an agent can say “this has no internal "
        f"receipt, but it is externally traceable to NSLS-II magnet maps and LHC triplet "
        f"shielding studies” &mdash; a very different conclusion from “baseless.”",
        ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> The experts get two cheat-sheets. One is the mission's "
        "own science book, which says what the machine is supposed to be able to do. "
        "The other is the history of every similar machine ever built, so when our list "
        "is missing something they can check whether the big kids already solved it.",
        ss, bg=colors.HexColor("#ECFDF5"), bar=GREEN))

    # ====================================================================== #
    # 8. THE AGENT ORGANIZATION
    # ====================================================================== #
    S.append(Paragraph("8. Half two, part 2: the panel of AI experts", ss["H2"]))
    S.append(Paragraph(
        "This is the centerpiece. Instead of one chatbot, TraceGraph runs a small "
        "<b>organization</b> of agents with distinct jobs that talk to each other:",
        ss["Body"]))
    S.append(_bullets(ss, [
        "<b>The orchestrator</b> &mdash; the chairperson. It picks which requirement to "
        "review, routes it to the right reviewer, runs the back-and-forth, and writes "
        "the final verdict and action items.",
        "<b>The “verifiable” agent &mdash; what we HAVE.</b> Three reviewer "
        "experts mirroring the real team's three groups: <b>General</b>, "
        "<b>Functional</b>, and <b>Performance</b>. Each reads the requirement off the "
        "graph and asks the hard implementation questions: is it traceable? is it "
        "measurable? is it verified?",
        "<b>The “theory” agent &mdash; what we WANT.</b> One expert per "
        "physics thrust. Grounded in the White Paper (and, online, a live web/paper "
        "search), it answers the physics: why this requirement exists, how you would "
        "actually build and measure it, what materials and instruments it needs, "
        "whether we are following our own design manuals, and whether the data will "
        "even answer the question.",
    ]))
    S.append(Paragraph(
        "For a single requirement, the orchestrated exchange runs like this, each step "
        "feeding the next:", ss["Body"]))
    S.append(_table([
        ["Step", "What happens"],
        ["1. Route", "Chairperson picks the right reviewer by layer and looks up the "
         "matching physics thrust."],
        ["2. Review &amp; question", "The reviewer reads graph facts (traceable? "
         "measurable? verified?) and poses pointed implementation questions."],
        ["3. Theory answers", "The physics expert responds from its grounding: the "
         "physics, the build, the instruments, the manuals, the data sufficiency."],
        ["4. Rationale", "It states WHY the requirement exists &mdash; the failure mode "
         "it prevents &mdash; and how its number makes it checkable."],
        ["5. External sources", "It adds cross-facility precedent, making the "
         "requirement externally traceable even with no internal receipt."],
        ["6. Literature", "Curated White-Paper references (offline) or a live web "
         "search (online) back the claim."],
        ["7. Validity", "Is it logically consistent &mdash; grounded vs. questionable "
         "&mdash; given its flow-down, measurability, duplicates, assumptions?"],
        ["8. Verdict + actions", "The chairperson decides and lists concrete next "
         "steps, now aware of external traceability."],
    ], [1.3 * inch, 5.7 * inch], ss))
    S.append(_callout(
        "<b>In plain words:</b> Picture a review meeting. A chairperson hands one to-do "
        "item to the right inspector. The inspector grills it &mdash; “how would we "
        "ever test this?” A physics professor answers using the science book and "
        "the history of other machines. Together they decide: keep it, fix it, or it's "
        "shaky &mdash; and here's exactly what to do next. The tool runs that whole "
        "meeting automatically for every requirement.", ss,
        bg=colors.HexColor("#ECFDF5"), bar=GREEN))

    # ====================================================================== #
    # 9. THREE REASONING LAYERS
    # ====================================================================== #
    S.append(Paragraph("9. Three judgements the tree alone can't make", ss["H2"]))
    S.append(Paragraph(
        "On top of the structural graph, the agents add three layers of reasoning that "
        "pure rules cannot provide:", ss["Body"]))
    S.append(_bullets(ss, [
        "<b>Internal vs. external traceability.</b> The rule-checker still flags "
        "“no parent / no test” (kept deterministic for the scored "
        "evaluation), but the agent verdict distinguishes “orphaned with no "
        "basis” from “internally orphaned but externally traceable to "
        "RHIC/LHC/NSLS-II.” Same structural fact, opposite action.",
        "<b>Rationale.</b> Every requirement gets a stated reason-for-existence, derived "
        "from its subsystem's failure mode and the physics thrust it serves &mdash; so a "
        "reviewer can judge whether it is pulling its weight.",
        "<b>Validity.</b> A logical-consistency check. A requirement is "
        "“grounded” when it has a physics motivation, a trace (internal or "
        "external), and a concrete non-conflicting bound; otherwise it is flagged "
        "“questionable” with the specific reasons.",
    ]))

    # ====================================================================== #
    # 10. COVERAGE
    # ====================================================================== #
    S.append(Paragraph("10. Theory vs. reality: the completeness story", ss["H2"]))
    S.append(Paragraph(
        f"Because the White Paper says what each goal <i>needs</i> and the graph says "
        f"what the database <i>has</i>, TraceGraph can subtract one from the other and "
        f"measure <b>coverage</b>. On the demo data, the database covers only about "
        f"<b>{facility_pct}%</b> of the White-Paper capabilities the mission goals "
        f"require. That is the headline “organize / incomplete” finding: not "
        f"that the requirements are wrong, but that large, namable pieces are simply not "
        f"written down yet. The system then has the theory agent <b>draft the missing "
        f"requirements</b> as concrete starting points.", ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> We line up “what the science needs” against "
        "“what the to-do list actually says,” and discover roughly two-thirds "
        "of it isn't written down yet. Then the AI drafts the missing items for the "
        "humans to review.", ss, bg=colors.HexColor("#ECFDF5"), bar=GREEN))

    # ====================================================================== #
    # 11. EVALUATION
    # ====================================================================== #
    S.append(Paragraph("11. How do we know it actually works?", ss["H2"]))
    S.append(Paragraph(
        "Claims are cheap, so the project measures itself. It starts from a clean "
        "requirement set, <b>injects one known defect at a time</b> (an orphan, a "
        "duplicate, a vague phrase, and so on), and checks whether the system catches "
        "it. The key score is <b>recall</b>: of all the defects we planted, what "
        "fraction did the tool find?", ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> We hide a known number of “bugs” in the list "
        "on purpose, then see how many the tool finds. Finding all of them is a perfect "
        "score.", ss, bg=colors.HexColor("#ECFDF5"), bar=GREEN))
    S.append(Paragraph(
        f"<b>Result:</b> TraceGraph recovers <b>{tg_recall}%</b> of the planted defect "
        f"types (recall {ev['tracegraph']['recall']:.2f}), versus <b>{base_recall}%</b> "
        f"(recall {ev['baseline']['recall']:.2f}) for an ordinary string-matching "
        f"baseline. The gap is the whole point: most of these defects are about "
        f"<i>missing relationships</i>, which keyword search structurally cannot see and "
        f"a graph can.", ss["Body"]))

    # ====================================================================== #
    # 12. ONLINE / OFFLINE / CLAUDE
    # ====================================================================== #
    S.append(Paragraph("12. Offline by default, smarter online", ss["H2"]))
    S.append(Paragraph(
        "Every part of TraceGraph runs <b>fully offline</b> using deterministic "
        "heuristics and the bundled knowledge bases, so the demo always works even with "
        "no internet and no API key. When a Claude API key is present, the same call "
        "sites swap in live model reasoning: schema-structured extraction and "
        "inference, free-text agent dialogue and verdicts, and a server-side web search "
        "for live literature. The reasoning model is <b>Claude (default "
        "claude-opus-4-8)</b> via the official <font name='Courier'>anthropic</font> "
        "SDK, all funneled through one client file so there is a single integration "
        "point. If any online call fails, the code silently falls back to the offline "
        "heuristic for that step &mdash; the demo can never break mid-review.", ss["Body"]))
    S.append(_callout(
        "<b>In plain words:</b> The tool works with the lights off &mdash; no internet "
        "needed. Plug in a Claude key and the same machine gets noticeably smarter. If "
        "the connection ever drops, it just keeps going on its backup brain.", ss,
        bg=colors.HexColor("#ECFDF5"), bar=GREEN))

    # ====================================================================== #
    # 13. THE APP
    # ====================================================================== #
    S.append(Paragraph("13. What you actually see: the app", ss["H2"]))
    S.append(Paragraph(
        "The whole thing is wrapped in a six-tab Streamlit web app:", ss["Body"]))
    S.append(_bullets(ss, [
        "<b>\U0001F91D Agent dialogue</b> &mdash; the live review meeting; the demo "
        "centerpiece.",
        "<b>\U0001F578 Graph</b> &mdash; the family tree, with hover tooltips showing "
        "each node's parents and children.",
        "<b>\U0001F4D6 Theory vs. reality</b> &mdash; the coverage view (the ~"
        f"{facility_pct}% story) and drafted missing requirements.",
        "<b>\U0001F6A9 Gaps</b> &mdash; the structural findings list.",
        "<b>\U0001F50E Explorer</b> &mdash; browse and search individual requirements.",
        "<b>\U0001F4CA Evaluation</b> &mdash; the recall scoreboard vs. the baseline.",
    ]))

    # ====================================================================== #
    # 14. GLOSSARY
    # ====================================================================== #
    S.append(Paragraph("14. One-line glossary for the room", ss["H2"]))
    S.append(_table([
        ["Term", "Say it like this"],
        ["EIC", "A 2.4-mile microscope for the inside of the proton, built at Brookhaven."],
        ["Requirement", "One testable promise the machine must keep."],
        ["Traceability", "Every promise connects up to a goal and down to a receipt."],
        ["Node / Edge", "A box in the family tree / a line connecting two boxes."],
        ["Orphan", "A requirement no goal actually needs."],
        ["Dangling", "A requirement nobody plans to test."],
        ["Coverage", "How much of the needed science is actually written down (~"
         f"{facility_pct}%)."],
        ["Recall", "Of the bugs we planted, the fraction we caught "
         f"({tg_recall}% vs {base_recall}%)."],
        ["Orchestrator", "The chairperson agent running the review meeting."],
        ["Grounding", "Giving the AI trusted reference facts so it doesn't guess."],
        ["Offline mode", "Runs with no internet using built-in rules and knowledge."],
    ], [1.5 * inch, 5.5 * inch], ss))

    S.append(Spacer(1, 8))
    S.append(HRFlowable(width="100%", thickness=0.6, color=LINE, spaceAfter=4))
    S.append(Paragraph(
        "Companion documents: EIC_TraceGraph_OneSlide.pptx (the pitch), "
        "EIC_TraceGraph_Technical_Report.pdf (the dense engineering version), "
        "EIC_TraceGraph_Executive_Summary.pdf (data provenance &amp; coverage). "
        "Stack: Python &middot; networkx &middot; Claude (Opus 4.8) &middot; Streamlit "
        "&middot; reportlab. Live numbers in this document are generated by the pipeline "
        "at build time.", ss["Small"]))

    out = config.ROOT / "EIC_TraceGraph_Explained.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter, leftMargin=0.75 * inch,
                            rightMargin=0.75 * inch, topMargin=0.65 * inch,
                            bottomMargin=0.6 * inch,
                            title="EIC TraceGraph, Explained From Scratch")
    doc.build(S)
    return out


if __name__ == "__main__":
    print(f"Wrote plain-language explainer -> {build()}")
