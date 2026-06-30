"""Generate the one-slide presentation deck (PowerPoint).

A single 16:9 slide that tells the whole story: the agent org chart, how we use
LLMs, and the headline result. Numbers are pulled live from the pipeline +
evaluation so the slide never goes stale.

Run:  python -m scripts.build_slide
Output: EIC_TraceGraph_OneSlide.pptx in the project root.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

import config
from src import agents, evaluation
from src.pipeline import run_pipeline

# Palette (matches the app)
BG = RGBColor(0x0E, 0x11, 0x17)
PANEL = RGBColor(0x16, 0x1B, 0x24)
AMBER = RGBColor(0xF4, 0xA3, 0x00)
BLUE = RGBColor(0x3B, 0x82, 0xF6)
PURPLE = RGBColor(0xA8, 0x55, 0xF7)
TEAL = RGBColor(0x14, 0xB8, 0xA6)
GREEN = RGBColor(0x22, 0xC5, 0x5E)
WHITE = RGBColor(0xF3, 0xF4, 0xF6)
GREY = RGBColor(0x9C, 0xA3, 0xAF)


def _txt(box, text, size, color, *, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, space_after=2):
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        runs = line.split("**")
        for j, seg in enumerate(runs):
            if not seg:
                continue
            r = p.add_run()
            r.text = seg
            r.font.size = Pt(size)
            r.font.bold = bold or (j % 2 == 1)
            r.font.color.rgb = color
            r.font.name = "Segoe UI"


def _box(slide, l, t, w, h, fill, *, line=None, rounded=True):
    shp = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
        Inches(l), Inches(t), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1.25)
    shp.shadow.inherit = False
    return shp


def _label(slide, l, t, w, h, text, size, color, **kw):
    tb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    _txt(tb, text, size, color, **kw)
    return tb


def _arrow(slide, l, t, w, h, color, shape=MSO_SHAPE.DOWN_ARROW):
    a = slide.shapes.add_shape(shape, Inches(l), Inches(t), Inches(w), Inches(h))
    a.fill.solid(); a.fill.fore_color.rgb = color
    a.line.fill.background(); a.shadow.inherit = False
    return a


def build() -> Path:
    res = run_pipeline(enrich=False)
    ev = evaluation.run()
    cov = agents.coverage_report(res.graph)
    facility_pct = round(sum(c.coverage_pct for c in cov) / len(cov)) if cov else 0
    n_gaps = len(res.findings)
    tg_recall = ev["tracegraph"]["recall"]
    bl_recall = ev["baseline"]["recall"]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank

    # Background
    _box(slide, -0.1, -0.1, 13.6, 7.7, BG, rounded=False)

    # Title band
    _label(slide, 0.5, 0.25, 12.4, 0.6,
           "EIC TraceGraph — a Multi-Agent Reviewer for the Requirements Database",
           26, WHITE, bold=True)
    _label(slide, 0.5, 0.92, 12.4, 0.4,
           "GENESIS Mission · Challenge 13 — Enhancing Particle Accelerators for Discovery   ·   "
           "grounded on the EIC White Paper (NSAC Long Range Plan, 2023)",
           12, AMBER)

    # ---------------- Left panel: the agent org chart ---------------- #
    _box(slide, 0.5, 1.5, 7.2, 4.5, PANEL)
    _label(slide, 0.7, 1.58, 6.8, 0.4, "One orchestrator → two sub-agents that talk to each other",
           14, WHITE, bold=True)

    # Orchestrator
    _box(slide, 2.7, 2.15, 2.8, 0.6, AMBER)
    _label(slide, 2.7, 2.22, 2.8, 0.5, "ORCHESTRATOR\n(lead systems engineer)",
           11, BG, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    _arrow(slide, 1.9, 2.85, 0.45, 0.5, GREY)
    _arrow(slide, 5.85, 2.85, 0.45, 0.5, GREY)

    # Verifiable agent (left)
    _box(slide, 0.75, 3.45, 3.15, 2.35, BLUE)
    _label(slide, 0.75, 3.5, 3.15, 0.7, "VERIFIABLE AGENT\nwhat we HAVE — the requirements DB",
           11, WHITE, bold=True, align=PP_ALIGN.CENTER)
    for i, name in enumerate(("General expert", "Functional expert", "Performance expert")):
        _box(slide, 1.0, 4.25 + i * 0.48, 2.65, 0.4, BG)
        _label(slide, 1.0, 4.29 + i * 0.48, 2.65, 0.35, name, 10.5, WHITE,
               align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    # Theory agent (right)
    _box(slide, 4.3, 3.45, 3.15, 2.35, PURPLE)
    _label(slide, 4.3, 3.5, 3.15, 0.7, "THEORY AGENT\nwhat we WANT — White Paper + web",
           11, WHITE, bold=True, align=PP_ALIGN.CENTER)
    _label(slide, 4.45, 4.25, 2.9, 1.5,
           "physics-thrust experts:\nspin · mass · 3D imaging\nsaturation · electroweak · detectors\n"
           "→ answers: the physics, how to build it,\nwith what materials/instrumentation,\n"
           "is it in the EPIC baseline?",
           10, WHITE, align=PP_ALIGN.CENTER)

    # Dialogue double-arrow between the two sub-agents
    _arrow(slide, 3.9, 4.4, 0.42, 0.5, GREEN, MSO_SHAPE.LEFT_RIGHT_ARROW)
    _label(slide, 3.5, 4.95, 1.2, 0.3, "dialogue", 9, GREEN, align=PP_ALIGN.CENTER)

    # ---------------- Right panel: what / result ---------------- #
    _box(slide, 7.95, 1.5, 4.85, 2.55, PANEL)
    _label(slide, 8.15, 1.6, 4.5, 0.4, "What it does", 14, WHITE, bold=True)
    _label(slide, 8.15, 2.05, 4.55, 2.0,
           "• **Organizes** the EIC requirements DB into a mission-goal → "
           "requirement → verification **knowledge graph**.\n"
           "• Agents review each requirement: *is it traceable, measurable, "
           "verified — and how is it actually built?*\n"
           "• **Grounded LLM use:** every trace link cites two real IDs + a "
           "confidence; every Theory answer cites a White-Paper section. "
           "Runs offline from the knowledge base.",
           11.5, GREY)

    # Result panel
    _box(slide, 7.95, 4.2, 4.85, 1.8, PANEL)
    _label(slide, 8.15, 4.3, 4.5, 0.4, "Result (measured)", 14, GREEN, bold=True)
    _label(slide, 8.15, 4.75, 4.55, 1.2,
           f"• Recovers **{int(round(tg_recall*100))}%** of injected defect types "
           f"(recall {tg_recall}) vs. **{int(round(bl_recall*100))}%** for a "
           f"string-matching baseline.\n"
           f"• Flags **{n_gaps} gaps** in the demo DB and shows it covers only "
           f"**~{facility_pct}%** of the White-Paper capabilities — a clear map of "
           f"what's left to build.",
           11.5, WHITE)

    # Footer
    _box(slide, 0.5, 6.25, 12.3, 0.75, PANEL)
    _label(slide, 0.7, 6.34, 12.0, 0.6,
           "Live demo:  pick a requirement → watch the orchestrator route it, the "
           "Performance expert challenge it, and the Theory agent answer from the "
           "White Paper — then read the verdict & fixes.   ·   "
           "Stack: Python · networkx · Claude (Opus) · Streamlit",
           11, AMBER, anchor=MSO_ANCHOR.MIDDLE)

    out = config.ROOT / "EIC_TraceGraph_OneSlide.pptx"
    prs.save(out)
    return out


if __name__ == "__main__":
    path = build()
    print(f"Wrote one-slide deck -> {path}")
