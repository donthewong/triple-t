"""Frontend (Streamlit) — the demo surface.

Six views:
  * 🤝 Agent dialogue   — the multi-agent review of one requirement (centerpiece)
  * 🕸 Traceability graph — interactive graph; hover a node for parents/children
  * 📖 Theory vs reality — White-Paper capabilities vs. what the database covers
  * 🚩 Gap report        — ranked structural findings
  * 🔎 Trace explorer    — a mission goal's flow-down & verification coverage
  * 📊 Evaluation        — precision / recall vs. a string baseline

Run:  streamlit run app.py
"""
from __future__ import annotations

import tempfile
from collections import Counter

import streamlit as st
import streamlit.components.v1 as components

import config
from src import evaluation, agents, whitepaper
from src.pipeline import run_pipeline

st.set_page_config(page_title="T³ — Trace · Track · Test", layout="wide", page_icon="🦇")

# --------------------------------------------------------------------------- #
# Palette
# --------------------------------------------------------------------------- #
TYPE_COLOR = {
    "MissionGoal": "#F4A300",
    "GlobalRequirement": "#3B82F6",
    "FunctionalRequirement": "#14B8A6",
    "PerformanceRequirement": "#60A5FA",
    "Interface": "#A855F7",
    "VerificationArtifact": "#22C55E",
}
SEV_COLOR = {"high": "#DC2626", "medium": "#F59E0B", "low": "#9CA3AF"}
SEV_BADGE = {"high": "🔴", "medium": "🟠", "low": "⚪"}

# Agent-org colors for the dialogue view.
# Border/accent per agent.
AGENT_COLOR = {"orchestrator": "#F4A300", "verifiable": "#3B82F6", "theory": "#A855F7"}
# Brighter, higher-contrast speaker-name colors (orchestrator & theory were hard
# to read on the dark bubble). Verifiable left as-is.
AGENT_LABEL = {"orchestrator": "#FCD34D", "verifiable": "#3B82F6", "theory": "#C084FC"}
KIND_LABEL = {
    "route": "routes", "review": "reviews", "question": "asks",
    "answer": "answers", "rationale": "why it exists", "precedent": "external sources",
    "literature": "literature scan", "synthesis": "verdict",
}


# --------------------------------------------------------------------------- #
# Pipeline (cached in session)
# --------------------------------------------------------------------------- #
def get_result(prefer_live: bool, enrich: bool):
    return run_pipeline(prefer_live=prefer_live, enrich=enrich)


# --------------------------------------------------------------------------- #
# Graph rendering (pyvis) — rich hover tooltip with parent/child relationships
# --------------------------------------------------------------------------- #
def _tooltip(res, n) -> str:
    g = res.graph
    nid = n.id
    d = n.to_dict()
    parents = g.parents(nid)
    children = g.children(nid)
    verifiers = g.verifiers(nid)
    goals = g.goals_reached(nid) if n.type != "MissionGoal" else [nid]
    thrust = whitepaper.best_thrust(n.text, d.get("subsystem", ""),
                                    goals[0] if goals else "")
    flags = ", ".join(d.get("data_quality_flags") or []) or "none"
    lines = [
        f"{nid}   [{n.type}]",
        f"subsystem: {d.get('subsystem') or '—'}   status: {d.get('status') or '—'}",
        f"verifiable: {d.get('verifiable')}   verified: {g.is_verified(nid)}",
        f"⬆ implements/refines: {', '.join(parents) or '— (none — orphan?)'}",
        f"⬇ implemented by: {', '.join(children) or '— (leaf)'}",
        f"✔ verified by: {', '.join(verifiers) or '— (none)'}",
        f"🎯 traces to goal(s): {', '.join(goals) or '— none'}",
        f"📖 physics thrust: {thrust['name'] if thrust else '— unmatched'}",
        f"⚑ flags: {flags}",
        "",
        n.text,
    ]
    return "\n".join(lines)


# Per-layer node shape & base size — a richer visual vocabulary than uniform dots.
TYPE_SHAPE = {
    "MissionGoal": "star",
    "GlobalRequirement": "hexagon",
    "FunctionalRequirement": "dot",
    "PerformanceRequirement": "dot",
    "Interface": "diamond",
    "VerificationArtifact": "triangle",
}
TYPE_SIZE = {
    "MissionGoal": 34, "GlobalRequirement": 24, "FunctionalRequirement": 18,
    "PerformanceRequirement": 16, "Interface": 19, "VerificationArtifact": 14,
}

# vis.js options: force-directed layout, smooth curved edges, glow shadows,
# legible labels and on-canvas navigation. Tuned for a darker, "cooler" look.
_GRAPH_OPTIONS = """
{
  "nodes": {
    "borderWidth": 2,
    "borderWidthSelected": 4,
    "font": {"color": "#F8FAFC", "size": 15, "face": "Inter, Segoe UI, sans-serif",
             "strokeWidth": 4, "strokeColor": "#0B1020"},
    "shadow": {"enabled": true, "color": "rgba(0,0,0,0.55)", "size": 16, "x": 0, "y": 4}
  },
  "edges": {
    "smooth": {"enabled": true, "type": "continuous", "roundness": 0.55},
    "arrows": {"to": {"enabled": true, "scaleFactor": 0.6}},
    "color": {"inherit": false, "opacity": 0.85},
    "shadow": {"enabled": true, "color": "rgba(0,0,0,0.35)", "size": 6, "x": 0, "y": 2},
    "selectionWidth": 2.5
  },
  "interaction": {
    "hover": true, "hoverConnectedEdges": true, "tooltipDelay": 120,
    "navigationButtons": true, "keyboard": false, "multiselect": true
  },
  "physics": {
    "solver": "forceAtlas2Based",
    "forceAtlas2Based": {"gravitationalConstant": -62, "centralGravity": 0.012,
                          "springLength": 140, "springConstant": 0.10, "damping": 0.55,
                          "avoidOverlap": 0.6},
    "minVelocity": 0.6,
    "stabilization": {"enabled": true, "iterations": 260, "fit": true}
  }
}
"""

# Injected after pyvis writes the page: a radial-gradient backdrop + soft frame
# so the canvas reads as a polished panel rather than a flat black box.
_GRAPH_CSS = """
<style>
  body { margin: 0; background: transparent; }
  #mynetwork {
    background: radial-gradient(circle at 30% 18%, #16213e 0%, #0d1326 48%, #070b16 100%) !important;
    border: 1px solid #233152;
    border-radius: 14px;
    box-shadow: inset 0 0 80px rgba(0,0,0,0.55), 0 0 0 1px rgba(80,120,200,0.08);
  }
  div.vis-network div.vis-navigation div.vis-button { filter: invert(0.85) hue-rotate(180deg); opacity: 0.55; }
  div.vis-network div.vis-navigation div.vis-button:hover { opacity: 1; }
  div.vis-tooltip {
    background: #111a2e !important; color: #E5E7EB !important;
    border: 1px solid #3B82F6 !important; border-radius: 8px !important;
    padding: 8px 10px !important; font-family: Inter, Segoe UI, sans-serif !important;
    font-size: 12px !important; white-space: pre-line !important;
    box-shadow: 0 8px 24px rgba(0,0,0,0.6) !important; max-width: 460px !important;
  }
</style>
"""


def render_graph(res, min_conf):
    from pyvis.network import Network

    node_sev: dict[str, str] = {}
    for f in res.findings:
        for nid in f.node_ids:
            cur = node_sev.get(nid)
            if cur is None or f.severity_rank < {"high": 0, "medium": 1, "low": 2}[cur]:
                node_sev[nid] = f.severity

    custom_ids = {n.id for n in res.nodes if (n.source or "").startswith("custom")}

    net = Network(height="680px", width="100%", bgcolor="#0B1020",
                  font_color="#E5E7EB", directed=True)

    for n in res.nodes:
        sev = node_sev.get(n.id)
        base = TYPE_COLOR.get(n.type, "#888")
        is_custom = n.id in custom_ids
        # Flagged nodes get a severity ring + matching glow; custom nodes a white ring.
        border = SEV_COLOR.get(sev) or ("#FFFFFF" if is_custom else base)
        glow = SEV_COLOR.get(sev) or ("#FFFFFF" if is_custom else base)
        net.add_node(
            n.id, label=n.id, title=_tooltip(res, n),
            color={"background": base, "border": border,
                   "highlight": {"background": base, "border": "#FFFFFF"},
                   "hover": {"background": base, "border": "#FFFFFF"}},
            borderWidth=4 if (sev or is_custom) else 2,
            shape=TYPE_SHAPE.get(n.type, "dot"),
            size=TYPE_SIZE.get(n.type, 16) + (6 if sev == "high" else 0),
            shadow={"enabled": True, "color": glow,
                    "size": 26 if (sev or is_custom) else 12, "x": 0, "y": 0},
        )

    edge_color = {"implements": "#7DA2FF", "refines": "#A9B6CC",
                  "verifies": "#34D399", "references": "#64748B",
                  "conflicts_with": "#F87171"}
    for e in res.edges:
        if e.confidence < min_conf:
            continue
        col = edge_color.get(e.type, "#888")
        net.add_edge(
            e.source, e.target,
            title=f"{e.type} · confidence {e.confidence:.2f} · {e.method}\n{e.rationale}",
            color={"color": col, "highlight": "#FFFFFF", "hover": "#FFFFFF"},
            width=1 + 3 * max(e.confidence, 0.15),
            dashes=(e.method == "llm"), arrows="to", smooth=True)

    net.set_options(_GRAPH_OPTIONS)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
        net.save_graph(fh.name)
        html = open(fh.name, encoding="utf-8").read()
    html = html.replace("</head>", _GRAPH_CSS + "</head>")
    components.html(html, height=720, scrolling=False)


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
st.sidebar.image(str(config.ROOT / "data" / "assets" / "tung_logo.png"),
                 width=80, use_container_width=False)
st.sidebar.title("T³")
st.sidebar.caption("**Trace · Track · Test** — a multi-agent reviewer for the EIC "
                   "requirements database")
st.sidebar.markdown(f"**Mode:** `{config.mode()}`")
if config.OFFLINE:
    st.sidebar.info("No Claude key — agents run from the bundled White-Paper "
                    "knowledge base (deterministic). Add `ANTHROPIC_API_KEY` for "
                    "live Claude reasoning + web literature search.")
else:
    st.sidebar.success(f"Claude online · web search: {'on' if config.WEB_SEARCH else 'off'}")

prefer_live = st.sidebar.checkbox(
    "Try live scrape of eic.jlab.org", value=False,
    help="Pull rows from the real EIC requirements site and merge them with the "
         "bundled set. Best-effort; falls back to bundled data if the site or "
         "network is unavailable.")
enrich = st.sidebar.checkbox(
    "LLM gap-filling (propose V&V)", value=not config.OFFLINE, disabled=config.OFFLINE,
    help="For every requirement that has NO verification evidence (a 'dangling' "
         "requirement), ask Claude to propose a verification method + a concrete, "
         "measurable success criterion. It fills *verification* gaps — not physics "
         "theory. Needs a Claude key; disabled offline.")
if st.sidebar.button("▶ Run pipeline", type="primary"):
    for k in ("res", "dialogues"):
        st.session_state.pop(k, None)

if "res" not in st.session_state:
    with st.spinner("Organizing the requirements database (ingest → graph → analyze)…"):
        st.session_state.res = get_result(prefer_live, enrich)
res = st.session_state.res
min_conf = st.sidebar.slider(
    "Min edge confidence", 0.0, 1.0, 0.0, 0.05,
    help="Filters which trace links are *drawn* in the graph by how sure we are of "
         "them. Each link carries a confidence 0–1: links the DB states explicitly "
         "= 1.0; links Claude infers get a lower score. 0.0 shows every link; raise "
         "it to hide low-confidence (mostly LLM-inferred, dashed) links and keep "
         "only the ones we trust. Affects the picture only, not the gap analysis.")

with st.sidebar.expander("🧠 How this uses LLMs / agents"):
    st.markdown(
        "**One orchestrator → two sub-agents that talk to each other.**\n\n"
        "- **Verifiable agent** (what we *have*): three reviewer experts — "
        "**General**, **Functional**, **Performance** — read each requirement off "
        "the traceability graph and pose implementation questions.\n"
        "- **Theory agent** (what we *want*): grounded on the **EIC White Paper** "
        "(+ live web/paper search) it answers — the physics, how to build it, with "
        "what materials/instrumentation, whether it follows the EPIC baseline.\n"
        "- The **orchestrator** routes each node, runs the dialogue and writes the "
        "verdict.\n\n"
        "LLM calls are **grounded**: trace links cite the two real IDs + a "
        "confidence; Theory answers cite a White-Paper section. Offline, every "
        "agent falls back to the knowledge base so the demo always runs."
    )

# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #
st.title("T³ (Trace · Track · Test)")
st.caption("Multi-agent traceability & gap reviewer for the EIC requirements database")
st.caption("GENESIS Mission · Challenge 13 — Enhancing Particle Accelerators for Discovery   ·   "
           "grounded on the EIC White Paper (NSAC Long Range Plan, 2023)")

s = res.summary
goals = res.graph.nodes_of_type("MissionGoal")
covered = sum(1 for g in goals if res.graph.children(g))
high = sum(1 for f in res.findings if f.severity == "high")
cov = agents.coverage_report(res.graph)
facility_pct = round(sum(c.coverage_pct for c in cov) / len(cov)) if cov else 0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Nodes organized", s["n_nodes"])
c2.metric("Trace links", s["n_edges"])
c3.metric("Goals with flow-down", f"{covered}/{len(goals)}")
c4.metric("Gaps found", len(res.findings))
c5.metric("White-Paper coverage", f"{facility_pct}%",
          help="Avg. of White-Paper capabilities each mission goal currently "
               "has a requirement for — the database is a partial build-out.")

with st.expander("ℹ️ Why so few requirements? (this is a curated subset of "
                 "eic.jlab.org/Requirements)"):
    st.markdown(
        "The live EIC requirements site lists **hundreds** of rows (e.g. "
        "`G-GBL-ENVIRON.01…68` alone, plus Global / Electron-Injector / "
        "Electron-Storage-Ring trees organized by WBS). This app ships a **small, "
        "hand-curated golden subset** (~2 dozen nodes) chosen because each one "
        "reproduces a *real, named defect class* — orphans, dangling V&V, broken "
        "trace links, duplicates, unfilled templates, vague language, unsafe "
        "Master-Parameter-Table assumptions. That keeps the demo fast, fully "
        "offline, and lets the evaluation inject one known defect at a time and "
        "measure recall against ground truth.\n\n"
        "It is **not** the whole database. To pull live rows, tick "
        "*“Try live scrape of eic.jlab.org”* in the sidebar (best-effort — the "
        "site is server-rendered HTML with no API), or add your own via the "
        "**➕ Add / compare** tab. The method scales to the full set; the subset "
        "is a demonstration harness, not a coverage claim.")

(tab_dialogue, tab_graph, tab_theory, tab_findings,
 tab_explore, tab_custom, tab_eval) = st.tabs(
    ["🤝 Agent dialogue", "🕸 Traceability graph", "📖 Theory vs reality",
     "🚩 Gap report", "🔎 Trace explorer", "➕ Add / compare", "📊 Evaluation"]
)

# --------------------------------------------------------------------------- #
# Agent dialogue tab — the centerpiece
# --------------------------------------------------------------------------- #
with tab_dialogue:
    st.markdown(
        "Pick a requirement. The **orchestrator** routes it to a **verifiable "
        "expert** (General / Functional / Performance), which reviews it and asks "
        "the **theory agent** — grounded on the White Paper — how it's actually "
        "built and whether the data answers the physics."
    )
    targets = res.graph.nodes_of_type(
        "MissionGoal", "GlobalRequirement", "FunctionalRequirement",
        "PerformanceRequirement", "Interface")

    # Surface the juicy ones first.
    flagged_ids = {nid for f in res.findings for nid in f.node_ids}
    ordered = sorted(targets, key=lambda x: (x not in flagged_ids, x))
    pick = st.selectbox(
        "Requirement / mission goal", ordered,
        format_func=lambda x: ("🚩 " if x in flagged_ids else "   ") +
        f"{x} — {res.graph.node(x).get('text','')[:55]}")

    st.session_state.setdefault("dialogues", {})
    if pick and (pick not in st.session_state["dialogues"]
                 or st.button("↻ Re-run agents on this node")):
        with st.spinner("Agents conferring…"):
            st.session_state["dialogues"][pick] = agents.review_requirement(res.graph, pick)
    a = st.session_state["dialogues"].get(pick)

    if a:
        top = st.columns([2, 3])
        with top[0]:
            st.markdown(f"**Owner:** {a.expert}")
            st.markdown(f"**Physics thrust:** {a.thrust_name}  \n*{a.section}*")
            st.markdown(f"**Engine:** `{a.method}`")
        with top[1]:
            st.markdown("**Status**")
            chips = list(a.chips)
            if a.external_traceable:
                chips.append("⛓ externally traceable")
            st.markdown(" ".join(f"`{c}`" for c in chips))
            valid_ok = not a.validity.startswith("Logically QUESTIONABLE")
            st.markdown(("✅ " if valid_ok else "⚠️ ") + f"**Validity:** {a.validity}")

        st.markdown("---")
        for t in a.dialogue:
            border = AGENT_COLOR.get(t.agent, "#888")
            label = AGENT_LABEL.get(t.agent, "#E5E7EB")
            st.markdown(
                f"<div style='border-left:4px solid {border};padding:.4rem .75rem;"
                f"margin:.3rem 0;background:#1B2230;border-radius:4px;color:#F3F4F6'>"
                f"<span style='color:{label};font-weight:700'>{t.speaker}</span> "
                f"<span style='color:#B6BDC9;font-size:.8em'>· {KIND_LABEL.get(t.kind, t.kind)}</span>"
                f"<br><span style='color:#F3F4F6'>{t.text}</span></div>",
                unsafe_allow_html=True)

        st.markdown("#### ✅ Recommended actions")
        for act in a.actions:
            st.markdown(f"- {act}")

        cols = st.columns(2)
        with cols[0]:
            if a.external_sources:
                with st.expander("⛓ External traceability (cross-facility precedent)"):
                    st.caption("Not in our DB ≠ untraceable. Similar philosophy, "
                               "cross-referenceable data at sibling accelerators:")
                    for srcs in a.external_sources:
                        st.markdown(f"- {srcs}")
        with cols[1]:
            if a.references:
                with st.expander("📚 White-Paper references cited"):
                    for r in a.references:
                        st.markdown(f"- {r}")

# --------------------------------------------------------------------------- #
# Graph tab
# --------------------------------------------------------------------------- #
with tab_graph:
    st.markdown(
        "Shape = layer (★ goal · ⬡ global · ● functional/performance · ◆ interface "
        "· ▲ verification) · **glowing red/amber ring** = node has a gap · "
        "**white ring** = your custom requirement · edge thickness = link confidence "
        "· green edges = verification · dashed edges = LLM-inferred · "
        "**hover a node** for its parents, children, verifiers and physics thrust. "
        "Drag to rearrange; use the on-canvas arrows to pan/zoom."
    )
    legend = "  ".join(f"<span style='color:{c}'>●</span> {t}" for t, c in TYPE_COLOR.items())
    st.markdown(legend, unsafe_allow_html=True)
    render_graph(res, min_conf)

# --------------------------------------------------------------------------- #
# Theory vs reality tab
# --------------------------------------------------------------------------- #
with tab_theory:
    st.markdown(
        "**What we *want* to build (White Paper) vs. what the database *has*.** "
        "The EIC requirements DB is a partial build-out; this shows, per physics "
        "goal, which White-Paper capabilities already have a requirement — and "
        "which don't yet."
    )
    for c in cov:
        with st.container():
            h = st.columns([3, 1])
            h[0].markdown(f"**{c.goal_id} — {c.thrust_name}**  \n"
                          f"<span style='color:#9CA3AF'>{c.section} · {c.goal_text}</span>",
                          unsafe_allow_html=True)
            h[1].metric("coverage", f"{c.coverage_pct}%",
                        f"{len(c.implementing_reqs)} reqs · {len(c.verified_reqs)} verified")
            st.progress(c.coverage_pct / 100)
            if c.missing_capabilities:
                with st.expander(f"❗ {len(c.missing_capabilities)} White-Paper "
                                 f"capabilities with no requirement yet"):
                    for cap in c.missing_capabilities:
                        st.markdown(f"- {cap}")
            st.markdown("")

    proposals = agents.propose_missing_requirements(res.graph)
    if proposals:
        st.markdown("### 🧩 Theory Agent — proposed requirements to fill the gaps")
        st.caption("Auto-drafted from White-Paper capabilities that nothing implements "
                   "yet. A reviewer accepts/edits these to push the database toward "
                   "completeness.")
        import pandas as pd
        st.dataframe(
            pd.DataFrame([{"goal": p["goal_id"], "thrust": p["thrust"],
                           "proposed requirement": p["proposed_requirement"]}
                          for p in proposals]),
            use_container_width=True, hide_index=True)

# --------------------------------------------------------------------------- #
# Findings tab
# --------------------------------------------------------------------------- #
with tab_findings:
    by_kind = Counter(f.kind for f in res.findings)
    st.markdown("**Detected issues by type:** " +
                " · ".join(f"`{k}`×{v}" for k, v in by_kind.most_common()))
    for f in res.findings:
        with st.expander(f"{SEV_BADGE[f.severity]} **{f.kind}** — {', '.join(f.node_ids)}"):
            st.write(f.message)
            # Full requirement text for each implicated node, in a scrollable box
            # so long statements are never clipped.
            for nid in f.node_ids:
                node = res.graph.node(nid) if res.graph.has(nid) else {}
                full = (node.get("text") or "").strip()
                if not full:
                    continue
                st.markdown(
                    f"<div style='font-size:.8em;color:#93C5FD;margin-bottom:2px'>{nid}</div>"
                    f"<div style='max-height:150px;overflow-y:auto;background:#111a2e;"
                    f"border:1px solid #233152;border-radius:6px;padding:8px 10px;"
                    f"color:#E5E7EB;font-size:.9em;line-height:1.5;white-space:pre-wrap'>"
                    f"{full}</div>",
                    unsafe_allow_html=True)
            if f.detail:
                # The detail may carry extra evidence (e.g. a proposed V&V). Show the
                # portion beyond the (possibly truncated) echoed requirement text.
                extra = f.detail
                marker = "▸ Proposed V&V:"
                if marker in extra:
                    extra = marker + extra.split(marker, 1)[1]
                    st.caption("💡 " + extra)
                elif not extra.endswith("…"):
                    st.caption(extra)
            st.caption(f"detector: {f.method}")

# --------------------------------------------------------------------------- #
# Trace explorer tab
# --------------------------------------------------------------------------- #
with tab_explore:
    st.markdown("Pick a mission goal to see its flow-down and verification coverage.")
    goal = st.selectbox("Mission goal", goals,
                        format_func=lambda g: f"{g} — {res.graph.node(g).get('text','')[:60]}")
    if goal:
        st.write(f"**{goal}** — {res.graph.node(goal).get('text','')}")
        children = res.graph.children(goal)
        if not children:
            st.error("⚠ No requirement implements this mission goal (childless goal).")
        for c in children:
            verified = res.graph.is_verified(c)
            icon = "✅ verified" if verified else "❌ no verification"
            st.markdown(f"- **{c}** ({res.graph.node(c).get('type')}) — {icon}")
            for gc in res.graph.children(c):
                v2 = "✅" if res.graph.is_verified(gc) else "❌"
                st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;↳ {gc} {v2}", unsafe_allow_html=True)

# --------------------------------------------------------------------------- #
# Add / compare tab — bring your own requirement and stack it against the DB
# --------------------------------------------------------------------------- #
# Which layers can sit one level above a given layer (for the parent suggestion).
_PARENT_LAYERS = {
    "GlobalRequirement": {"MissionGoal"},
    "FunctionalRequirement": {"GlobalRequirement"},
    "PerformanceRequirement": {"GlobalRequirement", "FunctionalRequirement"},
    "Interface": {"GlobalRequirement", "MissionGoal"},
    "VerificationArtifact": {"FunctionalRequirement", "PerformanceRequirement",
                             "GlobalRequirement"},
    "MissionGoal": set(),
}

with tab_custom:
    from src import custom as customlib

    st.markdown(
        "**Add your own requirement and see how it stacks up against the EIC "
        "database.** It is run through the *entire* pipeline — typed, traced, "
        "gap-checked and (optionally) reviewed by the agents — exactly like a "
        "scraped requirement. The panel on the right compares it, live, to the "
        "closest requirements already in the database."
    )
    existing_records = res.records
    existing_ids = {r.id for r in existing_records}
    current_custom = customlib.load_custom()

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("#### ✍️ Write a requirement")
        ctype = st.selectbox(
            "Layer", list(customlib.TYPE_TO_PREFIX.keys()), index=3,
            format_func=lambda t: {"MissionGoal": "Mission goal",
                                   "GlobalRequirement": "Global requirement",
                                   "FunctionalRequirement": "Functional requirement",
                                   "PerformanceRequirement": "Performance requirement",
                                   "Interface": "Interface",
                                   "VerificationArtifact": "Verification artifact"}[t])
        default_id = customlib.suggest_id(ctype, existing_ids | customlib.custom_ids())
        cid = st.text_input("Requirement ID", value=default_id, key="custom_id")
        ctext = st.text_area("Requirement statement", height=130, key="custom_text",
                             placeholder="e.g. The electron storage ring shall limit "
                             "the integrated beam-orbit drift to under 50 µm over a "
                             "physics fill.")
        parent_opts = ["(none / auto-detect)"] + sorted(existing_ids)
        cparent = st.selectbox("Parent it flows up to (optional)", parent_opts,
                               key="custom_parent")
        add = st.button("➕ Add & integrate", type="primary",
                        disabled=not ctext.strip() or not cid.strip())

    with right:
        st.markdown("#### 🔬 Compare to the database")
        if ctext.strip():
            sims = customlib.similar_existing(
                ctext, existing_records, k=5, exclude_ids={cid.strip()})
            if sims and sims[0]["score"] >= customlib.DUPLICATE_THRESHOLD:
                st.warning(
                    f"⚠ Likely a **near-duplicate** of `{sims[0]['id']}` "
                    f"(keyword overlap {sims[0]['score']:.0%}). Consider refining "
                    "or merging instead of adding.")
            # Suggested parent: best-overlapping requirement one layer up.
            allowed = _PARENT_LAYERS.get(ctype, set())
            sugg = next((s for s in sims if s["type"] in allowed), None)
            if sugg and cparent.startswith("(none"):
                st.info(f"💡 Suggested parent: **{sugg['id']}** "
                        f"({sugg['type']}, overlap {sugg['score']:.0%}). Pick it on "
                        "the left to wire the trace link, or leave auto.")
            if sims:
                st.caption("Closest existing requirements by keyword overlap:")
                for s in sims:
                    shared = ", ".join(s["shared"][:6]) or "—"
                    st.markdown(
                        f"- **{s['id']}** · {s['type']} · overlap **{s['score']:.0%}**  \n"
                        f"<span style='color:#9CA3AF;font-size:.85em'>{s['text'][:130]}"
                        f"{'…' if len(s['text']) > 130 else ''}<br>shared: {shared}</span>",
                        unsafe_allow_html=True)
            else:
                st.success("No keyword overlap with any existing requirement — this "
                           "looks like genuinely new ground (or a brand-new subsystem).")
        else:
            st.caption("Type a requirement on the left to see how it compares to "
                       "what's already in the database.")

    if add:
        rec = customlib.make_record(
            cid, ctype, ctext,
            parent_hint="" if cparent.startswith("(none") else cparent)
        customlib.add_custom(rec)
        for k in ("res", "dialogues"):
            st.session_state.pop(k, None)
        st.success(f"✅ Added **{cid}** and re-ran the pipeline. It now appears in the "
                   "🕸 graph (white ring), 🚩 gap report and 🤝 agent dialogue.")
        st.rerun()

    if current_custom:
        st.markdown("---")
        st.markdown("#### 📋 Your custom requirements (integrated)")
        for r in current_custom:
            row = st.columns([6, 1])
            flags = ", ".join(r.data_quality_flags) or "no flags"
            row[0].markdown(
                f"**{r.id}** · {customlib.PREFIX_TO_TYPE.get(r.type_prefix, r.type_prefix)}"
                f"{(' · parent ' + r.parent_hint) if r.parent_hint else ''}  \n"
                f"<span style='color:#9CA3AF'>{r.text}</span>  \n"
                f"<span style='color:#F59E0B;font-size:.8em'>⚑ {flags}</span>",
                unsafe_allow_html=True)
            if row[1].button("🗑 Remove", key=f"rm_{r.id}"):
                customlib.remove_custom(r.id)
                for k in ("res", "dialogues"):
                    st.session_state.pop(k, None)
                st.rerun()

        st.markdown("Run the multi-agent reviewer on one of them:")
        pick_c = st.selectbox("Custom requirement", [r.id for r in current_custom],
                              key="custom_review_pick")
        if st.button("🤝 Review with the agents"):
            with st.spinner("Agents conferring…"):
                st.session_state.setdefault("dialogues", {})[pick_c] = \
                    agents.review_requirement(res.graph, pick_c)
        a = st.session_state.get("dialogues", {}).get(pick_c)
        if a:
            st.markdown(f"**Verdict** ({a.method}): {a.verdict}")
            st.markdown(" ".join(f"`{c}`" for c in a.chips))
            st.markdown("**Recommended actions**")
            for act in a.actions:
                st.markdown(f"- {act}")
            st.caption("Full dialogue is in the 🤝 Agent dialogue tab "
                       f"(pick {pick_c}).")

# --------------------------------------------------------------------------- #
# Evaluation tab
# --------------------------------------------------------------------------- #
with tab_eval:
    st.markdown(
        "We inject one **known defect at a time** into a clean requirement set "
        "(which itself produces zero findings) and measure recovery against a "
        "naive string-matching baseline."
    )
    if st.button("Run evaluation"):
        st.session_state.eval = evaluation.run()
    ev = st.session_state.get("eval") or evaluation.run()

    cc1, cc2, cc3 = st.columns(3)
    cc1.metric("Clean-base findings", ev["clean_base_findings"], help="should be 0")
    cc2.metric("T³ recall", ev["tracegraph"]["recall"])
    cc3.metric("Baseline recall", ev["baseline"]["recall"])

    import pandas as pd
    df = pd.DataFrame([
        {"defect category": r["category"],
         "T³": "✅" if r["tracegraph_caught"] else "❌",
         "string baseline": "✅" if r["baseline_caught"] else "❌"}
        for r in ev["scenarios"]
    ])
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption(
        f"T³ — precision {ev['tracegraph']['precision']}, "
        f"recall {ev['tracegraph']['recall']}, F1 {ev['tracegraph']['f1']}  •  "
        f"Baseline — precision {ev['baseline']['precision']}, "
        f"recall {ev['baseline']['recall']}, F1 {ev['baseline']['f1']}"
    )
